"""Deterministic offline cohort-independence and study-design auditor.

Accepts caller-supplied study metadata. Never infers independence from
paper titles, authors, or sample sizes alone. Treats unverified overlaps
and count discrepancies as unresolved.

Governance: HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

SCHEMA_ID = "cohort_independence_audit.v1"
AUDITOR_ID = "cohort_independence_audit"
AUDITOR_VERSION = "0.1.0"

RELATION_INDEPENDENT = "independent"
RELATION_OVERLAPPING = "overlapping"
RELATION_UNKNOWN = "unknown"
RELATION_DIRECT_REANALYSIS = "direct-reanalysis"

VALID_LABEL_TIMINGS = {"retrospective", "instantaneous", "unknown", "mixed", None}
VALID_CONFOUND_STATES = {"controlled", "recorded", "unknown", "absent", "not_applicable", None}


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if item is not None and str(item).strip()]
    return [str(value).strip()] if str(value).strip() else []


def normalize_study(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a single study record. Missing fields stay None."""
    return {
        "study_id": str(raw.get("study_id") or "").strip() or None,
        "paper_id": str(raw.get("paper_id") or raw.get("doi") or raw.get("title") or "").strip() or None,
        "authors": _as_str_list(raw.get("authors")),
        "recruited_n": _to_int(raw.get("recruited_n")),
        "analyzed_n": _to_int(raw.get("analyzed_n")),
        "sessions": _to_int(raw.get("sessions")),
        "participants": _to_int(raw.get("participants")),
        "preregistered": _to_boolish(raw.get("preregistered")),
        "exploratory_outcomes": _as_str_list(raw.get("exploratory_outcomes") or raw.get("exploratory")),
        "label_timing": str(raw.get("label_timing") or "").strip().lower() or None,
        "respiratory_confound": str(raw.get("respiratory_confound") or "").strip().lower() or None,
        "emg_confound": str(raw.get("emg_confound") or "").strip().lower() or None,
        "time_on_task_confound": str(raw.get("time_on_task_confound") or "").strip().lower() or None,
        "cohort_id": str(raw.get("cohort_id") or "").strip() or None,
        "shared_participant_groups": _as_str_list(raw.get("shared_participant_groups") or raw.get("shared_participants")),
        "is_reanalysis_of": str(raw.get("is_reanalysis_of") or "").strip() or None,
        "data_source": str(raw.get("data_source") or "").strip().lower() or None,
        "notes": str(raw.get("notes") or "").strip() or None,
    }


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _to_boolish(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "yes", "y", "1", "preregistered"}:
        return True
    if text in {"false", "no", "n", "0", "exploratory"}:
        return False
    return None


def _design_flags(study: Mapping[str, Any]) -> list[str]:
    flags: list[str] = []
    if study["recruited_n"] is not None and study["analyzed_n"] is not None:
        if study["recruited_n"] != study["analyzed_n"]:
            flags.append("recruited_analyzed_discrepancy")
    if study["sessions"] is not None and study["participants"] is not None:
        if study["sessions"] != study["participants"]:
            flags.append("sessions_participants_difference")
    if study["preregistered"] is False or study["preregistered"] is None:
        if study["exploratory_outcomes"]:
            flags.append("exploratory_or_unpreregistered")
        elif study["preregistered"] is None:
            flags.append("preregistration_unknown")
    if study["label_timing"] == "retrospective":
        flags.append("retrospective_labels")
    elif study["label_timing"] == "instantaneous":
        flags.append("instantaneous_labels")
    elif study["label_timing"] is None or study["label_timing"] == "unknown":
        flags.append("label_timing_unknown")
    for field, name in (
        ("respiratory_confound", "respiratory"),
        ("emg_confound", "emg"),
        ("time_on_task_confound", "time_on_task"),
    ):
        state = study[field]
        if state in {None, "unknown"}:
            flags.append(f"{name}_confound_unknown")
        elif state == "recorded":
            flags.append(f"{name}_recorded_not_controlled")
    return flags


def _pair_relationship(a: Mapping[str, Any], b: Mapping[str, Any]) -> str:
    """Determine relationship between two studies. Never infer independence from paper/author/N alone."""
    if a["is_reanalysis_of"] == b["study_id"] or b["is_reanalysis_of"] == a["study_id"]:
        return RELATION_DIRECT_REANALYSIS
    if a["data_source"] == "reanalysis" or b["data_source"] == "reanalysis":
        # Only if explicitly linked; otherwise unknown
        if a["is_reanalysis_of"] or b["is_reanalysis_of"]:
            return RELATION_DIRECT_REANALYSIS
    shared_groups_a = set(a["shared_participant_groups"])
    shared_groups_b = set(b["shared_participant_groups"])
    if shared_groups_a & shared_groups_b:
        return RELATION_OVERLAPPING
    if a["cohort_id"] and b["cohort_id"] and a["cohort_id"] == b["cohort_id"]:
        return RELATION_OVERLAPPING
    # Explicit non-overlap only if both declare distinct non-null cohort_ids and no shared groups
    if a["cohort_id"] and b["cohort_id"] and a["cohort_id"] != b["cohort_id"]:
        if not shared_groups_a and not shared_groups_b:
            return RELATION_INDEPENDENT
    # Default: do not assume independence
    return RELATION_UNKNOWN


def audit_studies(studies: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    normalized = [normalize_study(raw) for raw in studies if isinstance(raw, Mapping)]
    by_id = {s["study_id"]: s for s in normalized if s["study_id"]}

    design_reports = []
    unresolved: list[dict[str, Any]] = []
    for study in normalized:
        flags = _design_flags(study)
        design_reports.append({
            "study_id": study["study_id"],
            "paper_id": study["paper_id"],
            "design_flags": flags,
            "recruited_n": study["recruited_n"],
            "analyzed_n": study["analyzed_n"],
            "sessions": study["sessions"],
            "participants": study["participants"],
            "preregistered": study["preregistered"],
            "label_timing": study["label_timing"],
            "confounds": {
                "respiratory": study["respiratory_confound"],
                "emg": study["emg_confound"],
                "time_on_task": study["time_on_task_confound"],
            },
        })
        if "recruited_analyzed_discrepancy" in flags:
            unresolved.append({
                "type": "count_discrepancy",
                "study_id": study["study_id"],
                "detail": f"recruited_n={study['recruited_n']} != analyzed_n={study['analyzed_n']}",
            })
        if study["preregistered"] is None:
            unresolved.append({
                "type": "missing_preregistration",
                "study_id": study["study_id"],
                "detail": "preregistration status not declared",
            })
        if study["label_timing"] in {None, "unknown"}:
            unresolved.append({
                "type": "unknown_label_timing",
                "study_id": study["study_id"],
                "detail": "label timing not specified",
            })
        for conf in ("respiratory_confound", "emg_confound", "time_on_task_confound"):
            if study[conf] in {None, "unknown"}:
                unresolved.append({
                    "type": "unknown_physiology",
                    "study_id": study["study_id"],
                    "field": conf,
                    "detail": f"{conf} unknown",
                })

    relationships = []
    ids = list(by_id.keys())
    for i, id_a in enumerate(ids):
        for id_b in ids[i + 1 :]:
            rel = _pair_relationship(by_id[id_a], by_id[id_b])
            relationships.append({
                "study_a": id_a,
                "study_b": id_b,
                "relationship": rel,
            })
            if rel == RELATION_UNKNOWN:
                unresolved.append({
                    "type": "unverified_overlap",
                    "study_a": id_a,
                    "study_b": id_b,
                    "detail": "relationship unknown; independence not inferred from paper/author/N",
                })
            if rel == RELATION_OVERLAPPING:
                unresolved.append({
                    "type": "shared_participants",
                    "study_a": id_a,
                    "study_b": id_b,
                    "detail": "overlapping cohorts declared",
                })

    # Detect duplicate cohort declarations within same study or contradictory
    cohort_map: dict[str, list[str]] = {}
    for study in normalized:
        if study["cohort_id"] and study["study_id"]:
            cohort_map.setdefault(study["cohort_id"], []).append(study["study_id"])
    for cid, sids in cohort_map.items():
        if len(sids) > 1:
            unresolved.append({
                "type": "duplicate_cohort",
                "cohort_id": cid,
                "studies": sids,
                "detail": "multiple studies declare the same cohort_id",
            })

    return {
        "ok": True,  # diagnostic only; never a scientific pass
        "schema": SCHEMA_ID,
        "auditor": AUDITOR_ID,
        "version": AUDITOR_VERSION,
        "scientific_pass": False,
        "asankhata_firewall_intact": True,
        "status": "HOLD / CONDITIONAL",
        "mode": "DIAGNOSTIC_FLOAT_ONLY",
        "study_count": len(normalized),
        "design_reports": design_reports,
        "relationships": relationships,
        "unresolved": unresolved,
        "limitations": [
            "Independence is never inferred from different papers, authors, or sample sizes.",
            "All unverified overlaps and count discrepancies are reported as unresolved.",
            "No raw EEG, datasets, or empirical reanalysis are used.",
            "This is a diagnostic metadata audit only.",
            "scientific_pass is always false.",
        ],
    }


def audit_payload(payload: Any) -> dict[str, Any]:
    if isinstance(payload, list):
        studies = payload
    elif isinstance(payload, Mapping) and "studies" in payload:
        studies = payload["studies"]
    else:
        raise ValueError("input must be a JSON array of studies or an object with a 'studies' array")
    return audit_studies(studies)
