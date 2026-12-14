SELECT c.id, d.title, c.text
FROM chunk AS c
INNER JOIN document AS d ON d.record_id = c.record_id
WHERE c.id = ANY(%(chunk_ids)s)
