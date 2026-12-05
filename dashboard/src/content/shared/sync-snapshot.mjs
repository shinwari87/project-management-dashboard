import { readFile, writeFile } from 'node:fs/promises';
const dataPath = new URL('../../data.json', import.meta.url);
const snapshotPath = new URL('../../../../dashboard-snapshot.json', import.meta.url);
const sqlPath = new URL('../../../../sql/analysis.sql', import.meta.url);
const current = JSON.parse(await readFile(dataPath, 'utf8'));
const data = JSON.parse(await readFile(snapshotPath, 'utf8'));
const sql = await readFile(sqlPath, 'utf8');
const projectById = new Map(data.projects.map(p => [p.project_id, p]));
const methods = [{ language: 'text', code: 'Run python3 scripts/analyze.py from the repository root to calculate the fixed-date snapshot from the synthetic CSVs using sql/analysis.sql. Then run node dashboard/src/content/shared/sync-snapshot.mjs. Copy the three record collections without altering their measures; enrich each collection with project_status by its unique project_id. Portfolio cards recompute additive totals and ratios from the currently filtered project records; partial forecasts include only non-null EAC values and the matching project budgets.' }];
const relevant = {
  projects: ['budget','pv','ev','actual_cost','cpi','spi','eac','forecast_variance','project_status','weighted_progress'],
  milestones: ['days_late','overdue_milestones'],
  risks: ['high_risks','risk_severity'],
};
const labels = { budget: 'Budget', pv: 'Planned value', ev: 'Earned value', actual_cost: 'Actual cost', cpi: 'Cost performance index', spi: 'Schedule performance index', eac: 'Forecast at completion', forecast_variance: 'Forecast variance', project_status: 'Project status', weighted_progress: 'Budget-weighted progress', days_late: 'Days overdue', overdue_milestones: 'Overdue milestone', high_risks: 'Open high risk', risk_severity: 'Risk severity' };
const queries = Object.fromEntries(['projects','milestones','risks'].map(key => [key, {
  rows: data[key].map(r => ({ ...r, project_status: projectById.get(r.project_id).status })),
  methods,
  source: {
    label: `Synthetic practice ${key}`,
    files: [`data/${key}.csv`, 'data/projects.csv', 'data/scenario.json', 'sql/analysis.sql'].filter((s,i,a)=>a.indexOf(s)===i),
    sql,
    filters: [`Status date: ${data.meta.status_date}`, 'All source records are fictional practice data.'],
    caveats: data.meta.limitations,
    metricDefinitions: relevant[key].map(k => ({ label: labels[k], definition: data.meta.metric_definitions[k] })),
    evidenceFlow: [
      { title: 'Synthetic inputs', detail: `Read data/${key}.csv, project attributes from data/projects.csv and the fixed status date from data/scenario.json. All records and roles are invented practice examples.` },
      { title: 'Calculated snapshot', detail: 'python3 scripts/analyze.py executes the SQLite views in sql/analysis.sql and writes dashboard-snapshot.json. No external system is queried.' },
      { title: 'Dashboard bindings', detail: 'node dashboard/src/content/shared/sync-snapshot.mjs preserves all snapshot values, adds the parent project status for consistent page filtering, and attaches this provenance.' },
    ],
  },
}]));
const snapshot = {
  id: current.id, surface: 'dashboard', title: 'Project portfolio', generatedAt: new Date().toISOString(), status: 'fixture', buildStatus: 'creating',
  filters: [
    { id: 'project_status', label: 'Status', field: 'project_status', defaultValue: 'all', queryIds: ['projects','milestones','risks'] },
    { id: 'project_id', label: 'Project', field: 'project_id', defaultValue: 'all', queryIds: ['projects','milestones','risks'], choiceLabels: Object.fromEntries(data.projects.map(p=>[p.project_id,p.name])) },
  ],
  queries,
};
await writeFile(dataPath, JSON.stringify(snapshot, null, 2) + '\n');
console.log(`Updated dashboard/src/data.json: ${data.projects.length} projects, ${data.milestones.length} milestones, ${data.risks.length} risks.`);
