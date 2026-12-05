-- All date-sensitive results use the single reporting date in settings.
CREATE VIEW milestone_detail AS
SELECT m.*, p.name AS project_name, s.status_date,
       CASE WHEN m.completed_date <= s.status_date THEN 'Complete'
            WHEN m.due_date < s.status_date THEN 'Overdue' ELSE 'Open' END AS status_as_of,
       CAST(MAX(0, julianday(CASE WHEN m.completed_date <= s.status_date
                                 THEN m.completed_date ELSE s.status_date END)
                        - julianday(m.due_date)) AS INTEGER) AS days_late,
       CASE WHEN m.due_date < s.status_date
                  AND (m.completed_date IS NULL OR m.completed_date > s.status_date)
            THEN 1 ELSE 0 END AS is_overdue
FROM milestones m JOIN projects p USING (project_id) CROSS JOIN settings s;

CREATE VIEW risk_detail AS
SELECT r.risk_id, r.project_id, r.description, r.probability, r.impact,
       CASE WHEN r.closed_date <= s.status_date THEN 'Closed' ELSE 'Open' END AS status,
       r.accountable_role, r.mitigation, r.opened_date, r.closed_date,
       p.name AS project_name, s.status_date, r.probability * r.impact AS score,
       CASE WHEN r.probability * r.impact >= 15 THEN 'High'
            WHEN r.probability * r.impact >= 8 THEN 'Medium' ELSE 'Low' END AS severity,
       CASE WHEN r.closed_date <= s.status_date THEN 0 ELSE 1 END AS is_open,
       CASE WHEN r.probability * r.impact >= 15
                  AND (r.closed_date IS NULL OR r.closed_date > s.status_date)
            THEN 1 ELSE 0 END AS is_high_open
FROM risks r JOIN projects p USING (project_id) CROSS JOIN settings s
WHERE r.opened_date <= s.status_date;

CREATE VIEW project_summary AS
WITH earned_value AS (
    SELECT p.*, s.status_date, budget * planned_pct / 100.0 AS pv,
           budget * actual_pct / 100.0 AS ev
    FROM projects p CROSS JOIN settings s
), indices AS (
    SELECT *, ev / NULLIF(actual_cost, 0) AS cpi, ev / NULLIF(pv, 0) AS spi
    FROM earned_value
), forecasts AS (
    SELECT *, CASE WHEN actual_pct = 100 THEN actual_cost
                   WHEN cpi > 0 THEN budget / cpi ELSE NULL END AS eac
    FROM indices
), milestone_counts AS (
    SELECT project_id, COUNT(*) AS total_milestones,
           SUM(status_as_of = 'Complete') AS completed_milestones,
           SUM(is_overdue) AS overdue_milestones
    FROM milestone_detail GROUP BY project_id
), risk_counts AS (
    SELECT project_id, SUM(is_open) AS open_risks, SUM(is_high_open) AS high_risks
    FROM risk_detail GROUP BY project_id
)
SELECT f.*, budget - eac AS forecast_variance,
       ev - actual_cost AS cost_variance, ev - pv AS schedule_variance,
       CASE WHEN actual_pct = 100 THEN 'Complete'
            WHEN actual_pct = 0 AND actual_cost = 0 AND planned_pct = 0 THEN 'Not started'
            WHEN cpi < 0.9 OR spi < 0.9 OR COALESCE(m.overdue_milestones, 0) > 0 THEN 'At risk'
            WHEN cpi < 0.95 OR spi < 0.95 OR COALESCE(r.high_risks, 0) > 0 THEN 'Watch'
            ELSE 'On track' END AS status,
       COALESCE(m.overdue_milestones, 0) AS overdue_milestones,
       COALESCE(m.completed_milestones, 0) AS completed_milestones,
       COALESCE(m.total_milestones, 0) AS total_milestones,
       COALESCE(r.open_risks, 0) AS open_risks,
       COALESCE(r.high_risks, 0) AS high_risks
FROM forecasts f LEFT JOIN milestone_counts m USING (project_id)
LEFT JOIN risk_counts r USING (project_id);

-- Aggregate numerators and denominators before calculating portfolio ratios.
-- Full EAC is withheld when any project is unforecastable.
CREATE VIEW portfolio_summary AS
SELECT MAX(status_date) AS status_date, COUNT(*) AS total_projects,
       SUM(budget) AS total_budget, SUM(actual_cost) AS actual_cost,
       SUM(pv) AS pv, SUM(ev) AS ev,
       SUM(ev) / NULLIF(SUM(actual_cost), 0) AS cpi,
       SUM(ev) / NULLIF(SUM(pv), 0) AS spi,
       100.0 * SUM(pv) / SUM(budget) AS weighted_planned_pct,
       100.0 * SUM(ev) / SUM(budget) AS weighted_actual_pct,
       CASE WHEN COUNT(eac) = COUNT(*) THEN SUM(eac) ELSE NULL END AS eac,
       SUM(eac) AS forecast_available_eac,
       SUM(CASE WHEN eac IS NOT NULL THEN budget ELSE 0 END) AS forecasted_budget,
       COUNT(*) - COUNT(eac) AS unforecastable_projects,
       COUNT(eac) = COUNT(*) AS is_forecast_complete,
       CASE WHEN COUNT(eac) = COUNT(*) THEN SUM(budget) - SUM(eac) ELSE NULL END AS forecast_variance,
       SUM(CASE WHEN eac IS NOT NULL THEN budget - eac ELSE 0 END) AS forecast_available_variance,
       SUM(total_milestones) AS total_milestones,
       SUM(completed_milestones) AS completed_milestones,
       SUM(overdue_milestones) AS overdue_milestones,
       SUM(open_risks) AS open_risks, SUM(high_risks) AS high_risks,
       SUM(status = 'At risk') AS at_risk_projects,
       SUM(status = 'Complete') AS complete_projects
FROM project_summary;
