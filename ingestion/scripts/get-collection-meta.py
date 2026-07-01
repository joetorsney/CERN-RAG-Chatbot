#!/usr/bin/env python3

"""
Grabs all of the paginated XML data describing all records in the collection.
"""

import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import time
import math

URL = "https://cds.cern.ch/oai2d"
SET = "cerncds:cms-pas"
OUTPUT = "cms-pas-all.xml"
OAI_NS = "http://www.openarchives.org/OAI/2.0/"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "curl/7.88.1"})
    with urllib.request.urlopen(req) as r:
        return r.read().decode("utf-8")


def get_resumption_info(xml_text):
    root = ET.fromstring(xml_text)
    elem = root.find(f".//{{{OAI_NS}}}resumptionToken")
    if elem is None or not elem.text:
        return None, None, None
    token = elem.text
    cursor = int(elem.get("cursor", 0))
    total = int(elem.get("completeListSize", 0))
    return token, cursor, total


first_url = f"{URL}?verb=ListRecords&set={urllib.parse.quote(SET)}&metadataPrefix=oai_dc"
print("Fetching page 1...")
t0 = time.monotonic()
response = fetch(first_url)
page_duration = time.monotonic() - t0

with open(OUTPUT, "w") as f:
    f.write(response)

page = 1
while True:
    token, cursor, total = get_resumption_info(response)
    if not token:
        break

    page += 1
    pages_done = page - 1
    pages_total = math.ceil(total / cursor * pages_done) if cursor else "?"

    if total and cursor:
        page_size = cursor // pages_done if pages_done else cursor
        pages_total = math.ceil(total / page_size)
        pages_remaining = pages_total - pages_done
        eta_s = pages_remaining * (page_duration + 1)
        eta_str = f"{int(eta_s // 60)}m{int(eta_s % 60)}s"
        print(
            f"Fetching page {page}/{pages_total}... " f"(records {cursor}/{total}, ETA {eta_str})"
        )
    else:
        print(f"Fetching page {page}...")

    next_url = f"{URL}?verb=ListRecords&resumptionToken={urllib.parse.quote(token)}"
    t0 = time.monotonic()
    response = fetch(next_url)
    page_duration = time.monotonic() - t0

    with open(OUTPUT, "a") as f:
        f.write(response)

    time.sleep(1)

print(f"Done. Output in {OUTPUT}")
