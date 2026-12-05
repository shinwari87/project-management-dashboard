# Certification evidence map

The project uses the same eight-project fictional scenario across three Microsoft technology pathways. The certification names were supplied by the portfolio owner. This map describes the repository's implementation and validation, rather than treating a credential as proof that these workloads have been deployed.

## DP-600: Fabric Analytics Engineer Associate

The [Fabric implementation](../fabric/) ingests the supplied CSV records into typed tables, validates keys and data quality, calculates gold reporting tables, and includes SQL endpoint reconciliation. The gold tables support a planned Direct Lake semantic model.

These files exercise data preparation, joins and aggregation, analytical assets, storage-mode decisions, and semantic-model planning. The deployment guide covers access and refresh checks. Notebook structure and Python syntax can be checked locally. Fabric Spark execution, Delta writes, workspace permissions, refresh, and Direct Lake performance require validation in a Fabric workspace.

The project implements a selected subset of [Microsoft's DP-600 objectives](https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/dp-600). It makes no claim of complete exam coverage or a deployed enterprise solution.

## DP-800: SQL AI Developer Associate

The [SQL Server implementation](../sqlserver/) provides typed tables, keys and constraints, deterministic sample loading, reporting views, and object-level permissions. The [risk retrieval component](../ai/) adds a vector import contract and SQL retrieval over risk and mitigation records. Search results carry source identifiers and evidence text so a reviewer can trace a response back to the scenario.

Embedding vectors must come from a real, consistently identified embedding model. Vector dimensions, source hashes, model identity, and retrieval coverage are part of the design. No embedding provider has been called during preparation. SQL Server execution, retrieval quality, query plans, and permission enforcement remain platform checks. The local checks validate the supplied input and artifact contracts.

This maps to database objects, T-SQL, object security, source-controlled validation, embeddings, and vector retrieval in [Microsoft's DP-800 objectives](https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/dp-800). The repository does not claim a trained AI model, a deployed assistant, or a completed SQL Database Project deployment pipeline.

## PL-300: Power BI Data Analyst Associate

The [Power BI implementation](../powerbi/) provides typed Power Query sources, a serialized model, one-to-many relationships, DAX measures, a report theme, and a row-level security example. The report guide defines the decision-focused layout and how to reconcile its results with the local analysis.

These artifacts address data preparation, model design, calculations, visualization planning, and row-level security from [Microsoft's PL-300 objectives](https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/pl-300). Local checks validate file structure and references. Import, refresh, DAX execution, report visuals, and security role behavior must be tested in Power BI before presenting a native report as completed.

## How the pathways fit together

```mermaid
flowchart TD
    S["Fictional project, milestone, and risk CSVs"]
    S --> L["Local SQLite reference analysis"]
    L --> E["CSV exports and snapshot"]
    E --> H["Packaged browser dashboard"]
    E --> P["Power BI Import model definition"]
    S --> F["Fabric notebook: typed silver and gold Delta tables"]
    F --> D["Direct Lake model deployment plan"]
    S --> Q["SQL Server 2025 schema and reporting views"]
    Q --> C["Risk text and source hashes"]
    C -. "optional external model execution" .-> M["User-selected embedding provider"]
    M --> V["Validated vectors and model signature"]
    C --> V
    V --> R["Vector retrieval with evidence IDs"]
```

The Fabric and SQL Server paths use the same source scenario but are separate deployment options. The checked-in Power BI model uses the CSV reference exports. Moving it to Direct Lake is a documented deployment step, not an existing cloud connection.

## A practical portfolio demonstration

1. Open the browser dashboard and identify an overdue milestone, a high open risk, and the project with no cost forecast.
2. Explain the grain of the three source tables and how separately aggregating milestones and risks prevents duplicated project budgets.
3. Run the local tests and inspect the SQL that computes weighted CPI and incomplete forecast coverage.
4. Import and run the Fabric notebook in a practice Lakehouse, then capture the reconciliation output and actual table lineage.
5. Deploy the SQL Server scripts to a dedicated practice database, generate real embeddings, test retrieved evidence, and record the model signature and evaluation results.
6. Import the Power BI model, build the report, validate the DAX totals and security role, and capture actual Power BI screenshots.

Record the environment, run date, results, changes, and contribution for each completed step. Keep deployment evidence separate from prepared source code. The fixed snapshot supports comparisons between projects; historical trend analysis requires additional dated source observations.
