-- <@> returns the negated BM25 score (lower ranks first), so flip its sign for `score`.
-- The index is named explicitly: pg_textsearch can't always infer it for dynamic query text.
-- Chunks starting "Available on the CERN CDS information server" are CDS title pages: short and
-- almost all keywords, so BM25 overrates them. They're skipped by every retriever.
-- (%% is how psycopg2 writes a literal percent sign.)
WITH top_chunks AS (
    SELECT id, record_id, text,
           text <@> to_bm25query(%(query)s, 'idx_chunk_text_bm25') AS distance
    FROM chunk
    WHERE text NOT LIKE 'Available on the CERN CDS information server%%'
    ORDER BY distance
    LIMIT %(k)s
)
SELECT top_chunks.id, top_chunks.record_id, top_chunks.text, d.title, -top_chunks.distance AS score
FROM top_chunks
INNER JOIN document AS d ON d.record_id = top_chunks.record_id
ORDER BY top_chunks.distance
