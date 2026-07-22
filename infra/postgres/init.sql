-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS documents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_name       TEXT NOT NULL,
    storage_path    TEXT NOT NULL,
    source_language TEXT NOT NULL DEFAULT 'en',
    target_language TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'uploaded',
    created_by      UUID NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS segments (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id     UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    segment_index   INT NOT NULL,
    segment_type    TEXT NOT NULL,
    source_text     TEXT NOT NULL,
    placeholders    JSONB DEFAULT '[]'::jsonb,
    position_meta   JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS translations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    segment_id      UUID NOT NULL REFERENCES segments(id) ON DELETE CASCADE,
    target_language TEXT NOT NULL,
    target_text     TEXT NOT NULL,
    source          TEXT NOT NULL,
    confidence      NUMERIC,
    match_score     NUMERIC,
    review_status   TEXT NOT NULL DEFAULT 'pending',
    reviewed_by     UUID,
    reviewed_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS translation_memory_pairs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_text     TEXT NOT NULL,
    target_text     TEXT NOT NULL,
    language        TEXT NOT NULL,
    domain          TEXT NOT NULL DEFAULT 'lease_deed',
    qdrant_point_id UUID NOT NULL,
    approved        BOOLEAN NOT NULL DEFAULT true,
    created_from    UUID REFERENCES translations(id),
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS glossary (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    term_source     TEXT NOT NULL,
    term_target     TEXT NOT NULL,
    language        TEXT NOT NULL,
    domain          TEXT NOT NULL DEFAULT 'legal',
    notes           TEXT,
    created_at      TIMESTAMPTZ DEFAULT now(),
    UNIQUE(term_source, language, domain)
);

CREATE TABLE IF NOT EXISTS segment_edits (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    translation_id  UUID NOT NULL REFERENCES translations(id) ON DELETE CASCADE,
    original_text   TEXT NOT NULL,
    edited_text     TEXT NOT NULL,
    edit_type       TEXT NOT NULL,
    edited_by       UUID NOT NULL,
    reason          TEXT,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS jobs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id     UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    stage           TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'queued',
    error_log       TEXT,
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_segments_document_id ON segments(document_id);
CREATE INDEX IF NOT EXISTS idx_translations_segment_id ON translations(segment_id);
CREATE INDEX IF NOT EXISTS idx_translations_review_status ON translations(review_status);
CREATE INDEX IF NOT EXISTS idx_tm_language ON translation_memory_pairs(language);
CREATE INDEX IF NOT EXISTS idx_glossary_language ON glossary(language);
CREATE INDEX IF NOT EXISTS idx_jobs_document_id ON jobs(document_id);

-- Full-text search index for BM25-style keyword matching on translation memory
ALTER TABLE translation_memory_pairs ADD COLUMN IF NOT EXISTS source_tsv tsvector
    GENERATED ALWAYS AS (to_tsvector('simple', source_text)) STORED;
CREATE INDEX IF NOT EXISTS idx_tm_source_tsv ON translation_memory_pairs USING GIN (source_tsv);
