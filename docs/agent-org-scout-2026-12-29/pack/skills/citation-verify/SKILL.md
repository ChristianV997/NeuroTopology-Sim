---
name: citation-verify
description: "Use when verifying references in NeuroTopology-Sim docs, reports, preprints, protocols, or PRs — DOI/arXiv resolution, retraction checks, claim-support checks. Trigger on: 'verify citations', 'check references', before merging writing, before client/preprint delivery, or whenever an LLM-drafted text contains references."
---

# Citation Verification — NeuroTopology-Sim

Hallucinated references are fatal to lab credibility (`AGENTS.md` rule 9).
The reviewer verifies load-bearing citations, not the author. Retrieval finds;
verification decides.

## Trigger conditions

- Any document/report/PR containing references is ready to merge or share.
- LLM-drafted text (Claude, Gemini, Grok, Awareness Studio) contains citations.
- A claim's only support is a cited paper.

## Inputs required

1. Document with citations in context (the sentence each citation supports).
2. Literature tool access: Semantic Scholar / OpenAlex MCP or direct APIs
   (Crossref/DataCite/PubMed/arXiv). If unavailable, say so and downgrade —
   never report a search that did not happen.
3. Claims-ledger entries for load-bearing claims.

## Procedure

For **each** reference:

1. **Resolve** DOI/arXiv ID via Semantic Scholar/OpenAlex/Crossref.
2. **Match** title + first author + year against the registry record. A
   resolving DOI alone proves nothing — swapped-DOI hallucinations are a known
   failure mode.
3. **Retraction/correction check:** Crossref update notices, OpenAlex
   `is_retracted`, publisher corrections.
4. **Claim-support check:** abstract/cited section actually supports the
   sentence — direction, population, method, magnitude. Metadata APIs do not
   verify support; reading does. Unsupported → downgrade or remove the sentence.
5. **Status label:** peer-reviewed vs preprint (label not-peer-reviewed +
   access date; e.g. Nov 2026 Hodge-vorticity / spike-to-field preprints are
   tracked, not established). Secondary sources labelled secondary.
6. **Source-class check:** Grok/X/social/blog findings are hypotheses, never
   citations — flag any. Vendor marketing is not evidence for efficacy claims.
7. **Record** verified form: authors, year, venue, DOI/arXiv ID, access date,
   in the citation format of `AGENTS.md` §5 (`[text]` label).

## Output

Table: citation | resolved ID | title/author/year match? | retracted? |
supports claim? | verdict (keep / fix / remove / `[UNVERIFIED]`). Plus list of
sentences downgraded for unsupported claims. Verification report only — edits
are a separate PR by the author, re-verified if load-bearing.

## Fail-closed rules

- Unverifiable reference = removed or `[UNVERIFIED]`; blocks client/preprint
  delivery.
- Author self-verification does not satisfy this skill for load-bearing claims.
- A literature-tool outage is reported as an outage, never filled from memory.
- Commercial-use terms for literature APIs (Semantic Scholar, Elicit) are
  `[UNVERIFIED]` until read — flag before product integration.
