#!/usr/bin/env python3
import argparse
import math
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from database.connect import get_connection  # noqa: E402
from database.query import run_query  # noqa: E402

OAI_URL = "https://cds.cern.ch/oai2d"
OAI_NS = "http://www.openarchives.org/OAI/2.0/"
MARC_NS = "http://www.loc.gov/MARC21/slim"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "curl/7.88.1"})
    with urllib.request.urlopen(req) as r:
        return r.read()


def subfield(datafield, code):
    el = datafield.find(f"{{{MARC_NS}}}subfield[@code='{code}']")
    return el.text.strip() if el is not None and el.text else None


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


def extract_records(xml_bytes, oai_set):
    root = ET.fromstring(xml_bytes)
    records = []
    for rec in root.findall(f".//{{{OAI_NS}}}record"):
        header = rec.find(f"{{{OAI_NS}}}header")
        if header is not None and header.get("status") == "deleted":
            continue

        marc = rec.find(f".//{{{MARC_NS}}}record")
        if marc is None:
            continue

        cf = marc.find(f"{{{MARC_NS}}}controlfield[@tag='001']")
        if cf is None:
            continue
        try:
            record_id = int(cf.text)
        except (ValueError, TypeError):
            continue

        title = None
        df245 = marc.find(f"{{{MARC_NS}}}datafield[@tag='245']")
        if df245 is not None:
            title = subfield(df245, "a")
            if title:
                title = title.rstrip(" /:")

        pdf_url = None
        for df856 in marc.findall(f"{{{MARC_NS}}}datafield[@tag='856']"):
            if subfield(df856, "y") == "Fulltext in PDF":
                pdf_url = subfield(df856, "u")
                break

        if not pdf_url:
            continue

        pub_date = None
        for tag in ("269", "260"):
            df = marc.find(f"{{{MARC_NS}}}datafield[@tag='{tag}']")
            if df is not None:
                pub_date = parse_date(subfield(df, "c"))
                if pub_date:
                    break

        is_scan = "scan" in oai_set.lower() or (pub_date is not None and pub_date.year < 1995)

        records.append(
            {
                "record_id": record_id,
                "title": title,
                "source": "cds",
                "source_set": oai_set,
                "pdf_url": pdf_url,
                "pub_date": pub_date,
                "is_scan": is_scan,
            }
        )

    return records


def get_resumption_info(xml_bytes):
    root = ET.fromstring(xml_bytes)
    elem = root.find(f".//{{{OAI_NS}}}resumptionToken")
    if elem is None or not elem.text:
        return None, None, None
    return elem.text, int(elem.get("cursor", 0)), int(elem.get("completeListSize", 0))


def main():
    parser = argparse.ArgumentParser(
        description="Harvest CDS records into the documents table (no PDF download)"
    )
    parser.add_argument(
        "--set", default="cerncds:cms-pas", metavar="SETSPEC", help="OAI setSpec to harvest"
    )
    parser.add_argument(
        "--limit", type=int, default=None, metavar="N", help="Stop after inserting N records"
    )
    args = parser.parse_args()

    conn = get_connection()
    conn.autocommit = False

    inserted = 0
    no_pdf = 0
    page = 1
    page_duration = 0

    first_url = (
        f"{OAI_URL}?verb=ListRecords"
        f"&set={urllib.parse.quote(args.set)}"
        f"&metadataPrefix=marcxml"
    )

    print(f"Harvesting set '{args.set}'...")
    print("Fetching page 1...")
    t0 = time.monotonic()
    response = fetch(first_url)
    page_duration = time.monotonic() - t0

    try:
        while True:
            records = extract_records(response, args.set)
            for rec in records:
                if args.limit is not None and inserted >= args.limit:
                    break

                run_query(conn, "add_document", rec)
                inserted += 1
                print(f"  {rec['record_id']} — {rec['title'] or '(no title)'}")

            conn.commit()

            if args.limit is not None and inserted >= args.limit:
                break

            token, cursor, total = get_resumption_info(response)
            if not token:
                break

            page += 1
            if total and cursor:
                page_size = cursor // (page - 1)
                pages_total = math.ceil(total / page_size)
                pages_remaining = pages_total - (page - 1)
                eta_s = pages_remaining * (page_duration + 1)
                eta_str = f"{int(eta_s // 60)}m{int(eta_s % 60)}s"
                print(
                    f"\nFetching page {page}/{pages_total}... "
                    f"(records {cursor}/{total}, ETA {eta_str})"
                )
            else:
                print(f"\nFetching page {page}...")

            next_url = f"{OAI_URL}?verb=ListRecords&resumptionToken={urllib.parse.quote(token)}"
            t0 = time.monotonic()
            response = fetch(next_url)
            page_duration = time.monotonic() - t0
            time.sleep(1)
    finally:
        conn.close()

    print(f"\nDone. Inserted/updated: {inserted}, skipped (no PDF): {no_pdf}")


if __name__ == "__main__":
    main()
