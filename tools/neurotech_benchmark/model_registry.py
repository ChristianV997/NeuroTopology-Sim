"""Bounded, offline provenance inventory; not a downloader or evaluation clearance.

Pins identify individual files, not entire executable environments. HF revisions
are Git commit IDs; SHA-256 values are publisher-reported LFS object hashes
from model API metadata, not independently downloaded/verified bytes. A
complete *weight bundle* still does not authorize code, data, or dependencies.
Unknown overlap is never evidence of a clean pretraining split.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
import re
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class ArtifactPin:
    filename: str
    revision: str
    sha256: str


@dataclass(frozen=True)
class ModelRecord:
    model_id: str
    name: str
    code_url: str
    code_license: str
    weights_url: str
    weight_license: str
    license_source: str
    provenance_source: str
    training_note: str
    pins: tuple[ArtifactPin, ...] = ()
    complete_weight_bundle: bool = False
    overlap_status: str = "unknown"


@dataclass(frozen=True)
class WeightAuthorization:
    """Permission check for one named artifact only, not a full model approval."""
    model_id: str
    pin: ArtifactPin
    weight_license: str
    use: str
    overlap_status: str
    complete_weight_bundle: bool


class AuthorizationError(ValueError):
    """Missing, unknown, incompatible or unreviewed weight metadata."""


@dataclass(frozen=True)
class DatasetOverlapAudit:
    """Reported corpus inclusion, not a subject-level or checkpoint clearance."""

    model_id: str
    dataset_id: str
    status: str
    source_url: str | None
    source_locator: str | None
    evidence_scope: str
    granularity: str = field(default="dataset", init=False)
    subject_overlap_status: str = field(default="unknown", init=False)
    checkpoint_overlap_status: str = field(default="unknown", init=False)
    independent_evaluation_cleared: bool = field(default=False, init=False)


# Positive disclosures only. Absence is NOT evidence of exclusion. The paper
# inventories the MIND-EEG pretraining corpus, not subject IDs or a verified
# file-level manifest for the pinned checkpoint.
_DATASET_DISCLOSURES = MappingProxyType({
    ("mind-eeg", "ds005620"): (
        "https://arxiv.org/html/2612.24072v1",
        "Section 5, Table 9, ds005620 row",
    ),
})


def _pin(filename: str, revision: str, digest: str) -> ArtifactPin:
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("invalid registry pin")
    return ArtifactPin(filename, revision, digest)


_ZUNA = "158b1d75fb8c6f23956f11a6b8220d4e4bbb770a"
_REVE = "33841986f6cc1438d9dcdbca5a2137d60f6007d9"
_ST = "24c1f616ea0287fa6e4dba6d9278b34de772f80a"
_MIND = "dc02c9be036120c66f0bcf046879004fa4ec4b32"
_UB = "821039809dcd3560e2524cf76dc14017cc3c4e32"
_NLM = "eddfff5c64a4139442f826d6c67c8369fd00f45a"
_RUSH = "013a9cc6a5d98583fb3bbd9411280e8fd43c3abb"

# Card and repository links are evidence pointers, not licenses for other
# variants. The ST checkpoint is a third-party conversion, not an upstream
# original. LBM here is BIOSerenity's model, distinct from LaBraM.
_RECORDS = (
    ModelRecord("zuna", "ZUNA", "https://github.com/Zyphra/zuna", "apache-2.0",
        "https://huggingface.co/Zyphra/ZUNA", "apache-2.0",
        "https://huggingface.co/Zyphra/ZUNA", "https://huggingface.co/Zyphra/ZUNA",
        "Card reports public EEG sources; subject-level overlap not established.",
        (_pin("model-00001-of-00001.safetensors", _ZUNA, "31e68d142c142f1c99fe05125ee01a00e075835b8ec3fc0c983e29c929011a28"),), True),
    ModelRecord("reve", "REVE base", "https://github.com/elouayas/reve_eeg", "mit",
        "https://huggingface.co/brain-bzh/reve-base", "reve-responsible-use-license-v1.0",
        "https://huggingface.co/brain-bzh/reve-base/blob/main/LICENSE",
        "https://brain.bzh/reve/", "Authors report 92 datasets; position bank is a separate artifact with unreviewed terms. Overlap unverified.",
        (_pin("model.safetensors", _REVE, "8ecc650619598748286c2457f81f5c6bd12e8bb59db44f7b02af1955c44de8fe"),)),
    ModelRecord("eeg-x", "EEG-X", "https://github.com/Emotiv/EEG-X", "research-academic-only",
        "https://github.com/Emotiv/EEG-X", "research-academic-only",
        "https://github.com/Emotiv/EEG-X#license-and-use", "https://arxiv.org/abs/2511.08861",
        "Prepared datasets and saved splits are separate; no verified artifact pin."),
    ModelRecord("st-eegformer", "ST-EEGFormer base (converted encoder)",
        "https://github.com/LiuyinYang1101/STEEGFormer", "mit",
        "https://huggingface.co/eugenehp/ST-EEGFormer", "mit",
        "https://huggingface.co/eugenehp/ST-EEGFormer", "https://github.com/LiuyinYang1101/STEEGFormer",
        "Third-party safetensors conversion of upstream weights; original releases and variants are distinct.",
        (_pin("ST-EEGFormer_base_encoder.safetensors", _ST, "90ab3726052fa483afdc747ee27ef5e7b5a24fa51b6e09bd35f8e8546dc82dc3"),), True),
    ModelRecord("mind-eeg", "MIND-EEG base",
        "https://github.com/OrangeP0P/mind-eeg/tree/6b254e079d84ee8bebc7ff1bfe29fd0caaf289e7", "mit",
        "https://huggingface.co/OrangeJuicy/mind-eeg", "cc-by-nc-4.0",
        "https://huggingface.co/OrangeJuicy/mind-eeg", "https://arxiv.org/abs/2612.24072",
        "Card reports 353 datasets; noncommercial weights, separate from MIT code.",
        (_pin("mind-base.safetensors", _MIND, "c07e1b2c3f48b68080de06748bc3b9025edd86fe94e1620c90a4c37fd2bc0694"),), True),
    ModelRecord("universal-brain", "Universal Brain base", "https://github.com/facebookresearch/universal-brain", "mit",
        "https://huggingface.co/facebook/universal-brain-base", "cc-by-nc-4.0",
        "https://huggingface.co/facebook/universal-brain-base", "https://github.com/facebookresearch/universal-brain",
        "Multimodal pretraining; checkpoint card reports 61k hours. Cohort overlap unverified.",
        (_pin("model.safetensors", _UB, "43ff00ec3aa96ea2756def8be94512de01d24df99c53ed02903253e7ef3aad83"),), True),
    ModelRecord("neurolm", "NeuroLM-B with VQ", "https://github.com/935963004/NeuroLM", "mit",
        "https://huggingface.co/Weibang/NeuroLM", "cc-by-4.0",
        "https://huggingface.co/Weibang/NeuroLM", "https://github.com/935963004/NeuroLM",
        "TUEG pretraining can overlap downstream TUH cohorts; verify recording/subject split.",
        (_pin("checkpoints/NeuroLM-B.pt", _NLM, "ffe098bc138b89f8817d3710a3604498d8ecd15135080e2ca27735d05c6d29ab"),
         _pin("checkpoints/VQ.pt", _NLM, "e792c39a6a9e6d1bf4604cf63090730424f1d37f942597883d0c0a1375a2663a")), True),
    ModelRecord("clef", "CLEF", "https://clef.csail.mit.edu/", "unknown",
        "https://clef.csail.mit.edu/", "unknown", "https://clef.csail.mit.edu/",
        "https://arxiv.org/abs/2605.10817",
        "Project page lists code and weights as coming soon; HEEDB and external TUH overlap not cleared."),
    ModelRecord("celm", "Clinical EEG Language Model", "https://github.com/Jathurshan0330/CELM", "mit",
        "https://github.com/Jathurshan0330/CELM", "unknown",
        "https://github.com/Jathurshan0330/CELM#celm-inference",
        "https://arxiv.org/abs/2601.22197",
        "Projector, CBraMod and language-model terms must be checked separately; no complete pinned bundle."),
    ModelRecord("lbm", "BIOSerenity Large Brain Model", "https://bioserenity.ai/large-brain-model/", "unknown",
        "https://bioserenity.ai/large-brain-model/", "unknown",
        "https://bioserenity.ai/large-brain-model/", "https://bioserenity.ai/large-brain-model/",
        "Company describes a clinical EEG model; public weight terms and pins not established. Not LaBraM."),
    ModelRecord("labram", "LaBraM (Large Brain Model)", "https://github.com/935963004/LaBraM", "mit",
        "https://github.com/935963004/LaBraM", "unknown", "https://github.com/935963004/LaBraM",
        "https://arxiv.org/abs/2405.18765", "Code license does not establish checkpoint terms; no SHA-256 pin verified."),
    ModelRecord("rush", "RUSH-EEG2Text", "https://github.com/rush0100/RUSH-EEG2Text", "mit",
        "https://huggingface.co/RUSH0100/RUSH-EEG2Text-Qwen2.5-7B", "mit",
        "https://huggingface.co/RUSH0100/RUSH-EEG2Text-Qwen2.5-7B",
        "https://github.com/rush0100/RUSH-EEG2Text",
        "Pre-submission EEG-to-text prototype; ZuCo and separate Qwen base terms require review. Bundle incomplete.",
        (_pin("stage2_projector_best.pt", _RUSH, "967828e0addeffda5bfab98510aeab5c8c6af743d841f90d533a32f3bd228f21"),
         _pin("stage2_lora_adapter/adapter_model.safetensors", _RUSH, "e779434448e72ada63ab7fc3ddac54e8e72d3d70348ff3a8e421470183e760e7"),
         _pin("stage2_cet_rvq_best.pt", _RUSH, "109c1c5c8cf2c420d48de68f4400cfb94e192956ff12a47acc96b4f24ff2e5e4"))),
)

MODEL_REGISTRY: Mapping[str, ModelRecord] = MappingProxyType({r.model_id: r for r in _RECORDS})
_ALIASES = {"universal brain": "universal-brain", "universal-brain-model": "universal-brain",
            "st-eegformer": "st-eegformer", "rush-eeg2text": "rush"}


def get_model(model_id: str) -> ModelRecord:
    """Look up a bounded ID; unknown names are never inferred or fetched."""
    if type(model_id) is not str:
        raise KeyError("model ID must be a string")
    key = model_id.strip().casefold().replace("_", "-")
    key = _ALIASES.get(key, key)
    try:
        return MODEL_REGISTRY[key]
    except KeyError:
        raise KeyError(f"unknown model ID: {model_id!r}") from None


def audit_dataset_overlap(model_id: str, dataset_id: str) -> DatasetOverlapAudit:
    """Audit only explicit dataset-level pretraining disclosures.

    Accepts canonical dataset IDs, case-insensitively; an OpenNeuro ID may
    also be prefixed with 'openneuro:'. A missing disclosure returns unknown,
    never 'independent'. Even a listed dataset does not establish overlap of
    individual subjects, recordings, or the pinned checkpoint's exact files.
    """
    model = get_model(model_id)
    if type(dataset_id) is not str:
        raise ValueError("dataset ID must be a string")
    key = dataset_id.strip().casefold()
    if key.startswith("openneuro:"):
        key = key.removeprefix("openneuro:")
        if not re.fullmatch(r"ds[0-9]{6}", key):
            raise ValueError("OpenNeuro ID must have the form dsNNNNNN")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._:-]*", key):
        raise ValueError("canonical dataset ID required")
    evidence = _DATASET_DISCLOSURES.get((model.model_id, key))
    if evidence is None:
        return DatasetOverlapAudit(model.model_id, key, "unknown", None, None, "not_assessed")
    return DatasetOverlapAudit(model.model_id, key, "known_overlap", evidence[0], evidence[1],
                               "reported_model_family_pretraining_corpus")


def authorize_weights(model_id: str, *, revision: str, sha256: str,
                      accepted_license: str, use: str | None = None,
                      custom_license_reviewed: bool = False) -> WeightAuthorization:
    """Check one registered file. Call authorize_bundle before loading a bundle.

    This is a local policy check, not a legal opinion or overlap clearance.
    No code, weights or metadata are fetched. Caller must verify local bytes.
    """
    model = get_model(model_id)
    if type(revision) is not str or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise AuthorizationError("immutable 40-hex revision required")
    if type(sha256) is not str or not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise AuthorizationError("lowercase SHA-256 required")
    license_ = model.weight_license
    if license_ == "unknown" or not license_ or accepted_license != license_:
        raise AuthorizationError("known weight license and exact acceptance required")
    if use not in ("academic_noncommercial", "commercial"):
        raise AuthorizationError("explicit supported use required")
    if license_ in ("cc-by-nc-4.0", "research-academic-only") and use != "academic_noncommercial":
        raise AuthorizationError("weight terms do not authorize commercial use")
    standard = {"apache-2.0", "mit", "cc-by-4.0", "cc-by-nc-4.0", "research-academic-only"}
    if license_ not in standard and custom_license_reviewed is not True:
        raise AuthorizationError("custom weight license requires explicit review")
    matches = [p for p in model.pins if p.revision == revision and compare_digest(p.sha256, sha256)]
    if len(matches) != 1:
        raise AuthorizationError("no unique registered revision/SHA-256 match")
    return WeightAuthorization(model.model_id, matches[0], license_, use,
                               model.overlap_status, model.complete_weight_bundle)


def authorize_bundle(model_id: str, *, revision: str, sha256_by_filename: Mapping[str, str],
                     accepted_license: str, use: str | None = None,
                     custom_license_reviewed: bool = False) -> tuple[WeightAuthorization, ...]:
    """Require the exact complete registered weight set at one revision."""
    model = get_model(model_id)
    if not model.complete_weight_bundle or not model.pins:
        raise AuthorizationError("complete weight bundle not registered")
    expected = {p.filename for p in model.pins}
    if not isinstance(sha256_by_filename, Mapping) or set(sha256_by_filename) != expected:
        raise AuthorizationError("exact registered weight filenames required")
    result = tuple(authorize_weights(model_id, revision=revision, sha256=sha256_by_filename[p.filename],
                                     accepted_license=accepted_license, use=use,
                                     custom_license_reviewed=custom_license_reviewed) for p in model.pins)
    if any(a.pin.filename != p.filename for a, p in zip(result, model.pins)):
        raise AuthorizationError("artifact hashes do not match their filenames")
    return result


def verify_local_artifact(path: str | Path, authorization: WeightAuthorization) -> None:
    """Hash a caller-supplied local file; never downloads or deserializes it."""
    digest = sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if not compare_digest(digest.hexdigest(), authorization.pin.sha256):
        raise AuthorizationError("local artifact SHA-256 mismatch")
