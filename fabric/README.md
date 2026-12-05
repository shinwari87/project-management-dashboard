# Fabric Lakehouse implementation

This folder adds an executable Fabric implementation of the same synthetic project portfolio. It demonstrates typed ingestion, validation, Delta tables, earned-value transformations, and reconciliation. The Direct Lake model and operational controls are implementation plans. No Fabric workspace, capacity, Lakehouse, notebook job, or semantic model has been created or executed by this project.

```mermaid
flowchart LR
    A[Files/project-management/data<br/>3 CSVs + scenario.json] --> B[PySpark validation]
    B --> C[pm_silver<br/>projects, milestones, risks, scenario]
    C --> D[pm_gold<br/>project_summary, milestone_detail,<br/>risk_detail, portfolio_summary]
    D --> E[SQL analytics endpoint<br/>read-only reconciliation]
    D --> F[Direct Lake model<br/>three detail tables + DAX]
```

The notebook computes gold frames from the validated silver frames in the same run, then writes both layers. The schemas and eight target names are fixed. Rerunning replaces those practice tables; it does not append historical snapshots or automatically evolve schemas. Delta provides the table storage shared by Spark and downstream analytics. [Microsoft: Lakehouse and Delta tables](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-and-delta-tables)

## Run in an authorized Fabric workspace

1. Use a schema-enabled Lakehouse and attach it as the notebook's default. Create `pm_silver` and `pm_gold` schemas in the Lakehouse explorer. Schema-qualified `saveAsTable` writes resolve against the default Lakehouse. [Microsoft: Lakehouse schemas](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-schemas)
2. Upload the repository's `data/projects.csv`, `data/milestones.csv`, `data/risks.csv`, and `data/scenario.json` to `Files/project-management/data` without changing their contents.
3. Import [lakehouse_pipeline.ipynb](lakehouse_pipeline.ipynb). Confirm the default Lakehouse and PySpark language. Run all cells. `WRITE_TABLES=True` writes the eight named tables; set it to `False` for a validation-only run.
4. After the notebook completes, run [sql_endpoint_reconcile.sql](sql_endpoint_reconcile.sql) against that Lakehouse's SQL analytics endpoint. Its check query should return zero failures. The file contains SELECT queries only. Endpoint metadata synchronization is separate from Spark completion. [Microsoft: SQL analytics endpoint metadata sync](https://learn.microsoft.com/en-us/fabric/data-engineering/sql-analytics-endpoint-metadata-sync)
5. Follow [direct-lake-model.md](direct-lake-model.md) to connect physical gold tables and reuse the repository's measures.

The canonical source hashes trigger exact baseline checks: 8 projects, 24 milestones, 16 risks; $1,324,000 BAC; CPI 0.9394; SPI 0.9331; 3 overdue milestones; 4 high open risks; one unforecastable project. These are the existing locally validated SQLite results, not Fabric execution results. Modified source files still receive range, key, relationship, date, total, coverage, and boundary checks; fixed baseline totals are skipped with an explicit message.

## Maintain and validate locally

Edit [lakehouse_pipeline.py](lakehouse_pipeline.py), then regenerate the notebook:

```bash
python3 fabric/sync_notebook.py
python3 fabric/sync_notebook.py --check
```

The check uses Python's standard library to validate notebook structure, compile all seven code cells, and confirm that the notebook matches the readable source. It does not import PySpark or execute transformations. PySpark is not installed in the local validation environment. The notebook has no fabricated cell outputs; Fabric runtime behavior, managed-table writes, endpoint queries, permissions, and Direct Lake refresh remain unverified until the documented cloud run is completed.

The implementation is a focused DP-600 practice example. It is not evidence of all exam objectives, a deployed production solution, or previously delivered employer work. The existing [data dictionary](../data/README.md) remains the metric contract.
