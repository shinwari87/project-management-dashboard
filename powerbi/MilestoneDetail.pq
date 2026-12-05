// Create a blank query named MilestoneDetail. Enable its load.
let
    Source = LoadReportCsv("milestone_detail.csv", {
        {"milestone_id", type text},
        {"project_id", type text},
        {"name", type text},
        {"owner_role", type text},
        {"due_date", type date},
        {"completed_date", type date},
        {"next_action", type text},
        {"project_name", type text},
        {"status_date", type date},
        {"status_as_of", type text},
        {"days_late", Int64.Type},
        {"is_overdue", Int64.Type}
    })
in
    Source
