#!/usr/bin/env python3
"""Build or statically validate the Fabric notebook using only the standard library.

python3 fabric/sync_notebook.py          # regenerate from the readable source
python3 fabric/sync_notebook.py --check  # check without writing, suitable for CI
This does not execute Spark or authenticate to Fabric.
"""

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "lakehouse_pipeline.py"
NOTEBOOK = HERE / "lakehouse_pipeline.ipynb"


def build_notebook():
    cells, buffer, kind = [], [], None

    def append_cell():
        if kind is None:
            return
        text = "".join(buffer).strip() + "\n"
        if kind == "markdown":
            text = "".join(line[2:] if line.startswith("# ") else "\n" if line.strip() == "#" else line
                           for line in text.splitlines(keepends=True))
        cell = {"cell_type": kind, "id": hashlib.sha256(f"{len(cells)}:{text}".encode()).hexdigest()[:12],
                "metadata": {}, "source": text.splitlines(keepends=True)}
        if kind == "code":
            cell.update({"execution_count": None, "outputs": []})
            compile(text, f"{SOURCE.name}:cell-{len(cells)}", "exec")
        cells.append(cell)

    for line in SOURCE.read_text(encoding="utf-8").splitlines(keepends=True):
        if line.startswith("# %%"):
            append_cell()
            kind = "markdown" if "[markdown]" in line else "code"
            buffer = []
        else:
            buffer.append(line)
    append_cell()
    compile(SOURCE.read_text(encoding="utf-8"), str(SOURCE), "exec")
    return {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Synapse PySpark", "language": "python", "name": "synapse_pyspark"},
            "language_info": {"name": "python"},
            "description": "Synthetic portfolio Lakehouse pipeline. Fabric execution is not verified.",
        },
        "cells": cells,
    }


def validate(notebook):
    if notebook.get("nbformat") != 4 or notebook.get("nbformat_minor") != 5:
        raise ValueError("Notebook must use nbformat 4.5")
    if not notebook.get("cells") or notebook["metadata"]["language_info"]["name"] != "python":
        raise ValueError("Missing notebook cells or Python metadata")
    seen = set()
    for number, cell in enumerate(notebook["cells"]):
        if cell["id"] in seen or not cell["id"]:
            raise ValueError("Duplicate or missing cell ID")
        seen.add(cell["id"])
        if cell["cell_type"] not in {"markdown", "code"} or not isinstance(cell["source"], list):
            raise ValueError("Unsupported cell structure")
        if cell["cell_type"] == "code":
            if cell["execution_count"] is not None or cell["outputs"]:
                raise ValueError("Unexecuted deliverable must not contain fabricated outputs")
            compile("".join(cell["source"]), f"cell-{number}", "exec")
    return sum(cell["cell_type"] == "code" for cell in notebook["cells"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = build_notebook()
    if not args.check:
        NOTEBOOK.write_text(json.dumps(expected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    observed = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    code_cells = validate(observed)
    if observed != expected:
        raise ValueError("Notebook differs from readable source. Run python3 fabric/sync_notebook.py")
    print(f"Notebook structure, source sync, and {code_cells} Python code cells validated. Spark execution not performed.")


if __name__ == "__main__":
    main()
