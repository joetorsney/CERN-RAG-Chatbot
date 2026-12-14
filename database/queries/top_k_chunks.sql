-- Chunks starting "Available on the CERN CDS information server" are CDS title pages: short and
-- almost all keywords, so BM25 overrates them. They're skipped by every retriever.
-- (%% is how psycopg2 writes a literal percent sign.)
WITH top_chunks AS (
    SELECT id, record_id, text, embedding <=> %(embedding)s::vector AS distance
    FROM chunk
    WHERE embedding_model = %(embedding_model)s
      AND text NOT LIKE 'Available on the CERN CDS information server%%'
    ORDER BY distance
    LIMIT %(k)s
)
SELECT top_chunks.id, top_chunks.record_id, top_chunks.text, d.title, 1 - top_chunks.distance AS score
FROM top_chunks
INNER JOIN document AS d ON d.record_id = top_chunks.record_id
ORDER BY top_chunks.distance
