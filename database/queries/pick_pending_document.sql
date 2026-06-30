UPDATE document
SET download_status = 'in_progress', updated_at = now()
WHERE record_id = (
    SELECT record_id FROM document
    WHERE download_status = 'pending' AND extract_status = 'pending'
    ORDER BY record_id
    LIMIT 1
    FOR UPDATE SKIP LOCKED
)
RETURNING record_id, title, pdf_url
