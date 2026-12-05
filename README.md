# Project management dashboard | Microsoft Fabric, SQL AI, and Power BI

A portfolio review that brings budgets, earned value, milestone delays, and risks into one view. Built around eight fictional projects and a fixed reporting date of **30 November 2026**.

**Microsoft Fabric · SQL Server 2025 · Power BI · DAX · PySpark**

This is an AI-assisted practice project prepared for Nasratullah Shinwari's portfolio. All organizations, projects, costs, milestones, and risks are invented. It does not represent employer records or a system deployed for a client.

## Three Microsoft certification pathways

This project connects project management reporting with the three Microsoft certifications listed on the portfolio. Each pathway has implementation files and a defined validation boundary.

| Certification | Project implementation | Start here |
|---|---|---|
| Fabric Analytics Engineer Associate (DP-600) | Typed Lakehouse ingestion, validated silver and gold Delta tables, SQL endpoint reconciliation, and a Direct Lake model plan | [Fabric notebook and deployment guide](fabric/) |
| SQL AI Developer Associate (DP-800) | SQL Server schema, reporting views, role-based permissions, vector import, and evidence-linked risk retrieval | [SQL Server implementation](sqlserver/) and [AI risk retrieval](ai/) |
| Power BI Data Analyst Associate (PL-300) | Power Query imports, a serialized semantic model, DAX measures, relationships, a row-level security example, and report design | [Power BI model and report guide](powerbi/) |

The local analysis and packaged browser dashboard provide a runnable baseline. The Microsoft-specific artifacts are prepared for deployment and engine validation in their respective environments. See the [certification evidence map](docs/certification-alignment.md) for the implemented subset, checks, and remaining platform validation.

![Budget versus forecast and planned versus earned progress across eight fictional projects](docs/overview.svg)

## What the sample shows

The portfolio has a **$1,324,000 approved budget**, **$863,300 spent**, three overdue milestones, and four open high risks. Its CPI of **0.9394** indicates that earned value is below actual spending.

Seven projects have a usable forecast. Their combined estimated cost is **$1,301,679.70**, compared with **$1,199,000** of approved budget for those same projects. The eighth project has not started and has no performance-based forecast. The dashboard makes that missing coverage visible.

## Explore the dashboard

Download this repository using **Code → Download ZIP**, unzip it, then open **dashboard.html** in your browser. The packaged dashboard contains its data and works without a database server.

The interactive view lets you select projects and review:

- Approved budget against estimated final cost, including missing forecast coverage.
- Planned progress against earned progress on the same project scale.
- Overdue milestones with accountable roles and days late.
- Open high risks with the proposed mitigation and risk owner role.

The browser dashboard is ready to explore. The [Power BI companion](powerbi/README.md) contains a serialized semantic model, import queries, a model diagram, DAX measures, and report-building instructions. A native `.pbix` report is not included.

## Questions for a weekly project review

1. Which projects have a cost or schedule performance index below 1?
2. Which overdue milestones need an owner follow-up?
3. Where does estimated final cost exceed the approved budget?
4. Which high risks remain open, and what is the proposed response?
5. Which project has too little progress to support a performance-based forecast?

## How the calculations work

The [SQL views](sql/analysis.sql) calculate all reporting tables from three small source CSVs. Milestones and risks are summarized separately before joining to projects, avoiding duplicated budget totals.

| Metric | Calculation | Interpretation |
|---|---|---|
| Planned value (PV) | Budget × planned completion | Budgeted value of work scheduled by the reporting date |
| Earned value (EV) | Budget × actual completion | Budgeted value of work completed by the reporting date |
| Cost performance index (CPI) | EV ÷ actual cost | Below 1 means less earned value per dollar spent |
| Schedule performance index (SPI) | EV ÷ PV | Below 1 means earned work is behind the plan |
| Estimate at completion (EAC) | Budget ÷ CPI | A scenario assuming current cost efficiency continues |
| Forecast variance | Budget − EAC | A negative value indicates forecast overspend |
| Overdue milestone | Due date before the reporting date and not completed by that date | Calendar-day lateness comes from milestone dates |
| High open risk | Probability × impact ≥ 15, still open at the reporting date | A review priority under the sample scoring rules |

Completed projects use actual cost as their final EAC. Undefined ratios remain blank. A not-started project has no performance-based forecast, so the dashboard reports the available forecast subtotal and its coverage instead of implying that it is a full portfolio estimate.

Portfolio CPI and SPI use summed values, not averages of project ratios. Portfolio EAC sums the individual project forecasts. SPI expresses progress against plan, not a number of days late. This is one reporting snapshot, so it supports no historical trend claim. The risk scores are ordinal review rules, not statistical loss forecasts.

## Reproduce the analysis

Use Python 3.10 or later. No additional Python packages are required.

```sh
python3 scripts/analyze.py
python3 -m unittest discover -s tests -v
```

The analysis recreates the CSV reports and `dashboard-snapshot.json` from the source data. See the [data dictionary](data/README.md) for fields, assumptions, and validation rules, and the [dashboard source guide](dashboard/PROJECT.md) for rebuilding the browser view.

Validation completed during preparation: 14 reference-analysis tests, four dashboard calculation tests, and nine embedding/seed contract tests passed. The Fabric notebook's seven code cells passed structure and syntax checks, and the Power BI model passed static reference and schema checks. The [GitHub validation workflow](.github/workflows/validate.yml) runs these local checks without credentials. Fabric Spark, SQL Server, and Power BI engine execution still require their respective environments.

| Path | Contents |
|---|---|
| `data/` | Fictional projects, milestones, risks, and field definitions |
| `sql/` | Constrained schema and reporting views |
| `scripts/analyze.py` | Load CSVs into SQLite and export the analysis |
| `reports/` | Reproducible reporting tables and portfolio totals |
| `tests/` | Calculation, date-boundary, and source-integrity checks |
| `dashboard.html` | Packaged interactive dashboard |
| `dashboard/src/content/dashboard/` | Project-specific React layout and calculations |
| `powerbi/` | Power Query imports, DAX measures, and report-building guide |
| `fabric/` | Lakehouse notebook, typed Delta transformations, reconciliation, and Direct Lake plan |
| `sqlserver/` | Microsoft T-SQL schema, seeded practice records, views, and permissions |
| `ai/` | Embedding import validation and evidence-linked risk retrieval |
| `.github/workflows/` | Automated local tests and artifact checks, without cloud deployment |

## Practice changes

Change a project's actual completion or actual cost, rerun the analysis, and explain why its CPI and forecast moved. Close a risk as of the reporting date and confirm it leaves the open-risk queue. Move a milestone completion to the day after the reporting date and confirm it is still open in this snapshot.

Keep any personal notes on what you changed and verified separate from the supplied practice implementation. The dashboard framework is generated from the OpenAI Data dashboard starter; the project-specific evidence, SQL, and presentation are included here for inspection.
