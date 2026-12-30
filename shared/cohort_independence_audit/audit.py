"""Deterministic offline cohort-independence and study-design auditor.

Accepts caller-supplied study metadata. Never infers independence from
paper titles, authors, sample sizes, or distinct declared cohort_ids alone.
Requires explicit evidence for any status stronger than unknown.
Treats unverified overlaps, missing references, and count issues as unresolved.
Does not treat ordinary attrition (recruited > analyzed) as a contradiction.

Governance: HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Iterable, Mapping

SCHEMA_ID = "cohort_independence_audit.v4"
AUDITOR_ID = "cohort_independence_audit"
AUDITOR_VERSION = "0.4.2"

RELATION_DECLARED_SEPARATION = "declared-separation"
RELATION_EVIDENCED_SEPARATION = "evidenced-separation"  # retained name; never emitted from caller fields
RELATION_INDEPENDENTLY_VERIFIED_SEPARATION = "independently-verified-separation"
RELATION_KNOWN_OVERLAP = "known-overlap"
RELATION_REANALYSIS = "reanalysis"
RELATION_UNKNOWN = "unknown"
RELATION_CONFLICT = "conflict"  # asymmetric, contradictory, or ambiguous identity

# Study N cannot legitimately exceed this. Larger values are overflow, not counts.
_MAX_COUNT = 10**12

VALID_LABEL_TIMINGS = {"retrospective", "instantaneous", "unknown", "mixed", None}
VALID_CONFOUND_STATES = {"controlled", "recorded", "unknown", "absent", "not_applicable", None}
VALID_SEPARATION_EVIDENCE = {"none", "declared", "evidenced", "unknown", None}

_OVERLAP_CLAIMS = frozenset({
    "same_cohort", "overlapping", "known-overlap", "overlap", "reanalysis",
})
_SEPARATION_CLAIMS = frozenset({
    "independent", "evidenced-separation", "declared-separation",
    "independently-verified-separation",
})
VALID_CLAIMED_RELATIONSHIPS = _OVERLAP_CLAIMS | _SEPARATION_CLAIMS | {"unknown", None}


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if item is not None and str(item).strip()]
    return [str(value).strip()] if str(value).strip() else []


def _integral_within_bound(value: float) -> tuple[int | None, str | None]:
    """Accept only a finite non-negative integral float inside _MAX_COUNT. Never calls int() on nonfinite values."""
    if not math.isfinite(value):
        return None, "invalid_nonfinite_count"
    if value < 0:
        return None, "invalid_negative_count"
    if value > _MAX_COUNT:
        return None, "invalid_overflow_count"
    truncated = math.trunc(value)
    if value != truncated:
        return None, "invalid_fractional_count"
    return int(truncated), None


def _to_count(value: Any) -> tuple[int | None, str | None]:
    """Return (count or None, error flag or None).

    Rejects nonfinite, overflowing, fractional, negative, and non-numeric values
    without raising OverflowError.
    """
    if value is None or value == "":
        return None, None
    if isinstance(value, bool):
        return None, "invalid_count_type"
    try:
        if isinstance(value, float):
            return _integral_within_bound(value)
        if isinstance(value, int):
            if value < 0:
                return None, "invalid_negative_count"
            if value > _MAX_COUNT:
                return None, "invalid_overflow_count"
            return value, None
        text = str(value).strip()
        if not text:
            return None, None
        lowered = text.lower()
        if lowered.lstrip("+-") in {"nan", "inf", "infinity"}:
            return None, "invalid_nonfinite_count"
        if any(ch in lowered for ch in ".e"):
            return _integral_within_bound(float(text))
        ival = int(text)
        if ival < 0:
            return None, "invalid_negative_count"
        if ival > _MAX_COUNT:
            return None, "invalid_overflow_count"
        return ival, None
    except OverflowError:
        return None, "invalid_overflow_count"
    except (TypeError, ValueError):
        return None, "invalid_count_type"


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


def _normalize_design_enum(value: Any, allowed: set[str | None]) -> tuple[str | None, bool]:
    """Normalize recognized string labels only; invalid declarations stay unresolved.

    None and blank text are missing values. Non-string values and unsupported
    text become the canonical unknown state and retain a separate error flag.
    In particular, truthy objects are never coerced into known declarations.
    """
    if value is None:
        return None, False
    if type(value) is not str:
        return "unknown", True
    token = value.strip().lower()
    if not token:
        return None, False
    return (token, False) if token in allowed else ("unknown", True)


def normalize_study(raw: Mapping[str, Any], index: int = 0) -> dict[str, Any]:
    """Normalize a single study record. Missing fields stay None. Flags invalid counts."""
    rec_n, rec_err = _to_count(raw.get("recruited_n"))
    ana_n, ana_err = _to_count(raw.get("analyzed_n"))
    sess, sess_err = _to_count(raw.get("sessions"))
    part, part_err = _to_count(raw.get("participants"))
    design_states = {}
    invalid_design_fields = []
    sep_ev, sep_ev_invalid = _normalize_design_enum(raw.get("separation_evidence"), VALID_SEPARATION_EVIDENCE)
    if sep_ev_invalid:
        sep_ev = "unknown_evidence"
        invalid_design_fields.append("separation_evidence")
    claimed_relationship, claim_invalid = _normalize_design_enum(
        raw.get("claimed_relationship"), VALID_CLAIMED_RELATIONSHIPS
    )
    if claim_invalid:
        invalid_design_fields.append("claimed_relationship")
    for name, allowed in (
        ("label_timing", VALID_LABEL_TIMINGS),
        ("respiratory_confound", VALID_CONFOUND_STATES),
        ("emg_confound", VALID_CONFOUND_STATES),
        ("time_on_task_confound", VALID_CONFOUND_STATES),
    ):
        state, invalid = _normalize_design_enum(raw.get(name), allowed)
        design_states[name] = state
        if invalid:
            invalid_design_fields.append(name)
    return {
        "study_id": str(raw.get("study_id") or "").strip() or None,
        "paper_id": str(raw.get("paper_id") or raw.get("doi") or raw.get("title") or "").strip() or None,
        "authors": _as_str_list(raw.get("authors")),
        "recruited_n": rec_n,
        "analyzed_n": ana_n,
        "sessions": sess,
        "participants": part,
        "count_errors": [e for e in (rec_err, ana_err, sess_err, part_err) if e],
        "preregistered": _to_boolish(raw.get("preregistered")),
        "exploratory_outcomes": _as_str_list(raw.get("exploratory_outcomes") or raw.get("exploratory")),
        **design_states,
        "invalid_design_fields": invalid_design_fields,
        "cohort_id": str(raw.get("cohort_id") or "").strip() or None,
        "shared_participant_groups": _as_str_list(raw.get("shared_participant_groups") or raw.get("shared_participants")),
        "is_reanalysis_of": str(raw.get("is_reanalysis_of") or "").strip() or None,
        "separation_evidence": sep_ev,
        "data_source": str(raw.get("data_source") or "").strip().lower() or None,
        "notes": str(raw.get("notes") or "").strip() or None,
        # Separate interoperability fields (byte identity ≠ participant overlap ≠ evidence taxonomy)
        "byte_identity": str(raw.get("byte_identity") or raw.get("data_digest") or "").strip() or None,
        "participant_overlap": _as_str_list(raw.get("participant_overlap") or raw.get("explicit_overlap")),
        "evidence_taxonomy": str(raw.get("evidence_taxonomy") or "").strip().lower() or None,
        "claimed_relationship": claimed_relationship,
        "_index": index,
    }


def _design_flags(study: Mapping[str, Any]) -> list[str]:
    flags: list[str] = list(study.get("count_errors") or [])
    flags.extend(f"invalid_{field}" for field in study.get("invalid_design_fields", ()))
    rec = study["recruited_n"]
    ana = study["analyzed_n"]
    if rec is not None and ana is not None:
        if ana > rec:
            flags.append("contradictory_analyzed_exceeds_recruited")
        # ordinary attrition (ana < rec) is not a contradiction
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
    elif study["label_timing"] == "mixed":
        flags.append("mixed_labels")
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
    if study["separation_evidence"] in {None, "unknown", "unknown_evidence", "none"}:
        flags.append("separation_evidence_unknown_or_none")
    elif study["separation_evidence"] == "declared":
        flags.append("separation_evidence_declared_only")
    elif study["separation_evidence"] == "evidenced":
        # Caller label only. This auditor does not independently verify separation.
        flags.append("caller_declared_evidence_not_independently_verified")
    return flags


def _build_reanalysis_graph(studies: list[dict[str, Any]]) -> dict[str, set[str]]:
    """Map study_id -> set of direct reanalysis targets. Only for existing IDs."""
    ids = {s["study_id"] for s in studies if s["study_id"]}
    graph: dict[str, set[str]] = defaultdict(set)
    for s in studies:
        sid = s["study_id"]
        target = s["is_reanalysis_of"]
        if sid and target:
            graph[sid].add(target)
    return graph


def _is_transitive_reanalysis(a_id: str, b_id: str, graph: dict[str, set[str]]) -> bool:
    """True if a reaches b or b reaches a via reanalysis links (direct or transitive)."""
    def reaches(start: str, goal: str) -> bool:
        if start == goal:
            return False
        visited = set()
        stack = [start]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            for nxt in graph.get(cur, ()):
                if nxt == goal:
                    return True
                if nxt not in visited:
                    stack.append(nxt)
        return False
    return reaches(a_id, b_id) or reaches(b_id, a_id)


def _detect_cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    """Detect simple cycles in reanalysis graph. Returns list of cycles found."""
    cycles = []
    visited = set()
    rec_stack = set()
    path = []

    def dfs(node: str) -> None:
        visited.add(node)
        rec_stack.add(node)
        path.append(node)
        for nei in graph.get(node, ()):
            if nei not in visited:
                dfs(nei)
            elif nei in rec_stack:
                # cycle
                try:
                    idx = path.index(nei)
                    cycles.append(path[idx:] + [nei])
                except ValueError:
                    pass
        path.pop()
        rec_stack.remove(node)

    for node in list(graph.keys()):
        if node not in visited:
            dfs(node)
    return cycles


def _pair_relationship(
    a: Mapping[str, Any],
    b: Mapping[str, Any],
    graph: dict[str, set[str]],
    duplicate_ids: set[str],
) -> str:
    """Determine relationship.

    Distinct cohort_ids never verify independence. Caller separation_evidence,
    including the string "evidenced", is only a declaration. Independently
    verified separation is a separate status this auditor never emits.

    Duplicate study IDs are quarantined (conflict), never separation.
    A same_cohort/overlap claim against differing cohort IDs is a conflict
    and can never yield evidenced-separation.
    """
    a_id = a["study_id"]
    b_id = b["study_id"]
    if a_id and (a_id == b_id or a_id in duplicate_ids or (b_id and b_id in duplicate_ids)):
        return RELATION_CONFLICT
    if a_id and b_id and _is_transitive_reanalysis(a_id, b_id, graph):
        return RELATION_REANALYSIS
    if a["is_reanalysis_of"] == b_id or b["is_reanalysis_of"] == a_id:
        return RELATION_REANALYSIS
    overlap_a = set(a.get("participant_overlap") or [])
    overlap_b = set(b.get("participant_overlap") or [])
    shared_groups_a = set(a["shared_participant_groups"])
    shared_groups_b = set(b["shared_participant_groups"])
    explicit_overlap = bool(overlap_a & overlap_b) or bool(shared_groups_a & shared_groups_b)
    same_cohort = bool(a["cohort_id"] and b["cohort_id"] and a["cohort_id"] == b["cohort_id"])
    distinct_cohorts = bool(a["cohort_id"] and b["cohort_id"] and a["cohort_id"] != b["cohort_id"])
    claim_a = a.get("claimed_relationship")
    claim_b = b.get("claimed_relationship")
    claims = {c for c in (claim_a, claim_b) if c}
    if distinct_cohorts and (claims & _OVERLAP_CLAIMS):
        return RELATION_CONFLICT
    if claim_a and claim_b and claim_a != claim_b:
        if (claim_a in _SEPARATION_CLAIMS and claim_b in _OVERLAP_CLAIMS) or (
            claim_b in _SEPARATION_CLAIMS and claim_a in _OVERLAP_CLAIMS
        ):
            return RELATION_CONFLICT
    if explicit_overlap or same_cohort:
        return RELATION_KNOWN_OVERLAP
    if distinct_cohorts and not shared_groups_a and not shared_groups_b and not overlap_a and not overlap_b:
        return RELATION_DECLARED_SEPARATION
    return RELATION_UNKNOWN


def audit_studies(studies: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    if isinstance(studies, (str, bytes, Mapping)):
        raise ValueError("studies must be an iterable of study objects, not str, bytes, or mapping")
    normalized: list[dict[str, Any]] = []
    malformed: list[dict[str, Any]] = []
    for i, raw in enumerate(studies):
        if isinstance(raw, Mapping):
            normalized.append(normalize_study(raw, i))
        else:
            malformed.append({"index": i, "type": type(raw).__name__})
    # Flag duplicate study_ids without dropping, preserving original input indices
    id_to_indices: dict[str, list[int]] = defaultdict(list)
    for s in normalized:
        if s["study_id"]:
            id_to_indices[s["study_id"]].append(s["_index"])

    design_reports = []
    unresolved: list[dict[str, Any]] = []
    if malformed:
        unresolved.append({
            "type": "malformed_records",
            "detail": "non-object records flagged rather than dropped",
            "records": malformed,
        })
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
            "separation_evidence": study["separation_evidence"],
            "confounds": {
                "respiratory": study["respiratory_confound"],
                "emg": study["emg_confound"],
                "time_on_task": study["time_on_task_confound"],
            },
        })
        if not study["study_id"]:
            unresolved.append({
                "type": "missing_study_id",
                "index": study["_index"],
                "detail": "record lacks study_id; flagged rather than dropped",
            })
        if study["count_errors"]:
            unresolved.append({
                "type": "invalid_counts",
                "study_id": study["study_id"],
                "errors": study["count_errors"],
                "detail": "negative, fractional, or non-numeric counts rejected/flagged",
            })
        if "contradictory_analyzed_exceeds_recruited" in flags:
            unresolved.append({
                "type": "contradictory_counts",
                "study_id": study["study_id"],
                "detail": f"analyzed_n={study['analyzed_n']} > recruited_n={study['recruited_n']}",
            })
        if study["preregistered"] is None:
            unresolved.append({
                "type": "missing_preregistration",
                "study_id": study["study_id"],
                "detail": "preregistration status not declared",
            })
        for field in study["invalid_design_fields"]:
            unresolved.append({
                "type": "invalid_design_enum",
                "study_id": study["study_id"],
                "field": field,
                "detail": "unrecognized or non-string declaration; normalized to unknown",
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
        if study["separation_evidence"] in {None, "unknown", "unknown_evidence"}:
            unresolved.append({
                "type": "unknown_separation_evidence",
                "study_id": study["study_id"],
                "detail": "separation evidence missing or unrecognized; stronger status not granted",
            })
        if study["is_reanalysis_of"] and study["is_reanalysis_of"] not in id_to_indices:
            unresolved.append({
                "type": "missing_reanalysis_reference",
                "study_id": study["study_id"],
                "target": study["is_reanalysis_of"],
                "detail": "is_reanalysis_of points to non-existent study_id",
            })

    # Duplicate study IDs
    for sid, idxs in id_to_indices.items():
        if len(idxs) > 1:
            unresolved.append({
                "type": "duplicate_study_id",
                "study_id": sid,
                "indices": idxs,
                "detail": "duplicate study_id; records flagged rather than dropped",
            })

    # Reanalysis graph and cycles
    graph = _build_reanalysis_graph(normalized)
    cycles = _detect_cycles(graph)
    for cyc in cycles:
        unresolved.append({
            "type": "cyclic_reanalysis",
            "cycle": cyc,
            "detail": "cyclic is_reanalysis_of references detected",
        })

    # Pairwise relationships (only pairs with distinct study_ids; duplicates still processed but flagged)
    duplicate_ids = {sid for sid, idxs in id_to_indices.items() if len(idxs) > 1}
    relationships = []
    unique_studies = [s for s in normalized if s["study_id"]]
    # For duplicates, we still pair them but the flag covers it
    seen_pairs = set()
    for i, a in enumerate(unique_studies):
        for b in unique_studies[i + 1:]:
            pair_key = tuple(sorted([a["study_id"], b["study_id"]]))
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            rel = _pair_relationship(a, b, graph, duplicate_ids)
            relationships.append({
                "study_a": a["study_id"],
                "study_b": b["study_id"],
                "relationship": rel,
            })
            if rel == RELATION_UNKNOWN:
                unresolved.append({
                    "type": "unverified_relationship",
                    "study_a": a["study_id"],
                    "study_b": b["study_id"],
                    "detail": "relationship unknown; no independence inferred from cohort_id, paper, author, or N",
                })
            if rel == RELATION_KNOWN_OVERLAP:
                unresolved.append({
                    "type": "shared_participants",
                    "study_a": a["study_id"],
                    "study_b": b["study_id"],
                    "detail": "known overlap via shared groups or identical cohort_id",
                })
            if rel == RELATION_DECLARED_SEPARATION:
                unresolved.append({
                    "type": "declared_separation_only",
                    "study_a": a["study_id"],
                    "study_b": b["study_id"],
                    "detail": "distinct cohort_ids declared but no explicit evidence of participant independence",
                })
            if rel == RELATION_CONFLICT:
                ambiguous = a["study_id"] in duplicate_ids or b["study_id"] in duplicate_ids
                unresolved.append({
                    "type": "ambiguous_duplicate_study_id" if ambiguous else "contradictory_declaration",
                    "study_a": a["study_id"],
                    "study_b": b["study_id"],
                    "detail": (
                        "duplicate study_id quarantined; not treated as separated or independent"
                        if ambiguous
                        else "contradictory or asymmetric declarations; both sides downgraded to conflict"
                    ),
                })

    # Same-cohort multiple studies
    cohort_map: dict[str, list[str]] = defaultdict(list)
    for study in normalized:
        if study["cohort_id"] and study["study_id"]:
            cohort_map[study["cohort_id"]].append(study["study_id"])
    for cid, sids in cohort_map.items():
        unique_sids = list(dict.fromkeys(sids))  # preserve order, unique
        if len(unique_sids) > 1:
            unresolved.append({
                "type": "duplicate_cohort",
                "cohort_id": cid,
                "studies": unique_sids,
                "detail": "multiple studies declare the same cohort_id (known overlap implied)",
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
        "independently_verified": False,
        "input_record_count": len(normalized) + len(malformed),
        "malformed_record_count": len(malformed),
        "study_count": len(normalized),
        "design_reports": design_reports,
        "relationships": relationships,
        "unresolved": unresolved,
        "limitations": [
            "Distinct declared cohort_id values do not prove independent participants; only declared-separation is returned.",
            "Caller separation_evidence='evidenced' is a declaration, not independently verified separation.",
            "independently-verified-separation is never emitted by this auditor.",
            "Contradictory same_cohort claims against differing cohort IDs are conflicts, never evidenced-separation.",
            "Duplicate study IDs are quarantined as conflict and are never treated as separated or independent.",
            "Independence is never inferred from different papers, authors, titles, or sample counts.",
            "Ordinary attrition (analyzed_n < recruited_n) is not treated as a contradiction.",
            "Missing, cyclic, or dangling reanalysis references are flagged rather than dropped.",
            "Duplicate study_ids and invalid counts are flagged; records are retained.",
            "Unrecognized design labels are normalized to unknown and flagged explicitly.",
            "All unverified relationships remain unresolved.",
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
    if not isinstance(studies, list):
        raise ValueError("studies must be a list")
    return audit_studies(studies)
