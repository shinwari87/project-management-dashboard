# SQL Server and evidence retrieval

This is an optional SQL Server 2025 path for the same synthetic portfolio: 8 projects, 24 milestones, 16 risks, and a November 30, 2026 status date. It adds typed T-SQL tables, views, object-scoped database roles, and risk-mitigation retrieval using real model embeddings supplied by the user.

The code is prepared for SQL Server 2025. It has **not been executed against SQL Server**, and no embedding provider, model, cloud resource, credential, or paid service was used. The local validator tests pass; those tests do not establish SQL runtime compatibility or semantic retrieval quality.

## What this demonstrates

| DP-800 area | Implemented practice evidence |
|---|---|
| Database design and programmability | Typed tables, constraints, foreign keys, supporting indexes, fixed-date views, and stored procedures |
| Database security and deployment | Repeatable scripts, insert-only fixture loading with conflict detection, separate reader/search/import roles, and parameterized client calls |
| AI capabilities | Embedding contract validation, native vector storage, exact similarity retrieval, model/source binding, and evidence IDs for downstream grounding |

These are selected skills from the [Microsoft DP-800 study guide](https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/dp-800), not complete exam coverage or evidence of professional deployment. This is the retrieval part of a potential RAG workflow; it does not generate answers or free-form SQL.

## Deploy to an existing practice database

Use an existing SQL Server 2025 instance and a dedicated database selected by its administrator. `OPENJSON` requires compatibility level 130 or later. These scripts do not create a database or change compatibility/security settings. Microsoft documents [JSON row parsing](https://learn.microsoft.com/en-us/sql/t-sql/functions/openjson-transact-sql?view=sql-server-ver17) and the [native vector type](https://learn.microsoft.com/en-us/sql/t-sql/data-types/vector-data-type?view=sql-server-ver17).

Run from the repository root using your already-configured sqlcmd authentication. The example uses Windows integrated authentication; select the supported authentication option for your environment. Do not add passwords to committed commands. Use `-x` to disable sqlcmd variable substitution in generated fixture strings and `-b` to stop on SQL errors.

```sh
python3 sqlserver/generate_seed.py --check
sqlcmd -S YOUR_SERVER -d YOUR_PRACTICE_DATABASE -E -b -x -i sqlserver/01_schema.sql
sqlcmd -S YOUR_SERVER -d YOUR_PRACTICE_DATABASE -E -b -x -i sqlserver/02_seed.sql
sqlcmd -S YOUR_SERVER -d YOUR_PRACTICE_DATABASE -E -b -x -i sqlserver/03_views.sql
sqlcmd -S YOUR_SERVER -d YOUR_PRACTICE_DATABASE -E -b -x -i sqlserver/04_vector_retrieval.sql
sqlcmd -S YOUR_SERVER -d YOUR_PRACTICE_DATABASE -E -b -x -i sqlserver/05_security.sql
```

`01_schema.sql` creates missing objects without deleting existing objects. `02_seed.sql` inserts missing fixture IDs, does nothing when their values match, and rolls back if an existing fixture row differs. It never updates or deletes existing business rows. The view/procedure scripts use `CREATE OR ALTER` within the dedicated `pm` schema. Role grants are repeatable, but membership is left to the administrator. Do not use this as a schema-migration tool for unrelated databases.

After changing the source CSVs, regenerate with `python3 sqlserver/generate_seed.py`. A changed existing fixture requires a reviewed migration or a separately provisioned empty practice database; the seed intentionally does not overwrite it.

Check results on the server:

```sql
SELECT * FROM pm.PortfolioSummary;
SELECT project_id,status,cpi,spi,eac FROM pm.ProjectSummary ORDER BY project_id;
SELECT risk_id,severity,is_open FROM pm.RiskDetail ORDER BY risk_id;
```

Expected portfolio checks: budget **1,324,000**, actual cost **863,300**, EV **810,950**, PV **869,050**, CPI **0.9394** at four decimals, **3** overdue milestones, **12** open risks, and **4** high open risks. EAC is `NULL` for PRJ-008 and the full portfolio. The seven forecastable projects total **1,301,679.70** at cents precision. Decimal arithmetic may differ from SQLite floats beyond displayed precision. A changed status date alone does not create historical financial observations.

## Prepare genuine embeddings

The table uses `VECTOR(1536)` with default float32 elements. Supply embeddings from a model that outputs 1,536 dimensions. Do not pad, truncate, or invent vectors to fit. The corpus and query must use the same provider, exact model/revision, dimension choice, and text preprocessing. Record that complete signature in `model_id` (at most 128 UTF-16 units).

Export the canonical text locally:

```sh
python3 ai/embeddings.py corpus --output /tmp/pm-risk-corpus.json
```

Each risk has a stable ID, canonical source text, and SHA-256 hash of its UTF-16LE bytes. Give the exact `content_text` strings to your chosen embedding provider through your own configured workflow. No provider integration or network call is included here. Retain the generated vectors, IDs, and hashes in this JSON contract:

```json
{
  "schema_version": 1,
  "model_id": "YOUR_PROVIDER/YOUR_MODEL@EXACT_REVISION;1536;raw-text-v1",
  "dimensions": 1536,
  "records": [
    {
      "risk_id": "RSK-003",
      "content_sha256": "COPY_THE_64_CHARACTER_HASH_FROM_THE_CORPUS_EXPORT",
      "embedding": ["REPLACE_WITH_EXACTLY_1536_REAL_NUMERIC_MODEL_OUTPUTS"]
    }
  ]
}
```

The example deliberately contains no working vector. Its string placeholder is invalid and will be rejected. Test-only unit vectors in the Python tests are artificial validation fixtures, not semantic embeddings.

```sh
python3 ai/embeddings.py validate --payload /tmp/pm-risk-embeddings.json
```

Validation checks unique known risk IDs, current source hashes, model metadata, dimensions, numeric/finite float32 range, and nonzero vectors. It rejects duplicate JSON keys. T-SQL checks the same material vector/source conditions before an atomic import. Source hashes detect changed text, not whether an embedding provider produced an honest vector; use a trusted embedding workflow.

## Import and retrieve with parameters

Only these commands need `pyodbc` and a compatible installed Microsoft ODBC driver. Install them in your own approved development environment if needed. Set `PM_SQL_CONNECTION_STRING` locally using the selected authentication and encrypted connection configuration; do not commit or paste the credential value into this repository. The scripts read it only for explicit `import` or `search` commands and never construct SQL from the query text.

```sh
python3 ai/embeddings.py import --payload /tmp/pm-risk-embeddings.json
python3 ai/embeddings.py search --query /tmp/pm-query.json --top-k 5 --output /tmp/pm-search-result.json
```

The query JSON has `model_id`, `dimensions: 1536`, a genuine numeric `embedding` array, and optional `case_id` and `query_text` labels. Generate the query embedding with the same model signature as the document embeddings. `--project-id PRJ-002` intersects the retrieval population. `--max-distance` optionally sets a cosine-distance cutoff between 0 and 2; a smaller distance indicates greater similarity. No calibrated threshold is claimed.

The stored procedure uses [VECTOR_DISTANCE](https://learn.microsoft.com/en-us/sql/t-sql/functions/vector-distance-transact-sql?view=sql-server-ver17), which performs exact comparison and does not use a vector index. A 16-record corpus does not warrant an approximate index. Search returns only open, as-of-date risks with a matching model and current source hash. Its second result set discloses eligible, embedded, and missing/stale risk counts. The client saves that coverage beside the returned risk IDs, original descriptions, recorded mitigations, roles, dates, hashes, and distances. Empty results and partial coverage remain visible. Distances are not calibrated confidence scores.

The search role gets `EXECUTE` on the search procedure only. The loader gets corpus `SELECT` and import-procedure `EXECUTE`; the reporting role gets `SELECT` on four reviewed views. These [object-level grants](https://learn.microsoft.com/en-us/sql/t-sql/statements/grant-object-permissions-transact-sql?view=sql-server-ver17) do not grant raw-table writes, schema changes, external service access, or role membership. A project selector is a viewing filter, not tenant security. A production multi-tenant system would need a separately designed authorization boundary.

## Verify locally and on SQL Server

```sh
python3 sqlserver/generate_seed.py --check
python3 -m unittest discover -s ai -p 'test_*.py'
```

Nine local tests cover source hashes, vector contract boundaries, duplicate/unknown/stale records, malformed JSON, evidence IDs, and deterministic escaped seed generation. They do not contact a database or provider.

For retrieval smoke testing, embed each query in `ai/evaluation.json`, execute `search`, then combine the five actual result objects into one JSON array. Evaluate that file:

```sh
python3 ai/embeddings.py evaluate --results /tmp/pm-actual-retrieval-results.json --output /tmp/pm-retrieval-evaluation.json
```

The cases include one unrelated question that should return no evidence. With no distance cutoff, nearest-neighbor retrieval can return irrelevant records for that case; this is a known behavior to evaluate, not a guaranteed abstention feature. These five authored cases are a small sanity check, not a blind benchmark. Semantic evaluation has not been run because no genuine embeddings or SQL Server connection were supplied.

Before claiming a deployed result, run the scripts on the target server, verify the expected metrics, rerun the seed to establish idempotency, import genuine embeddings, test stale-hash rejection and role permissions, and inspect real retrieval results. No server execution or production accuracy is claimed by this repository.
