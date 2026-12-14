-- =============================================================================
-- schema.sql  —  CDS document ingestion + pgvector / BM25 retrieval
-- Target: PostgreSQL 17+ with pgvector and pg_textsearch, the latter in
-- shared_preload_libraries (database/Dockerfile builds such an image)
--
-- Run inside your application database, e.g.:
--   psql -h 127.0.0.1 -U postgres -d cds < schema.sql      (via Cloud SQL Auth Proxy)
--
-- IMPORTANT: set the embedding dimension to match your model BEFORE running.
--   OpenAI text-embedding-3-small (`dimensions`=1024) ...... 1024
--   qwen3-embedding:0.6b (ollama) .......................... 1024
--   text-embedding-004 / many sentence-transformers ........ 768
--   OpenAI text-embedding-3-small .......................... 1536
--   OpenAI text-embedding-3-large .......................... 3072
-- The vector(N) dimension is fixed at column-creation time; changing it later
-- means an ALTER/rebuild. Pick deliberately.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS vector;

-- =============================================================================
-- 1. document  —  small, hot, metadata-only. One row per CDS record.
--    Queried/filtered constantly (by set, date, scan-flag). Keep it lean:
--    NO full text lives here.
-- =============================================================================
CREATE TABLE IF NOT EXISTS document (
    record_id        BIGINT       PRIMARY KEY,          -- CDS record id (e.g. 128661)
    title            TEXT,
    source           TEXT,                              -- where it was harvested from: 'cds' | 'inspire'
    source_set       TEXT,                              -- OAI setSpec, e.g. 'cerncds:atlas-pub'
    pdf_url          TEXT,                              -- CDS 856 $u /files/ URL, or INSPIRE /files/ URL
    pub_date         DATE,                              -- for born-digital vs scan-era filtering
    is_scan          BOOLEAN      NOT NULL DEFAULT FALSE,-- flagged at harvest (SCAN set / old date)

    -- ingestion bookkeeping
    download_status  TEXT         NOT NULL DEFAULT 'pending', -- pending|downloaded|failed
    extract_status   TEXT         NOT NULL DEFAULT 'pending', -- pending|extracted|skipped_no_text|failed
    harvested_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- Migration for databases created before the source column existed. Rows
-- harvested before then all came from CDS.
ALTER TABLE document ADD COLUMN IF NOT EXISTS source TEXT;
UPDATE document SET source = 'cds' WHERE source IS NULL;

-- Filter helpers for hybrid queries (vector search AND set/date predicates)
CREATE INDEX IF NOT EXISTS idx_document_source_set ON document (source_set);
CREATE INDEX IF NOT EXISTS idx_document_pub_date   ON document (pub_date);
CREATE INDEX IF NOT EXISTS idx_document_is_scan    ON document (is_scan);
CREATE INDEX IF NOT EXISTS idx_document_statuses   ON document (download_status, extract_status);

-- =============================================================================
-- 2. document_fulltext  —  the re-chunking checkpoint.
--    Separate table so the big TEXT blobs stay out of the hot document table.
--    1:1 with document. Only read in batch jobs, never in serving queries.
--
--    *** If your projected total text runs to tens of GB, DROP this table and
--    instead store a `fulltext_path` column on `document` pointing at the .txt
--    files on object storage / filesystem. For modest corpora (a few GB), keep
--    it here — transactional and simple. ***
-- =============================================================================
CREATE TABLE IF NOT EXISTS document_fulltext (
    record_id          BIGINT      PRIMARY KEY REFERENCES document(record_id) ON DELETE CASCADE,
    raw_text           TEXT        NOT NULL,           -- post-pdftotext, pre-chunk
    extractor          TEXT        NOT NULL,           -- e.g. 'pdftotext-24.02', 'tesseract-5.x'
    extractor_version  TEXT,                           -- version stamp for selective re-processing
    extracted_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- =============================================================================
-- 3. chunk  —  one row PER CHUNK (not per document). This is what you embed
--    and search. Carries denormalized filter columns so you can do hybrid
--    queries without joining back to document on the hot path.
-- =============================================================================
CREATE TABLE IF NOT EXISTS chunk (
    id           BIGINT       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    record_id    BIGINT       NOT NULL REFERENCES document(record_id) ON DELETE CASCADE,
    chunk_index  INTEGER      NOT NULL,                -- position within the document (0,1,2,...)
    text         TEXT         NOT NULL,                -- the chunk that was embedded
    token_count  INTEGER,                              -- handy for budgeting / debugging

    -- denormalized from document for cheap hybrid filtering at query time
    source_set   TEXT,
    pub_date     DATE,

    embedding        vector(1024) NOT NULL,            -- text-embedding-3-small @ 1024 dims
    embedding_model  TEXT         NOT NULL,            -- model that produced `embedding`
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),

    UNIQUE (record_id, chunk_index)                    -- idempotent re-runs / upserts
);

-- Migration for databases created before the embedding_model column existed.
-- Chunks embedded before then all came from the local ollama model.
ALTER TABLE chunk ADD COLUMN IF NOT EXISTS embedding_model TEXT;
UPDATE chunk SET embedding_model = 'qwen3-embedding:0.6b' WHERE embedding_model IS NULL;
ALTER TABLE chunk ALTER COLUMN embedding_model SET NOT NULL;

CREATE INDEX IF NOT EXISTS idx_chunk_record_id  ON chunk (record_id);
CREATE INDEX IF NOT EXISTS idx_chunk_source_set ON chunk (source_set);
CREATE INDEX IF NOT EXISTS idx_chunk_pub_date   ON chunk (pub_date);
CREATE INDEX IF NOT EXISTS idx_chunk_embedding_model ON chunk (embedding_model);

-- BM25 over chunk text, for the bm25 retriever (app/retrievers/strategies/bm25.py)
CREATE EXTENSION IF NOT EXISTS pg_textsearch;
CREATE INDEX IF NOT EXISTS idx_chunk_text_bm25 ON chunk USING bm25 (text) WITH (text_config = 'english');
