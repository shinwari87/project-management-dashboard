# Grounded risk retrieval

This provider-neutral client validates genuine embeddings, imports them with parameters, and retrieves original risk/mitigation records from SQL Server 2025. It makes no model calls and generates no answers or SQL. The database deployment, JSON formats, model signature, source-hash rules, access roles, and expected outputs are documented in [the SQL Server guide](../sqlserver/README.md).

Local commands from the repository root require only Python's standard library:

```sh
python3 ai/embeddings.py corpus --output /tmp/pm-risk-corpus.json
python3 ai/embeddings.py validate --payload /tmp/pm-risk-embeddings.json
python3 -m unittest discover -s ai -p 'test_*.py'
```

Use your chosen provider to embed the exported canonical text and each query with the same 1,536-dimension model/revision. Preserve the source IDs and hashes. No semantic vectors are included; unit vectors in tests are artificial contract fixtures.

After deploying the SQL scripts, installing an approved ODBC driver/pyodbc, and configuring `PM_SQL_CONNECTION_STRING` locally:

```sh
python3 ai/embeddings.py import --payload /tmp/pm-risk-embeddings.json
python3 ai/embeddings.py search --query /tmp/pm-query.json --top-k 5 --output /tmp/pm-search-result.json
```

Results contain source risk IDs, stored mitigations, distances, and embedding coverage. The SQL uses Microsoft's [native vector type](https://learn.microsoft.com/en-us/sql/t-sql/data-types/vector-data-type?view=sql-server-ver17) and [exact vector distance](https://learn.microsoft.com/en-us/sql/t-sql/functions/vector-distance-transact-sql?view=sql-server-ver17). Distances are not confidence scores.

Nine local tests pass. SQL Server execution, genuine embedding import, and semantic evaluation remain unexecuted. See `evaluation.json` and the SQL Server guide for the five manual retrieval smoke cases, including an unrelated query that tests abstention. No production accuracy is claimed.
