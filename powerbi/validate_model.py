#!/usr/bin/env python3
"""Validate portable model wiring and source consistency without a server.

This is deliberately not a TOM deserializer, M compiler, or DAX engine.
It checks the exported contract, references, key integrity, and DAX lexical
structure. Engine validation and RLS testing remain separate build steps.
"""

import csv
import json
import re
from datetime import date
from decimal import Decimal

from build_model import HERE, TABLES, TYPE_MAP, build_model, read_measures, read_types


def joined(value):
    return "\n".join(value) if isinstance(value, list) else value


def check_delimiters(expression, label):
    stack = []
    quoted = False
    index = 0
    while index < len(expression):
        char = expression[index]
        if char == '"':
            if quoted and index + 1 < len(expression) and expression[index + 1] == '"':
                index += 2
                continue
            quoted = not quoted
        elif not quoted:
            if char in "([":
                stack.append(char)
            elif char in ")]":
                assert stack and stack.pop() == {")": "(", "]": "["}[char], f"Unbalanced DAX delimiters: {label}"
        index += 1
    assert not quoted and not stack, f"Unclosed DAX string/delimiter: {label}"


def main():
    database = json.loads((HERE / "model.bim").read_text())
    assert database == build_model(), "model.bim is stale; run python3 powerbi/build_model.py"
    assert database["compatibilityLevel"] == 1600
    model = database["model"]
    assert model["defaultMode"] == "import"
    tables = {table["name"]: table for table in model["tables"]}
    assert set(tables) == set(TABLES)
    expressions = {item["name"]: item for item in model["expressions"]}
    assert set(expressions) == {"ReportsFolder", "LoadReportCsv"}
    assert all(item["kind"] == "m" for item in expressions.values())
    assert "IsParameterQuery = true" in joined(expressions["ReportsFolder"]["expression"])
    assert "ReportsFolder" in joined(expressions["LoadReportCsv"]["expression"])

    rows = {}
    for name, (filename, key) in TABLES.items():
        table = tables[name]
        with (HERE.parent / "reports" / filename).open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            headers = reader.fieldnames
            rows[name] = list(reader)
        columns = {column["name"]: column for column in table["columns"]}
        assert len(columns) == len(table["columns"]), f"Duplicate columns in {name}"
        assert set(columns) == set(headers), f"CSV/model schema mismatch: {name}"
        for field, source_type in read_types(name):
            column = columns[field]
            assert column["dataType"] == TYPE_MAP[source_type], f"Incorrect TOM type: {name}.{field}"
            assert column["sourceColumn"] == field
            assert column["summarizeBy"] == "none"
            for row in rows[name]:
                value = row[field]
                if value and source_type == "type date":
                    date.fromisoformat(value)
                elif value and source_type in {"Currency.Type", "type number", "Int64.Type"}:
                    number = Decimal(value)
                    assert number.is_finite()
                    if source_type == "Int64.Type":
                        assert number == number.to_integral_value()
        values = [row[key] for row in rows[name]]
        assert all(values) and len(values) == len(set(values)), f"Invalid primary key: {name}.{key}"
        assert columns[key]["isKey"] is True
        assert {row["status_date"] for row in rows[name]} == {"2026-11-30"}
        assert len(table["partitions"]) == 1
        partition = table["partitions"][0]
        assert partition["mode"] == "import" and partition["source"]["type"] == "m"
        source = joined(partition["source"]["expression"])
        assert f'LoadReportCsv("{filename}"' in source
        print(f"PASS {name}: {len(rows[name])} rows, {len(columns)} typed source columns")

    relationships = model["relationships"]
    assert len(relationships) == 2
    assert {r["fromTable"] for r in relationships} == {"MilestoneDetail", "RiskDetail"}
    for relation in relationships:
        assert relation["toTable"] == "ProjectSummary"
        assert relation["fromColumn"] == relation["toColumn"] == "project_id"
        assert relation["fromCardinality"] == "many" and relation["toCardinality"] == "one"
        assert relation["isActive"] is True
        assert relation["crossFilteringBehavior"] == relation["securityFilteringBehavior"] == "oneDirection"
        parent_keys = {row[relation["toColumn"]] for row in rows[relation["toTable"]]}
        assert all(row[relation["fromColumn"]] in parent_keys for row in rows[relation["fromTable"]])
    print("PASS relationship endpoints, cardinality, filter/security direction, and source foreign keys")

    all_measures = [measure for table in tables.values() for measure in table.get("measures", [])]
    measures = {measure["name"]: measure for measure in all_measures}
    assert len(measures) == len(all_measures), "Duplicate measures"
    assert {name: joined(measure["expression"]) for name, measure in measures.items()} == dict(read_measures())
    dependencies = {}
    qualified = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*)\[([^\]]+)\]")
    for name, measure in measures.items():
        expression = joined(measure["expression"])
        assert expression.strip()
        check_delimiters(expression, name)
        for table_name, column in qualified.findall(expression):
            assert table_name in tables, f"Unknown table in {name}: {table_name}"
            assert column in {c["name"] for c in tables[table_name]["columns"]}, f"Unknown column in {name}: {column}"
        remaining = qualified.sub("", expression)
        dependencies[name] = set(re.findall(r"\[([^\]]+)\]", remaining))
        assert dependencies[name] <= set(measures), f"Unknown measure reference in {name}"

    def visit(name, path):
        assert name not in path, f"Circular measure reference: {name}"
        for dependency in dependencies[name]:
            visit(dependency, path | {name})

    for name in measures:
        visit(name, set())
    print(f"PASS {len(measures)} DAX definitions: names, references, delimiters, and dependency graph")

    assert len(model["roles"]) == 1
    role = model["roles"][0]
    assert role["name"] == "DeliveryLeadReview" and role["modelPermission"] == "read"
    assert not role["members"], "Practice artifact must not assign identities"
    assert role["tablePermissions"] == [{"name": "ProjectSummary", "filterExpression": '[manager_role] = "Delivery Lead"'}]
    visible = {row["project_id"] for row in rows["ProjectSummary"] if row["manager_role"] == "Delivery Lead"}
    assert visible == {"PRJ-001"}, "Unexpected practice role scope"
    child_counts = [sum(row["project_id"] in visible for row in rows[name]) for name in ("MilestoneDetail", "RiskDetail")]
    assert child_counts == [3, 2]
    print("PASS static RLS example: PRJ-001, 3 milestones, 2 risk records; no role members")

    pbism = json.loads((HERE / "definition.pbism").read_text())
    assert pbism["version"] == "1.0" and pbism["settings"] == {}
    theme = json.loads((HERE / "theme.json").read_text())
    assert theme["name"] and len(theme["dataColors"]) >= 2
    for color in theme["dataColors"] + [theme[k] for k in ("background", "foreground", "tableAccent", "good", "neutral", "bad")]:
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", color), f"Invalid theme color: {color}"
    print("PASS semantic model descriptor and theme JSON structure")
    print("Static validation complete. TOM loading, M refresh, DAX execution, and RLS enforcement are not tested by this script.")


if __name__ == "__main__":
    main()
