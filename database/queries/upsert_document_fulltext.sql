INSERT INTO document_fulltext (record_id, raw_text, extractor)
VALUES (%s, %s, %s)
ON CONFLICT (record_id) DO UPDATE SET
    raw_text = EXCLUDED.raw_text,
    extracted_at = now()
