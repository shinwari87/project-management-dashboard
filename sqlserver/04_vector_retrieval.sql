-- SQL Server 2025 native float32 vectors. Exact search suits this 16-risk corpus.
-- No external endpoint, model download, credential, preview switch, or paid call.
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO
IF OBJECT_ID(N'pm.RiskEmbedding',N'U') IS NULL
CREATE TABLE pm.RiskEmbedding (
    risk_id varchar(20) NOT NULL,
    model_id nvarchar(128) COLLATE Latin1_General_100_BIN2 NOT NULL,
    content_sha256 binary(32) NOT NULL,
    embedding vector(1536) NOT NULL,
    imported_at datetime2(3) NOT NULL CONSTRAINT DF_pm_RiskEmbedding_imported DEFAULT SYSUTCDATETIME(),
    CONSTRAINT PK_pm_RiskEmbedding PRIMARY KEY (risk_id,model_id),
    CONSTRAINT FK_pm_RiskEmbedding_Risks FOREIGN KEY (risk_id) REFERENCES pm.Risks(risk_id)
);
GO
CREATE OR ALTER VIEW pm.RiskCorpus AS
SELECT r.risk_id,r.project_id,r.description,r.mitigation,
       t.content_text,
       CONVERT(binary(32),HASHBYTES('SHA2_256',t.content_text)) AS content_sha256
FROM pm.Risks r
CROSS APPLY (VALUES(CONCAT(CONVERT(nvarchar(max),N'Risk ID: '),r.risk_id,NCHAR(10),
    N'Project: ',r.project_id,NCHAR(10),N'Risk: ',r.description,NCHAR(10),N'Mitigation: ',r.mitigation))) t(content_text);
GO
CREATE OR ALTER PROCEDURE pm.ImportRiskEmbeddings
    @payload nvarchar(max)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF COALESCE(ISJSON(@payload,OBJECT),0) <> 1 OR DATALENGTH(@payload) > 20000000
        THROW 51100,'Expected a bounded JSON object.',1;
    -- Require one numeric integer token for each field. NULL, JSON strings,
    -- duplicate metadata keys, and nonnumeric values cannot pass through UNKNOWN.
    IF (SELECT COUNT(*) FROM OPENJSON(@payload) WHERE [key]=N'schema_version')<>1
       OR (SELECT COUNT(*) FROM OPENJSON(@payload) WHERE [key]=N'dimensions')<>1
       OR NOT EXISTS (SELECT 1 FROM OPENJSON(@payload) WHERE [key]=N'schema_version' AND [type]=2 AND [value]=N'1')
       OR NOT EXISTS (SELECT 1 FROM OPENJSON(@payload) WHERE [key]=N'dimensions' AND [type]=2 AND [value]=N'1536')
        THROW 51101,'Expected unique numeric integer schema_version 1 and dimensions 1536.',1;
    DECLARE @model_raw nvarchar(4000)=JSON_VALUE(@payload,'$.model_id');
    IF @model_raw IS NULL OR LEN(TRIM(@model_raw))=0 OR DATALENGTH(@model_raw)>256 OR DATALENGTH(@model_raw)<>DATALENGTH(TRIM(@model_raw))
        THROW 51102,'model_id must identify one provider/model/revision/preprocessing signature within 128 Unicode characters.',1;
    DECLARE @model nvarchar(128)=@model_raw;
    IF ISJSON(JSON_QUERY(@payload,'$.records'),ARRAY) <> 1 OR JSON_QUERY(@payload,'$.records') IS NULL
        THROW 51103,'records must be a JSON array.',1;
    DECLARE @rows TABLE (risk_id nvarchar(4000),content_hash nvarchar(4000),embedding_json nvarchar(max));
    INSERT @rows SELECT risk_id,content_hash,embedding_json
    FROM OPENJSON(@payload,'$.records') WITH (
        risk_id nvarchar(4000) '$.risk_id',content_hash nvarchar(4000) '$.content_sha256',
        embedding_json nvarchar(max) '$.embedding' AS JSON);
    IF (SELECT COUNT(*) FROM @rows) NOT BETWEEN 1 AND 1000
        THROW 51104,'Import requires 1 to 1000 risk records.',1;
    IF EXISTS (SELECT risk_id FROM @rows GROUP BY risk_id HAVING COUNT(*)>1)
        THROW 51105,'Duplicate risk IDs are not allowed.',1;
    IF EXISTS (SELECT 1 FROM @rows WHERE risk_id IS NULL OR LEN(risk_id)>20
        OR content_hash IS NULL OR LEN(content_hash)<>64 OR TRY_CONVERT(binary(32),content_hash,2) IS NULL
        OR embedding_json IS NULL OR ISJSON(embedding_json,ARRAY)<>1)
        THROW 51106,'Malformed risk identity, hash, or embedding array.',1;
    IF EXISTS (SELECT 1 FROM @rows r WHERE (SELECT COUNT(*) FROM OPENJSON(r.embedding_json))<>1536)
        THROW 51107,'Every vector must contain exactly 1536 dimensions.',1;
    IF EXISTS (SELECT 1 FROM @rows r CROSS APPLY OPENJSON(r.embedding_json) j
        WHERE j.[type]<>2 OR TRY_CONVERT(real,j.[value]) IS NULL)
        THROW 51108,'Embedding elements must be finite float32 JSON numbers.',1;
    IF EXISTS (SELECT 1 FROM @rows r WHERE NOT EXISTS
        (SELECT 1 FROM OPENJSON(r.embedding_json) j WHERE TRY_CONVERT(real,j.[value])<>0))
        THROW 51109,'A zero vector is invalid for cosine distance.',1;
    BEGIN TRY
        BEGIN TRANSACTION;
        IF EXISTS (SELECT 1 FROM @rows r LEFT JOIN pm.RiskCorpus c ON c.risk_id=r.risk_id
            WHERE c.risk_id IS NULL OR c.content_sha256<>CONVERT(binary(32),r.content_hash,2))
            THROW 51110,'Unknown risk ID or stale corpus hash. Re-embed the current canonical text.',1;
        UPDATE e SET content_sha256=CONVERT(binary(32),r.content_hash,2),
            embedding=CAST(r.embedding_json AS vector(1536)),imported_at=SYSUTCDATETIME()
        FROM pm.RiskEmbedding e WITH (UPDLOCK,HOLDLOCK) JOIN @rows r ON r.risk_id=e.risk_id
        WHERE e.model_id=@model COLLATE Latin1_General_100_BIN2;
        INSERT pm.RiskEmbedding(risk_id,model_id,content_sha256,embedding)
        SELECT r.risk_id,@model,CONVERT(binary(32),r.content_hash,2),CAST(r.embedding_json AS vector(1536))
        FROM @rows r WHERE NOT EXISTS (SELECT 1 FROM pm.RiskEmbedding e WITH (UPDLOCK,HOLDLOCK)
            WHERE e.risk_id=r.risk_id AND e.model_id=@model COLLATE Latin1_General_100_BIN2);
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH;
    SELECT COUNT(*) AS imported_records,@model AS model_id FROM @rows;
END;
GO
CREATE OR ALTER PROCEDURE pm.SearchRiskMitigations
    @query_embedding_json nvarchar(max),
    @model_id nvarchar(4000),
    @project_id varchar(20)=NULL,
    @top_k int=5,
    @max_distance float=NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @model_id IS NULL OR LEN(TRIM(@model_id))=0 OR DATALENGTH(@model_id)>256 OR DATALENGTH(@model_id)<>DATALENGTH(TRIM(@model_id))
        THROW 51120,'Supply the exact document embedding model signature.',1;
    IF @top_k IS NULL OR @top_k NOT BETWEEN 1 AND 20 OR @max_distance<0 OR @max_distance>2
        THROW 51121,'top_k must be 1 to 20; cosine max_distance must be NULL or 0 to 2.',1;
    IF @query_embedding_json IS NULL OR ISJSON(@query_embedding_json,ARRAY)<>1
        THROW 51122,'Query embedding must be a JSON array.',1;
    IF (SELECT COUNT(*) FROM OPENJSON(@query_embedding_json))<>1536
        THROW 51123,'Query must have 1536 dimensions.',1;
    IF EXISTS (SELECT 1 FROM OPENJSON(@query_embedding_json) WHERE [type]<>2 OR TRY_CONVERT(real,[value]) IS NULL)
        THROW 51124,'Query elements must be finite float32 JSON numbers.',1;
    IF NOT EXISTS (SELECT 1 FROM OPENJSON(@query_embedding_json) WHERE TRY_CONVERT(real,[value])<>0)
        THROW 51125,'A zero query vector is invalid for cosine distance.',1;
    DECLARE @query_vector vector(1536)=CAST(@query_embedding_json AS vector(1536));
    SELECT TOP (@top_k) r.risk_id,r.project_id,r.project_name,r.description,r.mitigation,
           r.accountable_role,r.severity,r.status_date,d.cosine_distance,
           e.model_id,CONVERT(varchar(64),e.content_sha256,2) AS content_sha256
    FROM pm.RiskEmbedding e
    JOIN pm.RiskCorpus c ON c.risk_id=e.risk_id AND c.content_sha256=e.content_sha256
    JOIN pm.RiskDetail r ON r.risk_id=e.risk_id
    CROSS APPLY (VALUES(VECTOR_DISTANCE('cosine',e.embedding,@query_vector))) d(cosine_distance)
    WHERE e.model_id=@model_id COLLATE Latin1_General_100_BIN2 AND r.is_open=1
      AND (@project_id IS NULL OR r.project_id=@project_id)
      AND (@max_distance IS NULL OR d.cosine_distance<=@max_distance)
    ORDER BY d.cosine_distance,r.risk_id;
    -- A second result set makes incomplete or stale embedding coverage visible.
    SELECT COUNT(*) AS eligible_open_risks,COUNT(e.risk_id) AS current_embedded_risks,
           COUNT(*)-COUNT(e.risk_id) AS missing_or_stale_embeddings,@model_id AS model_id
    FROM pm.RiskDetail r JOIN pm.RiskCorpus c ON c.risk_id=r.risk_id
    LEFT JOIN pm.RiskEmbedding e ON e.risk_id=c.risk_id AND e.content_sha256=c.content_sha256
      AND e.model_id=@model_id COLLATE Latin1_General_100_BIN2
    WHERE r.is_open=1 AND (@project_id IS NULL OR r.project_id=@project_id);
END;
GO
