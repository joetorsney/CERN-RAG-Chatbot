INSERT INTO chunk (record_id, chunk_index, text, source_set, pub_date, embedding, embedding_model)
VALUES (%s, %s, %s, %s, %s, %s::vector, %s)
ON CONFLICT (record_id, chunk_index) DO UPDATE SET
    text = EXCLUDED.text,
    embedding = EXCLUDED.embedding,
    embedding_model = EXCLUDED.embedding_model
