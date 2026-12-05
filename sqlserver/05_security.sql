-- Run after 01-04 using a separate deployment principal.
-- No logins/users, credentials, role membership, or external access are created.
IF DATABASE_PRINCIPAL_ID(N'pm_report_reader') IS NULL CREATE ROLE pm_report_reader AUTHORIZATION dbo;
IF DATABASE_PRINCIPAL_ID(N'pm_risk_searcher') IS NULL CREATE ROLE pm_risk_searcher AUTHORIZATION dbo;
IF DATABASE_PRINCIPAL_ID(N'pm_embedding_loader') IS NULL CREATE ROLE pm_embedding_loader AUTHORIZATION dbo;
GO
GRANT SELECT ON OBJECT::pm.ProjectSummary TO pm_report_reader;
GRANT SELECT ON OBJECT::pm.PortfolioSummary TO pm_report_reader;
GRANT SELECT ON OBJECT::pm.MilestoneDetail TO pm_report_reader;
GRANT SELECT ON OBJECT::pm.RiskDetail TO pm_report_reader;
GRANT EXECUTE ON OBJECT::pm.SearchRiskMitigations TO pm_risk_searcher;
GRANT SELECT ON OBJECT::pm.RiskCorpus TO pm_embedding_loader;
GRANT EXECUTE ON OBJECT::pm.ImportRiskEmbeddings TO pm_embedding_loader;
GO
-- DBA example only, after creating/mapping a named principal through approved auth:
-- ALTER ROLE pm_risk_searcher ADD MEMBER [YourApplicationDatabaseUser];
-- ALTER ROLE pm_report_reader ADD MEMBER [YourReportingDatabaseUser];
-- ALTER ROLE pm_embedding_loader ADD MEMBER [YourEmbeddingJobDatabaseUser];
-- These roles intentionally grant neither raw-table DML nor db_owner/DDL rights.
-- The database/schema owner is shared for the static ownership chain. No dynamic SQL.
-- Project filtering is a user filter, NOT a tenant authorization boundary.
