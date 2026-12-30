"""Check declared provenance bindings without fetching or evaluating evidence."""
from dataclasses import asdict, dataclass
import hashlib
import json
import re
from collections.abc import Mapping

from tools.clinical_scope_contract import ScopeDraft, validate

# Only descriptive source statements may be inventoried. These are not findings
# verified by this module. No clinical, efficacy or deployment claims.
CLAIM_KINDS = frozenset({"study_design", "population", "measured_endpoint",
                         "followup", "reported_limitation"})


@dataclass(frozen=True)
class SourceDeclaration:
    source_id: str
    citation: str
    version: str
    content_sha256: str
    locator: str
    # IDs explicitly supported by a human source review, not inferred here.
    reviewed_claim_digests: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class ClaimLink:
    claim_id: str
    kind: str
    statement: str
    source_id: str
    locator: str


@dataclass(frozen=True)
class ReleaseEntry:
    entry_id: str
    source_id: str
    source_sha256: str
    scope: ScopeDraft
    scope_sha256: str
    claims: tuple[ClaimLink, ...]
    blockers: tuple[str, ...]


@dataclass(frozen=True)
class Inventory:
    sources: tuple[SourceDeclaration, ...]
    entries: tuple[ReleaseEntry, ...]


def scope_digest(scope: ScopeDraft) -> str:
    """Canonical identity for this version of the declared scope, not a signature."""
    errors = validate(scope)
    if errors:
        raise ValueError("invalid scope: " + "; ".join(errors))
    payload = json.dumps({"schema": "clinical-scope-v1", "scope": asdict(scope)},
                         sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def claim_digest(claim: ClaimLink) -> str:
    """Bind the exact statement, kind, source and locator to the reviewed ID."""
    if type(claim) is not ClaimLink:
        raise ValueError("claim link required")
    payload = json.dumps({"schema": "clinical-claim-v1", "claim": asdict(claim)},
                         sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def review_digest(claim: ClaimLink, source: SourceDeclaration, scope_sha256: str) -> str:
    """Bind a declared review to exact source metadata, claim and scope identity."""
    if type(source) is not SourceDeclaration or not _digest(scope_sha256):
        raise ValueError("source declaration and scope digest required")
    payload = json.dumps({
        "schema": "clinical-review-binding-v1",
        "claim_sha256": claim_digest(claim),
        "source": [source.source_id, source.citation, source.version,
                   source.content_sha256, source.locator],
        "scope_sha256": scope_sha256,
    }, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _text(value):
    return type(value) is str and bool(value.strip()) and value == value.strip()


def _digest(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _texts(values):
    return (type(values) is tuple and all(_text(v) for v in values)
            and len(set(values)) == len(values))


def _reviewed(values):
    if type(values) is not tuple:
        return False
    if any(type(pair) is not tuple or len(pair) != 2 or not _text(pair[0])
           or not _digest(pair[1]) for pair in values):
        return False
    return len({pair[0] for pair in values}) == len(values)


def inspect_inventory(inventory: Inventory, *, source_bytes: Mapping[str, bytes] | None = None) -> tuple[str, ...]:
    """Return binding errors; even an empty result is not approval to release."""
    if type(inventory) is not Inventory:
        return ("inventory required",)
    if type(inventory.sources) is not tuple or type(inventory.entries) is not tuple:
        return ("source and entry tuples required",)
    if not inventory.sources or not inventory.entries:
        return ("nonempty sources and entries required",)
    errors = []
    if not isinstance(source_bytes, Mapping):
        return ("explicit source bytes required",)
    sources = {}
    for i, source in enumerate(inventory.sources):
        p = f"source[{i}]"
        if type(source) is not SourceDeclaration:
            errors.append(f"{p}: declaration required")
            continue
        if not all(_text(v) for v in (source.source_id, source.citation, source.version, source.locator)):
            errors.append(f"{p}: missing source provenance")
            continue
        if not _digest(source.content_sha256) or not _reviewed(source.reviewed_claim_digests):
            errors.append(f"{p}: invalid digest or reviewed claim IDs")
            continue
        raw = source_bytes.get(source.source_id)
        if type(raw) is not bytes or not raw:
            errors.append(f"{p}: exact source bytes required")
            continue
        if hashlib.sha256(raw).hexdigest() != source.content_sha256:
            errors.append(f"{p}: source bytes digest mismatch")
            continue
        if source.source_id in sources:
            errors.append(f"{p}: duplicate source ID")
        else:
            sources[source.source_id] = source
    seen = set()
    for i, entry in enumerate(inventory.entries):
        p = f"entry[{i}]"
        if type(entry) is not ReleaseEntry:
            errors.append(f"{p}: entry required")
            continue
        if not _text(entry.entry_id) or not _text(entry.source_id):
            errors.append(f"{p}: missing identity")
            continue
        if entry.entry_id in seen:
            errors.append(f"{p}: duplicate entry ID")
        seen.add(entry.entry_id)
        source = sources.get(entry.source_id)
        if source is None:
            errors.append(f"{p}: unknown source")
        elif entry.source_sha256 != source.content_sha256:
            errors.append(f"{p}: source identity mismatch")
        try:
            expected = scope_digest(entry.scope)
        except (ValueError, TypeError):
            errors.append(f"{p}: invalid scope draft")
        else:
            if entry.scope_sha256 != expected:
                errors.append(f"{p}: scope identity mismatch")
        if not _texts(entry.blockers) or not entry.blockers:
            errors.append(f"{p}: invalid blockers")
        if type(entry.claims) is not tuple or not entry.claims:
            errors.append(f"{p}: explicit claim links required")
            continue
        claim_ids = set()
        for j, claim in enumerate(entry.claims):
            q = f"{p}.claim[{j}]"
            if type(claim) is not ClaimLink:
                errors.append(f"{q}: claim link required")
                continue
            if not all(_text(v) for v in (claim.claim_id, claim.kind, claim.statement,
                                           claim.source_id, claim.locator)):
                errors.append(f"{q}: incomplete claim provenance")
                continue
            if claim.claim_id in claim_ids:
                errors.append(f"{q}: duplicate claim ID")
            claim_ids.add(claim.claim_id)
            if claim.kind not in CLAIM_KINDS:
                errors.append(f"{q}: unsupported claim kind")
            if source is None or claim.source_id != entry.source_id or not _digest(entry.scope_sha256) or dict(source.reviewed_claim_digests).get(claim.claim_id) != review_digest(claim, source, entry.scope_sha256):
                errors.append(f"{q}: no declared source support")
    if set(source_bytes) != set(sources):
        errors.append("source bytes keys must match verified source IDs")
    return tuple(errors)

@dataclass(frozen=True)
class CurrentSource:
    """Independently supplied snapshot entry; declarations are not authenticated."""
    source_id: str
    version: str
    content_sha256: str
    status: str


def inspect_current_inventory(inventory: Inventory, *, source_bytes: Mapping[str, bytes],
                              current_sources: tuple[CurrentSource, ...]) -> tuple[str, ...]:
    """Check a historical inventory against a separately supplied current snapshot.

    Empty errors mean consistency with that snapshot, never approval. The caller
    must establish snapshot authority and freshness outside this module.
    """
    errors = list(inspect_inventory(inventory, source_bytes=source_bytes))
    if errors:
        return tuple(errors)
    if type(current_sources) is not tuple or not current_sources:
        return ("explicit current source snapshot required",)
    current = {}
    for item in current_sources:
        if (type(item) is not CurrentSource or not _text(item.source_id)
                or not _text(item.version) or not _digest(item.content_sha256)
                or not _text(item.status)):
            errors.append("invalid current source snapshot")
            continue
        if item.source_id in current:
            errors.append("duplicate current source ID")
        current[item.source_id] = item
    for source in inventory.sources:
        item = current.get(source.source_id)
        if item is None:
            errors.append(f"{source.source_id}: current source unavailable")
        elif item.status != "active":
            errors.append(f"{source.source_id}: current source not active")
        elif (item.version, item.content_sha256) != (source.version, source.content_sha256):
            errors.append(f"{source.source_id}: current source identity mismatch")
    return tuple(errors)