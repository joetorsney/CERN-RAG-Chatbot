#!/usr/bin/env python3
"""Harvest documents into the documents table from the INSPIRE literature API.

CDS puts a bot check in front of its file downloads, but INSPIRE serves the
same PDFs without one. Records are keyed by their CDS record id (INSPIRE
lists it under external_system_identifiers), so a record harvested from both
sources is one row. A CDS row that hasn't been ingested yet is switched to the
INSPIRE PDF link and queued for download again. No PDFs are downloaded here.
"""

import argparse
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from database.connect import get_connection  # noqa: E402
from database.query import run_query  # noqa: E402

API_URL = "https://inspirehep.net/api/literature"
FIELDS = [
    "control_number",
    "titles",
    "report_numbers",
    "documents",
    "external_system_identifiers",
    "preprint_date",
    "earliest_date",
]
# The INSPIRE API allows at most 1000 records per page
MAX_PAGE_SIZE = 1000


def fetch_json(url):
    req = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": "cern-rag-harvester"}
    )
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def parse_date(raw):
    if not raw:
        return None
    raw = raw.strip()
    for fmt, length in [("%Y-%m-%d", 10), ("%Y-%m", 7), ("%Y", 4)]:
        try:
            return datetime.strptime(raw[:length], fmt).date()
        except ValueError:
            continue
    return None


def cds_record_id(metadata):
    for ident in metadata.get("external_system_identifiers", []):
        if ident.get("schema") == "CDS":
            try:
                return int(ident["value"])
            except (KeyError, ValueError, TypeError):
                continue
    return None


def main_pdf_url(metadata):
    """Pick the paper's PDF out of the attached files, which include figures."""
    pdfs = [
        doc
        for doc in metadata.get("documents", [])
        if doc.get("url") and doc.get("filename", "").lower().endswith(".pdf")
    ]
    for doc in pdfs:
        if doc.get("description") == "Fulltext in PDF":
            return doc["url"]
    for doc in pdfs:
        if doc["filename"].lower().endswith("-pas.pdf"):
            return doc["url"]
    for doc in pdfs:
        if not doc["filename"].lower().startswith("figure"):
            return doc["url"]
    return None


def extract_record(hit, source_set):
    """Return a document row for an INSPIRE hit, or (None, reason) if it is skipped."""
    metadata = hit.get("metadata", {})

    record_id = cds_record_id(metadata)
    if record_id is None:
        return None, "no CDS id"

    pdf_url = main_pdf_url(metadata)
    if not pdf_url:
        return None, "no PDF"

    titles = metadata.get("titles", [])
    title = " ".join(titles[0]["title"].split()) if titles and titles[0].get("title") else None

    pub_date = parse_date(metadata.get("preprint_date")) or parse_date(
        metadata.get("earliest_date")
    )

    return {
        "record_id": record_id,
        "title": title,
        "source_set": source_set,
        "pdf_url": pdf_url,
        "pub_date": pub_date,
        "is_scan": pub_date is not None and pub_date.year < 1995,
    }, None


def main():
    parser = argparse.ArgumentParser(
        description="Harvest INSPIRE records into the documents table (no PDF download)"
    )
    parser.add_argument(
        "--query",
        default="r CMS-PAS*",
        metavar="Q",
        help="INSPIRE search query (default: report numbers starting CMS-PAS)",
    )
    parser.add_argument(
        "--source-set",
        default="cerncds:cms-pas",
        metavar="SET",
        help="source_set to give new records (default matches the CDS harvest)",
    )
    parser.add_argument(
        "--page-size", type=int, default=MAX_PAGE_SIZE, metavar="N", help="Records per API page"
    )
    parser.add_argument(
        "--limit", type=int, default=None, metavar="N", help="Stop after adding/updating N records"
    )
    args = parser.parse_args()
    args.page_size = max(1, min(args.page_size, MAX_PAGE_SIZE))

    conn = get_connection()
    conn.autocommit = False

    inserted = updated = unchanged = 0
    skipped = {}
    page = 1

    url = f"{API_URL}?" + urllib.parse.urlencode(
        {"q": args.query, "size": args.page_size, "page": 1, "fields": ",".join(FIELDS)}
    )

    print(f"Harvesting INSPIRE query '{args.query}'...")
    try:
        while url:
            data = fetch_json(url)
            total = data["hits"]["total"]
            print(f"\nPage {page}/{max(1, math.ceil(total / args.page_size))} ({total} records)")

            for hit in data["hits"]["hits"]:
                if args.limit is not None and inserted + updated >= args.limit:
                    break

                rec, reason = extract_record(hit, args.source_set)
                if rec is None:
                    skipped[reason] = skipped.get(reason, 0) + 1
                    continue

                rows = run_query(conn, "upsert_inspire_document", rec)
                if not rows:
                    unchanged += 1
                    continue
                if rows[0][0]:
                    inserted += 1
                    action = "added"
                else:
                    updated += 1
                    action = "switched to INSPIRE"
                print(f"  {rec['record_id']} {action} — {rec['title'] or '(no title)'}")

            conn.commit()

            if args.limit is not None and inserted + updated >= args.limit:
                break

            url = data.get("links", {}).get("next")
            page += 1
            if url:
                time.sleep(1)  # INSPIRE rate-limits clients
    finally:
        conn.close()

    skipped_str = ", ".join(f"{n} {reason}" for reason, n in skipped.items()) or "none"
    print(
        f"\nDone. Added: {inserted}, switched to INSPIRE: {updated}, "
        f"unchanged: {unchanged}, skipped: {skipped_str}"
    )


if __name__ == "__main__":
    main()
