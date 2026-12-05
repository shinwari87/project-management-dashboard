#!/usr/bin/env python3
"""Validate synthetic source tables, run SQLite views, and publish a fixed snapshot.

Uses only Python's standard library. Run from any directory:
    python3 scripts/analyze.py
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SQL_DIR = ROOT / "sql"
SOURCE_COLUMNS = {
    "projects": ["project_id", "name", "sponsor_role", "manager_role", "start_date",
                 "target_date", "budget", "planned_pct", "actual_pct", "actual_cost"],
    "milestones": ["milestone_id", "project_id", "name", "owner_role", "due_date",
                   "completed_date", "next_action"],
    "risks": ["risk_id", "project_id", "description", "probability", "impact", "status",
              "accountable_role", "mitigation", "opened_date", "closed_date"],
}
NULLABLE = {"completed_date", "closed_date"}
NUMERIC = {"budget", "planned_pct", "actual_pct", "actual_cost", "probability", "impact"}
INTEGER = {"probability", "impact"}
FORECAST_FIELDS = {"eac", "forecast_variance", "forecast_available_eac", "forecast_available_variance"}
DATE_COLUMNS = {"start_date", "target_date", "due_date", "completed_date", "opened_date", "closed_date"}
METRIC_DEFINITIONS = {
    "budget": "Budget at completion (BAC), in USD.",
    "pv": "Planned value = budget * planned_pct / 100.",
    "ev": "Earned value = budget * actual_pct / 100.",
    "actual_cost": "Cumulative actual cost (AC) at the status date, in USD.",
    "cpi": "Cost performance index = EV / AC. Undefined when AC is zero. Portfolio CPI uses sum(EV) / sum(AC).",
    "spi": "Schedule performance index = EV / PV. Undefined when PV is zero. This is a ratio, not elapsed days. Portfolio SPI uses sum(EV) / sum(PV).",
    "eac": "Estimate at completion = BAC / CPI when CPI is positive. Completed projects use actual cost. Undefined estimates stay null. Assumes current cost efficiency continues.",
    "forecast_variance": "Budget minus EAC. Positive is a forecast underspend; negative is a forecast overrun.",
    "forecast_available_eac": "Sum of defined project EAC values. This is a partial forecast when unforecastable_projects is greater than zero.",
    "portfolio_eac": "Sum of project EAC only when every project has an EAC. Otherwise null, with coverage disclosed separately.",
    "cost_variance": "EV minus AC, in USD. Positive means earned value exceeds actual cost.",
    "schedule_variance": "EV minus PV, in USD of budgeted work. This is not a duration.",
    "days_late": "Calendar days after milestone due date. For a completed milestone, use completion date if on or before status date. Otherwise use status date. Minimum zero.",
    "overdue_milestones": "Incomplete as of the status date and due strictly before that date. A milestone due today is not overdue.",
    "high_risks": "Open as of the status date with probability * impact >= 15. Closed risks do not count.",
    "risk_severity": "Score 15-25 High; score 8-14 Medium; score 1-7 Low. These illustrative ordinal scores are not probabilities or expected monetary values.",
    "project_status": "Complete if actual_pct=100; Not started if planned_pct=actual_pct=actual_cost=0; At risk if CPI<0.90, SPI<0.90, or any overdue milestone; Watch if CPI<0.95, SPI<0.95, or any high open risk; otherwise On track. Evaluated in that order.",
    "weighted_progress": "Portfolio planned/actual percent equals sum(PV)/sum(BAC) or sum(EV)/sum(BAC), multiplied by 100.",
}


def read_scenario(data_dir: Path = DATA_DIR) -> dict[str, Any]:
    scenario = json.loads((data_dir / "scenario.json").read_text(encoding="utf-8"))
    date.fromisoformat(scenario["status_date"])
    if scenario.get("synthetic") is not True:
        raise ValueError("This example must remain explicitly labeled synthetic.")
    return scenario


def read_source(table: str, data_dir: Path = DATA_DIR) -> list[dict[str, Any]]:
    """Fail on malformed headers, blank required fields, dates, or numeric input."""
    path = data_dir / f"{table}.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != SOURCE_COLUMNS[table]:
            raise ValueError(f"{path.name}: headers must be {SOURCE_COLUMNS[table]}")
        records: list[dict[str, Any]] = []
        for line_no, record in enumerate(reader, 2):
            if None in record or any(value is None for value in record.values()):
                raise ValueError(f"{path.name}:{line_no}: wrong number of columns")
            cleaned: dict[str, Any] = {}
            for field, value in record.items():
                value = value.strip()
                if not value:
                    if field not in NULLABLE:
                        raise ValueError(f"{path.name}:{line_no}: {field} is required")
                    cleaned[field] = None
                    continue
                if field in DATE_COLUMNS:
                    if date.fromisoformat(value).isoformat() != value:
                        raise ValueError(f"{path.name}:{line_no}: use ISO dates")
                if field in NUMERIC:
                    numeric = float(value)
                    if not math.isfinite(numeric):
                        raise ValueError(f"{path.name}:{line_no}: {field} must be finite")
                    if field in INTEGER and not numeric.is_integer():
                        raise ValueError(f"{path.name}:{line_no}: {field} must be an integer")
                    cleaned[field] = int(numeric) if field in INTEGER else numeric
                else:
                    cleaned[field] = value
            records.append(cleaned)
    if not records:
        raise ValueError(f"{path.name}: source table is empty")
    return records


def build_connection(data_dir: Path = DATA_DIR) -> sqlite3.Connection:
    """Build the database in memory; SQLite enforces IDs, relations, and ranges."""
    scenario = read_scenario(data_dir)
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    try:
        connection.executescript((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
        connection.execute("INSERT INTO settings VALUES (?)", (scenario["status_date"],))
        for table, columns in SOURCE_COLUMNS.items():
            placeholders = ",".join("?" for _ in columns)
            records = read_source(table, data_dir)
            connection.executemany(
                f"INSERT INTO {table} ({','.join(columns)}) VALUES ({placeholders})",
                [[row[field] for field in columns] for row in records],
            )
        future_progress = connection.execute(
            "SELECT project_id FROM projects WHERE start_date > ? AND (actual_pct > 0 OR actual_cost > 0)",
            (scenario["status_date"],),
        ).fetchall()
        if future_progress:
            raise ValueError("Projects starting after the reporting date cannot have actual progress or cost.")
        connection.executescript((SQL_DIR / "analysis.sql").read_text(encoding="utf-8"))
        connection.commit()
        return connection
    except Exception:
        connection.close()
        raise


def normalized(row: sqlite3.Row) -> dict[str, Any]:
    """Keep nulls explicit and make published number precision consistent."""
    output = dict(row)
    for key, value in output.items():
        if isinstance(value, float):
            precision = 6 if key in FORECAST_FIELDS else 4 if key in {"cpi", "spi"} else 2
            output[key] = round(value, precision)
    return output


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def generate(output_dir: Path = ROOT, data_dir: Path = DATA_DIR) -> dict[str, Any]:
    """Publish a stable snapshot. No wall-clock timestamp enters generated files."""
    output_dir = Path(output_dir)
    reports = output_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    connection = build_connection(data_dir)
    try:
        tables = {}
        for key, view, order_by in [
            ("projects", "project_summary", "project_id"),
            ("milestones", "milestone_detail", "milestone_id"),
            ("risks", "risk_detail", "risk_id"),
        ]:
            tables[key] = [normalized(row) for row in connection.execute(f"SELECT * FROM {view} ORDER BY {order_by}")]
            write_csv(reports / f"{view}.csv", tables[key])
        portfolio = normalized(connection.execute("SELECT * FROM portfolio_summary").fetchone())
        portfolio["is_forecast_complete"] = bool(portfolio["is_forecast_complete"])
        scenario = read_scenario(data_dir)
        source_paths = [data_dir / "scenario.json"] + [data_dir / f"{table}.csv" for table in SOURCE_COLUMNS]
        source_metadata = [
            {"path": f"data/{path.name}", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            for path in source_paths
        ]
        snapshot = {
            "meta": {
                "schema_version": 1,
                **scenario,
                "source_files": source_metadata,
                "row_counts": {key: len(value) for key, value in tables.items()},
                "query_source": "sql/analysis.sql",
                "query_ids": ["project_summary", "milestone_detail", "risk_detail", "portfolio_summary"],
                "generated_by": "python3 scripts/analyze.py",
                "metric_definitions": METRIC_DEFINITIONS,
                "precision": "Modeled EAC and forecast variances retain 6 decimal places for aggregation; other USD values and percentages retain 2; CPI/SPI retain 4. Display currency at 2 decimal places. Ratios and totals are computed before rounding.",
                "limitations": [
                    "Illustrative data and scoring thresholds; no real organization or personal records.",
                    "Progress percentages are assumed deliverable estimates, not independently measured production results.",
                    "EAC extrapolates current cost efficiency and does not model scope changes or future cost commitments.",
                    "Financial balances support this one status date. Changing only a date does not create a historical snapshot.",
                ],
            },
            "portfolio": portfolio,
            **tables,
        }
        write_json(reports / "portfolio_summary.json", portfolio)
        write_json(output_dir / "dashboard-snapshot.json", snapshot)
        database_path = reports / "portfolio.sqlite"
        if database_path.exists():
            database_path.unlink()
        with sqlite3.connect(database_path) as destination:
            connection.backup(destination)
        return snapshot
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT, help="Destination for reports/ and dashboard-snapshot.json")
    args = parser.parse_args()
    snapshot = generate(args.output_dir)
    counts = snapshot["meta"]["row_counts"]
    print(f"Generated snapshot as of {snapshot['meta']['status_date']}: "
          f"{counts['projects']} projects, {counts['milestones']} milestones, {counts['risks']} risks.")
    print(f"Outputs: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
