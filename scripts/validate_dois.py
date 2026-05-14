#!/usr/bin/env python3
"""Validate DOIs in a .bib file against Crossref.

Usage: python3 validate_dois.py main.bib [--fix] [--output report.json]

Reads all entries with a `doi` field, queries Crossref, and reports:
- Mismatched titles (> 30% edit distance)
- Mismatched years (> 1 year difference)
- Invalid DOIs (Crossref returns 404)
- Entries with Anonymous/placeholder authors

With --fix, writes corrected entries to stdout as BibTeX.
"""

import re
import sys
import json
import time
import urllib.request
import urllib.parse
import argparse
from difflib import SequenceMatcher


def parse_bib_entries(bib_path):
    """Extract key, doi, title, author, year from each bib entry."""
    with open(bib_path, "r", encoding="utf-8") as f:
        content = f.read()

    entries = []
    # Split on @ at start of line
    raw_entries = re.split(r'\n(?=@)', content)
    for raw in raw_entries:
        key_match = re.match(r'@\w+\{([^,]+),', raw)
        if not key_match:
            continue
        key = key_match.group(1).strip()

        def extract_field(name):
            m = re.search(rf'{name}\s*=\s*\{{([^}}]*)\}}', raw, re.IGNORECASE)
            return m.group(1).strip() if m else None

        entries.append({
            "key": key,
            "doi": extract_field("doi"),
            "title": extract_field("title"),
            "author": extract_field("author"),
            "year": extract_field("year"),
            "eprint": extract_field("eprint"),
        })
    return entries


def query_crossref(doi, retries=3):
    """Query Crossref for a DOI. Returns dict or None."""
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "citation-audit/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode())
                return data.get("message", {})
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 ** attempt)
        except Exception:
            time.sleep(2 ** attempt)
    return None


def similarity(a, b):
    """Sequence similarity between two strings, 0-1."""
    if not a or not b:
        return 0.0
    a_clean = re.sub(r'[^a-z0-9 ]', '', a.lower())
    b_clean = re.sub(r'[^a-z0-9 ]', '', b.lower())
    return SequenceMatcher(None, a_clean, b_clean).ratio()


ANONYMOUS_PATTERNS = re.compile(
    r'^(Anonymous|Unknown|TBD|TODO|N/?A)$', re.IGNORECASE
)


def is_anonymous(author_str):
    """Check if author field is a placeholder."""
    if not author_str:
        return True
    # Check if the entire field is just a placeholder
    cleaned = re.sub(r'\s*and\s+others\s*', '', author_str).strip()
    return bool(ANONYMOUS_PATTERNS.match(cleaned))


def main():
    parser = argparse.ArgumentParser(description="Validate .bib DOIs against Crossref")
    parser.add_argument("bibfile", help="Path to .bib file")
    parser.add_argument("--output", default=None, help="Output JSON report path")
    args = parser.parse_args()

    entries = parse_bib_entries(args.bibfile)
    print(f"Parsed {len(entries)} bib entries", file=sys.stderr)

    issues = []
    for i, entry in enumerate(entries):
        key = entry["key"]

        # Check anonymous authors
        if is_anonymous(entry.get("author")):
            issues.append({
                "key": key,
                "type": "anonymous_author",
                "detail": f"author = {{{entry.get('author', 'MISSING')}}}",
                "doi": entry.get("doi"),
                "eprint": entry.get("eprint"),
            })

        # Validate DOI
        doi = entry.get("doi")
        if not doi:
            continue

        # Skip arXiv DOIs (10.48550/arXiv.*) — not in Crossref
        if "48550/arXiv" in doi:
            continue

        print(f"[{i+1}/{len(entries)}] Checking {key}: {doi}", file=sys.stderr)
        cr = query_crossref(doi)
        time.sleep(0.5)  # Be polite

        if cr is None:
            issues.append({
                "key": key,
                "type": "invalid_doi",
                "detail": f"DOI {doi} not found in Crossref",
            })
            continue

        # Title check
        cr_title = cr.get("title", [""])[0] if cr.get("title") else ""
        bib_title = entry.get("title", "")
        sim = similarity(bib_title, cr_title)
        if sim < 0.7:
            issues.append({
                "key": key,
                "type": "title_mismatch",
                "detail": f"Bib: '{bib_title[:60]}' vs Crossref: '{cr_title[:60]}' (sim={sim:.2f})",
            })

        # Year check
        cr_year = None
        if cr.get("published", {}).get("date-parts"):
            cr_year = cr["published"]["date-parts"][0][0]
        bib_year = int(entry["year"]) if entry.get("year") and entry["year"].isdigit() else None
        if cr_year and bib_year and abs(cr_year - bib_year) > 1:
            issues.append({
                "key": key,
                "type": "year_mismatch",
                "detail": f"Bib year={bib_year}, Crossref year={cr_year}",
            })

    # Report
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"AUDIT COMPLETE: {len(issues)} issues found in {len(entries)} entries", file=sys.stderr)
    for issue in issues:
        print(f"  [{issue['type']}] {issue['key']}: {issue['detail']}", file=sys.stderr)

    if args.output:
        with open(args.output, "w") as f:
            json.dump({"total_entries": len(entries), "issues": issues}, f, indent=2)
        print(f"Report saved to {args.output}", file=sys.stderr)

    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
