#!/bin/bash
URL="https://cds.cern.ch/oai2d"
SET="cerncds%3Acms-pas"
OUTPUT="cms-pas-all.xml"
PAGE=1

# First request
response=$(curl -s "$URL?verb=ListRecords&set=$SET&metadataPrefix=oai_dc")
echo "$response" > "$OUTPUT"

while true; do
  token=$(echo "$response" | xmllint --xpath "string(//*[local-name()='resumptionToken'])" - 2>/dev/null)
  
  # Check if token element exists AND has a non-empty value
  has_token=$(echo "$response" | xmllint --xpath "count(//*[local-name()='resumptionToken'][string-length(.) > 0])" - 2>/dev/null)
  [ "$has_token" = "0" ] && break

  echo "Fetching page $((++PAGE))... (token: $token)"
  encoded_token=$(python3 -c "import urllib.parse; print(urllib.parse.quote('$token'))")
  response=$(curl -s "$URL?verb=ListRecords&resumptionToken=$encoded_token")
  echo "$response" | xmllint --format - >> "$OUTPUT"
  sleep 1
done

echo "Done. Output in $OUTPUT"