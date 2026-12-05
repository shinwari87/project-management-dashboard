"""Regression tests for financial logic, reporting dates, and source integrity."""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze  # noqa: E402


class AnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = analyze.build_connection()
        self.addCleanup(self.connection.close)

    def one(self, sql: str, parameters: tuple = ()) -> dict:
        return dict(self.connection.execute(sql, parameters).fetchone())

    def test_source_counts_relations_and_snapshot_date(self) -> None:
        for table, expected in [("projects", 8), ("milestones", 24), ("risks", 16)]:
            self.assertEqual(self.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], expected)
        self.assertEqual(self.connection.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(self.one("SELECT * FROM settings")["status_date"], "2026-11-30")
        self.assertEqual(self.one("SELECT * FROM portfolio_summary")["overdue_milestones"], 3)
        self.assertEqual(self.one("SELECT * FROM portfolio_summary")["high_risks"], 4)

    def test_project_formulas_against_source_values(self) -> None:
        for row in self.connection.execute("SELECT * FROM project_summary"):
            self.assertAlmostEqual(row["pv"], row["budget"] * row["planned_pct"] / 100)
            self.assertAlmostEqual(row["ev"], row["budget"] * row["actual_pct"] / 100)
            self.assertAlmostEqual(row["cost_variance"], row["ev"] - row["actual_cost"])
            self.assertAlmostEqual(row["schedule_variance"], row["ev"] - row["pv"])
            if row["actual_cost"]:
                self.assertAlmostEqual(row["cpi"], row["ev"] / row["actual_cost"])
                self.assertAlmostEqual(row["eac"], row["budget"] / row["cpi"])

    def test_zero_denominators_are_null_not_infinite_or_zero(self) -> None:
        row = self.one("SELECT * FROM project_summary WHERE project_id='PRJ-008'")
        self.assertIsNone(row["cpi"])
        self.assertIsNone(row["spi"])
        self.assertIsNone(row["eac"])
        self.assertIsNone(row["forecast_variance"])
        self.assertEqual(row["status"], "Not started")
        self.connection.execute("UPDATE projects SET actual_pct=0, actual_cost=500 WHERE project_id='PRJ-001'")
        row = self.one("SELECT * FROM project_summary WHERE project_id='PRJ-001'")
        self.assertEqual(row["cpi"], 0)
        self.assertIsNone(row["eac"])

    def test_completed_eac_is_actual_cost_even_when_zero(self) -> None:
        row = self.one("SELECT * FROM project_summary WHERE project_id='PRJ-004'")
        self.assertEqual(row["status"], "Complete")
        self.assertEqual(row["eac"], row["actual_cost"])
        self.connection.execute("UPDATE projects SET actual_cost=0 WHERE project_id='PRJ-004'")
        row = self.one("SELECT * FROM project_summary WHERE project_id='PRJ-004'")
        self.assertIsNone(row["cpi"])
        self.assertEqual(row["eac"], 0)

    def test_portfolio_ratios_use_totals_not_averages(self) -> None:
        total = self.one("SELECT * FROM portfolio_summary")
        self.assertAlmostEqual(total["cpi"], 810950 / 863300)
        self.assertAlmostEqual(total["spi"], 810950 / 869050)
        simple_average = self.one("SELECT AVG(cpi) AS value FROM project_summary")["value"]
        self.assertNotAlmostEqual(total["cpi"], simple_average, places=3)
        self.assertAlmostEqual(total["weighted_actual_pct"], 100 * 810950 / 1324000)

    def test_partial_forecast_is_not_presented_as_complete(self) -> None:
        total = self.one("SELECT * FROM portfolio_summary")
        self.assertIsNone(total["eac"])
        self.assertIsNone(total["forecast_variance"])
        self.assertEqual(total["unforecastable_projects"], 1)
        self.assertEqual(total["is_forecast_complete"], 0)
        self.assertEqual(total["forecasted_budget"], 1199000)
        expected = sum(row[0] for row in self.connection.execute("SELECT eac FROM project_summary WHERE eac IS NOT NULL"))
        self.assertAlmostEqual(total["forecast_available_eac"], expected)
        self.connection.execute("UPDATE projects SET start_date='2026-11-01',planned_pct=10,actual_pct=10,actual_cost=15000 WHERE project_id='PRJ-008'")
        total = self.one("SELECT * FROM portfolio_summary")
        self.assertEqual(total["unforecastable_projects"], 0)
        self.assertEqual(total["is_forecast_complete"], 1)
        self.assertAlmostEqual(total["eac"], total["forecast_available_eac"])
        self.assertAlmostEqual(total["forecast_variance"], total["total_budget"] - total["eac"])

    def test_completed_late_milestone_is_not_currently_overdue(self) -> None:
        row = self.one("SELECT * FROM milestone_detail WHERE milestone_id='MS-004'")
        self.assertEqual(row["status_as_of"], "Complete")
        self.assertEqual(row["days_late"], 3)
        self.assertEqual(row["is_overdue"], 0)
        row = self.one("SELECT * FROM milestone_detail WHERE milestone_id='MS-002'")
        self.assertEqual(row["status_as_of"], "Overdue")
        self.assertEqual(row["days_late"], 10)

    def test_future_completion_does_not_remove_current_lateness(self) -> None:
        self.connection.execute("UPDATE milestones SET completed_date='2026-12-02' WHERE milestone_id='MS-002'")
        row = self.one("SELECT * FROM milestone_detail WHERE milestone_id='MS-002'")
        self.assertEqual(row["status_as_of"], "Overdue")
        self.assertEqual(row["days_late"], 10)
        self.assertEqual(row["is_overdue"], 1)
        project = self.one("SELECT * FROM project_summary WHERE project_id='PRJ-001'")
        self.assertEqual(project["completed_milestones"], 1)
        self.connection.execute("UPDATE milestones SET due_date='2026-11-30' WHERE milestone_id='MS-002'")
        row = self.one("SELECT * FROM milestone_detail WHERE milestone_id='MS-002'")
        self.assertEqual(row["status_as_of"], "Open")
        self.assertEqual(row["days_late"], 0)
        self.assertEqual(row["is_overdue"], 0)

    def test_high_closed_risk_excluded_and_dates_control_risk_status(self) -> None:
        closed = self.one("SELECT * FROM risk_detail WHERE risk_id='RSK-006'")
        self.assertEqual(closed["score"], 16)
        self.assertEqual(closed["severity"], "High")
        self.assertEqual(closed["is_high_open"], 0)
        self.connection.execute("UPDATE risks SET closed_date='2026-12-02' WHERE risk_id='RSK-006'")
        future_closed = self.one("SELECT * FROM risk_detail WHERE risk_id='RSK-006'")
        self.assertEqual(future_closed["status"], "Open")
        self.assertEqual(future_closed["is_high_open"], 1)
        self.connection.execute("UPDATE risks SET opened_date='2026-12-01' WHERE risk_id='RSK-016'")
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM risk_detail WHERE risk_id='RSK-016'").fetchone()[0], 0)

    def test_high_risk_threshold_is_inclusive_and_open_only(self) -> None:
        boundary = self.one("SELECT * FROM risk_detail WHERE risk_id='RSK-012'")
        self.assertEqual(boundary["score"], 15)
        self.assertEqual(boundary["is_high_open"], 1)
        self.connection.execute("UPDATE risks SET impact=4 WHERE risk_id='RSK-012'")
        below = self.one("SELECT * FROM risk_detail WHERE risk_id='RSK-012'")
        self.assertEqual(below["severity"], "Medium")
        self.assertEqual(below["is_high_open"], 0)

    def test_database_rejects_duplicate_or_orphan_records(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute("INSERT INTO projects SELECT * FROM projects WHERE project_id='PRJ-001'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute("UPDATE milestones SET project_id='missing' WHERE milestone_id='MS-001'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute("UPDATE risks SET probability=6 WHERE risk_id='RSK-001'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute("UPDATE projects SET planned_pct=101 WHERE project_id='PRJ-001'")


class PublishedArtifactTests(unittest.TestCase):
    def test_regeneration_is_deterministic_and_csv_matches_json(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            first = analyze.generate(output)
            first_hash = hashlib.sha256((output / "dashboard-snapshot.json").read_bytes()).hexdigest()
            second = analyze.generate(output)
            self.assertEqual(first, second)
            self.assertEqual(first_hash, hashlib.sha256((output / "dashboard-snapshot.json").read_bytes()).hexdigest())
            self.assertTrue(first["meta"]["synthetic"])
            self.assertIsNone(first["portfolio"]["eac"])
            self.assertEqual(first["meta"]["status_date"], "2026-11-30")
            with (output / "reports/project_summary.csv").open(newline="", encoding="utf-8") as handle:
                projects = list(csv.DictReader(handle))
            self.assertEqual(len(projects), len(first["projects"]))
            self.assertEqual(projects[-1]["eac"], "")
            for source, exported in zip(first["projects"], projects):
                self.assertEqual(source["project_id"], exported["project_id"])
                self.assertEqual(source["ev"], float(exported["ev"]))
            exported_forecast = sum(float(row["eac"]) for row in projects if row["eac"])
            self.assertEqual(round(exported_forecast, 2), round(first["portfolio"]["forecast_available_eac"], 2))
            with sqlite3.connect(output / "reports/portfolio.sqlite") as database:
                self.assertEqual(database.execute("SELECT COUNT(*) FROM project_summary").fetchone()[0], 8)
                self.assertEqual(database.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_source_hashes_match_actual_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            snapshot = analyze.generate(Path(temporary))
            for source in snapshot["meta"]["source_files"]:
                self.assertEqual(source["sha256"], hashlib.sha256((ROOT / source["path"]).read_bytes()).hexdigest())

    def test_loader_rejects_nonfinite_numbers_bad_dates_and_blank_roles(self) -> None:
        for old, new in [("185000", "NaN"), ("2026-06-01", "2026-02-30"), ("Operations Sponsor", "")]:
            with self.subTest(new=new), tempfile.TemporaryDirectory() as temporary:
                data_dir = Path(temporary) / "data"
                shutil.copytree(analyze.DATA_DIR, data_dir)
                path = data_dir / "projects.csv"
                path.write_text(path.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
                with self.assertRaises(ValueError):
                    analyze.build_connection(data_dir)


if __name__ == "__main__":
    unittest.main()
