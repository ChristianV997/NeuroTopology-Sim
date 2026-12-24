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


# Explicit OpenNeuro rows in arXiv:2612.24072v1, Section 5, Table 9.
# Dataset-level model-family disclosures only; no version, subject or checkpoint
# exclusion/clearance is inferred from a missing ID.
_MIND_TABLE9_OPENNEURO_IDS = frozenset("""
ds001784 ds001785 ds001787 ds001810 ds001849 ds001971 ds002034 ds002094
ds002158 ds002336 ds002338 ds002691 ds002718 ds002720 ds002721 ds002722
ds002723 ds002724 ds002725 ds002778 ds002814 ds003004 ds003039 ds003061
ds003194 ds003195 ds003458 ds003474 ds003478 ds003490 ds003506 ds003509
ds003516 ds003517 ds003518 ds003519 ds003522 ds003523 ds003555 ds003570
ds003574 ds003620 ds003626 ds003638 ds003655 ds003670 ds003690 ds003702
ds003710 ds003739 ds003753 ds003768 ds003775 ds003800 ds003801 ds003810
ds003822 ds003825 ds003846 ds003885 ds003887 ds003944 ds003947 ds003969
ds003987 ds004000 ds004010 ds004017 ds004018 ds004022 ds004024 ds004040
ds004043 ds004067 ds004075 ds004147 ds004148 ds004151 ds004152 ds004196
ds004252 ds004256 ds004262 ds004264 ds004279 ds004295 ds004315 ds004317
ds004324 ds004347 ds004348 ds004350 ds004356 ds004357 ds004362 ds004367
ds004369 ds004381 ds004388 ds004389 ds004395 ds004408 ds004475 ds004477
ds004502 ds004504 ds004505 ds004514 ds004515 ds004517 ds004532 ds004541
ds004563 ds004572 ds004574 ds004577 ds004579 ds004580 ds004582 ds004584
ds004587 ds004588 ds004595 ds004603 ds004621 ds004625 ds004626 ds004657
ds004660 ds004661 ds004706 ds004718 ds004752 ds004784 ds004796 ds004802
ds004816 ds004817 ds004840 ds004841 ds004843 ds004844 ds004849 ds004850
ds004851 ds004852 ds004853 ds004854 ds004855 ds004860 ds004902 ds004917
ds004940 ds004942 ds004951 ds004995 ds005079 ds005087 ds005089 ds005095
ds005106 ds005114 ds005121 ds005127 ds005131 ds005170 ds005178 ds005185
ds005189 ds005207 ds005262 ds005273 ds005274 ds005280 ds005284 ds005285
ds005286 ds005289 ds005291 ds005292 ds005293 ds005296 ds005305 ds005307
ds005340 ds005342 ds005345 ds005363 ds005383 ds005385 ds005406 ds005408
ds005410 ds005416 ds005429 ds005473 ds005486 ds005520 ds005530 ds005540
ds005565 ds005571 ds005586 ds005589 ds005594 ds005620 ds005628 ds005642
ds005648 ds005662 ds005672 ds005697 ds005779 ds005787 ds005795 ds005811
ds005815 ds005841 ds005857 ds005863 ds005866 ds005868 ds005872 ds005876
ds005907 ds005932 ds005960 ds006018 ds006033 ds006036 ds006040 ds006095
ds006104 ds006110 ds006142 ds006159 ds006171 ds006222 ds006260 ds006317
ds006374 ds006386 ds006394 ds006434 ds006437 ds006446 ds006465 ds006525
ds006547 ds006554 ds006563 ds006593 ds006647 ds006648 ds006695 ds006735
ds006768 ds006777 ds006801 ds006803 ds006817 ds006839 ds006840 ds006848
ds006861 ds006866 ds006897 ds006921 ds006923 ds006945 ds006963 ds006979
ds007006 ds007012 ds007020 ds007052 ds007056 ds007069 ds007096 ds007114
ds007137 ds007139 ds007162 ds007169 ds007172 ds007176 ds007180 ds007181
ds007216 ds007262 ds007314 ds007315 ds007327 ds007338 ds007347 ds007353
ds007358 ds007427 ds007431 ds007454 ds007521 ds007526 ds007541 ds007554
ds007558 ds007591 ds007615 ds007629 ds007647 ds007648 ds007655 ds007666
ds007667 ds007688 ds007720 ds007721 ds007753 ds007808 ds007813 ds007822
ds007823 ds007827 ds007864 ds007865 ds007895 ds007949 ds007955 ds007964
ds007968 ds007987 ds008037 ds008062 ds008065 ds008082 ds008083 ds008108
ds008446 ds008465 ds008496 ds008711
""".split())
_REVE_APPENDIX_B_OPENNEURO_IDS = frozenset("""
ds004706 ds004582 ds004356 ds004817 ds005189 ds003887 ds004043 ds003885
ds004357 ds003825 ds004816 ds004840 ds005262 ds004477 ds005273 ds004561
ds004951 ds004324 ds005095 ds005509 ds005505 ds005506 ds005507 ds005510
ds005511 ds005512 ds005514 ds001787 ds003690 ds004603 ds003969 ds004147
ds003004 ds002721 ds004152 ds005089 ds004264 ds004315 ds004408 ds005121
ds003775 ds004572 ds002778 ds003846 ds004279 ds004148 ds004902 ds002680
ds004284 ds004395 ds005508 ds005697 ds005620 ds005594 ds005586
""".split())

_DATASET_DISCLOSURES = MappingProxyType({
    ("mind-eeg", dataset_id): (
        "https://arxiv.org/html/2612.24072v1",
        f"Section 5, Table 9, {dataset_id} row",
    )
    for dataset_id in _MIND_TABLE9_OPENNEURO_IDS
} | {
    ("reve", dataset_id): (
        "https://arxiv.org/html/2510.21585v1",
        f"Appendix B, OpenNeuro, {dataset_id}",
    )
    for dataset_id in _REVE_APPENDIX_B_OPENNEURO_IDS
})


def _pin(filename: str, revision: str, digest: str) -> ArtifactPin:
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("invalid registry pin")
    return ArtifactPin(filename, revision, digest)


_ZUNA = "158b1d75fb8c6f23956f11a6b8220d4e4bbb770a"
_ZUNA11 = "10b9d6c8285ab808685f079f586bdafe3ad2c9a3"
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
    ModelRecord("zuna-1.1", "ZUNA 1.1 reconstruction", "https://github.com/Zyphra/zuna", "apache-2.0",
        "https://huggingface.co/Zyphra/ZUNA1.1", "apache-2.0",
        "https://huggingface.co/Zyphra/ZUNA1.1/blob/10b9d6c8285ab808685f079f586bdafe3ad2c9a3/README.md",
        "https://huggingface.co/Zyphra/ZUNA1.1",
        "Root reconstruction checkpoint only; classifier is separate. Card reports reconstruction and denoising, not clinical validation. Upstream quickstart may download automatically; no NTS loader.",
        (_pin("model-00001-of-00001.safetensors", _ZUNA11, "295fcddb42ab4623dc1346fba12176798d97ab95389c666907e32cbce23f7f33"),), True),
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
        "https://huggingface.co/eugenehp/ST-EEGFormer", "unknown",
        "https://github.com/LiuyinYang1101/STEEGFormer/blob/542ee17918c3c2c36ba1d4ea02bedff5eb149370/README.md#license",
        "https://github.com/LiuyinYang1101/STEEGFormer/releases",
        "Third-party card declares MIT for a conversion; upstream explicitly limits MIT to source code. Original weight rights not independently established; pin is not permission.",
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
        "Project page links the paper; no code or weight license and pinned artifacts verified. HEEDB and external TUH overlap not cleared."),
    ModelRecord("celm", "Clinical EEG Language Model", "https://github.com/Jathurshan0330/CELM", "mit",
        "https://github.com/Jathurshan0330/CELM", "unknown",
        "https://github.com/Jathurshan0330/CELM#celm-inference",
        "https://arxiv.org/abs/2601.22197",
        "Inference script specifies CBraMod, Qwen3-4B-Instruct-2507 and a site-specific projector; check terms and pins separately. No complete pinned bundle verified."),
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
        "Pre-submission EEG-to-text prototype; separate Qwen/Qwen2.5-7B-Instruct base, LoRA config and ZuCo terms require review. Bundle incomplete.",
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
