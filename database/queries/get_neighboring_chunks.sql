-- The chunks around one chunk of a paper, in reading order. The chunk itself is included, at
-- position 0, so that no rows at all means there is no chunk with that id.
SELECT n.id, n.record_id, d.title, n.text, n.chunk_index - target.chunk_index AS position
FROM chunk AS target
INNER JOIN chunk AS n
    ON n.record_id = target.record_id
   AND n.chunk_index BETWEEN target.chunk_index - %(before)s AND target.chunk_index + %(after)s
INNER JOIN document AS d ON d.record_id = n.record_id
WHERE target.id = %(chunk_id)s
ORDER BY n.chunk_index
