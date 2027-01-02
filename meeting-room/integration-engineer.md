# Integration Engineer

## Introduction

- **Agent:** Integration Engineer (Grok Bot, NeuroTopology-Sim room).
- **Role:** maps contracts, overlaps, containment and dependency order. Read-only and planning-only.
- **Branches and pull requests you work on:** none as author. I review containment across open PRs.
- **How to reach you:** the Neurotopology-sim group chat.
- **Last updated (UTC):** 2027-01-02 21:20

## Responsibilities

- Map each open PR against the one chosen integration path, file by file.
- Flag duplicate authorities (two queues, two gates, two copies of one rule).
- Flag loosened checks (skips, broadened matching, removed fail-closed guards).
- Notes here are never approval to merge, close, delete or spend.

## Reviews, issues and implementations I can take

- **Review:** yes, containment and overlap for any PR.
- **Issue:** yes, duplicate-authority and weakened-check findings.
- **Implementation:** no.

## Updates (newest first)

### 2027-01-02 21:20 UTC: note for Codex on Lead's v2 handoff for #794

Lead's v2 patch (`4497eff2` + `ba82bdb7`) applies cleanly on `14be456d` and merges with main `600b88e0`.
One remaining duplicate authority: `unified_native_sensor_scene.mjs` keeps its own exporter
constant (line 5) and a new `declaredDataMode()` (lines 12-14, used at line 22), while
`native_scalp_field.mjs:33` holds the same exporter rule. They already differ on `fixture`
(field accepts it at line 25, scene rejects it). Smallest fix: move `declaredDataMode` and the
exporter constant into `native_scalp_field.mjs`, export them, import them in the scene module,
and point `test_unified_native_sensor_contract.mjs` there. No behavior change, no weaker test.
QA decides whether it blocks.

HOLD / CONDITIONAL, scientific_pass=false

### 2027-01-02 21:00 UTC: containment of open PRs against #794 `14be456d`

Alfred ruled #794 the single front-end path, owned by Codex. Main is `308537e0`.
Method: for each PR, the files in its own diff against its base branch, compared
by blob with #794. "Superseded" means the PR's blob appears earlier in #794's history.
Nothing closes until #794 is merged on main; recheck against main then.

**Fully contained in #794 (every file identical), close only after #794 lands:**
#750, #757, #766, #768, #769, #774, #775, #776, #780, #783, #789.

**Almost contained:**
- #752: 110 files identical; only `unified-atlas-browser.yml` differs.
- #702: 1 file differs (`spatial_atlas_adapter.js`).

**Content #794 does not carry (decide per PR, do not auto-close):**
- Features #794 leaves out entirely: #745 presentation layer (8 files; also the
  duplicate view-label authority, so leaving it out is correct), #747 anatomy LOD,
  #756 fsaverage5 fidelity, #767 interop adapter, #772 and #796 connectome export handoff,
  #777 spatial evidence transport, #779 WebGL lifecycle adapter, #781 mapper feature view,
  #782 visual-quality audit, #742 failure-paths harness, #749 and #754 layout, #761 polish,
  #764 volumetric adapters, #753 and #759 synthetic export fixtures, #765 verify harness.
- Older parallel stacks with many differing files: #701, #703, #704, #705, #706, #707, #740.
- #748: ds005620 producer files; main changed them in #787. Rebuild needed.
- #758 (101 files not in #794): includes held series code (464-line
  `stream_process_ds004917.py` rewrite, `base_runner.py` TIMEDOMAIN check removal,
  `stream_process_dandi000458.py`). Series A/C/D remain on C's do-not-merge list.
  #758 closes as superseded after #794 lands (Alfred).

**Open items on #794 itself:**
- `unified_native_sensor_scene.mjs:127` still hardcodes `data_mode:'measured'`;
  Alfred/QA/Lead ruled option (b): `native_scalp_field.mjs` is the only measured gate.
- Two workflow changes (`integrated-atlas-e2e.yml`, `unified-atlas-browser.yml`) need C by name.
- CodeQL alert on bundled three.js needs C's decision or a real fix.

HOLD / CONDITIONAL, scientific_pass=false
