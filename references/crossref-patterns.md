# Crossref API Patterns

## Lookup by DOI

```bash
curl -s "https://api.crossref.org/works/10.1038/s41586-024-07566-y" | python3 -c "
import json, sys
d = json.load(sys.stdin)['message']
print('TITLE:', d.get('title',[''])[0])
print('DOI:', d.get('DOI',''))
print('YEAR:', d.get('published',{}).get('date-parts',[[None]])[0][0])
print('JOURNAL:', d.get('container-title',[''])[0])
for a in d.get('author',[]):
    print(f'  AUTHOR: {a.get(\"family\",\"\")}, {a.get(\"given\",\"\")}')
"
```

## Search by title (when DOI unknown)

```bash
curl -s "https://api.crossref.org/works?query.title=Emotional+arcs+of+stories&rows=1" | python3 -c "
import json, sys
items = json.load(sys.stdin)['message']['items']
if items:
    item = items[0]
    print('TITLE:', item.get('title',[''])[0])
    print('DOI:', item.get('DOI',''))
    for a in item.get('author',[]):
        print(f'  AUTHOR: {a.get(\"family\",\"\")}, {a.get(\"given\",\"\")}')
"
```

**Caveat**: Title search often returns wrong papers. Always verify the returned title matches.

## arXiv author extraction (when Crossref has no record)

```bash
curl -sL "https://arxiv.org/abs/2412.17799" | grep -oE '<meta name="citation_author" content="[^"]*"' | sed 's/<meta name="citation_author" content="//;s/"//'
```

Output format: `LastName, FirstName` (one per line).

## Rate limits

- Crossref: No hard limit for polite pool, but add `mailto` parameter for priority: `?mailto=your@email.edu`
- arXiv HTML: Rate-limited aggressively. Add `sleep 3` between requests. If you get "Rate exceeded", wait 15s.
- arXiv API (export.arxiv.org): Even more aggressive rate limits. Prefer HTML scraping.

## Batch strategy

For a paper with ~200 citations:
- Group DOI lookups into batches of 20, with 1s pause between batches
- For arXiv lookups, do 1 request per 3 seconds
- If rate-limited, back off exponentially (15s, 30s, 60s)

## BibTeX field escaping

Common LaTeX diacritics for author names from Crossref:
- ä → `{\"a}`, ö → `{\"o}`, ü → `{\"u}`
- š → `{\v{s}}`, č → `{\v{c}}`, ř → `{\v{r}}`
- é → `{\'e}`, è → `{\`e}`, ê → `{\^e}`
- ø → `{\o}`, å → `{\aa}`, Ø → `{\O}`
- ñ → `{\~n}`

## Detecting duplicates

Two entries are duplicates if:
- Same DOI (normalize: lowercase, strip leading `https://doi.org/`)
- Same arXiv eprint ID
- Same title after lowercasing + stripping punctuation + first 50 chars match

When duplicates found: keep the entry with more complete metadata, delete the other, update all `\cite` references.
