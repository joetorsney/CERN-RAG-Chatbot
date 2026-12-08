INSERT INTO document (
    record_id,
    title,
    source,
    source_set,
    pdf_url,
    pub_date,
    is_scan
) VALUES (
    %(record_id)s,
    %(title)s,
    %(source)s,
    %(source_set)s,
    %(pdf_url)s,
    %(pub_date)s,
    %(is_scan)s
)
ON CONFLICT (record_id) DO NOTHING