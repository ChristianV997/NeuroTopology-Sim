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

from collections import defaultdict
from typing import Any, Iterable, Mapping

SCHEMA_ID = "cohort_independence_audit.v3"
AUDITOR_ID = "cohort_independence_audit"
AUDITOR_VERSION = "0.3.0"

RELATION_DECLARED_SEPARATION = "declared-separation"
RELATION_EVIDENCED_SEPARATION = "evidenced-separation"
RELATION_KNOWN_OVERLAP = "known-overlap"
RELATION_REANALYSIS = "reanalysis"
RELATION_UNKNOWN = "unknown"
RELATION_CONFLICT = "conflict"  # asymmetric or inconsistent claims; both sides downgraded

VALID_LABEL_TIMINGS = {"retrospective", "instantaneous", "unknown", "mixed", None}
VALID_CONFOUND_STATES = {"controlled", "recorded", "unknown", "absent", "not_applicable", None}
VALID_SEPARATION_EVIDENCE = {"none", "declared", "evidenced", "unknown", None}


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if item is not None and str(item).strip()]
    return [str(value).strip()] if str(value).strip() else []


def _to_count(value: Any) -> tuple[int | None, str | None]:
    """Return (count or None, error flag or None). Rejects negative, fractional, non-numeric."""
    if value is None or value == "":
        return None, None
    if isinstance(value, bool):
        return None, "invalid_count_type"
    if isinstance(value, float):
        if value != int(value) or value < 0:
            return None, "invalid_fractional_or_negative_count"
        return int(value), None
    if isinstance(value, int):
        if value < 0:
            return None, "invalid_negative_count"
        return value, None
    text = str(value).strip()
    if not text:
        return None, None
    try:
        if "." in text or "e" in text.lower():
            fval = float(text)
            if fval != int(fval) or fval < 0:
                return None, "invalid_fractional_or_negative_count"
            return int(fval), None
        ival = int(text)
        if ival < 0:
            return None, "invalid_negative_count"
        return ival, None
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


def normalize_study(raw: Mapping[str, Any], index: int = 0) -> dict[str, Any]:
    """Normalize a single study record. Missing fields stay None. Flags invalid counts."""
    rec_n, rec_err = _to_count(raw.get("recruited_n"))
    ana_n, ana_err = _to_count(raw.get("analyzed_n"))
    sess, sess_err = _to_count(raw.get("sessions"))
    part, part_err = _to_count(raw.get("participants"))
    sep_ev = str(raw.get("separation_evidence") or "").strip().lower() or None
    if sep_ev and sep_ev not in VALID_SEPARATION_EVIDENCE:
        sep_ev = "unknown_evidence"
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
        "label_timing": str(raw.get("label_timing") or "").strip().lower() or None,
        "respiratory_confound": str(raw.get("respiratory_confound") or "").strip().lower() or None,
        "emg_confound": str(raw.get("emg_confound") or "").strip().lower() or None,
        "time_on_task_confound": str(raw.get("time_on_task_confound") or "").strip().lower() or None,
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
        "claimed_relationship": str(raw.get("claimed_relationship") or "").strip().lower() or None,
        "_index": index,
    }


def _design_flags(study: Mapping[str, Any]) -> list[str]:
    flags: list[str] = list(study.get("count_errors") or [])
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


def _pair_relationship(a: Mapping[str, Any], b: Mapping[str, Any], graph: dict[str, set[str]]) -> str:
    """Determine relationship. Require explicit evidence for stronger than unknown.
    Distinct cohort_ids alone never verify independence.
    Conflict (asymmetric or inconsistent claims) downgrades both sides.
    Byte identity, participant overlap, and evidence taxonomy are separate fields.
    """
    a_id = a["study_id"]
    b_id = b["study_id"]
    # Reanalysis (direct or transitive) takes priority
    if a_id and b_id and _is_transitive_reanalysis(a_id, b_id, graph):
        return RELATION_REANALYSIS
    if a["is_reanalysis_of"] == b_id or b["is_reanalysis_of"] == a_id:
        return RELATION_REANALYSIS
    # Explicit participant overlap (separate from cohort_id and byte_identity)
    overlap_a = set(a.get("participant_overlap") or [])
    overlap_b = set(b.get("participant_overlap") or [])
    shared_groups_a = set(a["shared_participant_groups"])
    shared_groups_b = set(b["shared_participant_groups"])
    explicit_overlap = bool(overlap_a & overlap_b) or bool(shared_groups_a & shared_groups_b)
    same_cohort = bool(a["cohort_id"] and b["cohort_id"] and a["cohort_id"] == b["cohort_id"])
    # Byte identity is recorded but does not by itself establish participant overlap
    # (kept separate; only used for flagging, not relationship promotion)
    # Asymmetric / conflicting claimed_relationship
    claim_a = a.get("claimed_relationship")
    claim_b = b.get("claimed_relationship")
    conflict = False
    if claim_a and claim_b and claim_a != claim_b:
        # e.g. one claims "independent", the other claims "overlapping" or "same_cohort"
        if {claim_a, claim_b} & {"independent", "evidenced-separation", "declared-separation"} and \
           {claim_a, claim_b} & {"overlapping", "known-overlap", "same_cohort", "reanalysis"}:
            conflict = True
    if conflict:
        return RELATION_CONFLICT
    if explicit_overlap or same_cohort:
        return RELATION_KNOWN_OVERLAP
    # Distinct declared cohort_ids with no shared groups / explicit overlap: declared-separation at best
    if a["cohort_id"] and b["cohort_id"] and a["cohort_id"] != b["cohort_id"]:
        if not shared_groups_a and not shared_groups_b and not overlap_a and not overlap_b:
            if a.get("separation_evidence") == "evidenced" and b.get("separation_evidence") == "evidenced":
                return RELATION_EVIDENCED_SEPARATION
            return RELATION_DECLARED_SEPARATION
    # Default: do not assume any separation; distinct IDs alone never verify independence
    return RELATION_UNKNOWN


def audit_studies(studies: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    normalized = [normalize_study(raw, i) for i, raw in enumerate(studies) if isinstance(raw, Mapping)]
    # Flag duplicate study_ids without dropping
    id_to_indices: dict[str, list[int]] = defaultdict(list)
    for i, s in enumerate(normalized):
        if s["study_id"]:
            id_to_indices[s["study_id"]].append(i)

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
            rel = _pair_relationship(a, b, graph)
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
                unresolved.append({
                    "type": "asymmetric_or_inconsistent_claims",
                    "study_a": a["study_id"],
                    "study_b": b["study_id"],
                    "detail": "conflicting claimed_relationship; both sides downgraded to conflict (not independence)",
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
        "study_count": len(normalized),
        "design_reports": design_reports,
        "relationships": relationships,
        "unresolved": unresolved,
        "limitations": [
            "Distinct declared cohort_id values do not prove independent participants; only declared-separation is returned.",
            "Evidenced-separation requires explicit separation_evidence='evidenced' on both studies.",
            "Independence is never inferred from different papers, authors, titles, or sample counts.",
            "Ordinary attrition (analyzed_n < recruited_n) is not treated as a contradiction.",
            "Missing, cyclic, or dangling reanalysis references are flagged rather than dropped.",
            "Duplicate study_ids and invalid counts are flagged; records are retained.",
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
    # Flag non-mapping entries rather than dropping silently
    cleaned = []
    malformed = []
    for i, item in enumerate(studies):
        if isinstance(item, Mapping):
            cleaned.append(item)
        else:
            malformed.append({"index": i, "type": type(item).__name__})
    report = audit_studies(cleaned)
    if malformed:
        report["unresolved"].append({
            "type": "malformed_records",
            "detail": "non-object records flagged rather than dropped",
            "records": malformed,
        })
        report["study_count"] = len(cleaned)  # still only process mappings
    return report
