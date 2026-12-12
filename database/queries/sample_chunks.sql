-- One pseudo-random chunk per document, documents in pseudo-random order. Hashing with a
-- seed rather than using random() makes the sample repeatable for the same chunk table.
WITH one_per_document AS (
    SELECT DISTINCT ON (record_id) id, record_id, text
    FROM chunk
    WHERE embedding_model = %(embedding_model)s
    ORDER BY record_id, md5(%(seed)s || ':' || id)
)
SELECT id, record_id, text
FROM one_per_document
ORDER BY md5(%(seed)s || ':' || record_id)
