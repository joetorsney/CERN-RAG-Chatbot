import re
 
# A header is either:
#   "3 Trigger Efficiency"   (number + Capitalized title)
#   "4.1 Sample Composition" (subsection)
#   "Abstract" / "References" (unnumbered)
#   "A PDF Shape Parameters" (appendix: single letter + Capitalized title)
HEADER_RE = re.compile(
    r"""^\s*(?:
          (?P<num>\d{1,2}(?:\.\d+)?)\s+(?P<title>[A-Z][^\n]*)   # numbered (max 2-digit section)
        | (?P<special>Abstract|References|Acknowledgements|Appendix)
        | (?P<app>[A-Z])\s+(?P<apptitle>[A-Z][^\n]*)             # appendix "A Title"
      )\s*$""",
    re.VERBOSE,
)
 
_REJECTIONS = [
    lambda m, t: bool(t) and t[-1].isdigit(),          # running header ending in page number
    lambda m, t: bool(m.group("num")) and m.group("num").startswith("0"),  # axis label "0.35 QCD..."
    lambda m, t: "." in t,                             # sentence fragment "3 GeV. The trigger..."
    lambda m, t: any(c in t for c in "/<>"),           # physics operators "GeV/c", "ET < 100"
    lambda m, t: "," in t,                             # formula "Eℓ(1 − cos ∆φ), (1)"
    lambda m, t: len(t) < 4,                           # p_T axis label extracted as "T"
    lambda m, t: t.isupper(),                          # ALL-CAPS table cell "NTOTAL NTOTAL"
]

def is_header(line):
    m = HEADER_RE.match(line.strip())
    if not m:
        return None
    title_part = (m.group("title") or m.group("apptitle") or m.group("special") or "").strip()
    if any(reject(m, title_part) for reject in _REJECTIONS):
        return None
    if m.group("num"):
        return f"{m.group('num')} {title_part}"
    return title_part

def split_sections(text):
    lines = text.splitlines()
    sections, current_title, buf = [], "PREAMBLE", []
    for line in lines:
        h = is_header(line)
        if h:
            sections.append((current_title, "\n".join(buf).strip()))
            current_title, buf = h, []
        else:
            buf.append(line)
    sections.append((current_title, "\n".join(buf).strip()))
    return [(t, b) for t, b in sections if (b or t != "PREAMBLE")]
