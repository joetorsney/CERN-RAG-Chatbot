-- Add a document harvested from INSPIRE. If CDS already gave us the record,
-- switch it to the INSPIRE PDF link (CDS's links are behind a bot check) and
-- queue it for download again, unless it has already been ingested.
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
    'inspire',
    %(source_set)s,
    %(pdf_url)s,
    %(pub_date)s,
    %(is_scan)s
)
ON CONFLICT (record_id) DO UPDATE SET
    source          = 'inspire',
    pdf_url         = EXCLUDED.pdf_url,
    title           = COALESCE(document.title, EXCLUDED.title),
    source_set      = COALESCE(document.source_set, EXCLUDED.source_set),
    pub_date        = COALESCE(document.pub_date, EXCLUDED.pub_date),
    download_status = 'pending',
    extract_status  = 'pending',
    updated_at      = now()
WHERE document.extract_status <> 'extracted'
  AND document.download_status <> 'in_progress'
  AND document.pdf_url IS DISTINCT FROM EXCLUDED.pdf_url
RETURNING (xmax = 0) AS inserted
