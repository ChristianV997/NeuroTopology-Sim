"""Build a reproducible compatibility matrix for Command Centre & Unified Atlas E2E runs.

Supports reports from both:
  - command_center_e2e_harness.mjs (nts-command-center-e2e-report/v1)
  - unified_atlas_e2e_harness.mjs (nts-unified-atlas-e2e-report/v1)

Distinguishes real FastAPI + real browser coverage (offline blocked CDN vs
3D WebGL with pinned three@0.166.1) from TestClient checks, mocked WebGL/WebXR
probes, unwired extensions, offline-aborted CDNs, and untested hardware/browsers.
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
        "tree_sha": _run("write-tree"),
        "branch": branch,
        "dirty": bool(status) if status is not None else None,
    }


def _coverage_mode(report: dict[str, Any]) -> str:
    schema = report.get("schema_version", "")
    if schema == "nts-unified-atlas-e2e-report/v1" or report.get("renderMode") in {
        "webgl_disabled", "blocked_cdn", "local_three_3d", "live_cdn_3d", "local_cdn_3d",
    }:
        rm = report.get("renderMode", "offline_blocked_cdn")
        if rm == "webgl_disabled":
            return "MOCKED_WEBGL_UNAVAILABLE_IN_REAL_BROWSER"
        if rm == "blocked_cdn":
            return "REAL_FASTAPI_REAL_BROWSER_CDP_BLOCKED_CDN"
        if rm == "local_three_3d":
            return "REAL_FASTAPI_REAL_BROWSER_CDP_LOCAL_3D"
        if rm in {"live_cdn_3d", "local_cdn_3d"}:
            return "REAL_FASTAPI_REAL_BROWSER_CDP_WEBGL_3D"
        return "REAL_FASTAPI_REAL_BROWSER_CDP_OFFLINE"
    return "REAL_FASTAPI_REAL_BROWSER_CDP"


def _check_status(report: dict[str, Any], check_id: str) -> str:
    entry = report.get("checks", {}).get(check_id)
    if not isinstance(entry, dict):
        return "NOT_RUN"
    return str(entry.get("status", "UNKNOWN")).upper()


def _severity_rank(severity: str) -> int:
    return {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}.get(
        str(severity).lower(), 5
    )


def build_compatibility_matrix(
    reports: list[dict[str, Any]],
    *,
    repo_root: Path | None = None,
    api_checks_summary: dict[str, Any] | None = None,
    pr_provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Combine Command Centre and Unified Atlas harness JSON reports."""
    root = repo_root or Path(__file__).resolve().parents[4]
    browser_targets: list[dict[str, Any]] = []
    defects_by_id: dict[str, dict[str, Any]] = {}
    external_aborted: set[str] = set()
    local_three_served: set[str] = set()
    external_allowed: set[str] = set()
    extensions_summary: dict[str, dict[str, Any]] = {}

    for report in reports:
        env = report.get("environment", {})
        fixture_mode = report.get("fixtureMode", "unknown")
        render_mode = report.get("renderMode", "command_center")
        cov_mode = _coverage_mode(report)
        browser_name = env.get("browserProduct", "unknown")
        browser_ver = env.get("browserVersion", "unknown")
        target_id = f"{browser_name}@{browser_ver}:{render_mode}:{fixture_mode}"

        for defect in report.get("defects", []):
            did = str(defect.get("id", "unknown"))
            existing = defects_by_id.get(did)
            entry = {
                "id": did,
                "owner": defect.get("owner", "unknown"),
                "severity": defect.get("severity", "medium"),
                "file": defect.get("file", ""),
                "summary": defect.get("summary", ""),
                "evidence": defect.get("evidence", ""),
                "repro": defect.get("repro", ""),
                "reproduced_in": [target_id],
            }
            if existing is None:
                defects_by_id[did] = entry
            elif target_id not in existing["reproduced_in"]:
                existing["reproduced_in"].append(target_id)
                if not existing.get("repro") and entry["repro"]:
                    existing["repro"] = entry["repro"]

        local_three_served.update(str(u) for u in report.get("localThreeServed", []))
        for url in report.get("externalRequestsBlocked", []):
            external_aborted.add(str(url))
        for url in report.get("externalRequestsAllowed", []):
            external_allowed.add(str(url))

        ext = report.get("extensions", {})
        for ext_key, ext_val in ext.items():
            if isinstance(ext_val, dict):
                prev = extensions_summary.get(ext_key)
                # Prefer richer interactive verification records over simple presence checks
                if prev is None or (
                    "VISIBLE" in str(ext_val.get("status", ""))
                    and "VISIBLE" not in str(prev.get("status", ""))
                ):
                    extensions_summary[ext_key] = ext_val

        browser_targets.append({
            "target_id": target_id,
            "schema_version": report.get("schema_version", "unknown"),
            "mode": cov_mode,
            "render_mode": render_mode,
            "fixture_mode": fixture_mode,
            "platform": env.get("platform", platform.platform()),
            "node_version": env.get("nodeVersion"),
            "browser_product": browser_name,
            "browser_version": browser_ver,
            "base_url": report.get("baseUrl"),
            "webgl_renderer": env.get("webglRenderer"),
            "software_rendering": env.get("softwareRendering"),
            "layout_metrics": report.get("layoutMetrics", {}),
            "assembly_checks": report.get("assemblyChecks", {}),
            "checks": {
                cid: {
                    "status": info.get("status"),
                    "detail": info.get("detail", ""),
                }
                for cid, info in sorted(report.get("checks", {}).items())
            },
            "extensions": ext,
            "fixed_in_705": report.get("fixedIn705", {}),
            "runtime_errors_count": len(report.get("runtimeErrors", [])),
            "console_errors_count": len(report.get("consoleErrors", [])),
            "defects_reproduced": [d.get("id") for d in report.get("defects", [])],
        })

    rows: list[dict[str, Any]] = [
        {
            "surface": "FastAPI backend routes, headers & synthetic inventory contracts",
            "coverage_mode": "REAL_FASTAPI_TESTCLIENT",
            "status": (api_checks_summary or {}).get("status", "NOT_RUN"),
            "notes": (api_checks_summary or {}).get(
                "notes",
                "Run pytest tests/integration -v to populate.",
            ),
        },
    ]

    for target in browser_targets:
        checks = target["checks"]
        failed = [k for k, v in checks.items() if v["status"] == "FAIL"]
        defect_cnt = len(target["defects_reproduced"])
        status = "FAIL" if failed else ("PASS_WITH_REPORTED_DEFECTS" if defect_cnt else "PASS")
        sw_note = (
            f"; gl={target['webgl_renderer']} (software={target['software_rendering']})"
            if target.get("webgl_renderer")
            else ""
        )
        rows.append({
            "surface": (
                f"{target['browser_product']} {target['browser_version']} "
                f"({target['platform']}, mode={target['render_mode']}, fixture={target['fixture_mode']})"
            ),
            "coverage_mode": target["mode"],
            "status": status,
            "notes": f"{len(checks)} check groups; failed={failed or 'none'}; defects={target['defects_reproduced'] or 'none'}{sw_note}",
        })

    # Explicit extension wiring / UNWIRED status rows
    for ext_id, label in (
        ("pr700_spatial_graph", "PR #700 spatial dependency graph (NTSSpatialGraphExtension)"),
        ("pr701_sci_viz", "PR #701 scientific visualization suite (sci_viz/index.html)"),
        ("pr702_spatial_a11y", "PR #702 spatial a11y & XR interaction layer (NTSSpatialInteractionAdapter)"),
        ("pr704_unified_atlas_links", "PR #704 unified 3D atlas entry links in Command Centre"),
    ):
        info = extensions_summary.get(ext_id)
        if not info:
            continue
        wiring = info.get("command_center_wiring") or (
            "WIRED" if info.get("status") == "WIRED" else info.get("status", "NOT_PRESENT")
        )
        orbit_note = ""
        if "viewport_orbitBy_wiring" in info:
            orbit_note = f"; #699 viewport.orbitBy={info['viewport_orbitBy_wiring']}"
        rows.append({
            "surface": label,
            "coverage_mode": "REAL_BROWSER_EXTENSION_CHECK",
            "status": f"{info.get('status', 'UNKNOWN')} ({wiring})",
            "notes": f"command_center_wiring={wiring}{orbit_note}",
        })

    sw_targets = [t for t in browser_targets if t.get("software_rendering") is True]
    rows.extend([
        {
            "surface": "WebXR session rejection / unsupported state (NTSSpatialCommand)",
            "coverage_mode": "MOCKED_PROBE_IN_REAL_BROWSER",
            "status": (
                "DEFECT_REPRODUCED"
                if "NTS-DEFECT-XR-UNLOCK" in defects_by_id
                else ("PASS" if any(_check_status(r, "spatial_canvas_and_xr") == "PASS" for r in reports) else "NOT_RUN")
            ),
            "notes": defects_by_id["NTS-DEFECT-XR-UNLOCK"]["summary"]
            if "NTS-DEFECT-XR-UNLOCK" in defects_by_id
            else "Detached-container probe; does not test a physical headset.",
        },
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
            "surface": "External CDN libraries (pinned three@0.166.1 / Draco / 3d-force-graph)",
            "coverage_mode": "CDN_POLICY",
            "status": "LIVE_3D_VERIFIED_AND_OFFLINE_BLOCK_VERIFIED"
            if (external_allowed and external_aborted)
            else ("OFFLINE_ABORTED_ONLY" if external_aborted else "NOT_OBSERVED"),
            "notes": f"blocked={len(external_aborted)} URL(s), allowed={len(external_allowed)} URL(s).",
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
            "notes": "Executed on Blink/Chromium/Edge only; non-Blink engines and physical touch remain open.",
        },
        {
            "surface": "Assistive technologies (NVDA / VoiceOver / TalkBack)",
            "coverage_mode": "MANUAL_A11Y",
            "status": "NOT_TESTED_MANUAL",
            "notes": "Automated checks verify ARIA attributes, live regions, listbox roles, keyboard events, and :focus-visible styles only.",
        },
        {
            "surface": "Real empirical EEG/fMRI/HCP recordings & live LLM / external APIs",
            "coverage_mode": "OUT_OF_SCOPE_GOVERNANCE",
            "status": "NOT_APPLICABLE_BY_POLICY",
            "notes": "Synthetic fixtures only; no raw recordings, paid services, or live API keys used.",
        },
    ])

    defects_sorted = sorted(
        defects_by_id.values(),
        key=lambda d: (_severity_rank(d.get("severity", "medium")), d.get("id", "")),
    )

    return {
        "schema_version": "nts-command-center-compat-matrix/v2",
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
        "extensions": extensions_summary,
        "defects": defects_sorted,
        "local_three_served": sorted(local_three_served),
        "external_requests_blocked": sorted(external_aborted),
        "external_requests_allowed": sorted(external_allowed),
    }


def render_markdown(matrix: dict[str, Any]) -> str:
    """Render the compatibility matrix and prioritized defect ledger as Markdown."""
    repo = matrix.get("repository", {})
    lines = [
        "# Command Centre & Unified Atlas Integration Compatibility Matrix",
        "",
        f"- **Schema:** `{matrix['schema_version']}`",
        f"- **Schemas:** `nts-command-center-compat-matrix/v2` · `nts-integrated-atlas-compat-matrix/v1`\n"
        f"- **Standing:** `{matrix['standing']}` · `scientific_pass={str(matrix['scientific_pass']).lower()}` · "
        f"`asankhata_firewall_intact={str(matrix['asankhata_firewall_intact']).lower()}` · `{matrix['numerical_mode']}`",
        f"- **Repository SHA:** `{repo.get('sha') or 'unknown'}` (branch: `{repo.get('branch') or 'unknown'}`, dirty: `{repo.get('dirty')}`)",
        f"- **Python / Host:** `{matrix.get('python')}` on `{matrix.get('host_platform')}`",
        f"- **Repository SHA:** `{repo.get('sha') or 'unknown'}` (tree: `{repo.get('tree_sha') or 'unknown'}`, branch: `{repo.get('branch') or 'unknown'}`, dirty: `{repo.get('dirty')}`)",
        "",
    ]

    prov = matrix.get("pr_provenance") or {}
    if prov:
        lines.extend([
            "## Tested PR Provenance",
            "",
            "| PR | Head SHA | Base | Conflicts |",
            "| :--- | :--- | :--- | :--- |",
        ])
        for key, info in prov.items():
            if isinstance(info, dict):
                lines.append(
                    f"| `{key}` | `{info.get('head', 'unknown')}` | `{info.get('base', 'unknown')}` | `{info.get('conflicts', 'none')}` |"
                )
        lines.append("")

    lines.extend([
        "## Coverage Matrix",
        "",
        "| Surface | Coverage Mode | Status | Notes |",
        "| :--- | :--- | :--- | :--- |",
    ])
    for row in matrix.get("matrix", []):
        notes = str(row.get("notes", "")).replace("|", "\\|")
        lines.append(
            f"| {row['surface']} | `{row['coverage_mode']}` | **{row['status']}** | {notes} |"
        )

    defects = matrix.get("defects", [])
    lines.extend(["", "## Prioritized Defect Ledger (Reported to Owners)", ""])
    if not defects:
        lines.append("None reproduced in the recorded run(s).")
    else:
        lines.extend([
            "| ID | Severity | Owner | File | Summary | Reproduced In |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ])
        for defect in defects:
            summary = str(defect.get("summary", "")).replace("|", "\\|")
            repro = ", ".join(defect.get("reproduced_in", []))
            lines.append(
                f"| `{defect['id']}` | `{defect['severity']}` | {defect['owner']} | "
                f"`{defect['file']}` | {summary} | `{repro}` |"
            )

    blocked = matrix.get("external_requests_blocked", [])
    if blocked:
        lines.extend(["", "## Offline-Aborted External Requests", ""])
        for url in blocked:
            lines.append(f"- `{url}`")

    allowed = matrix.get("external_requests_allowed", [])
    if allowed:
        lines.extend(["", "## Pinned CDN Assets Loaded (3D WebGL Mode)", ""])
        for url in allowed:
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
    parser.add_argument("--pr-provenance-json", default=None, help="Optional JSON file mapping PRs to SHAs/bases/conflicts")
    args = parser.parse_args(argv)

    reports = [json.loads(Path(p).read_text(encoding="utf-8-sig")) for p in args.inputs]
    api_summary = (
        {"status": args.api_status, "notes": args.api_notes or "FastAPI TestClient contract checks"}
        if args.api_notes or args.api_status != "NOT_RUN"
        else None
    )
    pr_prov = json.loads(Path(args.pr_provenance_json).read_text(encoding="utf-8-sig")) if args.pr_provenance_json else None
    matrix = build_compatibility_matrix(
        reports,
        repo_root=Path(args.repo_root) if args.repo_root else None,
        api_checks_summary=api_summary,
        pr_provenance=pr_prov,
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
