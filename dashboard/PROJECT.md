# Dashboard build and verification

This React dashboard is a synthetic practice portfolio. It shows eight invented projects at November 30, 2026. It does not represent an employer, client, or completed professional engagement.

The authored dashboard lives in `src/content/dashboard/DashboardContent.jsx`, `portfolio.css`, and `metrics.js`. It uses the Data app's public cards, chart renderer, filter controls, tables, and source inspection. The shared runtime and its integrity manifest are retained without changes.

## Open the packaged dashboard

The repository's `dashboard.html` is a portable single-file export with its data and chart runtime included. It can be downloaded and opened locally. No Node installation or chart CDN is required for that export.

The generated split build is not checked into GitHub. After running the installed Data compiler described below, serve that build from the repository root:

```sh
python3 -m http.server 4187 --bind 127.0.0.1 --directory dashboard/dist
```

Open `http://127.0.0.1:4187/`. Keep the HTML and its content-addressed snapshot JSON together. The manifest in `dist/data-app-build.json` records the matching SHA-256 hashes.

## Recalculate and synchronize data

Run from the repository root:

```sh
python3 scripts/analyze.py
node dashboard/src/content/shared/sync-snapshot.mjs
node --test dashboard/src/content/dashboard/metrics.test.mjs
```

The synchronization helper reads `dashboard-snapshot.json`, copies all project, milestone, and risk records, and adds the parent project's status to each collection. This makes the Project and Status filters apply consistently across charts, cards, queues, Sources, and copying. The displayed status date comes from the source records. Synchronization sets the authoring status to `creating` until the build is finished.

After completing edits and checks, set the status to complete:

```sh
node --input-type=module -e 'import fs from "node:fs"; const p="dashboard/src/data.json"; const d=JSON.parse(fs.readFileSync(p,"utf8")); d.buildStatus="complete"; fs.writeFileSync(p,JSON.stringify(d,null,2)+"\n");'
```

## Build with the installed Data compiler

The delivered artifact was compiled with the official Data dashboard starter and bundled runtime. Use the installed Data plugin's root in `DATA_PLUGIN_ROOT`; this is a local tool location, not a dependency embedded in the app.

```sh
DATA_PLUGIN_ROOT="/path/to/data-analytics-plugin"
env -u CODEX_SESSION_ID -u CODEX_THREAD_ID node "$DATA_PLUGIN_ROOT/output_formats/html/scripts/data-app.mjs" build --project-dir dashboard --separate-data --check
node "$DATA_PLUGIN_ROOT/output_formats/html/scripts/data-app.mjs" export-html --project-dir dashboard --output dashboard/.data-app-offline/exports/dashboard.html
cp dashboard/.data-app-offline/exports/dashboard.html dashboard.html
```

Use a clean generated `dist` directory for the first public build. The compiler preserves a previous local task association if one exists in an earlier HTML build. The delivered public build was generated without that metadata, and both the split output and standalone export were checked for local paths and task identifiers.

## Build from the committed source

The repository also includes the shared source runtime, package lock, and Vite configuration. With a compatible Node version (Node 22.12 or later), the conventional source workflow is:

```sh
cd dashboard
npm ci
npm run build
```

The package scripts and local import paths were inspected, but this npm installation/build path was not run for this delivery. It differs from the delivered prebuilt artifact: the source chart adapter loads a pinned OpenAI chart library from `persistent.oaistatic.com`, so its charts require network access. The provided `dashboard.html` bundles the chart runtime and requires no chart CDN. The installed Data compiler can also generate a split build with bundled charts.

## Metric behavior

- Budget and actual cost are additive across the filtered projects.
- Portfolio CPI is total earned value divided by total actual cost. Budget-weighted progress is total earned or planned value divided by total budget.
- Available forecast sums only defined project EAC values and discloses coverage. The not-started project has no valid cost-efficiency estimate. Its forecast stays unavailable. Forecast variance compares only forecastable projects with their own combined budgets.
- The cost and progress charts use the same project order. Chart mark actions, risk links, and milestone rows open project detail without discarding the portfolio comparison.
- Overdue milestones are incomplete and due strictly before the status date. High risks are open risks with probability × impact at least 15 on the illustrative 1–5 scales.
- Source inspection retains the synthetic classification, SQL, calculation definitions, scope, limitations, and reproduction steps.

## Checks completed

- Official prebuilt build plus authored check: passed with 0 errors and 0 warnings, covering 48 reviewed rows and the authored import graph, CSS boundaries, types, source bindings, and narrative checks.
- Protected runtime verification: 376 files passed; no protected runtime edits.
- Four dashboard calculation tests: passed for portfolio reconciliation, the At risk subset, missing EAC/CPI, and empty selections. The data pipeline has its separate tests at the repository root.
- Split-build HTML and snapshot SHA-256 digests matched their manifest.
- Standalone export reported `offline: true` and `requiresCdn: false`.
- Public artifact scan found no local user path, temporary path, local-thread metadata, or known session identifier.

Browser-rendered visual and interaction checks were not completed. The local preview server started, but the Mac was locked and computer control requested a manual unlock. Desktop/phone layout, painted chart marks, filter/reset interactions, source dialogs, keyboard actions, and screenshots remain unverified. A passing compile or numerical test does not establish those visual checks.
