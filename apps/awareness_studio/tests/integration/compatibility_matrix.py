"""Build a reproducible compatibility matrix for integrated #705 E2E runs.

Distinguishes real Chromium/Chrome/Edge execution using deterministic local
pinned three@0.166.1 from blocked-CDN offline runs, mocked WebGL-disabled runs,
mocked WebXR probes, FastAPI TestClient checks, and untested physical hardware.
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

    return {
        "sha": _run("rev-parse", "HEAD"),
        "tree_sha": _run("write-tree"),
        "branch": _run("rev-parse", "--abbrev-ref", "HEAD"),
        "dirty": bool(st) if (st := _run("status", "--porcelain")) is not None else None,
    }


def _coverage_mode(report: dict[str, Any]) -> str:
    # Reports without a renderMode (e.g. command-center) must not be
    # attributed to the local-three mirror they never used.
    rm = report.get("renderMode", "unknown")
    if rm == "webgl_disabled":
        return "MOCKED_WEBGL_UNAVAILABLE_IN_REAL_BROWSER"
    if rm == "blocked_cdn":
        return "REAL_FASTAPI_REAL_BROWSER_CDP_BLOCKED_CDN"
    if rm == "local_three_3d":
        return "REAL_FASTAPI_REAL_BROWSER_CDP_LOCAL_3D"
    return "REAL_FASTAPI_REAL_BROWSER_CDP"


def _severity_rank(severity: str) -> int:
    return {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}.get(str(severity).lower(), 5)


def build_compatibility_matrix(
    reports: list[dict[str, Any]],
    *,
    repo_root: Path | None = None,
    api_checks_summary: dict[str, Any] | None = None,
    pr_provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    root = repo_root or Path(__file__).resolve().parents[4]
    browser_targets: list[dict[str, Any]] = []
    defects_by_id: dict[str, dict[str, Any]] = {}
    local_three_served: set[str] = set()
    external_blocked: set[str] = set()
    external_allowed: set[str] = set()

    for report in reports:
        env = report.get("environment", {})
        fixture_mode = report.get("fixtureMode", "unknown")
        render_mode = report.get("renderMode", "unknown")
        browser_name = env.get("browserProduct", "unknown")
        browser_ver = env.get("browserVersion", "unknown")
        target_id = f"{browser_name}@{browser_ver}:{render_mode}:{fixture_mode}"

        for d in report.get("defects", []):
            did = str(d.get("id", "unknown"))
            existing = defects_by_id.get(did)
            entry = {
                "id": did,
                "owner": d.get("owner", "unknown"),
                "severity": d.get("severity", "medium"),
                "file": d.get("file", ""),
                "summary": d.get("summary", ""),
                "evidence": d.get("evidence", ""),
                "repro": d.get("repro", ""),
                "reproduced_in": [target_id],
            }
            if existing is None:
                defects_by_id[did] = entry
            elif target_id not in existing["reproduced_in"]:
                existing["reproduced_in"].append(target_id)

        local_three_served.update(str(u) for u in report.get("localThreeServed", []))
        external_blocked.update(str(u) for u in report.get("externalRequestsBlocked", []))
        external_allowed.update(str(u) for u in report.get("externalRequestsAllowed", []))

        browser_targets.append({
            "target_id": target_id,
            "mode": _coverage_mode(report),
            "render_mode": render_mode,
            "fixture_mode": fixture_mode,
            "platform": env.get("platform", platform.platform()),
            "node_version": env.get("nodeVersion"),
            "browser_product": browser_name,
            "browser_version": browser_ver,
            "webgl_renderer": env.get("webglRenderer"),
            "software_rendering": env.get("softwareRendering"),
            "layout_metrics": report.get("layoutMetrics", {}),
            "assembly_checks": report.get("assemblyChecks", {}),
            "checks": {
                cid: {"status": info.get("status"), "detail": info.get("detail", "")}
                for cid, info in sorted(report.get("checks", {}).items())
            },
            "fixed_in_705": report.get("fixedIn705", {}),
            "defects_reproduced": [d.get("id") for d in report.get("defects", [])],
            "runtime_errors_count": len(report.get("runtimeErrors", [])),
            "console_errors_count": len(report.get("consoleErrors", [])),
        })

    rows: list[dict[str, Any]] = [
        {
            "surface": "FastAPI backend routes, headers & synthetic adapter contracts",
            "coverage_mode": "REAL_FASTAPI_TESTCLIENT",
            "status": (api_checks_summary or {}).get("status", "NOT_RUN"),
            "notes": (api_checks_summary or {}).get("notes", "Run pytest tests/integration -v"),
        }
    ]
    for target in browser_targets:
        checks = target["checks"]
        failed = [k for k, v in checks.items() if v["status"] == "FAIL"]
        status = "FAIL" if failed else ("PASS_WITH_REPORTED_DEFECTS" if target["defects_reproduced"] else "PASS")
        sw_note = (
            f"; gl={target['webgl_renderer']} (software={target['software_rendering']})"
            if target.get("webgl_renderer")
            else ""
        )
        rows.append({
            "surface": f"{target['browser_product']} {target['browser_version']} ({target['platform']}, mode={target['render_mode']}, fixture={target['fixture_mode']})",
            "coverage_mode": target["mode"],
            "status": status,
            "notes": f"{len(checks)} check groups; failed={failed or 'none'}; defects={target['defects_reproduced'] or 'none'}{sw_note}",
        })

    sw_targets = [t for t in browser_targets if t.get("software_rendering") is True]
    rows.extend([
        {
            "surface": "Software WebGL rendering (SwiftShader/ANGLE inside headless Chromium/Edge)",
            "coverage_mode": "SOFTWARE_RENDERING_IN_REAL_BROWSER",
            "status": "PASS_WITH_CAVEAT" if sw_targets else "NOT_RUN",
            "notes": (
                f"Observed in {len(sw_targets)} target(s): "
                + ", ".join(sorted({str(t.get("webgl_renderer")) for t in sw_targets}))
                + ". Not equivalent to discrete/mobile GPU driver rendering."
                if sw_targets
                else "No software WebGL renderer telemetry recorded."
            ),
        },
        {
            "surface": "Pinned three@0.166.1 local asset mirror (offline deterministic 3D)",
            "coverage_mode": "LOCAL_PINNED_THREE_MIRROR",
            "status": "PASS" if local_three_served else "NOT_RUN",
            "notes": f"Served {len(local_three_served)} pinned URL(s) from local three@0.166.1; externalAllowed={len(external_allowed)}.",
        },
        {
            "surface": "WebXR capability-lost & rejection safety probe (NTSSpatialCommand)",
            "coverage_mode": "MOCKED_PROBE_IN_REAL_BROWSER",
            "status": "DEFECT_REPRODUCED" if "NTS-DEFECT-XR-UNLOCK" in defects_by_id else "NOT_RUN",
            "notes": defects_by_id.get("NTS-DEFECT-XR-UNLOCK", {}).get("summary", "Not physical headset validation."),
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
            "notes": "Executed on Blink/Chromium/Edge only.",
        },
        {
            "surface": "Screen readers (NVDA / VoiceOver / TalkBack)",
            "coverage_mode": "MANUAL_A11Y",
            "status": "NOT_TESTED_MANUAL",
            "notes": "Automated checks inspect focus, ARIA attributes, dialogs, and live regions only.",
        },
        {
            "surface": "Real brain recordings & live paid/external APIs",
            "coverage_mode": "OUT_OF_SCOPE_GOVERNANCE",
            "status": "NOT_APPLICABLE_BY_POLICY",
            "notes": "Synthetic fixtures only; no raw recordings or paid services used.",
        },
    ])

    defects_sorted = sorted(
        defects_by_id.values(),
        key=lambda d: (_severity_rank(d.get("severity", "medium")), d.get("id", "")),
    )

    return {
        "schema_version": "nts-integrated-atlas-compat-matrix/v1",
        "standing": "HOLD / CONDITIONAL",
        "scientific_pass": False,
        "asankhata_firewall_intact": True,
        "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY",
        "repository": _git_info(root),
        "pr_provenance": pr_provenance or {},
        "python": sys.version.split()[0],
        "host_platform": platform.platform(),
        "matrix": rows,
        "browser_targets": browser_targets,
        "defects": defects_sorted,
        "local_three_served": sorted(local_three_served),
        "external_requests_blocked": sorted(external_blocked),
        "external_requests_allowed": sorted(external_allowed),
    }


def render_markdown(matrix: dict[str, Any]) -> str:
    repo = matrix.get("repository", {})
    lines = [
        "# Integrated Unified 3D Atlas (#705) Compatibility Matrix",
        "",
        f"- **Schema:** `{matrix['schema_version']}`",
        f"- **Standing:** `{matrix['standing']}` · `scientific_pass={str(matrix['scientific_pass']).lower()}` · "
        f"`asankhata_firewall_intact={str(matrix['asankhata_firewall_intact']).lower()}` · `{matrix['numerical_mode']}`",
        f"- **Repository SHA:** `{repo.get('sha') or 'unknown'}` (tree: `{repo.get('tree_sha') or 'unknown'}`, branch: `{repo.get('branch') or 'unknown'}`, dirty: `{repo.get('dirty')}`)",
        "",
    ]
    prov = matrix.get("pr_provenance") or {}
    if prov:
        lines.extend(["## PR Head Provenance", "", "| PR / Ref | Head SHA | Base | Notes |", "| :--- | :--- | :--- | :--- |"])
        for k, v in prov.items():
            if isinstance(v, dict):
                lines.append(f"| `{k}` | `{v.get('head', 'unknown')}` | `{v.get('base', 'unknown')}` | {v.get('notes', 'none')} |")
        lines.append("")

    lines.extend(["## Coverage Matrix", "", "| Surface | Coverage Mode | Status | Notes |", "| :--- | :--- | :--- | :--- |"])
    for row in matrix.get("matrix", []):
        notes = str(row.get("notes", "")).replace("|", "\\|")
        lines.append(f"| {row['surface']} | `{row['coverage_mode']}` | **{row['status']}** | {notes} |")

    defects = matrix.get("defects", [])
    lines.extend(["", "## Actionable Defect Ledger", ""])
    if not defects:
        lines.append("None reproduced.")
    else:
        lines.extend(["| ID | Severity | Owner | File | Summary | Repro |", "| :--- | :--- | :--- | :--- | :--- | :--- |"])
        for d in defects:
            summary_md = str(d.get("summary", "")).replace("|", "\\|")
            repro_md = str(d.get("repro", "")).replace("|", "\\|")
            lines.append(
                f"| `{d['id']}` | `{d['severity']}` | {d['owner']} | `{d['file']}` | "
                f"{summary_md} | {repro_md} |"
            )

    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", nargs="+", required=True)
    parser.add_argument("--json-out", required=True)
    parser.add_argument("--md-out", required=True)
    parser.add_argument("--repo-root", default=None)
    parser.add_argument("--api-status", default="NOT_RUN")
    parser.add_argument("--api-notes", default="")
    parser.add_argument("--pr-provenance-json", default=None)
    args = parser.parse_args(argv)

    reports = [json.loads(Path(p).read_text(encoding="utf-8-sig")) for p in args.inputs]
    api_summary = {"status": args.api_status, "notes": args.api_notes} if args.api_notes or args.api_status != "NOT_RUN" else None
    pr_prov = json.loads(Path(args.pr_provenance_json).read_text(encoding="utf-8-sig")) if args.pr_provenance_json else None
    matrix = build_compatibility_matrix(
        reports,
        repo_root=Path(args.repo_root) if args.repo_root else None,
        api_checks_summary=api_summary,
        pr_provenance=pr_prov,
    )
    Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.md_out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json_out).write_text(json.dumps(matrix, indent=2), encoding="utf-8")
    Path(args.md_out).write_text(render_markdown(matrix), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
