from __future__ import annotations

from dataclasses import asdict, dataclass
import csv
import json
import math
import re
from pathlib import Path

import numpy as np

from sciencer_d.btc_icft import residual_controls as rc
from sciencer_d.btc_icft.level_m.ds005620_baseline import LevelMFeatureRow, build_mock_ds005620_level_m_rows
from sciencer_d.btc_icft.report_guardrails import BANNED_REPORT_PHRASES, validate_safe_text

M_REQUIRED_COLUMNS = ("row_id","subject_id","session_id","run_id","window_id","task_label","state_label","behavior_label","report_label","spectral_power_proxy","entropy_proxy","lzc_proxy","artifact_score")
T_REQUIRED_COLUMNS = ("row_id","subject_id","session_id","run_id","window_id","task_label","q_net","q_abs","f_dress","defect_density","n_valid_triangles","topology_quality")
KEY_FIELDS = ("row_id","subject_id","task_label")

@dataclass(frozen=True)
class LevelTFeatureRow:
    row_id: str; subject_id: str; session_id: str; run_id: str; window_id: str; task_label: str
    q_net: float; q_abs: float; f_dress: float; defect_density: float; n_valid_triangles: int; topology_quality: float
    # Where the T values came from. Blank means unknown, which residual_controls.is_synthetic_row flags.
    t_signal_provenance: str = ""; t_evidence_class: str = ""; t_run_mode: str = ""

@dataclass(frozen=True)
class LevelMTFeatureRow(LevelMFeatureRow):
    q_net: float; q_abs: float; f_dress: float; defect_density: float; n_valid_triangles: int; topology_quality: float

@dataclass(frozen=True)
class LevelMTRealJoinedRow(LevelMTFeatureRow):
    session_id: str
    run_id: str
    window_id: str
    t_signal_provenance: str = ""
    t_evidence_class: str = ""
    t_run_mode: str = ""


def _validate_safe_text(text: str) -> None:
    validate_safe_text(text)

def _missing(header:set[str], req:tuple[str,...])->list[str]: return [c for c in req if c not in header]

# The token "mock" as a whole word, so a name such as "mockingbird" is not mistaken for mock input.
_MOCK_TOKEN=re.compile(r"(?<![a-z])mock(?![a-z])")

def _csv_provenance(r:dict, prefix:str="")->dict[str,str]:
    """Provenance fields for one CSV row.

    The local window builders write no provenance columns, so an absent column gets the "unmarked" default.
    A column that is present but blank stays blank. Fixture builders leave their trace elsewhere (a source path
    or file name with the token mock, a fixture warning, null_method=fixture_none, a mock metric_kind), and that
    trace is kept.
    """
    out={}
    for key,default in (("signal_provenance","real_or_fixture_csv"),("evidence_class","unmarked_csv_load"),("run_mode","real_csv")):
        column=next((c for c in (prefix+key,key) if c in r),None)
        out[prefix+key]=default if column is None else (r[column] or "")
    traces=[]
    if _MOCK_TOKEN.search((r.get("source_file") or "").lower()): traces.append("mock_source_file")
    if "fixture" in (r.get("warnings") or "").lower(): traces.append("fixture_warning")
    traces+=[r[c] for c in ("null_method","metric_kind") if any(t in (r.get(c) or "").lower() for t in rc.SYNTHETIC_MARKERS)]
    if traces: out[prefix+"signal_provenance"]="|".join([out[prefix+"signal_provenance"],*traces])
    return out

def load_level_m_real_features(path:str)->list[LevelMFeatureRow]:
    p=Path(path)
    if not p.is_file(): raise FileNotFoundError(f"Missing Level M feature file: {p}. Run run_ds005620_m_real and run_ds005620_t_real first or use --mock-fixture")
    with p.open() as f: rows=list(csv.DictReader(f))
    miss=_missing(set(rows[0].keys() if rows else []), M_REQUIRED_COLUMNS)
    if miss: raise ValueError(f"Missing required Level M columns: {', '.join(miss)}")
    out=[]
    for r in rows:
        payload={}; provenance=_csv_provenance(r)
        for k in LevelMFeatureRow.__dataclass_fields__:
            if k=="y":
                payload[k]=int(r[k])
            elif k in {"spectral_power_proxy","entropy_proxy","lzc_proxy","artifact_score"}:
                payload[k]=float(r[k])
            elif k in provenance:
                payload[k]=provenance[k]
            else:
                payload[k]=r[k]
        out.append(LevelMFeatureRow(**payload))
    return out

def load_level_t_real_features(path:str)->list[LevelTFeatureRow]:
    p=Path(path)
    if not p.is_file(): raise FileNotFoundError(f"Missing Level T feature file: {p}. Run run_ds005620_m_real and run_ds005620_t_real first or use --mock-fixture")
    with p.open() as f: rows=list(csv.DictReader(f))
    miss=_missing(set(rows[0].keys() if rows else []), T_REQUIRED_COLUMNS)
    if miss: raise ValueError(f"Missing required Level T columns: {', '.join(miss)}")
    return [LevelTFeatureRow(row_id=r['row_id'],subject_id=r['subject_id'],session_id=r['session_id'],run_id=r['run_id'],window_id=r['window_id'],task_label=r['task_label'],q_net=float(r['q_net']),q_abs=float(r['q_abs']),f_dress=float(r['f_dress']),defect_density=float(r['defect_density']),n_valid_triangles=int(r['n_valid_triangles']),topology_quality=float(r['topology_quality']),**_csv_provenance(r,"t_")) for r in rows]

def build_mock_ds005620_level_t_rows()->list[LevelTFeatureRow]:
    out=[]
    for m in build_mock_ds005620_level_m_rows():
        q_net=0.35 if m.state_label=="awake" else 0.65; q_abs=q_net+0.2; f=(q_abs-abs(q_net))/q_abs
        session_id=getattr(m,'session_id','ses-01'); run_id=getattr(m,'run_id','run-01'); window_id=getattr(m,'window_id',f"win-{m.row_id}")
        out.append(LevelTFeatureRow(m.row_id,m.subject_id,session_id,run_id,window_id,m.task_label,q_net,q_abs,f,q_abs/20.0,20,0.8,t_signal_provenance=m.signal_provenance,t_evidence_class=m.evidence_class,t_run_mode=m.run_mode))
    return out

def join_level_m_t_real_rows(m_rows:list[LevelMFeatureRow], t_rows:list[LevelTFeatureRow])->list[LevelMTRealJoinedRow]:
    def key(r):
        return (r.row_id,r.subject_id,getattr(r,"session_id","ses-01"),getattr(r,"run_id","run-01"),getattr(r,"window_id",f"win-{r.row_id}"),r.task_label)
    m_keys=[key(r) for r in m_rows]; t_keys=[key(r) for r in t_rows]
    if len(set(m_keys))!=len(m_keys): raise ValueError("duplicate M composite keys")
    if len(set(t_keys))!=len(t_keys): raise ValueError("duplicate T composite keys")
    tm={key(r):r for r in t_rows}; out=[]; unmatched_t=set(tm)
    for m in m_rows:
        k=key(m); t=tm.get(k)
        if t is None: raise ValueError("M rows lack matching T rows")
        unmatched_t.discard(k)
        session_id=t.session_id if getattr(t,'session_id',None) else getattr(m,'session_id','ses-01')
        run_id=t.run_id if getattr(t,'run_id',None) else getattr(m,'run_id','run-01')
        window_id=t.window_id if getattr(t,'window_id',None) else getattr(m,'window_id',f"win-{m.row_id}")
        out.append(LevelMTRealJoinedRow(**{**asdict(m),**asdict(t),"session_id":session_id,"run_id":run_id,"window_id":window_id}))
    return sorted(out,key=lambda r:r.row_id)

def join_level_m_and_t_rows(m_rows,t_rows): return join_level_m_t_real_rows(m_rows,t_rows)

def _select(rows,task):
    out=[]
    for r in rows:
        y=r.y if getattr(r,'y',None) is not None else None
        if task=="awake_vs_sedated":
            if y is None and r.state_label in {"awake","sedated"}: y=1 if r.state_label=="sedated" else 0
        elif task=="responsive_vs_unresponsive":
            if y is None and r.behavior_label in {"responsive","unresponsive"}: y=1 if r.behavior_label=="unresponsive" else 0
        elif task=="experience_vs_no_experience":
            if y is None and r.report_label in {"experience","no_experience"}: y=1 if r.report_label=="no_experience" else 0
        if y is not None: out.append(LevelMTRealJoinedRow(**{**asdict(r),"y":y,"task_label":task}))
    return out

def _ece(y,s,n_bins:int=10):
    """Expected calibration error over equal-width bins; None for empty input. Measured, never a fixed value."""
    labels=np.asarray(y,dtype=float); probs=np.clip(np.asarray(s,dtype=float),0.0,1.0)
    if labels.size==0: return None
    bins=np.minimum((probs*n_bins).astype(int),n_bins-1)
    total=0.0
    for b in range(n_bins):
        mask=bins==b
        if np.any(mask): total+=float(mask.mean())*abs(float(labels[mask].mean())-float(probs[mask].mean()))
    return float(total)

def _score_m(r): return 1/(1+math.exp(-((2.5*r.spectral_power_proxy)-(1.2*r.entropy_proxy)-(0.4*r.lzc_proxy)-(0.8*r.artifact_score))))

# The score weights are fixed constants chosen by hand. They have not been fitted out of sample,
# so no row set can be promoted until they are. See residual_controls.py for the shared controls.
WEIGHTS_FITTED=False

# The full M+T model here combines topology_quality only, not all T components. Until a combined model
# is defined, the full-T ablation has nothing combined to test, so promotion stays blocked.
FULL_T_COMBINES_ALL_COMPONENTS=False

# The null passes only if the observed gain is also above this floor. A small p-value alone can come from a
# consistent but negligible gain.
MIN_OBSERVED_DELTA_AUC=0.02

# Single-component ablations carry the same T weight as the full model (residual_controls.T_ABLATION_WEIGHT),
# so the comparison is not confounded by leverage. The weight itself is hand-set, so these entries are
# reported for comparison and do not unlock promotion on their own.
_ABLATION_COMPONENTS=(
    ("M_plus_q_net","q_net",1.0),
    ("M_plus_q_abs","q_abs",1.0),
    ("M_plus_f_dress","f_dress",1.0),
    ("M_plus_defect_density","defect_density",-1.0),
    ("M_plus_topology_quality","topology_quality",1.0),
)

def _ablation_report(sel,y,ms,mts)->dict:
    models={"M_only":ms}
    for name,attr,sign in _ABLATION_COMPONENTS:
        models[name]=rc.single_component_scores(ms,[sign*getattr(r,attr) for r in sel])
    models["M_plus_all_T"]=mts
    base_auc=rc.rank_auc(y,ms); base_ece=_ece(y,ms)
    entries={}
    for name,scores in models.items():
        auc=rc.rank_auc(y,scores); ece=_ece(y,scores)
        entries[name]={
            "auc":auc,
            "ece":ece,
            "delta_auc_vs_M":None if auc is None or base_auc is None else auc-base_auc,
            "delta_ece_vs_M":None if ece is None or base_ece is None else ece-base_ece,
        }
    entries["ablations_passed"]=rc.ablation_criterion(entries)
    entries["full_t_note"]="M_plus_all_T is this scorer's M+T model, which combines topology_quality only."
    return entries

def _run_key(r):
    """Session and run of a row, or None when the run is unknown."""
    return None if rc.is_blank(r.run_id) else (str(r.session_id),str(r.run_id))

def evaluate_mt_residual(rows,task):
    labelled=_select(rows,task); sel=[r for r in labelled if rc.is_binary_label(r.y)]; n_dropped=len(labelled)-len(sel)
    y=[int(r.y) for r in sel]; ms=[_score_m(r) for r in sel]; mts=[min(1,max(0,m+0.16*(r.topology_quality-0.5))) for m,r in zip(ms,sel)]
    m_auc=rc.rank_auc(y,ms); mt_auc=rc.rank_auc(y,mts); da=None if m_auc is None or mt_auc is None else mt_auc-m_auc
    ece_m=_ece(y,ms); ece_mt=_ece(y,mts); de=None if ece_m is None or ece_mt is None else ece_mt-ece_m
    leakage_detected=len(set(r.row_id for r in sel))!=len(sel)
    artifact_dominance=(sum(r.artifact_score for r in sel)/len(sel) if sel else 0)>0.5
    # Labels are shuffled within subject, because rows from one subject are repeated measures, and as whole
    # runs, because windows of one run are correlated.
    null_report=rc.within_block_label_permutation_null(y,[r.subject_id for r in sel],ms,mts,runs=[_run_key(r) for r in sel])
    nulls_passed=bool(null_report["nulls_passed"]) and da is not None and da>MIN_OBSERVED_DELTA_AUC
    null_report.update(nulls_passed=nulls_passed,min_observed_delta_auc=MIN_OBSERVED_DELTA_AUC)
    ablation_report=_ablation_report(sel,y,ms,mts)
    ablations_passed=bool(ablation_report["ablations_passed"])
    # Every failing check is reported, so the reason names all of them.
    blockers=[]
    if not sel: blockers.append("no rows for task")
    if any(rc.is_synthetic_row(r) for r in sel): blockers.append(rc.SYNTHETIC_BLOCKER)
    if n_dropped: blockers.append(rc.non_binary_blocker(n_dropped))
    if not WEIGHTS_FITTED: blockers.append("score weights are not fitted out of sample")
    if da is None: blockers.append("delta_auc unavailable")
    elif da<0.03: blockers.append("delta_auc below threshold")
    if de is None or de>0: blockers.append("delta_ece must be <= 0")
    if not nulls_passed: blockers.append("null controls not passed")
    if not null_report["run_level_correlation_controlled"]: blockers.append(rc.RUN_CORRELATION_BLOCKER)
    if not ablations_passed: blockers.append("ablations failed")
    if not FULL_T_COMBINES_ALL_COMPONENTS: blockers.append("no combined T model for the full-T ablation")
    if leakage_detected: blockers.append("leakage detected")
    if artifact_dominance: blockers.append("artifact dominance")
    promoted=not blockers
    reason='promoted' if promoted else 'blocked: '+'; '.join(blockers)
    return type('R',(),dict(dataset_id='ds005620',task=task,metrics_m={'auc':m_auc},metrics_mt={'auc':mt_auc},delta_auc=da,delta_ece=de,promoted=promoted,promotion_reason=reason,null_report=null_report,ablation_report=ablation_report,label_report={'n_non_binary_labels_dropped':n_dropped},leakage_report={'leakage_detected':leakage_detected},artifact_report={'artifact_dominance':artifact_dominance},omega_event={'safe_claim':'residual predictive value'},safe_claim='Level T topology telemetry and Level M under specified controls'))

def write_mt_real_outputs(result, out_dir, joined_rows):
    b=Path(out_dir); b.mkdir(parents=True,exist_ok=True)
    with (b/'features_joined.csv').open('w',newline='') as f:
        fieldnames=["row_id","subject_id","session_id","run_id","window_id","task_label","spectral_power_proxy","entropy_proxy","lzc_proxy","artifact_score","q_net","q_abs","f_dress","defect_density","topology_quality"]
        extras=[k for k in asdict(joined_rows[0]).keys() if k not in fieldnames]
        w=csv.DictWriter(f,fieldnames=fieldnames+extras); w.writeheader(); [w.writerow(asdict(r)) for r in joined_rows]
    (b/'metrics_mt_real.json').write_text(json.dumps({'metrics_m':result.metrics_m,'metrics_mt':result.metrics_mt,'delta_auc':result.delta_auc,'delta_ece':result.delta_ece,**result.label_report,'promoted':result.promoted,'promotion_reason':result.promotion_reason},indent=2))
    (b/'nulls_real.json').write_text(json.dumps(result.null_report,indent=2)); (b/'ablations_real.json').write_text(json.dumps(result.ablation_report,indent=2))
    (b/'leakage_report.json').write_text(json.dumps(result.leakage_report,indent=2)); (b/'artifact_report.json').write_text(json.dumps(result.artifact_report,indent=2)); (b/'omega_event.json').write_text(json.dumps(result.omega_event,indent=2))
    rpt='residual predictive value\nLevel T topology telemetry\nLevel M\nspecified controls\n'; _validate_safe_text(rpt); (b/'report.md').write_text(rpt)

def write_mt_outputs(result,out_dir):
    rows=join_level_m_t_real_rows(build_mock_ds005620_level_m_rows(),build_mock_ds005620_level_t_rows()); write_mt_real_outputs(result,out_dir,rows)
