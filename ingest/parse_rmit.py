#!/usr/bin/env python3
"""
parse_rmit.py — Extract RMiT clause 10 & 11 paragraphs into structured rows.

Reads the BNM "Risk Management in Technology" PDF and splits Part B clauses
10 (Technology Operations Management) and 11 (Cybersecurity Management) into
one record per paragraph marker (e.g. "S 10.55", "G 11.7").

Output: regulation.json  ->  [{para_id, clause, section, para_text, page_no}, ...]
This file is consumed by ../load/load_to_snowflake.py to fill the REGULATION table.

Usage:
    python parse_rmit.py --pdf ~/Downloads/rmit.pdf --out regulation.json
"""

import argparse
import json
import re
import sys

try:
    import pdfplumber
except ImportError:
    sys.exit("Missing dependency: pip install pdfplumber")

# Paragraph marker: "S 10.1" ... "S 10.57", "G 11.7" — clause 10 or 11 only.
PARA_RE = re.compile(r"\b([SG])\s+(1[01])\.(\d{1,2})\b")

# Section sub-headings that appear in the PDF, mapped to a clean label.
# We assign each paragraph the closest preceding heading.
SECTION_HEADINGS = {
    "technology project management": "Technology Project Management",
    "system development and acquisition": "System Development & Acquisition",
    "cryptography": "Cryptography",
    "data loss prevention": "Data Loss Prevention",
    "data centre resilience": "Data Centre Resilience",
    "network resilience": "Network Resilience",
    "third party service provider": "Third Party Service Providers",
    "cloud services": "Cloud Services",
    "access control": "Access Control",
    "patch and end-of-life": "Patch & End-of-Life Management",
    "security of digital services": "Security of Digital Services",
    "cyber risk management": "Cyber Risk Management",
    "cybersecurity operations": "Cybersecurity Operations",
    "cyber response and recovery": "Cyber Response and Recovery",
    "distributed denial of service": "DDoS Protection",
    "data in motion": "Data in Motion",
}

CLAUSE_DEFAULT_SECTION = {
    "10": "Technology Operations Management",
    "11": "Cybersecurity Management",
}


def extract_pages(pdf_path):
    """Return list of (page_no, text) and the concatenated full text with
    a parallel list of (char_offset, page_no) boundaries."""
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            pages.append((i, page.extract_text() or ""))
    return pages


def build_fulltext(pages):
    full = []
    offsets = []  # (start_offset, page_no)
    pos = 0
    for page_no, text in pages:
        offsets.append((pos, page_no))
        full.append(text)
        pos += len(text) + 1  # +1 for the join newline
    return "\n".join(full), offsets


def page_at(offset, offsets):
    current = offsets[0][1]
    for start, page_no in offsets:
        if start <= offset:
            current = page_no
        else:
            break
    return current


def section_at(offset, full_text):
    """Find the closest section heading appearing before `offset`."""
    window = full_text[:offset].lower()
    best_pos, best_label = -1, None
    for key, label in SECTION_HEADINGS.items():
        p = window.rfind(key)
        if p > best_pos:
            best_pos, best_label = p, label
    return best_label


def clean(text):
    # Drop the repeating footer noise and collapse whitespace.
    text = re.sub(r"Risk Management in Technology\s+\d+\s+of\s+\d+", " ", text)
    text = re.sub(r"Issued on:\s*28 November 2025", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse(pdf_path):
    pages = extract_pages(pdf_path)
    full_text, offsets = build_fulltext(pages)

    matches = list(PARA_RE.finditer(full_text))
    records = []
    for idx, m in enumerate(matches):
        kind, clause, sub = m.group(1), m.group(2), m.group(3)
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(full_text)
        raw = full_text[start:end]

        para_id = f"{kind} {clause}.{sub}"
        section = section_at(start, full_text) or CLAUSE_DEFAULT_SECTION[clause]
        body = clean(raw)

        # Skip stray/duplicate cross-references that are too short to be a real paragraph.
        if len(body) < 40:
            continue

        records.append({
            "para_id": para_id,
            "clause": clause,
            "section": section,
            "para_text": body,
            "page_no": page_at(start, offsets),
        })

    # De-duplicate by para_id, keeping the longest (the real definition, not a cross-ref).
    best = {}
    for r in records:
        cur = best.get(r["para_id"])
        if cur is None or len(r["para_text"]) > len(cur["para_text"]):
            best[r["para_id"]] = r

    out = sorted(best.values(), key=lambda r: (int(r["clause"]), int(r["para_id"].split(".")[1])))
    return out


def main():
    ap = argparse.ArgumentParser(description="Parse RMiT C10/C11 into structured rows.")
    ap.add_argument("--pdf", required=True, help="Path to the RMiT PDF")
    ap.add_argument("--out", default="regulation.json", help="Output JSON path")
    args = ap.parse_args()

    records = parse(args.pdf)
    if not records:
        sys.exit("No C10/C11 paragraphs found — check the PDF path/layout.")

    with open(args.out, "w") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)

    c10 = sum(1 for r in records if r["clause"] == "10")
    c11 = sum(1 for r in records if r["clause"] == "11")
    print(f"Extracted {len(records)} paragraphs -> {args.out}")
    print(f"  Clause 10: {c10}   Clause 11: {c11}")
    print("  Sample:", records[0]["para_id"], "|", records[0]["section"])


if __name__ == "__main__":
    main()
