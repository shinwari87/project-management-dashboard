// Create a blank query named ProjectSummary. Enable its load.
let
    Source = LoadReportCsv("project_summary.csv", {
        {"project_id", type text},
        {"name", type text},
        {"sponsor_role", type text},
        {"manager_role", type text},
        {"start_date", type date},
        {"target_date", type date},
        {"budget", Currency.Type},
        {"planned_pct", type number},
        {"actual_pct", type number},
        {"actual_cost", Currency.Type},
        {"status_date", type date},
        {"pv", Currency.Type},
        {"ev", Currency.Type},
        {"cpi", type number},
        {"spi", type number},
        {"eac", Currency.Type},
        {"forecast_variance", Currency.Type},
        {"cost_variance", Currency.Type},
        {"schedule_variance", Currency.Type},
        {"status", type text},
        {"overdue_milestones", Int64.Type},
        {"completed_milestones", Int64.Type},
        {"total_milestones", Int64.Type},
        {"open_risks", Int64.Type},
        {"high_risks", Int64.Type}
    })
in
    Source
