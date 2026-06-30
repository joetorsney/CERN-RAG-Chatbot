INSERT INTO chunk (record_id, chunk_index, text, source_set, pub_date, embedding)
VALUES (%s, %s, %s, %s, %s, %s::vector)
ON CONFLICT (record_id, chunk_index) DO UPDATE SET
    text = EXCLUDED.text,
    embedding = EXCLUDED.embedding
