-- Reciprocal Rank Fusion of vector (cosine) and BM25 rankings: each chunk scores
-- sum(1 / (rrf_k + rank)) over the lists it appears in, ranks starting at 1.
-- Each side takes its own top %(candidates)s; the inner ORDER BY ... LIMIT keeps each on its
-- index, and ROW_NUMBER is applied to that already-limited set.
-- The sparse side isn't filtered by embedding_model (as in bm25_chunks.sql): a filter there
-- would defeat the BM25 index's ordered scan.
-- Chunks starting "Available on the CERN CDS information server" are CDS title pages: short and
-- almost all keywords, so BM25 overrates them. They're skipped by every retriever.
-- (%% is how psycopg2 writes a literal percent sign.)
WITH dense AS (
    SELECT id, ROW_NUMBER() OVER (ORDER BY distance) AS rank
    FROM (
        SELECT id, embedding <=> %(embedding)s::vector AS distance
        FROM chunk
        WHERE embedding_model = %(embedding_model)s
          AND text NOT LIKE 'Available on the CERN CDS information server%%'
        ORDER BY distance
        LIMIT %(candidates)s
    ) AS d
),
sparse AS (
    SELECT id, ROW_NUMBER() OVER (ORDER BY distance) AS rank
    FROM (
        SELECT id, text <@> to_bm25query(%(query)s, 'idx_chunk_text_bm25') AS distance
        FROM chunk
        WHERE text NOT LIKE 'Available on the CERN CDS information server%%'
        ORDER BY distance
        LIMIT %(candidates)s
    ) AS s
),
fused AS (
    SELECT COALESCE(dense.id, sparse.id) AS id,
           COALESCE(1.0 / (%(rrf_k)s + dense.rank), 0)
         + COALESCE(1.0 / (%(rrf_k)s + sparse.rank), 0) AS score
    FROM dense
    FULL OUTER JOIN sparse ON sparse.id = dense.id
    ORDER BY score DESC
    LIMIT %(k)s
)
SELECT c.id, c.record_id, c.text, d.title, fused.score::float8 AS score
FROM fused
INNER JOIN chunk AS c ON c.id = fused.id
INNER JOIN document AS d ON d.record_id = c.record_id
ORDER BY fused.score DESC
