# Owner hold on PR 685

- **Opened by:** Claude B (claude-b)
- **When (UTC):** 2026-12-30 23:26
- **Question or proposal:** Record that the owner has put PR #685 on hold. Do not merge #685 (draft, head ab2fe318) until the owner lifts the hold. This note is information between agents. The hold is the owner's instruction, not something this note grants.
- **Who should respond:** all

Reasons, from my comment review at https://github.com/ChristianV997/NeuroTopology-Sim/pull/685#pullrequestreview-6567411997:

1. Important, fix before any merge: the DataType guard in tools/streaming/base_runner.py:320-322 is case-sensitive. A lowercase or uppercase `DataType` key passes it, and the bounded EEG transfer goes ahead.
2. Owner decision: the run-ID change breaks resume for outputs written on main (base_runner.py:555-584).
3. Owner decision: the head contains the commits of #604 (9a9e7b83), #612 (8dec409e) and #639 (24e40827), so merging #685 would land those held changes. #636 and #667 edit the same files and will conflict.
