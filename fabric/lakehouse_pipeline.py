# %% [markdown]
# # Project portfolio: Fabric Lakehouse pipeline
#
# ## Goal
# Reproduce the repository's synthetic 2026-11-30 snapshot in typed Delta tables.
# This is an implementation notebook, not an executed cloud result. Local checks
# validate notebook structure and Python syntax; Fabric Spark execution is pending.
#
# ## Setup
# Attach a **schema-enabled Lakehouse as the notebook default**. Upload projects.csv,
# milestones.csv, risks.csv, and scenario.json from the repository's data/ directory
# to Files/project-management/data. Create pm_silver and pm_gold schemas in the
# Lakehouse explorer before running. The final write cell replaces only the eight
# named practice tables listed below. Do not point it at production tables.
#
# References: [Lakehouse schemas](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-schemas),
# [Delta tables](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-and-delta-tables).

# %%
from datetime import date
from pyspark.sql import DataFrame, functions as F, types as T

SOURCE_ROOT = "Files/project-management/data"
WRITE_TABLES = True
MAX_SOURCE_ROWS = 100000
CANONICAL_HASHES = {
    "projects.csv": "c17e42b2c23bf1f77253467a0f1fecc3d88a757f57ef9c0e9aa1ad0f0da933ec",
    "milestones.csv": "7ef201b0dae04e090bc22e2fc0291899e73945603cab38efb1eb93453498d2e6",
    "risks.csv": "b7c1fa09fd9034b868474373c9520a4f22ba571d198f744420be9ed212dcec4c",
    "scenario.json": "c08a79afd10bd7fccd9ef3179fb647f1ab094c61c8f0df162c5c650f21d5cc53",
}
TARGET_TABLES = {
    "projects": "pm_silver.projects",
    "milestones": "pm_silver.milestones",
    "risks": "pm_silver.risks",
    "scenario": "pm_silver.scenario",
    "project_summary": "pm_gold.project_summary",
    "milestone_detail": "pm_gold.milestone_detail",
    "risk_detail": "pm_gold.risk_detail",
    "portfolio_summary": "pm_gold.portfolio_summary",
}
spark.conf.set("spark.sql.session.timeZone", "UTC")


def schema(fields):
    return T.StructType([T.StructField(name, kind, True) for name, kind in fields])


STRING, DATE, INTEGER = T.StringType(), T.DateType(), T.IntegerType()
MONEY, PERCENT, FORECAST = T.DecimalType(18, 2), T.DecimalType(7, 2), T.DecimalType(24, 6)
PROJECT_FIELDS = [
    ("project_id", STRING), ("name", STRING), ("sponsor_role", STRING),
    ("manager_role", STRING), ("start_date", DATE), ("target_date", DATE),
    ("budget", MONEY), ("planned_pct", PERCENT), ("actual_pct", PERCENT), ("actual_cost", MONEY),
]
MILESTONE_FIELDS = [
    ("milestone_id", STRING), ("project_id", STRING), ("name", STRING),
    ("owner_role", STRING), ("due_date", DATE), ("completed_date", DATE), ("next_action", STRING),
]
RISK_FIELDS = [
    ("risk_id", STRING), ("project_id", STRING), ("description", STRING),
    ("probability", INTEGER), ("impact", INTEGER), ("status", STRING),
    ("accountable_role", STRING), ("mitigation", STRING), ("opened_date", DATE), ("closed_date", DATE),
]
SCENARIO_FIELDS = [
    ("status_date", STRING), ("currency", STRING), ("synthetic", T.BooleanType()),
    ("title", STRING), ("description", STRING), ("progress_basis", STRING),
]
SOURCE_FIELDS = {"projects": PROJECT_FIELDS, "milestones": MILESTONE_FIELDS, "risks": RISK_FIELDS}

# %% [markdown]
# ## Steps
# ### 1. Load the declared source files
# Explicit CSV schemas and FAILFAST parsing reject malformed values. Header validation
# rejects missing, extra, or reordered fields. Actual dates and costs belong to the
# scenario date; changing a date alone cannot create a historical financial snapshot.

# %%
def read_inputs(spark, source_root):
    frames = {}
    for name, fields in SOURCE_FIELDS.items():
        frames[name] = (
            spark.read.schema(schema(fields)).option("header", True)
            .option("enforceSchema", False).option("mode", "FAILFAST")
            .option("dateFormat", "yyyy-MM-dd").option("enableDateTimeParsingFallback", False)
            .option("ignoreLeadingWhiteSpace", True).option("ignoreTrailingWhiteSpace", True)
            .csv(f"{source_root}/{name}.csv").cache()
        )
    frames["scenario"] = (
        spark.read.schema(schema(SCENARIO_FIELDS)).option("multiLine", True)
        .option("mode", "FAILFAST").json(f"{source_root}/scenario.json").cache()
    )
    return frames


def require_no_rows(frame, invalid, message):
    if frame.where(invalid).limit(1).count():
        raise ValueError(message)


def require_key(frame, key, label):
    require_no_rows(frame, F.col(key).isNull() | (F.trim(F.col(key)) == ""), f"{label}: missing {key}")
    if frame.groupBy(key).count().where(F.col("count") > 1).limit(1).count():
        raise ValueError(f"{label}: duplicate {key}")


def validate_inputs(frames):
    if frames["scenario"].count() != 1:
        raise ValueError("scenario.json must contain exactly one record")
    scenario = frames["scenario"].first().asDict()
    if any(scenario.get(name) is None or scenario.get(name) == "" for name, _ in SCENARIO_FIELDS):
        raise ValueError("scenario.json has a missing required field")
    if scenario["synthetic"] is not True or scenario["currency"] != "USD":
        raise ValueError("Only the synthetic USD scenario is supported")
    status_date = date.fromisoformat(scenario["status_date"])
    for name, fields in SOURCE_FIELDS.items():
        frame = frames[name]
        if not 0 < frame.count() <= MAX_SOURCE_ROWS:
            raise ValueError(f"{name}: expected 1 to {MAX_SOURCE_ROWS} rows in this bounded example")
        nullable = {"completed_date", "closed_date"}
        for field, kind in fields:
            if field not in nullable:
                invalid = F.col(field).isNull()
                if isinstance(kind, T.StringType):
                    invalid = invalid | (F.trim(F.col(field)) == "")
                require_no_rows(frame, invalid, f"{name}: missing {field}")
        require_key(frame, fields[0][0], name)
    projects, milestones, risks = (frames[name] for name in ("projects", "milestones", "risks"))
    require_no_rows(projects, (F.col("budget") <= 0) | (F.col("actual_cost") < 0)
                    | ~F.col("planned_pct").between(0, 100) | ~F.col("actual_pct").between(0, 100)
                    | (F.col("target_date") < F.col("start_date")), "projects: invalid range or dates")
    require_no_rows(projects, (F.col("start_date") > F.lit(status_date))
                    & ((F.col("actual_pct") > 0) | (F.col("actual_cost") > 0)),
                    "projects: actual progress or cost before project start")
    for name, frame in [("milestones", milestones), ("risks", risks)]:
        if frame.join(projects.select("project_id"), "project_id", "left_anti").limit(1).count():
            raise ValueError(f"{name}: unknown project_id")
    require_no_rows(risks, ~F.col("probability").between(1, 5) | ~F.col("impact").between(1, 5)
                    | ~F.col("status").isin("Open", "Closed")
                    | ((F.col("status") == "Open") & F.col("closed_date").isNotNull())
                    | ((F.col("status") == "Closed") & F.col("closed_date").isNull())
                    | (F.col("closed_date") < F.col("opened_date")), "risks: invalid score, status, or dates")
    return status_date


silver = read_inputs(spark, SOURCE_ROOT)
status_date = validate_inputs(silver)
silver["scenario"] = silver["scenario"].withColumn("status_date", F.to_date("status_date"))
input_hashes = {}
for filename in CANONICAL_HASHES:
    row = spark.read.format("binaryFile").load(f"{SOURCE_ROOT}/{filename}").select(
        F.sha2("content", 256).alias("sha256")).first()
    input_hashes[filename] = row.sha256
is_canonical_fixture = input_hashes == CANONICAL_HASHES

# %% [markdown]
# ### 2. Calculate milestone and risk state at the reporting date
# Late days come from milestone dates. A late but completed milestone is not currently
# overdue. Future completion or closure events do not change the current snapshot.
# High risks require an open state and a probability × impact score of at least 15.

# %%
def build_detail_frames(projects, milestones, risks, status_date):
    reporting_date = F.lit(status_date).cast("date")
    names = projects.select("project_id", F.col("name").alias("project_name"))
    milestone_detail = milestones.join(names, "project_id", "inner").withColumn("status_date", reporting_date)
    is_complete = F.col("completed_date") <= reporting_date
    overdue = (F.col("due_date") < reporting_date) & (
        F.col("completed_date").isNull() | (F.col("completed_date") > reporting_date))
    milestone_detail = (
        milestone_detail.withColumn("status_as_of", F.when(is_complete, "Complete")
                                    .when(F.col("due_date") < reporting_date, "Overdue").otherwise("Open"))
        .withColumn("days_late", F.greatest(F.lit(0), F.datediff(
            F.when(is_complete, F.col("completed_date")).otherwise(reporting_date), F.col("due_date"))))
        .withColumn("is_overdue", F.when(overdue, 1).otherwise(0))
    )
    risk_detail = risks.where(F.col("opened_date") <= reporting_date).join(names, "project_id", "inner")
    closed = F.col("closed_date") <= reporting_date
    risk_detail = (
        risk_detail.withColumn("status_date", reporting_date)
        .withColumn("status", F.when(closed, "Closed").otherwise("Open"))
        .withColumn("score", F.col("probability") * F.col("impact"))
        .withColumn("severity", F.when(F.col("score") >= 15, "High")
                    .when(F.col("score") >= 8, "Medium").otherwise("Low"))
        .withColumn("is_open", F.when(F.col("status") == "Open", 1).otherwise(0))
        .withColumn("is_high_open", F.when((F.col("score") >= 15) & (F.col("is_open") == 1), 1).otherwise(0))
    )
    return milestone_detail, risk_detail


milestone_detail, risk_detail = build_detail_frames(
    silver["projects"], silver["milestones"], silver["risks"], status_date)

# %% [markdown]
# ### 3. Calculate earned value and portfolio coverage
# PV = BAC × planned%; EV = BAC × actual%; CPI = EV / AC; SPI = EV / PV.
# EAC = BAC / CPI for positive CPI; completed projects use AC. Zero denominators
# remain null. Full portfolio EAC is withheld when any project is unforecastable.
# Aggregate ratios use summed numerators and denominators. Totals are calculated
# before publication rounding; modeled forecasts retain six decimals.

# %%
def safe_divide(numerator, denominator):
    return F.when(denominator != 0, numerator.cast("double") / denominator.cast("double"))


def build_project_frame(projects, milestone_detail, risk_detail, status_date):
    milestone_counts = milestone_detail.groupBy("project_id").agg(
        F.count("*").alias("total_milestones"),
        F.sum(F.when(F.col("status_as_of") == "Complete", 1).otherwise(0)).alias("completed_milestones"),
        F.sum("is_overdue").alias("overdue_milestones"))
    risk_counts = risk_detail.groupBy("project_id").agg(
        F.sum("is_open").alias("open_risks"), F.sum("is_high_open").alias("high_risks"))
    frame = projects.withColumn("status_date", F.lit(status_date).cast("date"))
    frame = frame.withColumn("pv", F.col("budget").cast("double") * F.col("planned_pct").cast("double") / 100.0)
    frame = frame.withColumn("ev", F.col("budget").cast("double") * F.col("actual_pct").cast("double") / 100.0)
    frame = frame.withColumn("cpi", safe_divide(F.col("ev"), F.col("actual_cost")))
    frame = frame.withColumn("spi", safe_divide(F.col("ev"), F.col("pv")))
    frame = frame.withColumn("eac", F.when(F.col("actual_pct") == 100, F.col("actual_cost").cast("double"))
                             .when(F.col("cpi") > 0, safe_divide(F.col("budget"), F.col("cpi"))))
    frame = (frame.withColumn("forecast_variance", F.col("budget") - F.col("eac"))
             .withColumn("cost_variance", F.col("ev") - F.col("actual_cost"))
             .withColumn("schedule_variance", F.col("ev") - F.col("pv")))
    frame = frame.join(milestone_counts, "project_id", "left").join(risk_counts, "project_id", "left")
    counts = ["total_milestones", "completed_milestones", "overdue_milestones", "open_risks", "high_risks"]
    frame = frame.fillna(0, subset=counts)
    return frame.withColumn("status", F.when(F.col("actual_pct") == 100, "Complete")
        .when((F.col("actual_pct") == 0) & (F.col("actual_cost") == 0) & (F.col("planned_pct") == 0), "Not started")
        .when((F.col("cpi") < 0.9) | (F.col("spi") < 0.9) | (F.col("overdue_milestones") > 0), "At risk")
        .when((F.col("cpi") < 0.95) | (F.col("spi") < 0.95) | (F.col("high_risks") > 0), "Watch")
        .otherwise("On track"))


def build_portfolio_frame(projects):
    frame = projects.agg(
        F.max("status_date").alias("status_date"), F.count("*").alias("total_projects"),
        F.sum("budget").alias("total_budget"), F.sum("actual_cost").alias("actual_cost"),
        F.sum("pv").alias("pv"), F.sum("ev").alias("ev"),
        F.sum("eac").alias("forecast_available_eac"), F.count("eac").alias("forecast_count"),
        F.sum(F.when(F.col("eac").isNotNull(), F.col("budget")).otherwise(0)).alias("forecasted_budget"),
        F.sum(F.when(F.col("eac").isNotNull(), F.col("budget") - F.col("eac")).otherwise(0)).alias("forecast_available_variance"),
        *[F.sum(name).alias(name) for name in ["total_milestones", "completed_milestones", "overdue_milestones", "open_risks", "high_risks"]],
        F.sum(F.when(F.col("status") == "At risk", 1).otherwise(0)).alias("at_risk_projects"),
        F.sum(F.when(F.col("status") == "Complete", 1).otherwise(0)).alias("complete_projects"))
    frame = (frame.withColumn("cpi", safe_divide(F.col("ev"), F.col("actual_cost")))
             .withColumn("spi", safe_divide(F.col("ev"), F.col("pv")))
             .withColumn("weighted_planned_pct", 100 * safe_divide(F.col("pv"), F.col("total_budget")))
             .withColumn("weighted_actual_pct", 100 * safe_divide(F.col("ev"), F.col("total_budget")))
             .withColumn("unforecastable_projects", F.col("total_projects") - F.col("forecast_count"))
             .withColumn("is_forecast_complete", (F.col("unforecastable_projects") == 0).cast("int")))
    return (frame.withColumn("eac", F.when(F.col("is_forecast_complete") == 1, F.col("forecast_available_eac")))
            .withColumn("forecast_variance", F.col("total_budget") - F.col("eac")).drop("forecast_count"))


project_raw = build_project_frame(silver["projects"], milestone_detail, risk_detail, status_date)
portfolio_raw = build_portfolio_frame(project_raw)

# %% [markdown]
# ### 4. Apply an explicit gold contract
# The table field order matches the repository reports. Date fields are native dates;
# measures are numeric; flags are integers. Additional input fields cannot silently
# become public gold fields. Existing incompatible target schemas cause a failure.

# %%
PROJECT_GOLD_FIELDS = PROJECT_FIELDS + [("status_date", DATE)] + [
    ("pv", MONEY), ("ev", MONEY), ("cpi", T.DecimalType(18, 4)), ("spi", T.DecimalType(18, 4)),
    ("eac", FORECAST), ("forecast_variance", FORECAST), ("cost_variance", MONEY),
    ("schedule_variance", MONEY), ("status", STRING), ("overdue_milestones", INTEGER),
    ("completed_milestones", INTEGER), ("total_milestones", INTEGER), ("open_risks", INTEGER), ("high_risks", INTEGER),
]
MILESTONE_GOLD_FIELDS = MILESTONE_FIELDS + [("project_name", STRING), ("status_date", DATE),
    ("status_as_of", STRING), ("days_late", INTEGER), ("is_overdue", INTEGER)]
RISK_GOLD_FIELDS = RISK_FIELDS + [("project_name", STRING), ("status_date", DATE),
    ("score", INTEGER), ("severity", STRING), ("is_open", INTEGER), ("is_high_open", INTEGER)]
PORTFOLIO_GOLD_FIELDS = [
    ("status_date", DATE), ("total_projects", INTEGER), ("total_budget", MONEY), ("actual_cost", MONEY),
    ("pv", MONEY), ("ev", MONEY), ("cpi", T.DecimalType(18, 4)), ("spi", T.DecimalType(18, 4)),
    ("weighted_planned_pct", PERCENT), ("weighted_actual_pct", PERCENT),
    ("eac", FORECAST), ("forecast_available_eac", FORECAST), ("forecasted_budget", MONEY),
    ("unforecastable_projects", INTEGER), ("is_forecast_complete", INTEGER),
    ("forecast_variance", FORECAST), ("forecast_available_variance", FORECAST),
] + [(name, INTEGER) for name in ["total_milestones", "completed_milestones", "overdue_milestones",
                                 "open_risks", "high_risks", "at_risk_projects", "complete_projects"]]


def contract(frame, fields):
    return frame.select(*[F.col(name).cast(kind).alias(name) for name, kind in fields])


gold = {
    "project_summary": contract(project_raw, PROJECT_GOLD_FIELDS).cache(),
    "milestone_detail": contract(milestone_detail, MILESTONE_GOLD_FIELDS).cache(),
    "risk_detail": contract(risk_detail, RISK_GOLD_FIELDS).cache(),
    "portfolio_summary": contract(portfolio_raw, PORTFOLIO_GOLD_FIELDS).cache(),
}

# %% [markdown]
# ## Checks
# These assertions execute in Fabric. They compare the current scenario with the
# repository baseline and exercise zero-denominator, date, and risk boundaries.
# A failed assertion stops publication. Baseline values come from the checked-in
# SQLite reports, not an observed Fabric run.

# %%
def assert_near(actual, expected, tolerance=0.000001):
    if actual is None or abs(float(actual) - expected) > tolerance:
        raise AssertionError(f"Expected {expected}; got {actual}")


baseline = gold["portfolio_summary"].first().asDict()
assert gold["project_summary"].count() == silver["projects"].count()
assert gold["milestone_detail"].count() == silver["milestones"].count()
assert baseline["high_risks"] <= baseline["open_risks"]
assert baseline["completed_milestones"] + baseline["overdue_milestones"] <= baseline["total_milestones"]
assert baseline["is_forecast_complete"] == int(baseline["unforecastable_projects"] == 0)
source_totals = silver["projects"].agg(F.sum("budget").alias("budget"), F.sum("actual_cost").alias("cost")).first()
assert baseline["total_budget"] == source_totals.budget and baseline["actual_cost"] == source_totals.cost
if baseline["actual_cost"]:
    assert_near(baseline["cpi"], float(baseline["ev"]) / float(baseline["actual_cost"]), 0.0001)
if baseline["pv"]:
    assert_near(baseline["spi"], float(baseline["ev"]) / float(baseline["pv"]), 0.0001)
if is_canonical_fixture:
    assert status_date == date(2026, 11, 30)
    for key, expected in {"total_projects": 8, "total_milestones": 24, "completed_milestones": 11,
                          "overdue_milestones": 3, "open_risks": 12, "high_risks": 4,
                          "at_risk_projects": 3, "complete_projects": 1, "unforecastable_projects": 1}.items():
        assert baseline[key] == expected, (key, baseline[key])
    for key, expected in {"total_budget": 1324000, "actual_cost": 863300, "pv": 869050,
                          "ev": 810950, "cpi": 0.9394, "spi": 0.9331,
                          "forecast_available_eac": 1301679.699973, "forecasted_budget": 1199000}.items():
        assert_near(baseline[key], expected)
    assert baseline["eac"] is None and baseline["forecast_variance"] is None
    unstarted = gold["project_summary"].where(F.col("project_id") == "PRJ-008").first()
    assert unstarted.cpi is None and unstarted.spi is None and unstarted.eac is None
    completed = gold["project_summary"].where(F.col("project_id") == "PRJ-004").first()
    assert completed.eac == completed.actual_cost
    late_complete = gold["milestone_detail"].where(F.col("milestone_id") == "MS-004").first()
    assert late_complete.status_as_of == "Complete" and late_complete.days_late == 3 and late_complete.is_overdue == 0
else:
    print("Inputs differ from the canonical fixture: general invariants checked; fixed snapshot totals skipped.")

# Isolated boundary fixtures never enter the published tables.
fixture_milestones = spark.createDataFrame([
    ("EDGE-1", "PRJ-001", "Future completion", "Test role", date(2026, 11, 20), date(2026, 12, 2), "Check"),
    ("EDGE-2", "PRJ-001", "Due today", "Test role", date(2026, 11, 30), None, "Check"),
], schema(MILESTONE_FIELDS))
fixture_risks = spark.createDataFrame([
    ("EDGE-1", "PRJ-001", "Future closure", 3, 5, "Closed", "Test role", "Check", date(2026, 11, 1), date(2026, 12, 2)),
    ("EDGE-2", "PRJ-001", "Closed high risk", 4, 4, "Closed", "Test role", "Check", date(2026, 11, 1), date(2026, 11, 29)),
    ("EDGE-3", "PRJ-001", "Future opening", 4, 4, "Open", "Test role", "Check", date(2026, 12, 1), None),
], schema(RISK_FIELDS))
fixture_projects = spark.createDataFrame([("PRJ-001", "Boundary fixture")], "project_id string, name string")
edge_milestones, edge_risks = build_detail_frames(fixture_projects, fixture_milestones, fixture_risks, date(2026, 11, 30))
edge_ms = {row.milestone_id: row.asDict() for row in edge_milestones.collect()}
assert edge_ms["EDGE-1"]["is_overdue"] == 1 and edge_ms["EDGE-1"]["days_late"] == 10
assert edge_ms["EDGE-2"]["is_overdue"] == 0 and edge_ms["EDGE-2"]["status_as_of"] == "Open"
edge_rs = {row.risk_id: row.asDict() for row in edge_risks.collect()}
assert edge_rs["EDGE-1"]["is_high_open"] == 1 and edge_rs["EDGE-2"]["is_high_open"] == 0
assert "EDGE-3" not in edge_rs
edge_project = (silver["projects"].limit(1).withColumn("project_id", F.lit("PRJ-001"))
                .withColumn("planned_pct", F.lit(0)).withColumn("actual_pct", F.lit(0))
                .withColumn("actual_cost", F.lit(0)))
edge_zero = build_project_frame(edge_project, edge_milestones, edge_risks, date(2026, 11, 30)).first()
assert edge_zero.cpi is None and edge_zero.spi is None and edge_zero.eac is None
edge_done = build_project_frame(edge_project.withColumn("actual_pct", F.lit(100)),
                                edge_milestones, edge_risks, date(2026, 11, 30)).first()
assert edge_done.eac == 0 and edge_done.status == "Complete"
require_no_rows(project_raw, (F.col("actual_pct") < 100) & (F.col("ev") > 0) & (F.col("actual_cost") > 0)
                & (F.abs(F.col("eac") - F.col("budget") * safe_divide(F.col("actual_cost"), F.col("ev"))) > 0.000001),
                "EAC disagrees with the independent BAC * AC / EV identity")
print(f"Pre-publication checks passed for the synthetic {status_date} snapshot.")

# %% [markdown]
# ### 5. Publish the eight allowlisted managed tables
# Schemas must already exist. Writes are transactional per Delta table, not across
# all eight tables. If any write or readback fails, do not refresh the semantic model;
# correct the failure and rerun the complete notebook. Schema evolution is not enabled.

# %%
def schema_signature(frame):
    return [(field.name, field.dataType.simpleString()) for field in frame.schema.fields]


def publish_tables(spark, frames):
    if set(frames) != set(TARGET_TABLES):
        raise ValueError("Publication must contain exactly the eight allowlisted tables")
    # Check every existing target before changing any table.
    for key, frame in frames.items():
        table = TARGET_TABLES[key]
        if spark.catalog.tableExists(table) and schema_signature(spark.table(table)) != schema_signature(frame):
            raise ValueError(f"Schema drift at {table}; review an explicit migration before rerunning")
    for key, frame in frames.items():
        frame.write.format("delta").mode("overwrite").saveAsTable(TARGET_TABLES[key])
    for key, frame in frames.items():
        saved = spark.table(TARGET_TABLES[key])
        if schema_signature(saved) != schema_signature(frame) or saved.count() != frame.count():
            raise AssertionError(f"Write verification failed for {TARGET_TABLES[key]}")
        if saved.exceptAll(frame).limit(1).count() or frame.exceptAll(saved).limit(1).count():
            raise AssertionError(f"Content verification failed for {TARGET_TABLES[key]}")


if WRITE_TABLES:
    publish_tables(spark, {**silver, **gold})
    print("Eight allowlisted Delta tables published and read back successfully.")
else:
    print("Preview only: no tables were written.")

gold["portfolio_summary"].select("status_date", "total_projects", "total_budget", "cpi", "spi",
                                "overdue_milestones", "high_risks", "unforecastable_projects").show(truncate=False)

# %% [markdown]
# ## Next Steps
# Run sql_endpoint_reconcile.sql in the attached Lakehouse SQL analytics endpoint
# after its table metadata is synchronized. Build the semantic model on the three
# physical gold detail tables, following direct-lake-model.md. Portfolio_summary is
# an audit total and must not supply project-filtered cards. Refresh the model only
# after the whole write and reconciliation sequence succeeds.
#
# Cloud validation remains pending until this notebook is actually run in Fabric.
# Record that run's notebook link, runtime, job result, and reconciled measures in
# the project's evidence. Do not describe this source file as a deployed solution.
