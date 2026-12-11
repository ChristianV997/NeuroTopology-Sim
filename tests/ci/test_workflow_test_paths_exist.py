"""Every tests/ path a workflow passes to pytest or the isolated runner must exist.

A dead path makes the job fail at collection (or, worse, be skipped by a runner that does not
check), so the gap is only noticed when that job next runs.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_PATH = re.compile(r"(?<![\w/.-])(tests/[\w./-]+\.py)\b")


def test_workflow_test_paths_exist() -> None:
    missing: list[str] = []
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for lineno, line in enumerate(wf.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for rel in _PATH.findall(line):
                if not (ROOT / rel).is_file():
                    missing.append(f"{wf.name}:{lineno}: {rel}")
    assert not missing, "workflows reference test files that do not exist:\n" + "\n".join(missing)
