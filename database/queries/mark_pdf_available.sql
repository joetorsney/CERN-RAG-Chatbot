UPDATE document
SET download_status = 'pending', extract_status = 'pending', updated_at = now()
WHERE record_id = %s AND extract_status <> 'extracted'
