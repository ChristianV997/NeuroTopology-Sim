"""Read-only code inventory. Presence never implies execution or validation."""
import os
from pathlib import Path


_STAGES = (
    {"id": "prepare", "label": "Prepare", "description": "Review inputs and provenance."},
    {"id": "compare", "label": "Compare", "description": "Run approved comparisons separately."},
    {"id": "review", "label": "Review", "description": "Inspect outputs and limitations."},
)

_LANES = (
    ("bundle", "Input bundle", "workflow", "prepare", ("tools/research_input_bundle/__init__.py",),
     "Requires authorized inputs and aligned metadata."),
    ("matched", "Matched comparison", "workflow", "compare", ("tools/research_workflow/runner.py",),
     "Requires participant-disjoint folds and numerical dependencies."),
    ("encoders", "Frozen encoder rivals", "optional", "compare", ("tools/research_encoder_rivals/factory.py",),
     "Requires authorized local weights and documented overlap review."),
    ("report", "Comparison report", "workflow", "review", ("tools/research_comparison_report/__init__.py",),
     "Requires matched result provenance."),
    ("hcp", "HCP connectomics", "protocol", "prepare", ("tools/hcp_connectomics/protocol.py", "tools/hcp_connectomics/ledger.py"),
     "Requires authorized family linkage, acquisition pairing and QC."),
    ("physiology", "Physiology features", "optional", "prepare", ("tools/neurotech_benchmark/body_features.py",),
     "Requires authorized inputs, units and optional physiology dependencies."),
    ("spd", "SPD comparison", "workflow", "compare", ("tools/spd_matched_benchmark/benchmark.py",),
     "Requires aligned covariance inputs and independent evaluation."),
    ("sleep", "Sleep adapter", "optional", "prepare", ("adapters/yasa_sleep.py",),
     "Requires authorized inputs and separately verified dependencies."),
    ("streaming", "Bounded streaming", "optional", "prepare", ("tools/streaming/bounded.py",),
     "Requires explicit bounded requests and provenance review."),
    ("neuralbench", "NeuralBench split audit", "protocol", "prepare", ("tools/neuralbench_split_audit.py",),
     "Requires verified identity linkage and split review."),
)


def build_research_workflow(repo_root: Path | None = None) -> dict:
    """Project file presence only; never import or execute research code."""
    root = Path(repo_root) if repo_root is not None else None
    if root is None:
        configured = os.getenv("NEUROTOPOLOGY_REPOSITORY_ROOT")
        if configured:
            root = Path(configured)
        else:
            root = next((p for p in Path(__file__).resolve().parents
                         if (p / "AGENTS.md").is_file() and (p / "tools").is_dir()), None)

    def presence(markers):
        try:
            if root is None:
                return "CHECKOUT_UNAVAILABLE"
            if not root.is_dir():
                return "NOT_IN_CHECKOUT"
            for marker in markers:
                path = root / marker
                if not path.is_file():
                    return "NOT_IN_CHECKOUT"
            return "CODE_PRESENT"
        except OSError:
            return "CHECKOUT_UNAVAILABLE"

    lanes = [{"id": key, "label": label, "kind": kind, "stage": stage,
              "status": presence(markers),
              "description": description, "requirements": list(markers)}
             for key, label, kind, stage, markers, description in _LANES]
    return {"schema_version": "nts-research-workflow-ui/v1", "standing": "HOLD / CONDITIONAL",
            "scientific_pass": False, "asankhata_firewall_intact": True,
            "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY", "stages": [dict(s) for s in _STAGES],
            "lanes": lanes, "gates": [
                {"id": "execution", "label": "Execution", "status": "NOT_ASSESSED", "detail": "Code presence does not establish execution."},
                {"id": "provenance", "label": "Provenance", "status": "REVIEW_REQUIRED", "detail": "Authorization and identity require independent review."},
                {"id": "science", "label": "Scientific validation", "status": "HOLD", "detail": "No scientific promotion is performed."}]}
