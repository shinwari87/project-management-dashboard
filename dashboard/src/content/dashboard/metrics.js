export const sum = (rows, field) => rows.reduce((total, row) => total + (Number.isFinite(row[field]) ? row[field] : 0), 0);
export const money = (value, compact = true) => Number.isFinite(value) ? new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', notation: compact ? 'compact' : 'standard', maximumFractionDigits: compact ? 2 : 0 }).format(value) : 'Unavailable';
export const pct = (value) => Number.isFinite(value) ? `${value.toFixed(1)}%` : 'Unavailable';
export const date = (value) => value ? new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${value}T00:00:00Z`)) : 'Open';
export function summarize(projects) {
  const budget = sum(projects, 'budget');
  const actual = sum(projects, 'actual_cost');
  const forecasted = projects.filter(p => Number.isFinite(p.eac));
  const forecast = sum(forecasted, 'eac');
  const coveredBudget = sum(forecasted, 'budget');
  const earned = sum(projects, 'ev');
  const planned = sum(projects, 'pv');
  return { count: projects.length, forecastedCount: forecasted.length, coveredBudget, budget, actual, forecast, earned, planned, cpi: actual > 0 ? earned / actual : null, spi: planned > 0 ? earned / planned : null, earnedPct: budget > 0 ? earned / budget * 100 : null, plannedPct: budget > 0 ? planned / budget * 100 : null, variance: forecast - coveredBudget };
}
