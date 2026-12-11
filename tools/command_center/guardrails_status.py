from __future__ import annotations
import argparse, datetime, json
from pathlib import Path

def _read(p: Path):
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None

def build_guardrails_status() -> dict:
    files = [
        Path("outputs/btc_icft/ontology_claim_language_validation.json"),
        Path("outputs/btc_icft/ds005620_generated_language_validation.json"),
        Path("outputs/tol_digest/tol_digest_validation.json"),
        Path("outputs/tol_digest/tol_synthesis_validation.json"),
        Path("outputs/openai_rag/rag_policy_check.json"),
    ]
    warnings=[]; violations=[]; guardrails=[]; unverified=[]
    for p in files:
        d = _read(p)
        if d is None:
            # A guardrail that cannot be read has not passed: fail closed, never "ok".
            warnings.append(f"{'unreadable' if p.exists() else 'missing'}:{p}")
            unverified.append(str(p))
            continue
        if not isinstance(d, dict) or "ok" not in d:
            warnings.append(f"no_ok_field:{p}")
            unverified.append(str(p))
            continue
        ok = bool(d["ok"])
        guardrails.append({"file": str(p), "ok": ok})
        if not ok:
            violations.append(str(p))
    all_clear = not violations and not unverified
    return {
        "ok": all_clear,
        "guardrails": guardrails,
        "violations": violations,
        "unverified": unverified,
        "warnings": warnings,
        "last_checked": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
        "safe_to_answer_publicly": all_clear,
        "safe_to_run_real_data": False,
        "ontology_promotion_allowed": False,
    }

def main(argv=None):
    p=argparse.ArgumentParser(); p.add_argument("--out", required=True); a=p.parse_args(argv)
    out=Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(build_guardrails_status(), indent=2, sort_keys=True), encoding="utf-8")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
