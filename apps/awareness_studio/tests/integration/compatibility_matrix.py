"""Build a reproducible compatibility matrix for Command Centre E2E runs.

Distinguishes real FastAPI + real browser coverage from FastAPI TestClient
checks, mocked probes (such as WebXR rejection), offline-aborted external CDNs,
unmounted extensions, and untested physical hardware or browsers.
"""
from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any


def _git_info(repo_root: Path) -> dict[str, Any]:
    def _run(*args: str) -> str | None:
        try:
            proc = subprocess.run(
                ["git", "-C", str(repo_root), *args],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            return proc.stdout.strip() if proc.returncode == 0 else None
        except OSError:
            return None

    sha = _run("rev-parse", "HEAD")
    branch = _run("rev-parse", "--abbrev-ref", "HEAD")
    status = _run("status", "--porcelain")
    return {
        "sha": sha,
        "branch": branch,
        "dirty": bool(status) if status is not None else None,
    }


def _check_status(report: dict[str, Any], check_id: str) -> str:
    checks = report.get("checks", {})
    entry = checks.get(check_id)
    if not isinstance(entry, dict):
        return "NOT_RUN"
    status = str(entry.get("status", "UNKNOWN")).upper()
    return status


def _defect_note(report: dict[str, Any], defect_id: str) -> str:
    for item in report.get("defects", []):
        if item.get("id") == defect_id:
            return f"{item.get('severity', 'UNKNOWN')}: {item.get('summary', '')}"
    return ""


def build_compatibility_matrix(
    reports: list[dict[str, Any]],
    *,
    repo_root: Path | None = None,
    api_checks_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Combine one or more harness JSON reports into a structured matrix."""
    root = repo_root or Path(__file__).resolve().parents[4]
    browser_targets: list[dict[str, Any]] = []
    defects_by_id: dict[str, dict[str, Any]] = {}
    external_aborted: set[str] = set()

    for report in reports:
        env = report.get("environment", {})
        fixture_mode = report.get("fixtureMode", "unknown")
        browser_name = env.get("browserProduct", "unknown")
        browser_ver = env.get("browserVersion", "unknown")
        target_id = f"{browser_name}@{browser_ver}:{fixture_mode}"

        defects = report.get("defects", [])
        for defect in defects:
            did = str(defect.get("id", "unknown"))
            existing = defects_by_id.get(did)
            entry = {
                "id": did,
                "owner": defect.get("owner", "unknown"),
                "severity": defect.get("severity", "medium"),
                "file": defect.get("file", ""),
                "summary": defect.get("summary", ""),
                "evidence": defect.get("evidence", ""),
                "reproduced_in": [target_id],
            }
            if existing is None:
                defects_by_id[did] = entry
            elif target_id not in existing["reproduced_in"]:
                existing["reproduced_in"].append(target_id)

        for url in report.get("externalRequestsBlocked", []):
            external_aborted.add(str(url))

        ext = report.get("extensions", {})
        browser_targets.append({
            "target_id": target_id,
            "mode": "REAL_FASTAPI_REAL_BROWSER_CDP",
            "fixture_mode": fixture_mode,
            "platform": env.get("platform", platform.platform()),
            "node_version": env.get("nodeVersion"),
            "browser_product": browser_name,
            "browser_version": browser_ver,
            "base_url": report.get("baseUrl"),
            "checks": {
                cid: {
                    "status": info.get("status"),
                    "detail": info.get("detail", ""),
                }
                for cid, info in sorted(report.get("checks", {}).items())
            },
            "extensions": ext,
            "runtime_errors_count": len(report.get("runtimeErrors", [])),
            "console_errors_count": len(report.get("consoleErrors", [])),
            "same_origin_failures_count": len(report.get("sameOriginFailures", [])),
            "defects_reproduced": [d.get("id") for d in defects],
        })

    rows: list[dict[str, Any]] = [
        {
            "surface": "FastAPI backend routes, headers & synthetic inventory contracts",
            "coverage_mode": "REAL_FASTAPI_TESTCLIENT",
            "status": (api_checks_summary or {}).get("status", "NOT_RUN"),
            "notes": (api_checks_summary or {}).get(
                "notes",
                "Run pytest tests/integration/test_command_center_e2e.py to populate.",
            ),
        },
    ]

    for target in browser_targets:
        checks = target["checks"]
        failed = [k for k, v in checks.items() if v["status"] == "FAIL"]
        defect_cnt = len(target["defects_reproduced"])
        status = "FAIL" if failed else ("PASS_WITH_REPORTED_DEFECTS" if defect_cnt else "PASS")
        rows.append({
            "surface": (
                f"{target['browser_product']} {target['browser_version']} "
                f"({target['platform']}, fixture={target['fixture_mode']})"
            ),
            "coverage_mode": "REAL_FASTAPI_REAL_BROWSER_CDP",
            "status": status,
            "notes": (
                f"{len(checks)} check groups; failed={failed or 'none'}; "
                f"reproduced_defects={target['defects_reproduced'] or 'none'}; "
                f"ext_700={target['extensions'].get('pr700_spatial_graph', {}).get('status', 'NOT_CHECKED')}; "
                f"ext_701={target['extensions'].get('pr701_sci_viz', {}).get('status', 'NOT_CHECKED')}"
            ),
        })

    rows.extend([
        {
            "surface": "WebXR session rejection / unsupported state (NTSSpatialCommand)",
            "coverage_mode": "MOCKED_PROBE_IN_REAL_BROWSER",
            "status": (
                "DEFECT_REPRODUCED"
                if "NTS-DEFECT-XR-UNLOCK" in defects_by_id
                else ("PASS" if any(_check_status(r, "spatial_canvas_and_xr") == "PASS" for r in reports) else "NOT_RUN")
            ),
            "notes": _defect_note(reports[0], "NTS-DEFECT-XR-UNLOCK") if reports and "NTS-DEFECT-XR-UNLOCK" in defects_by_id else (
                "Synthetic detached-container probe; does not exercise a physical headset or native WebXR runtime."
            ),
        },
        {
            "surface": "External CDN libraries in Atlas sub-viewers (Three.js / Plotly / jsDelivr)",
            "coverage_mode": "OFFLINE_ABORTED_EXTERNAL",
            "status": "NOT_TESTED_OFFLINE",
            "notes": (
                f"Aborted {len(external_aborted)} non-loopback URL(s) to preserve offline determinism; "
                "vendored CDN rendering is covered separately by .github/workflows/page-checks.yml (NTS_PAGE_LIBS)."
            ),
        },
        {
            "surface": "Physical WebXR headset (Quest / Vision Pro / OpenXR)",
            "coverage_mode": "HARDWARE_GATED",
            "status": "NOT_TESTED_HARDWARE",
            "notes": "Requires physical secure-context XR device testing outside headless CI.",
        },
        {
            "surface": "Firefox (Gecko), Safari / iOS WebKit, Android Chrome touch hardware",
            "coverage_mode": "CROSS_BROWSER_DEVICE",
            "status": "NOT_TESTED_PLATFORM",
            "notes": "Desktop/mobile viewport emulation ran on Chromium/Edge only; real touch/non-Blink engines remain open.",
        },
        {
            "surface": "Assistive technologies (NVDA / VoiceOver / screen-reader announcement flow)",
            "coverage_mode": "MANUAL_A11Y",
            "status": "NOT_TESTED_MANUAL",
            "notes": "Automated checks verify ARIA attributes, keyboard events, and :focus-visible styles only.",
        },
        {
            "surface": "Real empirical EEG/fMRI/HCP recordings & live LLM / external APIs",
            "coverage_mode": "OUT_OF_SCOPE_GOVERNANCE",
            "status": "NOT_APPLICABLE_BY_POLICY",
            "notes": "Synthetic fixtures only; no raw recordings, paid services, or live API keys used.",
        },
    ])

    return {
        "schema_version": "nts-command-center-compat-matrix/v1",
        "standing": "HOLD / CONDITIONAL",
        "scientific_pass": False,
        "asankhata_firewall_intact": True,
        "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY",
        "repository": _git_info(root),
        "python": sys.version.split()[0],
        "host_platform": platform.platform(),
        "matrix": rows,
        "browser_targets": browser_targets,
        "defects": list(defects_by_id.values()),
        "external_requests_blocked": sorted(external_aborted),
    }


def render_markdown(matrix: dict[str, Any]) -> str:
    """Render the compatibility matrix as a compact Markdown report."""
    repo = matrix.get("repository", {})
    lines = [
        "# Command Centre Integration Compatibility Matrix",
        "",
        f"- **Schema:** `{matrix['schema_version']}`",
        f"- **Standing:** `{matrix['standing']}` · `scientific_pass={str(matrix['scientific_pass']).lower()}` · "
        f"`asankhata_firewall_intact={str(matrix['asankhata_firewall_intact']).lower()}` · `{matrix['numerical_mode']}`",
        f"- **Repository SHA:** `{repo.get('sha') or 'unknown'}` (branch: `{repo.get('branch') or 'unknown'}`, dirty: `{repo.get('dirty')}`)",
        f"- **Python / Host:** `{matrix.get('python')}` on `{matrix.get('host_platform')}`",
        "",
        "## Coverage Matrix",
        "",
        "| Surface | Coverage Mode | Status | Notes |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for row in matrix.get("matrix", []):
        notes = str(row.get("notes", "")).replace("|", "\\|")
        lines.append(
            f"| {row['surface']} | `{row['coverage_mode']}` | **{row['status']}** | {notes} |"
        )

    defects = matrix.get("defects", [])
    lines.extend(["", "## Reproduced Defects Reported to Owners", ""])
    if not defects:
        lines.append("None reproduced in the recorded run(s).")
    else:
        lines.extend([
            "| ID | Owner | Severity | File | Summary | Reproduced In |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ])
        for defect in defects:
            summary = str(defect.get("summary", "")).replace("|", "\\|")
            repro = ", ".join(defect.get("reproduced_in", []))
            lines.append(
                f"| `{defect['id']}` | {defect['owner']} | `{defect['severity']}` | "
                f"`{defect['file']}` | {summary} | `{repro}` |"
            )

    blocked = matrix.get("external_requests_blocked", [])
    if blocked:
        lines.extend(["", "## Offline-Aborted External Requests", ""])
        for url in blocked:
            lines.append(f"- `{url}`")

    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", nargs="+", required=True, help="Harness JSON report files")
    parser.add_argument("--json-out", required=True, help="Output JSON matrix path")
    parser.add_argument("--md-out", required=True, help="Output Markdown matrix path")
    parser.add_argument("--repo-root", default=None, help="Repository root for git provenance")
    parser.add_argument("--api-status", default="NOT_RUN", help="Status for FastAPI TestClient checks")
    parser.add_argument("--api-notes", default="", help="Notes for FastAPI TestClient checks")
    args = parser.parse_args(argv)

    reports = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.inputs]
    api_summary = {"status": args.api_status, "notes": args.api_notes or "FastAPI TestClient contract checks"} if args.api_notes or args.api_status != "NOT_RUN" else None
    matrix = build_compatibility_matrix(
        reports,
        repo_root=Path(args.repo_root) if args.repo_root else None,
        api_checks_summary=api_summary,
    )
    json_out = Path(args.json_out)
    md_out = Path(args.md_out)
    json_out.parent.mkdir(parents=True, exist_ok=True)
    md_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(matrix, indent=2), encoding="utf-8")
    md_out.write_text(render_markdown(matrix), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
