#!/usr/bin/env python3
"""Serialize the reviewed M queries and DAX definitions as a TOM/TMSL database.

This writes local definition files only. It does not connect, deploy, or refresh.
Run validate_model.py afterward. Standard library only.
"""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
TABLES = {
    "ProjectSummary": ("project_summary.csv", "project_id"),
    "MilestoneDetail": ("milestone_detail.csv", "milestone_id"),
    "RiskDetail": ("risk_detail.csv", "risk_id"),
}
TYPE_MAP = {
    "type text": "string", "type date": "dateTime", "type number": "double",
    "Currency.Type": "decimal", "Int64.Type": "int64",
}
MONEY = "$#,0.00;($#,0.00);$0.00"
PERCENT_MEASURES = {
    "Budget Weighted Progress", "Budget Weighted Planned Progress",
    "Forecast Coverage", "Forecast Budget Coverage", "Milestone Completion Rate",
}
COUNT_MEASURES = {
    "Projects", "Forecastable Projects", "Unforecastable Projects", "Milestones",
    "Completed Milestones", "Overdue Milestones", "Open Risks", "Open High Risks",
}
INDEX_MEASURES = {"Cost Performance Index", "Schedule Performance Index"}


def read_m(name):
    return (HERE / f"{name}.pq").read_text(encoding="utf-8").strip()


def read_types(name):
    return re.findall(r'\{"([a-z_]+)",\s*(type text|type date|type number|Currency.Type|Int64.Type)\}', read_m(name))


def read_measures():
    # Top-level measure definitions start at column zero. Remove comment lines
    # before splitting, so explanatory comments cannot become DAX expressions.
    source = "\n".join(line for line in (HERE / "measures.dax").read_text().splitlines()
                       if not line.lstrip().startswith("//"))
    starts = list(re.finditer(r"^([A-Za-z][A-Za-z ]+)\s*=", source, re.MULTILINE))
    definitions = []
    for index, match in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(source)
        definitions.append((match.group(1).strip(), source[match.end():end].strip()))
    return definitions


def measure_folder(name):
    if "Milestone" in name:
        return "Milestones"
    if "Risk" in name:
        return "Risks"
    if any(word in name for word in ("Forecast", "EAC", "Estimate")):
        return "Forecast and coverage"
    return "Portfolio performance"


def build_model():
    tables = []
    for name, (csv_name, key) in TABLES.items():
        columns = []
        for column_name, m_type in read_types(name):
            column = {
                "name": column_name, "dataType": TYPE_MAP[m_type],
                "sourceColumn": column_name, "summarizeBy": "none",
            }
            if column_name == key:
                column["isKey"] = True
            if m_type == "type date":
                column["formatString"] = "yyyy-MM-dd"
            elif m_type == "Currency.Type":
                column["formatString"] = MONEY
            elif m_type == "Int64.Type":
                column["formatString"] = "0"
            elif column_name in {"planned_pct", "actual_pct"}:
                column["formatString"] = "0.0"
                column["description"] = "Source percentage on a 0 to 100 scale, not a fractional percentage."
            elif m_type == "type number":
                column["formatString"] = "0.0000"
            if name == "ProjectSummary" and column_name in {"cpi", "spi"}:
                column["isHidden"] = True
                column["description"] = "Project-level source index. Use explicit portfolio ratio measures for totals."
            columns.append(column)
        table = {
            "name": name,
            "description": f"Synthetic snapshot at 2026-11-30. Source: reports/{csv_name}.",
            "columns": columns,
            "partitions": [{
                "name": name, "mode": "import",
                "source": {"type": "m", "expression": read_m(name).splitlines()},
            }],
        }
        tables.append(table)

    measures = []
    for name, expression in read_measures():
        fmt = ("0.0%" if name in PERCENT_MEASURES else
               "0" if name in COUNT_MEASURES else
               "0.00" if name in INDEX_MEASURES else MONEY)
        measures.append({
            "name": name, "expression": expression.splitlines(),
            "formatString": fmt, "displayFolder": measure_folder(name),
            "description": "Explicit measure from powerbi/measures.dax; see the build guide for snapshot and filter semantics.",
        })
    tables[0]["measures"] = measures
    relationships = [{
        "name": f"{detail}_ProjectSummary", "isActive": True,
        "fromTable": detail, "fromColumn": "project_id", "fromCardinality": "many",
        "toTable": "ProjectSummary", "toColumn": "project_id", "toCardinality": "one",
        "crossFilteringBehavior": "oneDirection", "securityFilteringBehavior": "oneDirection",
    } for detail in ("MilestoneDetail", "RiskDetail")]
    return {
        "name": "ProjectManagementPortfolio",
        "compatibilityLevel": 1600,
        "model": {
            "culture": "en-US", "sourceQueryCulture": "en-US", "defaultMode": "import",
            "defaultPowerBIDataSourceVersion": "powerBI_V3", "discourageImplicitMeasures": True,
            "annotations": [
                {"name": "PortfolioSnapshotDate", "value": "2026-11-30"},
                {"name": "DataClassification", "value": "Synthetic practice data"},
                {"name": "SourceGenerator", "value": "powerbi/build_model.py"},
            ],
            "expressions": [{"name": name, "kind": "m", "expression": read_m(name).splitlines()}
                            for name in ("ReportsFolder", "LoadReportCsv")],
            "tables": tables,
            "relationships": relationships,
            "roles": [{
                "name": "DeliveryLeadReview", "modelPermission": "read",
                "description": "Practice static RLS: only projects managed by the Delivery Lead role. No members are assigned.",
                "members": [],
                "tablePermissions": [{
                    "name": "ProjectSummary",
                    "filterExpression": "[manager_role] = \"Delivery Lead\"",
                }],
            }],
        },
    }


if __name__ == "__main__":
    model = build_model()
    (HERE / "model.bim").write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
    (HERE / "definition.pbism").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "1.0", "settings": {},
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote model.bim: {len(model['model']['tables'])} tables, "
          f"{len(model['model']['tables'][0]['measures'])} measures, 2 relationships, 1 role.")
