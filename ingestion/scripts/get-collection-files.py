#!/usr/bin/env python3
import argparse
import math
import os
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

OAI_URL = "https://cds.cern.ch/oai2d"
OAI_SET = "cerncds:cms-pas"
OAI_NS = "http://www.openarchives.org/OAI/2.0/"
MARC_NS = "http://www.loc.gov/MARC21/slim"
DEFAULT_OUTPUT_DIR = "data/pdfs"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "curl/7.88.1"})
    with urllib.request.urlopen(req) as r:
        return r.read()


def subfield(datafield, code):
    el = datafield.find(f"{{{MARC_NS}}}subfield[@code='{code}']")
    return el.text if el is not None else None


def extract_records(xml_bytes):
    root = ET.fromstring(xml_bytes)
    records = []
    for rec in root.findall(f".//{{{OAI_NS}}}record"):
        marc = rec.find(f".//{{{MARC_NS}}}record")
        if marc is None:
            continue

        record_id = None
        cf = marc.find(f"{{{MARC_NS}}}controlfield[@tag='001']")
        if cf is not None:
            record_id = cf.text

        report_num = None
        df037 = marc.find(f"{{{MARC_NS}}}datafield[@tag='037']")
        if df037 is not None:
            report_num = subfield(df037, "a")

        pdf_url = None
        for df856 in marc.findall(f"{{{MARC_NS}}}datafield[@tag='856']"):
            if subfield(df856, "y") == "Fulltext in PDF":
                pdf_url = subfield(df856, "u")
                break

        if pdf_url:
            records.append((record_id, report_num, pdf_url))

    return records


def get_resumption_info(xml_bytes):
    root = ET.fromstring(xml_bytes)
    elem = root.find(f".//{{{OAI_NS}}}resumptionToken")
    if elem is None or not elem.text:
        return None, None, None
    return elem.text, int(elem.get("cursor", 0)), int(elem.get("completeListSize", 0))


def main():
    parser = argparse.ArgumentParser(description="Download CMS PAS PDFs via OAI marcxml")
    parser.add_argument(
        "--limit", type=int, default=None, metavar="N", help="Stop after downloading N PDFs"
    )
    parser.add_argument(
        "--output-dir", default=DEFAULT_OUTPUT_DIR, help="Output directory (default: pdfs/)"
    )
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    downloaded = 0
    skipped = 0
    no_pdf = 0
    page = 1
    page_duration = 0

    first_url = (
        f"{OAI_URL}?verb=ListRecords"
        f"&set={urllib.parse.quote(OAI_SET)}"
        f"&metadataPrefix=marcxml"
    )

    print("Fetching page 1...")
    t0 = time.monotonic()
    response = fetch(first_url)
    page_duration = time.monotonic() - t0

    while True:
        print(f"Extracting records for page {page}")
        records = extract_records(response)
        for record_id, report_num, pdf_url in records:
            if args.limit and downloaded + skipped >= args.limit:
                break

            label = report_num or record_id
            dest = os.path.join(args.output_dir, f"{label}.pdf")

            if os.path.exists(dest):
                print(f"  {label} — already exists, skipping")
                skipped += 1
                continue

            print(f"  {label} — downloading...", end=" ", flush=True)
            try:
                data = fetch(pdf_url)
                with open(dest, "wb") as f:
                    f.write(data)
                print(f"done ({len(data) // 1024} KB)")
                downloaded += 1
            except Exception as e:
                print(f"error: {e}")
                no_pdf += 1

            time.sleep(0.3)

        if args.limit and downloaded + skipped >= args.limit:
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

    print(f"\nDone. Downloaded: {downloaded}, skipped: {skipped}, no PDF: {no_pdf}")


if __name__ == "__main__":
    main()
