# Power BI build companion

Build a Power BI report from this repository's fictional eight-project portfolio, fixed at **November 30, 2026**. This folder supplies a native [model.bim semantic model definition](model.bim), typed import queries, DAX measures, a [report theme](theme.json), and build instructions. **There is no completed `.pbix` or `.pbip` report. The model has passed static checks; it has not been loaded, refreshed, or executed in Power BI Desktop or a TOM engine.** Complete the checks below before describing your own Power BI report as validated.

This is a new practice project. It does not represent an employer's projects, the owner's past delivery results, or a production deployment.

For the native definition, supported offline import steps, role security example, and the PL-300/DP-600 architecture connection, see [MODEL.md](MODEL.md). To build the report manually in Power BI Desktop, follow the steps below. Both paths use the same M and DAX source files.

## 1. Prepare the files

1. Download or clone the repository to a local folder on a Windows computer with Power BI Desktop. Microsoft documents the current installation options and system requirements in its [Power BI Desktop guide](https://learn.microsoft.com/en-us/power-bi/fundamentals/desktop-get-the-desktop).
2. Confirm that `reports/project_summary.csv`, `reports/milestone_detail.csv`, and `reports/risk_detail.csv` exist. The checked-in reports can be imported directly. See the [root README](../README.md) to regenerate them from the source data.
3. Keep these three files together. This model contains one snapshot, not a history table. Replacing the reports and refreshing replaces the snapshot.

## 2. Import and type the tables

In Power BI Desktop, open **Transform data**, create a **Blank query**, open **Advanced Editor**, and paste one file at a time. Rename each query exactly as shown. Create them in this order:

| Query name | Code to paste | Load to model? |
| --- | --- | --- |
| `ReportsFolder` | [ReportsFolder.pq](ReportsFolder.pq) | No |
| `LoadReportCsv` | [LoadReportCsv.pq](LoadReportCsv.pq) | No; this is a function |
| `ProjectSummary` | [ProjectSummary.pq](ProjectSummary.pq) | Yes |
| `MilestoneDetail` | [MilestoneDetail.pq](MilestoneDetail.pq) | Yes |
| `RiskDetail` | [RiskDetail.pq](RiskDetail.pq) | Yes |

Replace the placeholder path in `ReportsFolder` with the absolute path to your local **reports** folder, for example `C:\Projects\project-management-dashboard\reports`. In M, ordinary Windows backslashes do not require doubling. Right-click a helper query to clear **Enable load** if that option appears. Leave the three table queries enabled, inspect their previews, and select **Close & Apply**.

The helper reads UTF-8 CSV, promotes the first row as column names, changes empty strings to null, and applies explicit types. Missing expected columns raise an error instead of silently dropping a metric. Money uses fixed decimal `Currency.Type`, percentages and indices use decimal numbers, dates use `date`, and counts/flags use whole numbers. These operations follow Microsoft's [Csv.Document](https://learn.microsoft.com/en-us/powerquery-m/csv-document) and [Table.TransformColumnTypes](https://learn.microsoft.com/en-us/powerquery-m/table-transformcolumntypes) documentation. You can also start with the standard [Text/CSV connector](https://learn.microsoft.com/en-us/power-query/connectors/text-csv), but preserve these names and types.

Check that `ProjectSummary` has eight rows with unique, nonblank `project_id` values and that all `status_date` values are `2026-11-30`. Blank completion/closure dates and undefined CPI, SPI, or EAC must remain null. Do not replace them with zero.

## 3. Set the relationships

In Model view, create or verify these two **active, one-to-many, single-direction** relationships:

| One side | Many side | Filter direction |
| --- | --- | --- |
| `ProjectSummary[project_id]` | `MilestoneDetail[project_id]` | ProjectSummary to MilestoneDetail |
| `ProjectSummary[project_id]` | `RiskDetail[project_id]` | ProjectSummary to RiskDetail |

```mermaid
flowchart LR
    P["ProjectSummary\n1 row per project"] -->|"project_id: 1 to many"| M["MilestoneDetail\n1 row per milestone"]
    P -->|"project_id: 1 to many"| R["RiskDetail\n1 row per risk opened by snapshot"]
```

Use `ProjectSummary[name]`, `manager_role`, and `status` for portfolio slicers. Filters from that table then reach both detail tables. Keep milestone and risk tables separate; joining them together would multiply rows and can double-count costs. Relationships propagate filters but do not enforce data integrity, so validate the project keys in the pipeline and inspect any automatically detected relationships. See Microsoft's [model relationship guidance](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-relationships-understand).

Do not add bidirectional relationships to make a detail-table slicer change portfolio costs. With the specified model, a risk-severity slicer changes risk measures only, and a milestone-status slicer changes milestone measures only. The project slicers control all three tables. This is intentional.

## 4. Add and format the measures

Select `ProjectSummary`, choose **New measure**, and copy each definition from [measures.dax](measures.dax) separately. The file is a collection of measure definitions, not a DAX query that can be pasted and run as one block.

| Measures | Suggested format |
| --- | --- |
| Budget, Planned Value, Earned Value, Actual Cost, variances, EAC values | USD currency, 0 or 2 decimals |
| Cost Performance Index, Schedule Performance Index | Decimal, 2 places |
| Budget Weighted Progress, Budget Weighted Planned Progress, Forecast Coverage, Forecast Budget Coverage, Milestone Completion Rate | Percentage, 1 decimal |
| Project, milestone, and risk counts | Whole number |

Source `planned_pct` and `actual_pct` are on a **0 to 100** scale. Do not apply Power BI's percentage format directly to those columns. The weighted progress measures return **0 to 1** fractions and can use percentage formatting. Hide the imported `cpi` and `spi` columns from report view after verifying them, or set their default summarization to **Don't summarize**. Build cards and totals from the measures.

### Metric rules

- **Budget** is the sum of project budgets, also called budget at completion (BAC).
- **Planned value (PV)** is `budget × planned_pct / 100`; **earned value (EV)** is `budget × actual_pct / 100`. Actual progress is a supplied fictional estimate, not derived from milestone counts.
- **Actual cost (AC)** is the supplied cumulative cost through the snapshot. Cost variance is `EV − AC`; schedule variance is `EV − PV`, measured in money rather than days.
- **Portfolio CPI** is `sum(EV) / sum(AC)`; **portfolio SPI** is `sum(EV) / sum(PV)`. Do not average the project index columns. Ratios use [DIVIDE](https://learn.microsoft.com/en-us/dax/divide-function-dax), which returns blank for a zero denominator when no alternate result is provided. An undefined ratio is not a score of zero.
- **Project EAC** is `BAC / CPI` when CPI is positive, assuming the same cost efficiency continues. Completed projects use AC. A project with no usable CPI is unforecastable. This is a practice forecasting assumption, not an approved estimate.
- **Available EAC** sums the defined project EAC values. It uses [SUMX](https://learn.microsoft.com/en-us/dax/sumx-function-dax), which evaluates rows and ignores blanks. This subtotal is incomplete when **Unforecastable Projects** is greater than zero.
- **Estimate at Completion** shows the sum only when every selected project has a defined forecast. It remains blank for an incomplete selection. Show **Available EAC**, **Unforecastable Projects**, and **Forecast Coverage** together when displaying the partial subtotal. Never calculate portfolio EAC as total BAC divided by pooled CPI.
- **Forecast Variance** is `Budget − Estimate at Completion`, with positive values indicating forecast under budget. **Available Forecast Variance** compares only the budget and EAC of forecastable projects. Both remain blank when their matching forecast is unavailable.
- **Completed milestones** have `completed_date ≤ status_date`. **Overdue milestones** have `due_date < status_date` and were not completed by that date. Due today is not overdue. The exported `status_as_of` and `is_overdue` fields apply these rules; do not use `TODAY()` for this historical snapshot.
- **Open risks** were opened by the snapshot and were not closed by it. Risk score is probability × impact; high severity starts at 15. **Open High Risks** excludes closed risks, even when their severity is High. The risk export contains the as-of flags used by the measures.

The detail measures use [KEEPFILTERS](https://learn.microsoft.com/en-us/dax/keepfilters-function-dax) so their conditions intersect with the current selection. For example, filtering milestones to Complete makes Overdue Milestones zero. Filtering risks to Closed makes Open Risks zero. A milestone completion rate on a Complete-only selection is therefore 100%; leave that filter clear when showing the overall completion rate.

## 5. Build a useful report page

Use a 16:9 page titled **Project Portfolio | 30 Nov 2026 | Fictional practice data**.

Import [theme.json](theme.json) using **Design > Import theme** in current Power BI Desktop releases, or the equivalent theme import command in your installed version. Microsoft documents [custom theme import](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-report-themes). The theme supplies colors; the following steps create the actual visuals.

1. Add project, manager role, and project status slicers from `ProjectSummary` across the top.
2. Add cards for Budget, Actual Cost, Cost Performance Index, Schedule Performance Index, Overdue Milestones, and Open High Risks.
3. Add a forecast area with Estimate at Completion, Available EAC, Unforecastable Projects, and Forecast Coverage. Label Available EAC **Forecast subtotal for covered projects**. Include a note that the full forecast is unavailable when coverage is below 100%.
4. Add a clustered bar chart with project name on the axis and Budget, Actual Cost, and Available EAC as values. Keep missing forecasts blank.
5. Add a project matrix showing Budget, Earned Value, Actual Cost, CPI, SPI, Available EAC, Overdue Milestones, and Open High Risks. Use the measures for totals. Add `ProjectSummary[status]` as a row field if useful.
6. Add an overdue milestone table with project name, milestone name, owner role, due date, days late, and next action. Apply a visual-level `is_overdue = 1` filter.
7. Add an open high risk table with project name, description, score, accountable role, and mitigation. Apply a visual-level `is_high_open = 1` filter.

Use both text and color to communicate status. Make the snapshot label visible and disable date hierarchies where you want an exact due date. A historical trend chart or changing as-of date requires new historical source data and model work; the current snapshot does not support either.

## 6. Validate your native report

Perform these checks after importing and after changing the model. Keep all slicers clear for the initial comparison.

| Check | Expected result |
| --- | --- |
| Project count and snapshot | 8 projects; November 30, 2026 |
| Budget, PV, EV, and AC | $1,324,000; $869,050; $810,950; $863,300, respectively; match the project CSV column totals |
| CPI and SPI totals | Approximately 0.9394 and 0.9331; calculated as `sum(ev) / sum(actual_cost)` and `sum(ev) / sum(pv)` |
| Available EAC | $1,301,679.70 at two decimals; equals the sum of nonblank project `eac` values at displayed currency precision |
| EAC recomputation | `Available EAC Recomputed` agrees with Available EAC within $0.01 per forecastable project, allowing for CSV rounding |
| Forecast exclusions | 1 unforecastable project; 7 of 8 projects covered (87.5%); $1,199,000 of budget covered |
| Full EAC | Blank whenever any selected project's `eac` is blank; equals Available EAC when all selected projects have EAC |
| Completed and overdue milestone counts | 11 completed and 3 overdue, out of 24 milestones; match the project summary with no detail filters |
| Open risk and open high risk counts | 12 open risks and 4 open high risks; match the project summary with no detail filters |
| Project slicer | All project, milestone, and risk measures change to the selected project's records |
| Risk and milestone slicers | Filter their own detail measures and preserve portfolio costs under the single-direction model |
| Refresh | Refresh succeeds using your local ReportsFolder path; no type errors or missing project keys |

Compare the same metrics with the browser dashboard and its [snapshot file](../dashboard-snapshot.json). Forecast exports retain six decimal places; the Power Query fixed decimal type retains four. Reconcile displayed currency totals at two decimals. Save your validated report locally as `project-management-dashboard.pbix` if you want a native artifact. Capture an actual Power BI screenshot only after building it; the repository's browser preview is not evidence of a completed Power BI report.

## Practice exercises

1. Explain why the portfolio CPI differs from the simple average of the project CPI column. Show the numerator and denominator you used.
2. Select the unforecastable project and explain why its EAC and indices are blank. Then select only projects with a forecast and confirm that the full EAC appears.
3. Identify one overdue milestone and one open high risk. Write a short fictional status update that names the role responsible and the next action, without claiming real client outcomes.
4. Build the report, run the validation checklist, and record the changes you personally made and checked. Use that evidence when describing your contribution to this practice project.
