---
name: reality-citation-audit
description: Audit and repair all citations in a LaTeX academic paper. Use when the user asks to check citations, verify references, audit a bibliography, fix Anonymous authors, validate DOIs, check citation-content coherence, or find missing papers. Triggers on phrases like "check citations", "audit references", "verify bib", "fix bibliography", "citation check", "are all papers cited correctly", or any request to ensure a .bib/.tex pair is accurate and complete.
---

# Reality Citation Audit

Full-pipeline audit of citations in a LaTeX manuscript. The audit has five phases, each delegated to a parallel or sequential subagent to manage token budget. All phases must complete before the final coherence pass.

## Workflow

### Phase 0 — Inventory

Read `main.tex` (or the root `.tex` file). Extract every `\cite{...}` key. Read `main.bib`. Build two lists:
- **cited_keys**: keys referenced in `.tex`
- **bib_keys**: keys defined in `.bib`

Report: keys in tex but missing from bib (broken refs), keys in bib but never cited (dead entries).

### Phase 1 — Author verification (parallel subagent)

For every bib entry in **cited_keys**, check the `author` field:
1. Flag entries with `author = {Anonymous}`, `{Anonymous and others}`, `{others}` as sole content, or placeholder names like `TBD`, `TODO`, `Unknown`, `N/A`.
2. For each flagged entry, resolve real authors:
   - If a `doi` field exists, query **Crossref**: `curl -s "https://api.crossref.org/works/{DOI}"` and extract `message.author[].given` + `message.author[].family`.
   - If no DOI but an `eprint` (arXiv ID) exists, query **arXiv HTML metadata**: `curl -sL "https://arxiv.org/abs/{ID}"` and extract `<meta name="citation_author" content="...">` tags.
   - If neither, search Crossref by title: `curl -s "https://api.crossref.org/works?query.title={URL-encoded-title}&rows=1"`.
3. Replace the `author` field with the real authors. Use proper LaTeX escaping for diacritics (`{\"a}`, `{\v{c}}`, etc.).
4. Also fix entries where `and others` appears but the entry IS cited — look up full author lists.

### Phase 2 — DOI and metadata verification (parallel subagent)

For every bib entry in **cited_keys**:
1. If a `doi` exists, fetch the canonical record from Crossref (`https://api.crossref.org/works/{DOI}`). **Replace the entire bibtex entry with the Crossref-sourced version** — Crossref is the source of truth. Regenerate all fields (`author`, `title`, `journal`/`booktitle`, `year`, `volume`, `number`, `pages`, `publisher`, `doi`) from the Crossref response. Preserve only the original bib key and the entry type (`@article`, `@inproceedings`, etc., mapping from Crossref's `type` if needed). Apply proper LaTeX escaping (diacritics, `&` → `\&`, `%` → `\%`).
   - Before replacing, sanity-check that the Crossref title matches the original title (token overlap > 60% or the user-visible context). If the DOI resolves to a wholly unrelated work (the wrong-DOI failure mode from the FAccT audit), DO NOT silently replace — flag it as `WRONG_DOI` and ask the user to confirm or supply the correct DOI.
2. If no `doi` exists but the entry has a `url` or `eprint`, try to find the DOI:
   - For arXiv preprints: check if a published version exists by searching **both Crossref and DataCite** by title (`https://api.crossref.org/works?query.title={title}&rows=5` and `https://api.datacite.org/dois?query=titles.title:{title}`). Cross-check the returned authors and publication date against the arXiv `eprint` date — only accept matches whose publication date is on or after the arXiv submission date. If found, add the published DOI, update `journal`/`booktitle`, `year`, `volume`, `number`, and `pages`, then re-run step 1 (full replace from Crossref). Otherwise keep the arXiv entry but normalize fields against arXiv metadata.
   - For URLs (blog posts, tech reports): verify the URL is reachable (`curl -sI`). Flag 404s. Leave as-is if no DOI exists.
3. Check `year` against Crossref metadata. Flag mismatches > 1 year as `YEAR_MISMATCH` for human review (do not auto-overwrite — preprint vs. published-version year drift is common and intentional).
4. Check for duplicate bib keys (same DOI or arXiv ID appearing under different keys) — merge to a single canonical entry and rewrite all `\cite{}` references in `.tex` to the surviving key.

### Phase 3 — Missing citation scan (parallel subagent)

Read the deep research notes (if a `notes/` directory exists) or any research brief / literature review the user points to. For each paper mentioned in the notes:
1. Check whether it appears in `main.bib` (by arXiv ID, DOI, title substring, or author+year).
2. If missing, assess importance: is the paper described as "must cite", "critical", "canonical", "desk-reject-if-missing", or a concrete use-case/demonstration of the paper's thesis?
3. Produce a ranked list of missing papers with importance level (HIGH / MEDIUM / LOW) and which section they belong in.
4. For HIGH-priority missing papers: generate the bib entry using Crossref or arXiv metadata (never Anonymous, always with DOI).

### Phase 4 — Citation-content coherence (sequential, full-paper read)

Read the entire `.tex` file sentence by sentence. For every `\cite`:
1. **Claim-citation match**: Does the cited paper actually support the specific claim it is attached to? Flag mismatches:
   - Paper cited as support but actually argues the opposite
   - Paper cited for a result it doesn't contain (e.g., speech model cited as "music model")
   - Paper cited for a method it doesn't use (e.g., LoRA cited as "SAE")
   - Paper cited as evidence but is actually aspirational/prospective
   - Multiple papers bundled in one `\cite{}` where one doesn't fit the claim
2. **Specificity check**: Are quantitative claims (percentages, correlation values, sample sizes) traceable to the cited paper?
3. **Tense and hedging**: Are unpublished/preprint results presented as established facts? Flag overclaims.
4. **Cross-reference consistency**: If the same paper is cited in multiple places, are the descriptions consistent?
5. **Count checks**: If the text says "five opportunities" but lists six, flag it.
6. **Pronoun consistency**: Check I/We consistency throughout.
7. **Dangling references**: Check `\ref` and `\S` cross-references resolve.
8. **Abstract quality**: Check for draft notes, broken sentences, placeholder text.

### Phase 5 — Apply fixes

After all phases report, apply fixes in order:
1. Fix all flagged bib entries (authors, DOIs, metadata).
2. Add HIGH-priority missing bib entries.
3. Edit `.tex` to fix citation-content mismatches (reword claims, move citations, split citation clusters).
4. Rebuild: `pdflatex && bibtex && pdflatex && pdflatex`. Verify zero undefined citations, zero bibtex errors.

## Subagent delegation

Use parallel subagents for Phases 1–3 (they are independent). Phase 4 requires the full paper context. Phase 5 is sequential and depends on all prior phases.

```
chain:
  - parallel:
    - agent: researcher, task: "Phase 1 — Author verification: {task}"
    - agent: researcher, task: "Phase 2 — DOI/metadata verification: {task}"
    - agent: researcher, task: "Phase 3 — Missing citation scan: {task}"
  - agent: researcher, task: "Phase 4 — Citation-content coherence: {previous}"
  - agent: coder, task: "Phase 5 — Apply fixes: {previous}"
```

## Key tools

- **Crossref API**: `https://api.crossref.org/works/{DOI}` — canonical source of truth for author names, titles, venues, years. Always prefer Crossref over web search for metadata.
- **arXiv HTML**: `https://arxiv.org/abs/{ID}` — extract `<meta name="citation_author">` tags for preprints not yet in Crossref.
- **Crossref title search**: `https://api.crossref.org/works?query.title={title}&rows=1` — find DOIs for entries that lack them.
- **curl -sI {url}**: verify URLs are reachable.

## Output

Produce a markdown audit report with:
1. Summary statistics (total citations, entries fixed, missing papers added)
2. Table of all fixes applied (entry key, field, old value, new value)
3. Table of citation-content issues found and how each was resolved
4. Table of missing papers not added (with rationale)
5. Confirmation of clean build (zero undefined citations, zero bibtex errors)

Save the report to `outputs/citation-audit-report.md` in the project directory.
