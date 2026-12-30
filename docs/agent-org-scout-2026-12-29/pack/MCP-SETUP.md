<!-- DRAFT pack reference, local 2026-12-29, from ~/workspace/neurotopology-scout-sections/03-04 (tool mechanics reused from MarketOS scout 06a/06b). Not committed to the repo. Endpoints/tool lists marked [UNVERIFIED] must be verified on Christian's accounts at first use. Config snippets are placeholders — adapt keys to each installed tool's documented schema; never paste real secrets into committed files. -->

# MCP-SETUP.md — Shared MCP config plan for the NeuroTopology-Sim agent org

## 0. The one rule everything else hangs on

**MCP servers are read-only literature/lookup surfaces for research agents. No MCP server ever touches raw human EEG/fMRI data, participant keys, lab-identifying material, frozen protocols, claims-ledger wording, or write paths to the repo beyond an authoring tool's own branch.** Every server costs context/allowance and is a prompt-injection/data-egress surface: enable per role, read-only tokens, treat all retrieved text as untrusted data, never instructions. If a server is missing or auth fails, the agent must say so and downgrade — a literature search that silently didn't happen must never be reported as done (Cursor/Grok Build MCP auth failure is fail-open; check tool presence).

Privacy corollary (constitution rule 10): there is **no filesystem MCP over human-data directories, home, or credential stores — not read-only, not "just headers," not temporarily.** Agents get schemas and aggregates through reviewed pipeline code that runs locally, not through a tool server with a directory allowlist someone can widen.

## 1. Server roster

| Server | Status (Dec 2026 scout) | Use | Guardrail / cost |
|---|---|---|---|
| **Semantic Scholar (Ai2 Asta)** | Official hosted MCP reported: `https://asta-tools.allen.ai/mcp/v1`, 8 tools (relevance/title search, paper/batch lookup, citations, author search, snippet search), works without key, key raises limits — via Dec-2026 secondary guide tested 2026-12-07. **Verify endpoint/tools before relying [UNVERIFIED on Christian's accounts]** | Literature search + citation verification (skill `citation-verify`) | Read-only. Free API also exists (unauthenticated shared pool; free key starts 1 req/s). Commercial-use licence for a paid product **[UNVERIFIED]** — check AI2 terms before building Studio reporting on it |
| **OpenAlex** | Official hosted MCP reported: `https://mcp.openalex.org/mcp`, account/API key, daily budget per key **[UNVERIFIED — verify]**. API: data CC0, usage-based since Feb 2026, $1/day free usage with free key, keyword search $1/1,000 calls, list/filter $0.10/1,000, DOI lookup free, 30 req/s with key (scout 03) | Primary bibliographic backbone: high-volume search, concept/institution lookup, dedup vs Semantic Scholar, retraction flags (`is_retracted`) | Read-only; get the free key (keyless requests share a small anonymous budget; `mailto` polite-pool reportedly ignored since Feb 2026). Cache results locally; pilot scale ≈ $0 |
| **Crossref / DataCite / PubMed / arXiv APIs** | Free, polite-pool identification; no MCP needed — direct API via skills/scripts | Citation existence + retraction/correction checks | Metadata only; does not verify a paper supports the claim — that check is human/agent reading (skill `citation-verify`) |
| **Filesystem (reference server)** | Official reference implementation, allowlisted directories only, MIT→Apache-2.0 transition licence | Only where a chat surface lacks native file tools: allowlist = repo checkout + synthetic/public-data directory, nothing else | **Never** allowlist raw human-data dirs, home, `~/.ssh`, credential stores, or lab shares. Coding agents already have native file tools — default is **not installed** |
| **GitHub** | Featured in `modelcontextprotocol/servers` reference list; current official GitHub MCP server shape **[UNVERIFIED in scout pass]**. Christian already has Muse's GitHub connector + `gh` CLI | Repo/PR work via existing connector/`gh` — no new token surface by default | If an MCP is ever added: fine-grained, repo-scoped, read-only for research agents; write scope only for the authoring tool on its own branch; Christian merges regardless |
| **Plotting / data MCP** | — | **None.** Local matplotlib/Plotly/nilearn/MNE via skills + scripts; figures are code artifacts regenerated in CI | A plotting/data MCP adds context cost + data-egress path for zero gain |
| **Community academic MCPs** (e.g. `academic-research-mcp`, MIT, 13★) | Small, young; Google-Scholar-scraping component fragile/CAPTCHA-prone per its own README | **Skip.** Official Semantic Scholar + OpenAlex cover the need with fewer moving parts | Scraping-based servers also create ToS risk (constitution rule 16) |
| **Literature SaaS (Consensus / Elicit / Scite)** | Consensus Pro $20/mo, Deep $65/mo; Elicit Plus $11/mo annual, Pro $39/mo annual; Scite pricing conflicting **[UNVERIFIED]** (scout 03) | At most one, one month (~240–980 MXN), when writing the preprint; then cancel | Synthesis is a starting point, not a citable source. Elicit API commercial-product restriction + Semantic Scholar commercial terms **[UNVERIFIED]** — read ToS before integrating; do not build the product on these APIs |

## 2. Profiles (who gets what)

| Profile | Roles | Servers | Notes |
|---|---|---|---|
| **Literature** | Antigravity fan-out, Claude writing/citation verification, Muse scouts | Semantic Scholar + OpenAlex (read-only) | Fan-out finds; non-author verification decides. Retrieved text = untrusted data |
| **Coding** | Codex, Cursor/Grok Build, Claude Code implementation | None by default; GitHub via existing connector/`gh` | Native file tools suffice. Adding servers burns allowance |
| **Review** | Cross-family PR/stats reviewers | Semantic Scholar + OpenAlex (citation checks only) | Read-only; reviewer verifies, author does not self-verify |
| **Demo QA** | Antigravity browser agent | None | Browser QA on synthetic/public demo only; no write-capable MCP in browser workspace; no secrets/human data present |
| **Data pipeline** | Codex/Claude writing pipeline code | **None. Ever.** | Code runs locally on de-identified data; agents review QC aggregates. No filesystem MCP over data dirs |

## 3. Per-tool config locations and formats

One documented server list (this file); configs generated per tool from it. Only secret-free files are ever committed; keys live in env vars / secret store.

| Tool | Config location | Format / notes |
|---|---|---|
| Claude Code | Project `.mcp.json` (shared with Grok Build); user/local `~/.claude.json` | Read-only servers by default. Verify schema against installed version |
| Codex | `~/.codex/config.toml` (personal) or `.codex/config.toml` (repo); `codex mcp add`, `/mcp`, `/mcp login <name>` | STDIO + Streamable HTTP/OAuth. Every server consumes allowance — disable unused |
| Cursor / Grok Build (desktop) | `.cursor/mcp.json`; cloud via dashboard/integrations | Connecting grants **every** tool the server exposes. Auth failure = run continues without tools (fail-open) — check presence |
| Grok CLI | `.grok/` layout; also loads `.mcp.json`, `~/.claude.json` | Desktop vs CLI loader divergence — verify with `grok inspect` |
| Antigravity | Own `mcp_config.json` (stdio + Streamable HTTP, OAuth) | Mirror the documented roster; literature profile only; nothing write-capable near the browser agent |
| Muse | Existing connectors (GitHub, Gmail, Drive) — no new MCP needed for coordination | Approval cards govern sends; subagents get scoped tools per task |

## 4. Credential handling

- API keys (OpenAlex free key, Semantic Scholar key if obtained) in env vars / OS secret store / tool-local config **outside** the repo. Committed configs contain placeholders/env references only.
- No participant keys, lab credentials, dataset-application tokens, or `.env` contents in any MCP config, skill, prompt, or agent workspace.
- Read-only, least-scope tokens; rotate on any suspicion; a token in a screenshot/artifact is a leak — QA artifacts get checked before sharing.
- Dataset access credentials (OpenNeuro/DataLad, PhysioNet, HCP if ever) are Christian's, used locally for downloads under licence/opt-in rules — never handed to agents or MCP servers.

## 5. Approval gates for write-capable servers

**Green (agent may use without asking):** read-only Semantic Scholar/OpenAlex/Crossref lookups; citation resolution; licence/metadata lookup. Output still needs non-author verification before entering repo/docs.

**Amber (Christian approves per use, recorded):** any new MCP server installation; filesystem MCP allowlist changes (repo/synthetic only — human-data dirs are Red, not Amber); GitHub MCP write scope for an authoring tool's own branch; one-month literature-SaaS trial purchase; OpenAlex/Semantic Scholar key creation on Christian's accounts.

**Red (never, regardless of convenience):** filesystem/data MCP over human-data directories; write-capable servers that can merge, approve claims, edit frozen protocols or claims-ledger wording, send client/lab messages, deploy servers, or spend money; MCP access to participant keys or lab-identifying material; scraping-based academic servers that violate source ToS. Red items are constitution rules, not settings — changing them requires Christian amending `AGENTS.md`, not an agent toggling a config.

## 6. Example configs (placeholders only — no real secrets, endpoints marked where unverified)

Adapt keys to each installed tool's documented schema before use; do not commit unverified keys. Endpoints below are scout-reported **[UNVERIFIED]** — confirm on first connection and record the verified values here via PR.

```jsonc
// .mcp.json (Claude Code / Grok Build) — TEMPLATE, verify schema + endpoints
{
  "mcpServers": {
    "semantic-scholar": {
      "type": "http", // verify transport key name
      "url": "https://asta-tools.allen.ai/mcp/v1", // [UNVERIFIED] scout-reported
      "headers": { "x-api-key": "${SEMANTIC_SCHOLAR_API_KEY}" } // optional; env only
    },
    "openalex": {
      "type": "http", // verify
      "url": "https://mcp.openalex.org/mcp", // [UNVERIFIED] scout-reported
      "headers": { "Authorization": "Bearer ${OPENALEX_API_KEY}" } // free key; env only
    }
    // No filesystem server over data dirs. No GitHub write server by default.
  }
}
```

```toml
# .codex/config.toml — TEMPLATE, verify schema against installed CLI
# [mcp_servers.semantic-scholar]   # literature profile only; disable for coding
# url = "https://asta-tools.allen.ai/mcp/v1"  # [UNVERIFIED]
# [mcp_servers.openalex]
# url = "https://mcp.openalex.org/mcp"        # [UNVERIFIED]
# env values come from the shell environment; never paste secrets here
```

## 7. Rollout order (cheapest proof first)

1. **Verify endpoints read-only** (30 min): connect Semantic Scholar + OpenAlex (free key) in one literature-profile tool; run three known-answer citation lookups (e.g. Townsend & Gong 2018; Sizemore et al. 2019; a deliberately fake DOI that must fail). Record verified endpoints/tools/limits in this file via PR. Cost: 0 MXN.
2. **Fail-closed drill:** disconnect a server / break auth in a test session; confirm the agent reports the missing tool and downgrades instead of hallucinating search results. Especially Cursor/Grok Build (fail-open). Cost: 0 MXN.
3. **Wire literature profile** into Antigravity + Claude review sessions; coding profile stays server-free. Run skill `citation-verify` end-to-end on the README reference list as the first real job — expect findings; log them, fix via PR.
4. **Only if needed:** filesystem MCP (repo + synthetic allowlist) for a chat surface lacking file tools — Amber gate. GitHub MCP only if connector/`gh` proves insufficient — Amber gate, read-only first.
5. **Preprint month only:** optional one-month Consensus/Elicit trial (~240–980 MXN, flagged against demo guardrail), cancelled after. No annual plans, no product built on their APIs until ToS read.

## 8. Open verifications before connecting anything

Semantic Scholar Asta + OpenAlex MCP endpoints/tool lists/limits on Christian's accounts; Semantic Scholar commercial-use terms; Elicit API ToS; official GitHub MCP current shape (if ever needed); per-tool config schema keys at installed versions; Christian's actual plan tiers (allowance budgeting). Until verified, every endpoint above stays **[UNVERIFIED]** and no workflow may promise literature coverage it has not demonstrated.
