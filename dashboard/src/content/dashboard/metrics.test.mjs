import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { summarize } from './metrics.js';
const data = JSON.parse(readFileSync(new URL('../../../../dashboard-snapshot.json', import.meta.url), 'utf8'));
const near = (actual, expected, tolerance = .005) => assert.ok(Math.abs(actual - expected) < tolerance, `${actual} differs from ${expected}`);

test('all-project totals reconcile to independent SQL portfolio results', () => {
  const s = summarize(data.projects);
  assert.equal(s.count, 8);
  assert.equal(s.budget, data.portfolio.total_budget);
  assert.equal(s.actual, data.portfolio.actual_cost);
  assert.equal(s.earned, data.portfolio.ev);
  assert.equal(s.planned, data.portfolio.pv);
  near(s.cpi, data.portfolio.cpi, .00005);
  near(s.forecast, data.portfolio.forecast_available_eac);
  assert.equal(s.forecastedCount, 7);
  assert.equal(s.coveredBudget, 1199000);
  near(s.variance, -data.portfolio.forecast_available_variance);
});

test('At risk filter recomputes ratio from dollar totals', () => {
  const s = summarize(data.projects.filter(p => p.status === 'At risk'));
  assert.equal(s.count, 3);
  assert.equal(s.budget, 603000);
  assert.equal(s.actual, 420400);
  near(s.cpi, 352090 / 420400, .0000001);
  near(s.plannedPct, 425150 / 603000 * 100, .0000001);
});

test('not-started project preserves unavailable cost-efficiency and forecast coverage', () => {
  const s = summarize(data.projects.filter(p => p.project_id === 'PRJ-008'));
  assert.equal(s.count, 1);
  assert.equal(s.budget, 125000);
  assert.equal(s.cpi, null);
  assert.equal(s.spi, null);
  assert.equal(s.forecastedCount, 0);
  assert.equal(s.coveredBudget, 0);
});

test('empty selection does not manufacture rates', () => {
  const s = summarize([]);
  assert.equal(s.count, 0);
  assert.equal(s.cpi, null);
  assert.equal(s.earnedPct, null);
  assert.equal(s.plannedPct, null);
});
