PRAGMA foreign_keys = ON;

CREATE TABLE settings (status_date TEXT NOT NULL);

CREATE TABLE projects (
    project_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    sponsor_role TEXT NOT NULL,
    manager_role TEXT NOT NULL,
    start_date TEXT NOT NULL,
    target_date TEXT NOT NULL,
    budget REAL NOT NULL CHECK (budget > 0),
    planned_pct REAL NOT NULL CHECK (planned_pct BETWEEN 0 AND 100),
    actual_pct REAL NOT NULL CHECK (actual_pct BETWEEN 0 AND 100),
    actual_cost REAL NOT NULL CHECK (actual_cost >= 0),
    CHECK (target_date >= start_date)
);

CREATE TABLE milestones (
    milestone_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(project_id),
    name TEXT NOT NULL,
    owner_role TEXT NOT NULL,
    due_date TEXT NOT NULL,
    completed_date TEXT,
    next_action TEXT NOT NULL
);

CREATE TABLE risks (
    risk_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(project_id),
    description TEXT NOT NULL,
    probability INTEGER NOT NULL CHECK (probability BETWEEN 1 AND 5),
    impact INTEGER NOT NULL CHECK (impact BETWEEN 1 AND 5),
    status TEXT NOT NULL CHECK (status IN ('Open', 'Closed')),
    accountable_role TEXT NOT NULL,
    mitigation TEXT NOT NULL,
    opened_date TEXT NOT NULL,
    closed_date TEXT,
    CHECK (closed_date IS NULL OR closed_date >= opened_date),
    CHECK ((status = 'Open' AND closed_date IS NULL) OR
           (status = 'Closed' AND closed_date IS NOT NULL))
);
