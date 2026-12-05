// Create a blank query named RiskDetail. Enable its load.
let
    Source = LoadReportCsv("risk_detail.csv", {
        {"risk_id", type text},
        {"project_id", type text},
        {"description", type text},
        {"probability", Int64.Type},
        {"impact", Int64.Type},
        {"status", type text},
        {"accountable_role", type text},
        {"mitigation", type text},
        {"opened_date", type date},
        {"closed_date", type date},
        {"project_name", type text},
        {"status_date", type date},
        {"score", Int64.Type},
        {"severity", type text},
        {"is_open", Int64.Type},
        {"is_high_open", Int64.Type}
    })
in
    Source
