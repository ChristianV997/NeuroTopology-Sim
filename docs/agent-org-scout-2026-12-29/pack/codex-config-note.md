<!-- DRAFT / CONFIG NOTE for Codex in NeuroTopology-Sim. Local pack 2026-12-29, per scout 04 (mechanics reused from MarketOS scout 06a). Nothing here is committed; config snippets are templates to adapt and verify against Christian's installed CLI version. -->

# Codex configuration note — NeuroTopology-Sim

Codex lives inside ChatGPT plans (CLI, IDE extension, desktop app, cloud/web/iOS, GitHub review, Slack). Likely tier: ChatGPT Plus $20/mo ≈ 398–399 MXN [arithmetic inference, UNVERIFIED against Christian's account]. Binding constraint: Plus allowance is small (5-hour + weekly caps) and since Dec 2026 is **shared with ChatGPT** — heavy chat reasoning/image use eats coding capacity. Use the fast/bulk model (Luna-class) for extraction/classification/repeatable transforms (~20× allowance stretch vs flagship at scout time), everyday model (Sol-class) as default, flagship (Astra-class) only for cross-module tracing. Model names churn and retire (GPT-5.5/5.6 removals Oct–Dec 2026) — pin CLI versions in scripts, expect saved configs/scheduled tasks to break on retirements, and re-verify model IDs at use time; do not hard-code scout-time names into repo automation. **Cheap/bulk tiers never do statistics, protocol design, or claim wording** (constitution §3).

## Instruction + skill + MCP conventions (scout 06a, official docs)

| Mechanism | Path | Notes |
|---|---|---|
| Instructions | `AGENTS.md`: global `~/.codex/AGENTS.md`, repo root, nested subdirectories — closer file wins | Root `AGENTS.md` is the NeuroTopology-Sim constitution. Nested `AGENTS.md` only where a subpackage genuinely differs (e.g. `apps/awareness_studio/` proprietary boundary, `validation/` protocol rules) — never to relax a root rule. `/init` scaffolds — do not let it overwrite the constitution |
| Review guidance | `code_review.md` referenced from `AGENTS.md` | One review checklist shared by `@Codex` review and `/review` [create in repo; not in this pack]. Must include the stats-review + claims checks, not just code style |
| Skills | Repo `.agents/skills/`, global `~/.agents/skills`; folder + `SKILL.md` (name+description frontmatter), optional `scripts/`, `references/`, `assets/` | Same bundles as `.claude/skills/` + `.grok/skills/`: `validation-protocol`, `stats-review`, `citation-verify`, `synthetic-ground-truth`, `bids-qc`, `figure-regen`, `claims-ledger`, `licence-check`. Explicit `$skill-name` or implicit by description. Plugins are the installable distribution unit |
| MCP | `~/.codex/config.toml` (personal) or `.codex/config.toml` (repo); `codex mcp add`, `/mcp`, `/mcp login <name>`; STDIO + Streamable HTTP/OAuth | Every server adds context and consumes allowance — enable per role, disable unused. Read-only scholarly servers only (Semantic Scholar/OpenAlex per pack `MCP-SETUP.md`); **no filesystem MCP over human-data directories, no write tokens beyond Codex's own branch** |
| Subagents | First-class; custom agents with own role/tools/MCP; `/subagents` | Native mechanism for parallel synthetic-test / benchmark fan-out. Role prompts originate in `ROLES.md`. Subagents get synthetic/public data only |
| Slash commands | `/plan`, `/review`, `/init`, `/model`, `/permissions`, `/approve`, `/agents`, `/subagents`, `/skills`, `/mcp`, `/status`, `/compact`, `/resume`, `/fork`, `/persistent` | `/status` shows usage — the honest basis for upgrade decisions. Persistent/Ultra/Fast modes burn allowance fast; use deliberately |
| Scheduled tasks | ChatGPT desktop app (project + prompt + cadence, local or worktree); CLI has no scheduler — external cron + `codex exec` | Local tasks need machine on/awake [secondary]. Start read-only/reporting (citation-resolution sweep, licence scan, claims-ledger drift check); no auto-fix-to-main, no scheduled analysis on real data |
| Memories | Local cross-session context | Convenience, never evidence; never store participant/lab-identifying material |

Codex-as-MCP-server was removed 2026-09-05 — do not design around it. API-key sessions lose cloud/GitHub review/Slack and are a separate pay-as-you-go bill; CI automation via API key is a cost decision for Christian, not a default.

## Sandbox / approvals — the fail-closed settings

Two knobs: **approval policy** (`on-request` default, `never`, granular) and **sandbox mode** (read-only → workspace-write → broader). This is the strongest permission story in the stack; configure it like it matters — in this repo the asset at risk is human brain data and scientific credibility, not just code:

- Research/literature/stats-review agents: **read-only sandbox**, approvals on-request.
- Implementers: **workspace-write**, approvals on-request, one worktree per task (`agent/codex/<area>/<slug>`).
- **Never** `never`/full-access for anything touching human data directories, frozen protocols, claims ledger wording, auth code, or licence files. Codex writes pipeline code; the pipeline runs locally on real data outside the agent sandbox (constitution rule 10).
- Check `/permissions` before assuming a human gate: CLI 0.180.0 reportedly made automatic approval review default for eligible workspace-write sessions [secondary — verify in Christian's install]. Auto-review is not Christian, and it is not cross-family review.
- Network off locally by default [secondary — re-verify in config]. Sandbox ≠ privacy control: what matters is that raw identifiable data is never in the workspace, the context, or an MCP allowlist at all.

Template shape for repo `.codex/config.toml` — **adapt keys to the installed CLI's documented schema before committing; do not commit unverified keys**:

```toml
# NeuroTopology-Sim repo Codex config — template only, verify schema + model IDs at commit time.
# approval_policy = "on-request"        # never "never" in this repo
# sandbox_mode = "workspace-write"      # read-only for research/review tasks
# model = "<everyday model id>"         # flagship only by explicit task choice;
#                                       # bulk tier never for stats/claims
# [mcp_servers.<name>]                  # read-only scholarly servers only, pinned,
# ...                                   # mirrored from MCP-SETUP.md roster
```

## GitHub workflow role

Codex cloud task → branch/PR; automatic PR reviews or `@Codex` on PR (Plus+); `/review` locally vs base branch/uncommitted/commit. In the org loop Codex is **delegated implementer + synthetic-test/benchmark author + cross-reviewer**: it authors well-scoped tickets end-to-end (ticket = function signature + tests + tolerance; deliverable is a PR with test output, not a chat claim that it works), writes property tests / brute-force checks on synthetic ground truth for Claude-designed algorithms, red-teams validation protocols (leakage, circularity, multiplicity, surrogate design), and reviews Claude/Cursor-authored PRs. It never solely reviews its own PR, never approves a claim, and never merges. Christian approves claims/prices and merges.

Collision rules: one branch + one worktree per task; draft PR early with scope/files; rebase on merged `main`, never silently stack on another agent's unmerged branch (56 open PRs, 55 draft at scout snapshot — triage before adding more); area ownership per `ROLES.md`; cross-module/protocol/claims/auth/licence change = plan first + Christian's OK.

## Cost discipline

Credits beyond allowance and Fast/Ultrafast multipliers are metered extras — buy deliberately, no auto-top-up [auto-purchase behaviour UNVERIFIED]. If Plus caps repeatedly block paid lab-pilot delivery, compare Pro ($100 ≈ 1,990 MXN) vs Cursor/Grok Premium on measured `/status` limit-hits over 2–4 weeks, not vibes. Keep heavy ChatGPT reasoning out of the shared allowance during validation/pilot weeks. Dataset downloads and long pipeline runs are local compute, not agent allowance — schedule them so agents review aggregates, not babysit downloads.
