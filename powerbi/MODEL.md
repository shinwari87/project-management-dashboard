# Native semantic model source

[model.bim](model.bim) is a serialized TOM/TMSL database definition at compatibility level 1600. It contains three tables, 53 typed source columns, 27 DAX measures, three Import partitions, two relationships, two named M expressions, and one example RLS role. It is a real metadata artifact with executable query and measure definitions. Data, credentials, a report canvas, and a completed PBIX are not embedded.

Microsoft documents `model.bim` as the TMSL database definition used in a [Power BI project semantic model folder](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-dataset). The accompanying [definition.pbism](definition.pbism) selects format version 1.0, which expects TMSL. These two files are the native model definition parts, not a complete Power BI project or report. Fabric supports [TMSL and TMDL semantic model definitions](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/semantic-model-definition); a model uses one format at a time.

## Open and inspect the artifact

1. On Windows, open Tabular Editor 2 and choose **File > Open > From File**.
2. Select this folder's `model.bim`. This loads metadata into the editor without deploying it. Tabular Editor's [official getting-started guide](https://docs.tabulareditor.com/en/getting-started/Getting-Started-te2.html) documents this supported workflow and its TOM-based loading.
3. Inspect the tables, measure expressions, Import partitions, relationships, named expressions, and `DeliveryLeadReview` role.
4. In **Expressions > ReportsFolder**, replace the placeholder local path with the folder containing the three report CSVs. Preserve the `meta` parameter declaration. Save a local working copy.
5. To create a report through the manual Desktop path, follow [README.md](README.md). To integrate the native definition into your own Power BI project, use a newly created project configured for TMSL and its semantic model folder. Preserve the report's reference to that folder and use `model.bim` with `definition.pbism`. The TMDL `definition/` format is an alternative, not an additional copy of this model.
6. In the chosen model authoring environment, configure local file access, refresh all three tables, validate DAX, and run the reconciliation and role checks below. Opening a JSON file alone does not validate the M queries or calculate the measures.

For an offline metadata inspection, the equivalent command is:

```powershell
TabularEditor.exe "C:\Projects\project-management-dashboard\powerbi\model.bim"
```

The checked-in artifact is a local CSV Import model. A published service model needs an appropriate refresh connection and gateway or a supported cloud source. No workspace, tenant, account, or deployment target is encoded here.

## Model contract

| Object | Contract |
| --- | --- |
| ProjectSummary | One row per project at 2026-11-30; unique `project_id`; project attributes and snapshot financial values |
| MilestoneDetail | One row per milestone; unique `milestone_id`; as-of completion and overdue flags |
| RiskDetail | One row per risk opened by the snapshot; unique `risk_id`; as-of open and high-risk flags |
| ReportsFolder | Required text parameter with an editable local placeholder |
| LoadReportCsv | UTF-8 CSV function with explicit column types and empty-string-to-null conversion |
| Relationships | MilestoneDetail and RiskDetail many-to-one to ProjectSummary by `project_id`; active; single-direction query and security filters from project to detail |
| Measures | All 27 definitions come directly from `measures.dax`; stored on ProjectSummary in display folders |
| Numeric formatting | Fixed decimal currency; whole-number counts; explicit fractional percentage measures; CPI/SPI are ratios of sums |
| Forecast coverage | Undefined project EAC is null; partial available EAC is labeled separately; full selected-portfolio EAC is blank when coverage is incomplete |

All source columns use `summarizeBy: none`. The model encourages explicit measures and hides the imported project CPI/SPI columns to avoid misleading averages. Money fields use TOM `decimal`, counts use `int64`, ratios use `double`, and dates use `dateTime` formatted `yyyy-MM-dd`. M supplies date-only values. These are metadata choices; [TMSL object definitions](https://learn.microsoft.com/en-us/analysis-services/tmsl/tmsl-reference-tabular-objects?view=sql-analysis-services-2025) describe the database/model hierarchy. Import partitions contain [Power Query M source expressions](https://learn.microsoft.com/en-us/analysis-services/tabular-models/partitions-ssas-tabular?view=sql-analysis-services-2025).

This compact snapshot model combines project attributes and one project's financial snapshot in ProjectSummary. A multi-period enterprise model would normally separate a project dimension from a project-snapshot fact table and add a date dimension. That redesign needs historical records and clear grain; the current dataset contains one snapshot.

## Static row-level security example

The model defines the read-only role **DeliveryLeadReview** with this filter on ProjectSummary:

```dax
[manager_role] = "Delivery Lead"
```

No users, email addresses, or groups are assigned. The role is a static practice scope, not an identity lookup. In the supplied data it selects **PRJ-001, Harbor Inventory Upgrade**. Query and security filters flow from ProjectSummary to both detail tables. The serialized [role object](https://learn.microsoft.com/en-us/analysis-services/tmsl/roles-object-tmsl?view=sql-analysis-services-2022) carries the table permission and an empty membership list.

After loading and refreshing the model, test the role in the authoring environment. For the manual Desktop build, create the same role under **Modeling > Manage roles**, then use **View as**. Expect one project, three milestone records, two risk records, Budget **$185,000**, Actual Cost **$138,000**, one overdue milestone, and one open high risk. Clear View as and confirm that the complete eight-project portfolio returns.

If you publish your own report, assign authorized members in the service and test again as a Viewer. RLS does not restrict workspace Admin, Member, or Contributor roles. Microsoft's [RLS guidance](https://learn.microsoft.com/en-us/fabric/security/service-admin-row-level-security) explains role testing and membership. The provided static checks confirm the intended row set; they do not prove enforcement by a running engine.

## How the certification tracks connect

| Track | Concrete practice evidence in this repository |
| --- | --- |
| PL-300, Power BI Data Analyst | Typed Power Query import, relationships, filter context, 27 measures, source reconciliation, a static RLS role, theme, and the report layout exercise |
| DP-600, Fabric Analytics Engineer | A versionable semantic model definition, explicit storage choice and grain, reusable business measures, and the separate Fabric curated-table/Direct Lake path |
| DP-800, SQL AI Developer | SQL Server views share the reporting contract; the supplied semantic model reads local CSV reference exports from the SQLite pipeline |

The PL-300 alignment centers on preparing, modeling, analyzing, and securing data; see the [PL-300 study guide](https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/pl-300). DP-600 adds management of Fabric analytics assets and semantic-model storage and performance decisions; see the [DP-600 study guide](https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/dp-600). These are project-to-skill connections, not evidence that every exam objective or a production deployment has been completed.

The [Fabric track](../fabric/README.md) and [Direct Lake model plan](../fabric/direct-lake-model.md) materialize `pm_gold.project_summary`, `pm_gold.milestone_detail`, and `pm_gold.risk_detail`. A separately created Direct Lake model can expose them as ProjectSummary, MilestoneDetail, and RiskDetail to reuse this relationship and DAX contract. Its source bindings and storage definition must be authored for Direct Lake; the local `File.Contents` partitions remain Import queries. Use `pm_gold.portfolio_summary` for audit reconciliation, because project slicers must recompute totals from the project rows.

## Rebuild and check

From the repository root:

```sh
python3 powerbi/build_model.py
python3 powerbi/validate_model.py
```

The generator reads the `.pq` files and `measures.dax`, then writes `model.bim` and `definition.pbism`. Edit those source files before regenerating. Keep machine-specific path changes in a local working copy.

The standard-library validator checks:

- Exact synchronization with the M/DAX source files.
- JSON structure, TOM type mapping, source columns, dates, numeric values, primary keys, and relationship foreign keys.
- Relationship endpoints, cardinalities, active state, and query/security filter direction.
- DAX measure/column references, balanced strings and delimiters, and circular measure dependencies.
- The static role's intended project/detail row set and absence of assigned identities.
- The semantic model descriptor and theme's JSON/color structure.

**These checks passed for the supplied artifact.** They are not a complete Microsoft JSON-schema validation, TOM deserialization, M compilation/refresh, DAX execution, or RLS enforcement test. Complete those steps in the supported authoring environment, then apply the [report reconciliation checklist](README.md#6-validate-your-native-report). The theme and report layout also need to be applied and viewed in Desktop.
