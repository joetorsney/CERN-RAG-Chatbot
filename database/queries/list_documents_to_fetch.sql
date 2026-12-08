SELECT record_id, title, pdf_url
FROM document
WHERE pdf_url IS NOT NULL AND extract_status <> 'extracted'
ORDER BY pub_date DESC NULLS LAST, record_id DESC
