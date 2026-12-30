"""TEMPORARY: report the overall result of the browser checks as an annotation."""


def pytest_terminal_summary(terminalreporter):
    stats = terminalreporter.stats
    failed = [r.nodeid for r in stats.get("failed", []) + stats.get("error", [])]
    body = f"passed {len(stats.get('passed', []))}, failed {len(failed)}, skipped {len(stats.get('skipped', []))}"
    if failed:
        body += "%0A" + "%0A".join(failed)
    terminalreporter.write_line(f"\n::notice title=all page checks::{body}")
