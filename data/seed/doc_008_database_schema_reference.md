# Acme Database Schema Reference

## Overview

PostgreSQL 16 schema for the AtlasRAG platform with pgvector extension.

## Extensions

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gin;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
```

## Core Tables

### tenants
```sql
CREATE TABLE tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    display_name TEXT NOT NULL,
    tier TEXT NOT NULL DEFAULT 'free',
    status TEXT NOT NULL DEFAULT 'active',
    settings JSONB NOT NULL DEFAULT '{}',
    quotas JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ
);

-- RLS
ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenants
    USING (id = current_setting('app.current_tenant', true));
```

### documents
```sql
CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    source TEXT,
    uri TEXT,
    title TEXT,
    mime TEXT,
    content_hash TEXT NOT NULL,
    version INT NOT NULL DEFAULT 1,
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    acl_principals TEXT[] NOT NULL DEFAULT '{}',
    parser_used TEXT,
    parse_confidence REAL,
    status TEXT NOT NULL DEFAULT 'pending',
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ,

    UNIQUE (tenant_id, content_hash, version)
);

-- Indexes
CREATE INDEX idx_documents_tenant ON documents(tenant_id);
CREATE INDEX idx_documents_hash ON documents(tenant_id, content_hash);
CREATE INDEX idx_documents_status ON documents(tenant_id, status) WHERE is_current;
CREATE INDEX idx_documents_acl ON documents USING GIN (acl_principals);

-- RLS
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
CREATE POLICY doc_tenant_isolation ON documents
    USING (tenant_id = current_setting('app.current_tenant', true));
CREATE POLICY doc_acl_check ON documents
    USING (
        acl_principals = '{}' OR
        acl_principals && string_to_array(current_setting('app.current_principals', true), ',')
    );
```

### chunks
```sql
CREATE TABLE chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id),
    doc_version INT NOT NULL,
    parent_id UUID REFERENCES chunks(id),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    chunk_type TEXT NOT NULL,
    text TEXT NOT NULL,
    section_path TEXT,
    page INT,
    t_start REAL,
    t_end REAL,
    token_count INT,
    metadata JSONB NOT NULL DEFAULT '{}',
    acl_principals TEXT[] NOT NULL DEFAULT '{}',
    embedding VECTOR(384),
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    deleted_at TIMESTAMPTZ,

    -- For parent-child queries
    CONSTRAINT valid_parent CHECK (parent_id IS NULL OR parent_id != id)
);

-- Indexes
CREATE INDEX idx_chunks_tenant ON chunks(tenant_id);
CREATE INDEX idx_chunks_document ON chunks(document_id, doc_version) WHERE is_current;
CREATE INDEX idx_chunks_parent ON chunks(parent_id) WHERE is_current;
CREATE INDEX idx_chunks_acl ON chunks USING GIN (acl_principals);
CREATE INDEX idx_chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);
CREATE INDEX idx_chunks_fts ON chunks USING GIN (to_tsvector('english', text));

-- RLS
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
CREATE POLICY chunk_tenant_isolation ON chunks
    USING (tenant_id = current_setting('app.current_tenant', true));
CREATE POLICY chunk_acl_check ON chunks
    USING (
        acl_principals = '{}' OR
        acl_principals && string_to_array(current_setting('app.current_principals', true), ',')
    );
```

### index_meta
```sql
CREATE TABLE index_meta (
    id INT PRIMARY KEY DEFAULT 1,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    embedding_model_id TEXT NOT NULL,
    dim INT NOT NULL,
    chunker_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (tenant_id)
);

-- RLS
ALTER TABLE index_meta ENABLE ROW LEVEL SECURITY;
CREATE POLICY index_meta_tenant_isolation ON index_meta
    USING (tenant_id = current_setting('app.current_tenant', true));
```

### ingest_jobs
```sql
CREATE TABLE ingest_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id),
    stage TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INT NOT NULL DEFAULT 0,
    error TEXT,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}'
);

-- Indexes
CREATE INDEX idx_ingest_jobs_status ON ingest_jobs(status) WHERE status IN ('pending', 'running');
CREATE INDEX idx_ingest_jobs_document ON ingest_jobs(document_id);
```

### audit_log
```sql
CREATE TABLE audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    actor_user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    severity TEXT NOT NULL DEFAULT 'info',
    details JSONB NOT NULL DEFAULT '{}',
    ip_address INET,
    user_agent TEXT,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes
CREATE INDEX idx_audit_log_tenant ON audit_log(tenant_id, timestamp DESC);
CREATE INDEX idx_audit_log_actor ON audit_log(actor_user_id, timestamp DESC);
CREATE INDEX idx_audit_log_action ON audit_log(action, timestamp DESC);

-- RLS
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
CREATE POLICY audit_log_tenant_isolation ON audit_log
    USING (tenant_id = current_setting('app.current_tenant', true));
```

### cost_ledger
```sql
CREATE TABLE cost_ledger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL,
    trace_id TEXT NOT NULL,
    model_role TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INT NOT NULL,
    output_tokens INT NOT NULL,
    estimated_cost_usd NUMERIC(10, 6) NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes
CREATE INDEX idx_cost_ledger_tenant ON cost_ledger(tenant_id, timestamp DESC);
CREATE INDEX idx_cost_ledger_user ON cost_ledger(tenant_id, user_id, timestamp DESC);
CREATE INDEX idx_cost_ledger_trace ON cost_ledger(trace_id);

-- RLS
ALTER TABLE cost_ledger ENABLE ROW LEVEL SECURITY;
CREATE POLICY cost_ledger_tenant_isolation ON cost_ledger
    USING (tenant_id = current_setting('app.current_tenant', true));
```

## Functions

### Set Tenant Context
```sql
CREATE OR REPLACE FUNCTION set_tenant_context(p_tenant_id TEXT, p_principals TEXT[])
RETURNS VOID AS $$
BEGIN
    PERFORM set_config('app.current_tenant', p_tenant_id, false);
    PERFORM set_config('app.current_principals', array_to_string(p_principals, ','), false);
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
```

### Check Quota
```sql
CREATE OR REPLACE FUNCTION check_quota(p_tenant_id TEXT, p_type TEXT, p_amount INT DEFAULT 1)
RETURNS BOOLEAN AS $$
DECLARE
    v_limit INT;
    v_current INT;
BEGIN
    -- Get limit from tenant quotas
    SELECT quotas->p_type->>'max' INTO v_limit FROM tenants WHERE id = p_tenant_id;
    IF v_limit IS NULL OR v_limit = -1 THEN
        RETURN TRUE;
    END IF;

    -- Get current usage (simplified)
    SELECT COUNT(*) INTO v_current FROM documents WHERE tenant_id = p_tenant_id AND is_current;

    RETURN (v_current + p_amount) <= v_limit;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
```

## Vector Search Queries

### Dense Search with ACL
```sql
SELECT id, document_id, text, embedding <=> $1 AS distance
FROM chunks
WHERE tenant_id = $2
  AND is_current
  AND (acl_principals = '{}' OR acl_principals && $3)
ORDER BY embedding <=> $1
LIMIT $4;
```

### Keyword Search with ACL
```sql
SELECT id, document_id, text, ts_rank_cd(to_tsvector('english', text), plainto_tsquery('english', $1)) AS rank
FROM chunks
WHERE tenant_id = $2
  AND is_current
  AND (acl_principals = '{}' OR acl_principals && $3)
  AND to_tsvector('english', text) @@ plainto_tsquery('english', $1)
ORDER BY rank DESC
LIMIT $4;
```

### Hybrid Search (RRF in application layer)
```sql
-- Dense results
SELECT *, 'dense' AS source FROM (
    SELECT id, document_id, text, embedding <=> $1 AS score
    FROM chunks
    WHERE tenant_id = $2 AND is_current AND (acl_principals = '{}' OR acl_principals && $3)
    ORDER BY embedding <=> $1 LIMIT $4
) d

UNION ALL

-- Keyword results
SELECT *, 'keyword' AS source FROM (
    SELECT id, document_id, text, ts_rank_cd(to_tsvector('english', text), plainto_tsquery('english', $1)) AS score
    FROM chunks
    WHERE tenant_id = $2 AND is_current AND (acl_principals = '{}' OR acl_principals && $3)
      AND to_tsvector('english', text) @@ plainto_tsquery('english', $1)
    ORDER BY score DESC LIMIT $4
) k
ORDER BY source, score;
```
