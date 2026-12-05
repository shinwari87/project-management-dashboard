-- Run against the Lakehouse SQL analytics endpoint after the notebook succeeds.
-- Read-only: no CREATE, INSERT, UPDATE, DELETE, MERGE, or other table mutations.
-- Gold tables are physical Delta tables registered by Spark, not endpoint views.

SELECT status_date, total_projects, total_budget, actual_cost, pv, ev, cpi, spi,
       eac, forecast_available_eac, forecasted_budget, unforecastable_projects,
       overdue_milestones, open_risks, high_risks
FROM pm_gold.portfolio_summary;

-- Recalculate portfolio measures from projects. Do not average project ratios.
SELECT MAX(status_date) AS status_date,
       COUNT(*) AS total_projects,
       SUM(budget) AS total_budget,
       SUM(actual_cost) AS actual_cost,
       SUM(ev) / NULLIF(SUM(actual_cost), 0) AS cpi,
       SUM(ev) / NULLIF(SUM(pv), 0) AS spi,
       CASE WHEN COUNT(eac) = COUNT(*) THEN SUM(eac) END AS eac,
       SUM(eac) AS forecast_available_eac,
       SUM(CASE WHEN eac IS NOT NULL THEN budget ELSE 0 END) AS forecasted_budget,
       COUNT(*) - COUNT(eac) AS unforecastable_projects
FROM pm_gold.project_summary;

-- A clean result is zero rows. Amount checks use display cents because individual
-- modeled forecasts retain six decimals; SQL and Spark can differ below one cent.
WITH project_totals AS (
    SELECT COUNT(*) AS projects, SUM(budget) AS budget, SUM(actual_cost) AS actual_cost,
           SUM(pv) AS pv, SUM(ev) AS ev, SUM(eac) AS available_eac,
           COUNT(*) - COUNT(eac) AS missing_eac,
           SUM(CASE WHEN eac IS NOT NULL THEN budget ELSE 0 END) AS covered_budget
    FROM pm_gold.project_summary
), milestone_totals AS (
    SELECT COUNT(*) AS milestones,
           SUM(CASE WHEN status_as_of = 'Complete' THEN 1 ELSE 0 END) AS complete,
           SUM(is_overdue) AS overdue
    FROM pm_gold.milestone_detail
), risk_totals AS (
    SELECT SUM(is_open) AS open_risks, SUM(is_high_open) AS high_risks
    FROM pm_gold.risk_detail
), observed AS (
    SELECT a.*, p.projects, p.budget, p.available_eac, p.missing_eac, p.covered_budget,
           p.ev / NULLIF(p.actual_cost, 0) AS recomputed_cpi,
           p.ev / NULLIF(p.pv, 0) AS recomputed_spi,
           m.milestones, m.complete, m.overdue,
           r.open_risks AS detail_open_risks, r.high_risks AS detail_high_risks
    FROM pm_gold.portfolio_summary a CROSS JOIN project_totals p
    CROSS JOIN milestone_totals m CROSS JOIN risk_totals r
)
SELECT 'project_count_or_budget' AS failed_check FROM observed
WHERE total_projects <> projects OR total_budget <> budget
UNION ALL
SELECT 'weighted_indices' FROM observed
WHERE ABS(cpi - recomputed_cpi) > 0.0001 OR ABS(spi - recomputed_spi) > 0.0001
   OR (cpi IS NULL AND recomputed_cpi IS NOT NULL) OR (cpi IS NOT NULL AND recomputed_cpi IS NULL)
   OR (spi IS NULL AND recomputed_spi IS NOT NULL) OR (spi IS NOT NULL AND recomputed_spi IS NULL)
UNION ALL
SELECT 'forecast_coverage' FROM observed
WHERE unforecastable_projects <> missing_eac OR forecasted_budget <> covered_budget
   OR (missing_eac > 0 AND (eac IS NOT NULL OR forecast_variance IS NOT NULL))
   OR (missing_eac = 0 AND (eac IS NULL OR ROUND(eac, 2) <> ROUND(available_eac, 2)))
   OR ROUND(forecast_available_eac, 2) <> ROUND(available_eac, 2)
   OR (forecast_available_eac IS NULL AND available_eac IS NOT NULL)
   OR (forecast_available_eac IS NOT NULL AND available_eac IS NULL)
UNION ALL
SELECT 'milestone_counts' FROM observed
WHERE total_milestones <> milestones OR completed_milestones <> complete OR overdue_milestones <> overdue
UNION ALL
SELECT 'risk_counts' FROM observed
WHERE open_risks <> detail_open_risks OR high_risks <> detail_high_risks
UNION ALL
SELECT 'source_or_snapshot_grain'
WHERE (SELECT COUNT(*) FROM pm_silver.scenario) <> 1
   OR (SELECT COUNT(*) FROM pm_gold.portfolio_summary) <> 1
   OR (SELECT COUNT(*) FROM pm_gold.project_summary) <> (SELECT COUNT(*) FROM pm_silver.projects)
   OR (SELECT COUNT(*) FROM pm_gold.milestone_detail) <> (SELECT COUNT(*) FROM pm_silver.milestones);

-- Detail priorities are traceable to dates and risk scores, not SPI-derived days.
SELECT project_name, name AS milestone, due_date, days_late, owner_role, next_action
FROM pm_gold.milestone_detail
WHERE is_overdue = 1
ORDER BY days_late DESC, milestone_id;

SELECT project_name, description, score, accountable_role, mitigation
FROM pm_gold.risk_detail
WHERE is_high_open = 1
ORDER BY score DESC, risk_id;
