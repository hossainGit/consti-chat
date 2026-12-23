-- Every ingested file (the Constitution, uploaded PDFs, ...) gets one row.
-- Its chunks live in the vector table (chunks_<provider>_<dim>) and point
-- back here through their document_id metadata column.
CREATE TABLE IF NOT EXISTS documents (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title       TEXT NOT NULL,
    source      TEXT NOT NULL UNIQUE,          -- file path, e.g. data/raw/constitution_en.html
    status      TEXT NOT NULL DEFAULT 'pending', -- pending | processing | ready | failed
    chunk_count INTEGER NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
