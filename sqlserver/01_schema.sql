-- SQL Server 2025 (17.x). Run in an existing dedicated practice database.
-- Idempotent create-only schema. No database creation, DROP, TRUNCATE, or data reset.
SET NOCOUNT ON;
SET XACT_ABORT ON;
IF SCHEMA_ID(N'pm') IS NULL EXEC(N'CREATE SCHEMA pm AUTHORIZATION dbo;');
GO
IF OBJECT_ID(N'pm.Settings', N'U') IS NULL
CREATE TABLE pm.Settings (
    settings_id tinyint NOT NULL CONSTRAINT PK_pm_Settings PRIMARY KEY,
    status_date date NOT NULL,
    CONSTRAINT CK_pm_Settings_singleton CHECK (settings_id = 1)
);
IF OBJECT_ID(N'pm.Projects', N'U') IS NULL
CREATE TABLE pm.Projects (
    project_id varchar(20) NOT NULL CONSTRAINT PK_pm_Projects PRIMARY KEY,
    name nvarchar(200) NOT NULL,
    sponsor_role nvarchar(100) NOT NULL,
    manager_role nvarchar(100) NOT NULL,
    start_date date NOT NULL,
    target_date date NOT NULL,
    budget decimal(19,2) NOT NULL,
    planned_pct decimal(7,2) NOT NULL,
    actual_pct decimal(7,2) NOT NULL,
    actual_cost decimal(19,2) NOT NULL,
    CONSTRAINT CK_pm_Projects_budget CHECK (budget > 0),
    CONSTRAINT CK_pm_Projects_planned CHECK (planned_pct BETWEEN 0 AND 100),
    CONSTRAINT CK_pm_Projects_actual CHECK (actual_pct BETWEEN 0 AND 100),
    CONSTRAINT CK_pm_Projects_cost CHECK (actual_cost >= 0),
    CONSTRAINT CK_pm_Projects_dates CHECK (target_date >= start_date)
);
IF OBJECT_ID(N'pm.Milestones', N'U') IS NULL
CREATE TABLE pm.Milestones (
    milestone_id varchar(20) NOT NULL CONSTRAINT PK_pm_Milestones PRIMARY KEY,
    project_id varchar(20) NOT NULL,
    name nvarchar(200) NOT NULL,
    owner_role nvarchar(100) NOT NULL,
    due_date date NOT NULL,
    completed_date date NULL,
    next_action nvarchar(1000) NOT NULL,
    CONSTRAINT FK_pm_Milestones_Projects FOREIGN KEY (project_id) REFERENCES pm.Projects(project_id)
);
IF OBJECT_ID(N'pm.Risks', N'U') IS NULL
CREATE TABLE pm.Risks (
    risk_id varchar(20) NOT NULL CONSTRAINT PK_pm_Risks PRIMARY KEY,
    project_id varchar(20) NOT NULL,
    description nvarchar(1000) NOT NULL,
    probability tinyint NOT NULL,
    impact tinyint NOT NULL,
    status varchar(10) NOT NULL,
    accountable_role nvarchar(100) NOT NULL,
    mitigation nvarchar(1000) NOT NULL,
    opened_date date NOT NULL,
    closed_date date NULL,
    CONSTRAINT FK_pm_Risks_Projects FOREIGN KEY (project_id) REFERENCES pm.Projects(project_id),
    CONSTRAINT CK_pm_Risks_score CHECK (probability BETWEEN 1 AND 5 AND impact BETWEEN 1 AND 5),
    CONSTRAINT CK_pm_Risks_dates CHECK (closed_date IS NULL OR closed_date >= opened_date),
    CONSTRAINT CK_pm_Risks_status CHECK ((status = 'Open' AND closed_date IS NULL)
        OR (status = 'Closed' AND closed_date IS NOT NULL))
);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id = OBJECT_ID(N'pm.Milestones') AND name = N'IX_pm_Milestones_project_due')
    CREATE INDEX IX_pm_Milestones_project_due ON pm.Milestones(project_id, due_date) INCLUDE(completed_date);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id = OBJECT_ID(N'pm.Risks') AND name = N'IX_pm_Risks_project_open')
    CREATE INDEX IX_pm_Risks_project_open ON pm.Risks(project_id, opened_date) INCLUDE(closed_date, probability, impact);
GO
