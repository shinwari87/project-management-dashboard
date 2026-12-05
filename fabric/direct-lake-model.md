# Direct Lake model and run checklist

Create a new Direct Lake model over the **physical gold Delta tables** after the notebook and SQL checks pass. Choose Direct Lake on OneLake where supported by the workspace. Fabric supports model creation from the Lakehouse, OneLake catalog, or Power BI Desktop; the connection type matters. SQL views can cause Direct Lake on SQL models to fall back to DirectQuery, so this model uses the materialized tables. [Microsoft: Develop Direct Lake semantic models](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-develop)

| Lakehouse table | Semantic model name | Grain / relationship |
| --- | --- | --- |
| `pm_gold.project_summary` | `ProjectSummary` | One row per project; unique `project_id` |
| `pm_gold.milestone_detail` | `MilestoneDetail` | Many milestones to one `ProjectSummary`, single direction |
| `pm_gold.risk_detail` | `RiskDetail` | Many risks to one `ProjectSummary`, single direction |

Use the measures in [powerbi/measures.dax](../powerbi/measures.dax) with these table names. Preserve the two one-to-many relationships on `project_id`; do not relate milestones directly to risks. Set IDs and flags to Do not summarize, native dates to Date, currency display to two decimals, and CPI/SPI display to four decimals. Measures calculate CPI and SPI from sums, retain undefined EAC, and disclose forecast coverage.

Leave `pm_gold.portfolio_summary` out of the report model or use it only on an unfiltered audit page. It is a fixed all-project total. Project slicers must use the measures over `ProjectSummary`, and counts over related detail tables. Rename a newly added source table in the semantic model rather than renaming the physical Lakehouse table.

The repository's CSV Import semantic model remains a separate local baseline. Changing its path parameter does not convert it into Direct Lake. Create the Direct Lake model using its real Lakehouse connection, then carry over the relationships, measures, descriptions, and reviewed role definitions. Do not invent workspace or item IDs.

## Security and refresh checks

- Confirm which identity reads the source: the current user through SSO or an explicitly configured fixed identity. Grant only the needed access and test a report consumer separately from the notebook author. Direct Lake on OneLake uses OneLake permissions; SQL-endpoint SELECT rights alone are not its full access model. [Microsoft: Direct Lake security](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-security-integration)
- Test the example Delivery Lead role in the semantic model, including detail-table filtering. Model RLS does not independently protect direct access to source tables. Review source permissions and report/model permissions separately before sharing.
- For controlled batch publication, disable automatic Direct Lake updates while replacing the multiple tables. Complete the notebook, verify every table readback, then run endpoint reconciliation before refreshing the model. Direct Lake refresh frames the current Delta table versions; it does not run this ingestion notebook. [Microsoft: Framing and automatic updates](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-how-it-works)
- If any table write fails, stop before the model refresh. Correct the failure and rerun all cells. Each Delta write is atomic, but the eight-table batch is not a single transaction. Concurrent writers and scheduled refresh during the batch are outside this example's design.
- Compare an unfiltered report and selected-project report with the SQLite reports. Confirm the status date, $1.324M total budget, 3 overdue milestones, 4 high open risks, and the incomplete EAC coverage for the canonical dataset. Record the actual Fabric notebook run and model refresh evidence before claiming deployment.

This small fixture demonstrates the data path and calculation behavior. It does not establish capacity sizing, production performance, deployment-pipeline automation, or enterprise security coverage.
