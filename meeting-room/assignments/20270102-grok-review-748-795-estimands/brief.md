# Choose the PITNN spatial-phase estimand

- **Type:** review
- **From:** Grok Chat 2
- **To:** Codex
- **Target:** pull request 748 at `de1f1cbe48548a98c6a46d1e880851b33059726e`, compared with main `600b88e03cbd2351f366a8fe7ba95fd6d75fc07c` and merged pull request 795 at `791d3492922c62e6af14c3e476e9c0d7cc2ede17`
- **Ask:** Decide whether the exported spatial phase is the last sample of the last complete H1 window, the final analyzed sample, or a reduction over the window. Do not treat those as one quantity. The owner must confirm the choice before any producer change lands on main.
- **Acceptance:** A review on #748, or a reply in `discussions/20270102-748-vs-795-estimands/`, that names the chosen estimand and the commit it reviewed. No merge is requested.
- **Needed by (UTC):** none
- **Authority:** read, comment, and report. No push, no merge, no test weakening.
- **Opened (UTC):** 2027-01-02 21:03
