import React, { useRef, useState } from 'react';
import { DataComponent, DataTable, Dropdown, EvidenceChart, Filters, MetricCard, Section, SectionHeader, SortableItem, SortableRegion, useDataApp, useDashboardTabs, chartConfigEntries } from '../../data-app-public.jsx';
import { date, money, pct, summarize } from './metrics.js';
import './portfolio.css';

const budgetSpec = {
  type: /** @type {const} */ ('horizontalBar'), x: 'name', y: 'budget', fields: ['budget', 'eac'],
  currency: 'USD', valueDecimals: 0, stackable: false, startAtZero: true,
  colors: { budget: '#a3b6c6', eac: '#126c78' },
  legend: { labels: { budget: 'Budget', eac: 'Forecast at completion' } },
  showLegend: true, showXAxisLabel: false, showYAxisLabel: false,
};
const progressSpec = {
  type: /** @type {const} */ ('horizontalBar'), x: 'name', y: 'Planned (%)', fields: ['Planned (%)', 'Earned (%)'],
  valueDecimals: 1, stackable: false, startAtZero: true,
  colors: { 'Planned (%)': '#a3b6c6', 'Earned (%)': '#4469c5' },
  legend: { labels: { 'Planned (%)': 'Planned', 'Earned (%)': 'Earned' } },
  showLegend: true, showXAxisLabel: false, showYAxisLabel: false,
};
const milestoneColumns = [
  { key: 'name', label: 'Milestone', presentation: /** @type {const} */ ('identity'), secondaryField: 'project_name' },
  { key: 'due_date', label: 'Due', renderCell: date },
  { key: 'days_late', label: 'Days overdue' },
  { key: 'owner_role', label: 'Accountable role' },
  { key: 'next_action', label: 'Next action' },
];
const detailColumns = [
  { key: 'name', label: 'Milestone' },
  { key: 'due_date', label: 'Due', renderCell: date },
  { key: 'status_as_of', label: 'Status', presentation: /** @type {const} */ ('status') },
  { key: 'owner_role', label: 'Accountable role' },
  { key: 'next_action', label: 'Next action' },
];

function RiskList({ rows, onSelect }) {
  return rows.length ? <ul className="pm-risk-list" data-reviewed-rows>{rows.map(r => <li key={r.risk_id}>
    <div className="pm-risk-top"><button type="button" className="pm-project-link" onClick={() => onSelect(r.project_id)}>{r.project_name}</button><span className="pm-score">Score {r.score}/25</span></div>
    <p className="pm-risk-description">{r.description}</p>
    <p className="pm-risk-mitigation"><strong>Mitigation</strong> {r.mitigation}</p>
    <span className="pm-risk-owner">{r.accountable_role}</span>
  </li>)}</ul> : <div className="pm-empty">No open high risks in this selection.</div>;
}

export function DashboardContent() {
  useDashboardTabs([{ id: 'portfolio', label: 'Portfolio' }]);
  const { snapshot, queries, filters, setFilter, reviewedRows, visible } = useDataApp();
  const statusDate = queries.projects.rows?.[0]?.status_date;
  const cutoffLabel = date(statusDate);
  const [selectedProject, setSelectedProject] = useState('');
  const detailRef = useRef(/** @type {HTMLDivElement | null} */ (null));
  const projects = reviewedRows('projects', ['project_id']).slice().sort((a, b) => (Number.isFinite(b.eac) ? b.eac - b.budget : -Infinity) - (Number.isFinite(a.eac) ? a.eac - a.budget : -Infinity) || a.project_id.localeCompare(b.project_id));
  const milestones = reviewedRows('milestones', ['milestone_id']);
  const risks = reviewedRows('risks', ['risk_id']);
  const totals = summarize(projects);
  const overdue = milestones.filter(r => r.is_overdue).sort((a, b) => b.days_late - a.days_late || a.milestone_id.localeCompare(b.milestone_id));
  const highRisks = risks.filter(r => r.status === 'Open' && r.severity === 'High').sort((a, b) => b.score - a.score || a.risk_id.localeCompare(b.risk_id));
  const selected = projects.find(p => p.project_id === selectedProject) ?? projects[0];
  const selectedMilestones = selected ? milestones.filter(m => m.project_id === selected.project_id) : [];
  const selectedRisks = selected ? risks.filter(r => r.project_id === selected.project_id && r.status === 'Open') : [];
  const progressRows = projects.map(p => ({ ...p, 'Planned (%)': p.planned_pct, 'Earned (%)': p.actual_pct }));
  const [progressChart] = chartConfigEntries({ id: 'progress-comparison', title: 'Planned and earned progress', rows: progressRows, spec: { type: 'horizontalBar', y: 'name', x: ['Planned (%)', 'Earned (%)'], xDomain: [0, 100], stackable: false, colors: progressSpec.colors, legend: progressSpec.legend, valueDecimals: 1, showLegend: true } });
  const chooseProject = (id) => { setSelectedProject(id); detailRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' }); };
  /** @type {import('../../data-app-public.jsx').ChartOptions} */
  const chartOptions = { getMarkActions: ({ row }) => row?.project_id ? [{ label: 'View project details', onSelect: () => chooseProject(row.project_id) }] : [] };
  const rowScope = selected ? [{ field: 'project_id', label: 'Detail project', value: selected.project_id }] : [];
  const chartHeight = Math.max(260, projects.length * 48 + 45);

  return <article className="page pm-dashboard">
    <Filters filters={snapshot.filters} queries={queries} values={filters} onChange={setFilter} sticky
      ariaLabel="Portfolio filters" clearLabel="Reset filters"
      trailingControls={<span className="pm-dataset-label">Synthetic practice data <span aria-hidden="true">·</span> {cutoffLabel}</span>} />

    <SortableRegion id="portfolio:overview" variant="canvas" spacing="standard" columns={12} label="Portfolio overview"
      rows={[
        { id: 'portfolio:metrics', kind: 'metrics', items: ['portfolio-budget', 'portfolio-actual', 'portfolio-forecast', 'portfolio-cpi'] },
        { id: 'portfolio:comparisons', items: ['budget-comparison', 'progress-comparison'], header: <SectionHeader id="portfolio-comparison-heading" title="Cost and delivery" /> },
      ]}>
      <SortableItem id="portfolio-budget" label="Budget" kind="metric" span={3}>
        <MetricCard id="portfolio-budget" queryId="projects" title="Total budget" value={projects.length ? money(totals.budget) : 'No projects'}
          sourceRows={projects} displayRows={projects} periodLabel={`${projects.length} projects in scope`} description="Sum of approved practice budgets for the selected projects." />
      </SortableItem>
      <SortableItem id="portfolio-actual" label="Actual cost" kind="metric" span={3}>
        <MetricCard id="portfolio-actual" queryId="projects" title="Actual cost to date" value={projects.length ? money(totals.actual) : 'No projects'}
          sourceRows={projects} displayRows={projects} periodLabel={projects.length ? `${pct(totals.earnedPct)} of budgeted work earned` : 'No matching projects'} description={`Costs incurred through ${cutoffLabel}. Earned progress is weighted by each project's budget.`} />
      </SortableItem>
      <SortableItem id="portfolio-forecast" label="Forecast" kind="metric" span={3}>
        <MetricCard id="portfolio-forecast" queryId="projects" title="Available forecast" value={totals.forecastedCount ? money(totals.forecast) : 'Unavailable'}
          sourceRows={projects} displayRows={projects} periodLabel={`${totals.forecastedCount} of ${projects.length} projects forecastable`}
          description="Sum of available project estimates at completion (EAC). EAC equals budget divided by CPI, assuming current cost efficiency continues. Completed projects use actual cost. Projects without a valid CPI retain an unavailable forecast.">
          <p className="pm-metric-note">{totals.forecastedCount ? `${money(Math.abs(totals.variance))} ${totals.variance >= 0 ? 'above' : 'below'} their combined budget` : 'Cost history is needed to estimate completion.'}</p>
        </MetricCard>
      </SortableItem>
      <SortableItem id="portfolio-cpi" label="Cost performance" kind="metric" span={3}>
        <MetricCard id="portfolio-cpi" queryId="projects" title="Cost performance index" value={totals.cpi == null ? 'Unavailable' : totals.cpi.toFixed(2)}
          sourceRows={projects} displayRows={projects} periodLabel="Earned value ÷ actual cost" description="CPI divides the budgeted value of completed work by its actual cost. Below 1.00 means cost efficiency is behind budget; portfolio CPI uses summed earned value and summed actual cost.">
          <p className="pm-metric-note">Below 1.00 is over budget for work earned.</p>
        </MetricCard>
      </SortableItem>
      <SortableItem id="budget-comparison" label="Budget and forecast" kind="chart" span={6}>
        <EvidenceChart id="budget-comparison" queryId="projects" title="Budget and forecast by project" spec={budgetSpec}
          rows={projects} sourceRows={projects} height={chartHeight} chartOptions={chartOptions}
          description="Budget and forecast at completion in USD. Both charts use the same project order, sorted by forecast dollars above budget.">
          <p className="pm-chart-note">{totals.forecastedCount < projects.length ? `${projects.length - totals.forecastedCount} project has no forecast. Portfolio total is incomplete.` : 'Forecast assumes current cost efficiency continues.'}</p>
        </EvidenceChart>
      </SortableItem>
      <SortableItem id="progress-comparison" label="Planned and earned progress" kind="chart" span={6}>
        <EvidenceChart {...progressChart} queryId="projects" rows={progressRows} sourceRows={projects} height={chartHeight} chartOptions={chartOptions}
          description={`Planned and earned progress at ${cutoffLabel}. Earned progress is the practice estimate of completed scope. The project order matches the budget chart.`}>
          <p className="pm-chart-note">Budget-weighted progress: {pct(totals.earnedPct)} earned / {pct(totals.plannedPct)} planned.</p>
        </EvidenceChart>
      </SortableItem>
    </SortableRegion>

    <Section id="attention-heading" title="Actions needing attention" spacing="section">
      {visible('overdue-milestones') && <DataComponent id="overdue-milestones" queryId="milestones" kind="table" title="Overdue milestones"
        description={`Incomplete milestones due before ${cutoffLabel}, ordered by days overdue. Select a row to inspect the project's full milestone plan.`}
        sourceRows={overdue} displayRows={overdue} scopeFilters={[{ field: 'is_overdue', label: 'Milestone status', value: 'Overdue' }]}>
        {overdue.length ? <DataTable rows={overdue} columns={milestoneColumns} rowKey="milestone_id" label="Overdue milestone action queue"
          onRowSelect={row => chooseProject(row.project_id)} rowActionLabel={row => `Inspect ${row.project_name}`} />
          : <div className="pm-empty">No overdue milestones in this selection.</div>}
      </DataComponent>}
      {visible('high-risks') && <DataComponent id="high-risks" queryId="risks" kind="table" title="Open high risks"
        description="Open risks with probability × impact scores of 15 or greater, using a 1–5 scale for each. Closed risks are excluded."
        sourceRows={highRisks} displayRows={highRisks} scopeFilters={[{ field: 'severity', label: 'Risk severity', value: 'High' }, { field: 'status', label: 'Risk status', value: 'Open' }]}>
        <RiskList rows={highRisks} onSelect={chooseProject} />
      </DataComponent>}
    </Section>

    <div ref={detailRef} className="pm-detail-anchor">
      <Section id="project-detail-heading" title="Project detail" spacing="section"
        filters={<Dropdown label="Inspect project" value={selected?.project_id ?? 'none'} choices={projects.map(p => p.project_id)}
          choiceLabels={Object.fromEntries(projects.map(p => [p.project_id, p.name]))} onChange={setSelectedProject} />}>
        {!selected ? <div className="pm-empty">No project matches the current filters. Reset filters to inspect the portfolio.</div> : <>
          {visible('project-detail-summary') && <DataComponent id="project-detail-summary" queryId="projects" kind="metric" variant="card" title={selected.name}
            sourceRows={[selected]} displayRows={[selected]} scopeFilters={rowScope} description="Selected project cost, schedule, role ownership, and target date. All values remain within the page's project and status filters.">
            <div className="pm-detail-meta" data-reviewed-rows><span className={`pm-status pm-status-${selected.status.toLowerCase().replaceAll(' ', '-')}`}>{selected.status}</span><span>{selected.manager_role}</span><span>Target {date(selected.target_date)}</span></div>
            <dl className="pm-detail-stats" data-reviewed-rows>
              <div><dt>Budget</dt><dd>{money(selected.budget)}</dd></div><div><dt>Actual cost</dt><dd>{money(selected.actual_cost)}</dd></div>
              <div><dt>Forecast</dt><dd>{money(selected.eac)}</dd></div><div><dt>Earned / planned</dt><dd>{pct(selected.actual_pct)} / {pct(selected.planned_pct)}</dd></div>
              <div><dt>Milestones complete</dt><dd>{selected.completed_milestones} / {selected.total_milestones}</dd></div><div><dt>Open risks</dt><dd>{selected.open_risks}</dd></div>
            </dl>
          </DataComponent>}
          {visible('project-detail-milestones') && <DataComponent id="project-detail-milestones" queryId="milestones" kind="table" title="Milestone plan"
            sourceRows={selectedMilestones} displayRows={selectedMilestones} scopeFilters={rowScope} description="All milestones for the selected project, including completed and upcoming work.">
            <DataTable rows={selectedMilestones} columns={detailColumns} rowKey="milestone_id" label="Selected project's milestone plan" searchable={false} />
          </DataComponent>}
          {visible('project-detail-risks') && <DataComponent id="project-detail-risks" queryId="risks" kind="table" title="Project risk register"
            sourceRows={selectedRisks} displayRows={selectedRisks} scopeFilters={[...rowScope, { field: 'status', label: 'Risk status', value: 'Open' }]} description="All open risks for this project; severity is based on probability multiplied by impact.">
            {selectedRisks.length ? <DataTable rows={selectedRisks} columns={[{ key: 'description', label: 'Risk' }, { key: 'severity', label: 'Severity', presentation: /** @type {const} */ ('status') }, { key: 'score', label: 'Score / 25' }, { key: 'accountable_role', label: 'Accountable role' }, { key: 'mitigation', label: 'Mitigation' }]} rowKey="risk_id" label="Selected project's open risks" searchable={false} /> : <div className="pm-empty">No open risks for this project.</div>}
          </DataComponent>}
        </>}
      </Section>
    </div>
  </article>;
}
