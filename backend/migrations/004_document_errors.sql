-- Why a document could not be ingested, in words the documents page can show
-- (for example a scanned PDF with no text in it). NULL when ingestion worked.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS error TEXT;
