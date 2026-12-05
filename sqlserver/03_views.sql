-- Fixed-date parity with sql/analysis.sql. Ratios are calculated before display rounding.
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO
CREATE OR ALTER VIEW pm.MilestoneDetail AS
SELECT m.*, p.name AS project_name, s.status_date,
       CASE WHEN m.completed_date <= s.status_date THEN 'Complete'
            WHEN m.due_date < s.status_date THEN 'Overdue' ELSE 'Open' END AS status_as_of,
       CASE WHEN DATEDIFF(day,m.due_date,d.end_date) > 0
            THEN DATEDIFF(day,m.due_date,d.end_date) ELSE 0 END AS days_late,
       CASE WHEN m.due_date < s.status_date AND (m.completed_date IS NULL OR m.completed_date > s.status_date)
            THEN 1 ELSE 0 END AS is_overdue
FROM pm.Milestones m JOIN pm.Projects p ON p.project_id = m.project_id
CROSS JOIN pm.Settings s
CROSS APPLY (VALUES (CASE WHEN m.completed_date <= s.status_date THEN m.completed_date ELSE s.status_date END)) d(end_date);
GO
CREATE OR ALTER VIEW pm.RiskDetail AS
SELECT r.risk_id,r.project_id,r.description,r.probability,r.impact,
       CASE WHEN r.closed_date <= s.status_date THEN 'Closed' ELSE 'Open' END AS status,
       r.accountable_role,r.mitigation,r.opened_date,r.closed_date,p.name AS project_name,s.status_date,
       r.probability * r.impact AS score,
       CASE WHEN r.probability * r.impact >= 15 THEN 'High'
            WHEN r.probability * r.impact >= 8 THEN 'Medium' ELSE 'Low' END AS severity,
       CASE WHEN r.closed_date <= s.status_date THEN 0 ELSE 1 END AS is_open,
       CASE WHEN r.probability * r.impact >= 15 AND (r.closed_date IS NULL OR r.closed_date > s.status_date)
            THEN 1 ELSE 0 END AS is_high_open
FROM pm.Risks r JOIN pm.Projects p ON p.project_id = r.project_id CROSS JOIN pm.Settings s
WHERE r.opened_date <= s.status_date;
GO
CREATE OR ALTER VIEW pm.ProjectSummary AS
WITH earned AS (
    SELECT p.*,s.status_date,
           CAST(p.budget * p.planned_pct / 100.0 AS decimal(28,8)) AS pv,
           CAST(p.budget * p.actual_pct / 100.0 AS decimal(28,8)) AS ev
    FROM pm.Projects p CROSS JOIN pm.Settings s
), indices AS (
    SELECT *, CAST(ev / NULLIF(actual_cost,0) AS decimal(28,12)) AS cpi,
              CAST(ev / NULLIF(pv,0) AS decimal(28,12)) AS spi FROM earned
), forecasts AS (
    SELECT *, CASE WHEN actual_pct = 100 THEN CAST(actual_cost AS decimal(28,8))
                   WHEN cpi > 0 THEN CAST(budget / cpi AS decimal(28,8)) ELSE NULL END AS eac FROM indices
), milestones AS (
    SELECT project_id,COUNT(*) AS total_milestones,
           SUM(CASE WHEN status_as_of = 'Complete' THEN 1 ELSE 0 END) AS completed_milestones,
           SUM(is_overdue) AS overdue_milestones FROM pm.MilestoneDetail GROUP BY project_id
), risks AS (
    SELECT project_id,SUM(is_open) AS open_risks,SUM(is_high_open) AS high_risks FROM pm.RiskDetail GROUP BY project_id
)
SELECT f.*,budget - eac AS forecast_variance,ev - actual_cost AS cost_variance,ev - pv AS schedule_variance,
       CASE WHEN actual_pct = 100 THEN 'Complete'
            WHEN actual_pct = 0 AND actual_cost = 0 AND planned_pct = 0 THEN 'Not started'
            WHEN cpi < 0.90 OR spi < 0.90 OR COALESCE(m.overdue_milestones,0) > 0 THEN 'At risk'
            WHEN cpi < 0.95 OR spi < 0.95 OR COALESCE(r.high_risks,0) > 0 THEN 'Watch'
            ELSE 'On track' END AS status,
       COALESCE(m.overdue_milestones,0) AS overdue_milestones,
       COALESCE(m.completed_milestones,0) AS completed_milestones,
       COALESCE(m.total_milestones,0) AS total_milestones,
       COALESCE(r.open_risks,0) AS open_risks,COALESCE(r.high_risks,0) AS high_risks
FROM forecasts f LEFT JOIN milestones m ON m.project_id=f.project_id LEFT JOIN risks r ON r.project_id=f.project_id;
GO
CREATE OR ALTER VIEW pm.PortfolioSummary AS
SELECT MAX(status_date) AS status_date,COUNT(*) AS total_projects,
       SUM(budget) AS total_budget,SUM(actual_cost) AS actual_cost,SUM(pv) AS pv,SUM(ev) AS ev,
       CAST(SUM(ev) / NULLIF(SUM(actual_cost),0) AS decimal(28,12)) AS cpi,
       CAST(SUM(ev) / NULLIF(SUM(pv),0) AS decimal(28,12)) AS spi,
       100.0 * SUM(pv) / NULLIF(SUM(budget),0) AS weighted_planned_pct,
       100.0 * SUM(ev) / NULLIF(SUM(budget),0) AS weighted_actual_pct,
       CASE WHEN COUNT(eac)=COUNT(*) THEN SUM(eac) ELSE NULL END AS eac,
       SUM(eac) AS forecast_available_eac,
       SUM(CASE WHEN eac IS NOT NULL THEN budget ELSE 0 END) AS forecasted_budget,
       COUNT(*)-COUNT(eac) AS unforecastable_projects,
       CAST(CASE WHEN COUNT(eac)=COUNT(*) THEN 1 ELSE 0 END AS bit) AS is_forecast_complete,
       CASE WHEN COUNT(eac)=COUNT(*) THEN SUM(budget)-SUM(eac) ELSE NULL END AS forecast_variance,
       SUM(CASE WHEN eac IS NOT NULL THEN budget-eac ELSE 0 END) AS forecast_available_variance,
       SUM(total_milestones) AS total_milestones,SUM(completed_milestones) AS completed_milestones,
       SUM(overdue_milestones) AS overdue_milestones,SUM(open_risks) AS open_risks,SUM(high_risks) AS high_risks,
       SUM(CASE WHEN status='At risk' THEN 1 ELSE 0 END) AS at_risk_projects,
       SUM(CASE WHEN status='Complete' THEN 1 ELSE 0 END) AS complete_projects
FROM pm.ProjectSummary;
GO
