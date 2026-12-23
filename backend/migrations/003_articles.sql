-- The full, unsplit text of each Constitution article.
-- Chunks (in the vector table) are for search; this table is what
-- GET /articles/{article_no} shows in the citation side panel, so a long
-- article never appears with the repeated overlap text of its chunks.
CREATE TABLE IF NOT EXISTS articles (
    document_id     UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    article_no      TEXT NOT NULL,                 -- "27", "2A", "Preamble", ...
    part            TEXT,                          -- "PART III - FUNDAMENTAL RIGHTS"
    article_title   TEXT,                          -- marginal heading
    body            TEXT NOT NULL,
    amendment_notes JSONB NOT NULL DEFAULT '[]'::jsonb,
    position        INTEGER NOT NULL,              -- order inside the Constitution
    PRIMARY KEY (document_id, article_no)
);
