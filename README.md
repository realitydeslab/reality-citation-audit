# reality-citation-audit

A Claude [Skill](https://docs.claude.com/en/docs/claude-code/skills) that audits and repairs the bibliography of a LaTeX academic paper end-to-end — verifying every DOI against Crossref, fixing `Anonymous` authors, finding missing citations, and catching the kind of citation-content mismatches that survive human proofreading.

Built by [reality design lab](https://reality.design) for our own academic workflow, after a manual citation audit on a FAccT 2026 submission turned up four bib entries whose DOIs resolved to completely unrelated books from the same publisher. This skill makes that class of failure unmissable.

## What it catches

- **Wrong DOIs** that resolve to unrelated works (the silent-but-deadly failure mode).
- **`Anonymous`, `others`, `TBD`, `Unknown`** as author fields — resolved against Crossref, then arXiv, then Crossref title search.
- **Preprints with a published version** — auto-upgrades arXiv-only entries to the published DOI by searching both Crossref and DataCite, with a date-sanity check (published date must be ≥ arXiv submission date).
- **Citation-content mismatches** — a paper cited as supporting a claim it actually argues against, a speech model cited as a music model, a LoRA paper cited as an SAE paper, aspirational results presented as established facts.
- **Bundled `\cite{a,b,c}`** where one of the entries doesn't fit the claim.
- **Quantitative claims** (percentages, sample sizes, correlations) that aren't actually in the cited paper.
- **Duplicate bib keys** (same DOI under two different keys) — merges them and rewrites every `\cite{}` reference in the `.tex`.
- **Dead entries** — bib entries never cited.
- **Broken refs** — `\cite{}` keys with no bib entry.
- **Dangling cross-refs** — `\ref{}` and `\S{}` that don't resolve.
- **Count drift** — text says "five opportunities" but lists six.
- **Pronoun drift** — I/We inconsistency throughout the paper.

## How it works

A six-phase pipeline. Phases 1–3 dispatch as parallel subagents (independent, network-bound). Phase 4 needs the full paper in one context window. Phase 5 is sequential and depends on every prior phase.

| Phase | Purpose | Execution |
|---|---|---|
| **0 — Inventory** | Diff `\cite{}` keys against `.bib` keys; report broken refs and dead entries. | Sequential |
| **1 — Author verification** | Resolve `Anonymous`/`others`/`TBD` via Crossref → arXiv `<meta>` → Crossref title search. Apply LaTeX diacritic escaping. | Parallel subagent |
| **2 — DOI/metadata verification** | Replace each bib entry with the canonical Crossref record. Search Crossref + DataCite for arXiv-published-version upgrades. Flag `WRONG_DOI` when the DOI resolves to an unrelated work. Flag `YEAR_MISMATCH > 1yr` for human review. Merge duplicate keys. | Parallel subagent |
| **3 — Missing citation scan** | Cross-check the bib against research notes / literature reviews. Rank missing papers HIGH/MEDIUM/LOW; auto-generate bib entries for HIGH-priority ones. | Parallel subagent |
| **4 — Citation–content coherence** | Sentence-by-sentence read of the entire `.tex`. Flags claim/citation mismatches, overclaims, count drift, pronoun drift, dangling refs, abstract quality. | Sequential, full context |
| **5 — Apply fixes** | Edit `.bib` and `.tex`, rebuild `pdflatex && bibtex && pdflatex && pdflatex`, verify zero undefined citations and zero bibtex errors. | Sequential |

## The `WRONG_DOI` safeguard

Crossref is treated as the source of truth — but a DOI that points to a wholly unrelated work would silently overwrite a correct entry with garbage if you trusted it blindly. So before replacing, the skill compares the original title to the Crossref title (token overlap > 60%). Mismatches are flagged `WRONG_DOI` for human confirmation rather than auto-applied.

This is the exact failure mode we hit on the FAccT submission: four entries (`bodin1992sovereignty`, `hinsley1986sovereignty`, `philpott2001revolutions`, `jamjala2024freysaai`) had DOIs pointing to unrelated books from the same publisher. Auto-lookup tools that don't cross-check titles will happily "fix" your bibliography into nonsense.

## Install

### Claude Code

```bash
mkdir -p ~/.claude/skills
git clone https://github.com/realitydeslab/reality-citation-audit.git \
  ~/.claude/skills/reality-citation-audit
```

Then in any Claude Code session, just ask: "audit the citations in this paper" or "check the bib". The skill auto-triggers.

### Claude Agent SDK

Place the directory anywhere your agent loads skills from (commonly `./skills/` or `~/.agents/skills/`):

```bash
git clone https://github.com/realitydeslab/reality-citation-audit.git \
  ~/.agents/skills/reality-citation-audit
```

The skill is plain markdown plus two helper assets — no install step beyond cloning.

## Usage

The skill activates on natural-language triggers — no slash command needed:

- "audit the citations in main.tex"
- "check the bibliography"
- "verify all DOIs against Crossref"
- "are all the papers cited correctly?"
- "fix Anonymous authors in main.bib"
- "find any missing citations from my notes"

The skill produces a markdown report at `outputs/citation-audit-report.md` with:

1. Summary statistics (total citations, entries fixed, missing papers added).
2. Table of all fixes applied (entry key, field, old value, new value).
3. Table of citation-content issues found and how each was resolved.
4. Table of missing papers not added (with rationale).
5. Confirmation of clean build (zero undefined citations, zero bibtex errors).

## Helper assets

- **`scripts/validate_dois.py`** — Standalone CLI. Reads a `.bib`, queries Crossref for every DOI, reports title mismatches (>30% edit distance), year mismatches (>1yr), 404 DOIs, and Anonymous-author entries. Run with `--fix` to emit corrected BibTeX to stdout.
- **`references/crossref-patterns.md`** — Copy-paste `curl` patterns for Crossref DOI lookup, title search, arXiv `<meta>` extraction, plus rate-limit guidance.

## Requirements

- `curl` (Crossref + DataCite + arXiv HTTP requests).
- `python3` (for the helper script and inline JSON parsing).
- `pdflatex` + `bibtex` (Phase 5 build verification).
- A LaTeX project with a root `.tex` file and a `.bib` file. Defaults assume `main.tex` / `main.bib`; the skill will adapt to other names.

No API keys required. Crossref's polite pool gives priority if you set a `mailto` parameter — see `references/crossref-patterns.md`.

## When NOT to use

- Single-author preprint with five citations — just check it manually.
- Non-LaTeX papers (Word, Markdown, Google Docs). The Phase 4 coherence pass is LaTeX-aware; the rest could be adapted but isn't out of the box.
- Bibliographies generated by reference managers (Zotero, Mendeley) where the source-of-truth is the manager itself, not the `.bib`. Run the audit on the manager's library instead, then re-export.

## License

MIT. See [LICENSE](LICENSE).

## Credits

Maintained by [reality design lab](https://reality.design). Authored by [Botao 'Amber' Hu](https://github.com/botaohu) (Oxford) and the lab.
