# Data dictionary

All records are invented for this practice portfolio. Project names, roles, budgets, progress, dates, milestones, and risks do not describe an employer, client, or personal work history. The reporting date is **November 30, 2026**, set in `scenario.json`. Currency is USD. Roles identify accountability without personal information.

## Source tables

| File | Grain and key | Fields |
| --- | --- | --- |
| `projects.csv` | One row per project; `project_id` | `name`; `sponsor_role`; `manager_role`; `start_date`; `target_date`; `budget` (approved budget at completion); `planned_pct`; `actual_pct`; `actual_cost` (cumulative cost at the reporting date) |
| `milestones.csv` | One row per milestone; `milestone_id` | `project_id` (project foreign key); `name`; `owner_role`; `due_date`; nullable `completed_date`; `next_action` |
| `risks.csv` | One row per risk; `risk_id` | `project_id` (project foreign key); `description`; `probability`; `impact`; `status`; `accountable_role`; `mitigation`; `opened_date`; nullable `closed_date` |
| `scenario.json` | One scenario | Fixed `status_date`, `currency`, synthetic flag, scenario description, and progress basis |

Dates use `YYYY-MM-DD`. Percentages range from 0 to 100. Budget is positive; actual cost is nonnegative. Probability and impact are ordinal integers from 1 to 5. Risk source status is `Open` or `Closed`; a closed source row requires a closure date. Blank completion and closure cells mean no recorded event. Primary keys must be unique, and every milestone and risk must reference an existing project.

Planned and actual progress are synthetic estimates of weighted deliverable completion. The data has 8 projects, 24 milestones, and 16 risks. Stonebridge starts December 1, so its current planned value, earned value, and actual cost are zero. Pre-kickoff risks are already registered.

## Published calculations

`sql/analysis.sql` defines four SQLite views. `scripts/analyze.py` loads validated source CSVs into SQLite, runs the views, and exports matching reports and dashboard JSON. Modeled EAC and forecast-variance values retain six decimal places for downstream aggregation. Other amounts and percentages use two decimal places; CPI and SPI use four. Display currency at two decimal places. All calculations and portfolio totals use unrounded values before export.

| Field | Meaning |
| --- | --- |
| `pv` | Planned value = budget × planned_pct / 100 |
| `ev` | Earned value = budget × actual_pct / 100 |
| `cpi` | EV / actual cost; null if actual cost is zero |
| `spi` | EV / PV; null if PV is zero |
| `eac` | Budget / CPI when CPI is positive; completed projects use actual cost; otherwise null |
| `cost_variance` | EV minus actual cost; positive is favorable |
| `schedule_variance` | EV minus PV, in budgeted dollars of work; not days |
| `forecast_variance` | Budget minus EAC; positive is a forecast underspend |
| `status_as_of` | Milestone `Complete` if completed by the reporting date; otherwise `Overdue` if due before that date; otherwise `Open` |
| `days_late` | Positive calendar days between due date and observed completion date, or reporting date if incomplete at that date |
| `is_overdue` | 1 only for a milestone due before the reporting date and still incomplete at that date |
| `score`, `severity` | Probability × impact; High ≥15, Medium 8–14, Low 1–7 |
| `is_open`, `is_high_open` | As-of-date risk flags; high requires both Open and score ≥15 |

Each report row includes `status_date`. Risk reports exclude risks opened after that date. Closures and milestone completions after that date do not change the as-of state. A completed milestone can have `days_late > 0` while `is_overdue = 0`. A milestone due on the reporting date is not yet overdue. Closed high-score risks remain visible in the risk detail but do not enter high open-risk counts.

Project `status` follows an explicit sequence: Complete at 100% actual completion; Not started when planned progress, actual progress, and actual cost are all zero; At risk when CPI <0.90, SPI <0.90, or an overdue milestone exists; Watch when CPI <0.95, SPI <0.95, or a high open risk exists; otherwise On track. These are illustrative reporting thresholds, not universal standards.

## Portfolio aggregation and forecast coverage

Portfolio CPI is total EV / total actual cost. Portfolio SPI is total EV / total PV. Percent complete is weighted by budget. Project ratios and percentages are never averaged directly.

Full portfolio `eac` and `forecast_variance` are null if any project has no defensible EAC. `forecast_available_eac` sums only defined project estimates; `forecasted_budget` is their combined budget; `forecast_available_variance` compares that covered budget with those estimates. `unforecastable_projects` and `is_forecast_complete` make coverage explicit. This scenario has seven forecastable projects and one unstarted project with no cost-performance basis. Do not compare the partial forecast with the full portfolio budget.

EAC assumes current cost efficiency continues. It does not model scope changes, future commitments, or a new delivery plan. Risk scores are ordinal priorities, not statistical probabilities or expected dollar losses. SPI indicates progress against planned value and cannot be converted into days late.

## Outputs and reproducibility

Run `python3 scripts/analyze.py` from the repository root. It writes:

- `reports/project_summary.csv`, `reports/milestone_detail.csv`, and `reports/risk_detail.csv`
- `reports/portfolio_summary.json`
- `reports/portfolio.sqlite`, including source tables, the fixed reporting date, and analysis views
- `dashboard-snapshot.json`, with `meta`, `portfolio`, `projects`, `milestones`, and `risks`

Snapshot metadata includes source SHA-256 hashes, row counts, SQL query IDs, definitions, and limitations. No current wall-clock timestamp is embedded, so the JSON and CSV outputs reproduce byte for byte from unchanged source files and code. Financial source balances support this one status date; changing a date alone cannot reconstruct history. Run `python3 -m unittest discover -s tests -v` to verify calculations, date handling, source integrity, and report consistency.
