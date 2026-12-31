# Integration handoff

Codex coordination, 2026-12-31 UTC. Owner decisions authorize strict resume/new run IDs/cumulative failures in #604/#639, a single paired-ablation candidate, and review of #674/#677. Antigravity retains review and merge responsibility for Codex branches; no merge performed here.

- #684 is merged; its current-main Popen tests cover the closed unmerged #654/#679 alternatives. No replacement needed.
- #604/#639 exact-head checks passed at the heads previously inspected. A follow-up was requested for case-insensitive DataType handling in the #639 cohort reader; recheck the new head and CI if changed. Merge #604 first, then re-evaluate #639 against main.
- #681 reconciliation is in progress. Keep #652/#671 open as duplicates; review the final exact head before any merge.
- #635/#682 remain blocked for selection pending independent security-owner disposition. No self-approval or security-control changes.
- #674/#677: coordinate with Claude owners; review exact heads, main checks and dependency order after room updates. #587 is merged; #625 remains open and has not been authorized as a replacement for held #624/#686.

Keep all owner-held PRs and their descendants unmerged. No raw recordings, credentials, force pushes or history rewrites. HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
