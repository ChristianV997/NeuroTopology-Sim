"""Made-up viewer inputs for the page checks.

Every number here is invented so that each page has something to draw. Nothing is
read from a recording, and nothing here is a result.
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import struct
from pathlib import Path

CHANNELS = ["Fz", "Cz", "Pz", "Oz", "F3", "F4", "P3", "P4"]
COORDS = [[0.0, 0.6], [0.0, 0.0], [0.0, -0.6], [0.0, -0.9], [-0.5, 0.5], [0.5, 0.5], [-0.5, -0.5], [0.5, -0.5]]
TRIANGLES = [[0, 4, 1], [0, 1, 5], [1, 4, 6], [1, 7, 5], [1, 6, 2], [1, 2, 7], [2, 6, 3], [2, 3, 7]]
SUBJECTS = ("sub-01", "sub-02")
CONDITIONS = ("awake", "sedated")
ZONES = {"frontal": [0.0, 0.55], "central": [0.0, 0.0], "parietal": [0.0, -0.55], "occipital": [0.0, -0.9]}
BANDS = ("delta", "theta", "alpha", "beta", "gamma_low")
WAVEFORM_RATE_HZ = 125.0


def _wave(seconds: float, hz: float, offset: float) -> list[float]:
    count = int(seconds * WAVEFORM_RATE_HZ)
    return [round(10 * math.sin(2 * math.pi * hz * i / WAVEFORM_RATE_HZ + offset), 3) for i in range(count)]


def _snapshot(seed: int, waveform_seconds: float) -> dict:
    winding = [(1.0 if (i + seed) % 3 == 0 else -1.0 if (i + seed) % 3 == 1 else 0.0) for i in range(len(TRIANGLES))]
    return {
        "channel_coordinates": COORDS,
        "phase": [round(math.sin(seed + i), 4) for i in range(len(CHANNELS))],
        "defects": {"triangle_indices": TRIANGLES, "signed_winding": winding},
        "beta1": 2,
        "h1_cycles": [{"birth_cell": [0, 1], "death_cell": [2, 3], "birth": 0.1, "death": 0.4}],
        "zone_band_power": {
            zone: {"centroid_xy": xy, "n_channels": 2, "bands_power_rel": {band: 0.2 for band in BANDS}}
            for zone, xy in ZONES.items()
        },
        "eeg_waveform": {
            "channels": CHANNELS[:4],
            "sfreq": WAVEFORM_RATE_HZ,
            "samples": [_wave(waveform_seconds, 6 + k, seed + k) for k in range(4)],
        },
    }


def _windows(seed: int) -> list[dict]:
    return [
        {
            "window": i,
            "start_s": 10.0 * i,
            "mean_plv": 0.4 + 0.05 * i,
            "integrated_landscape_area": 0.01,
            "beta1": 1 + (seed % 2),
            "filtration_beta1_max": 2,
            "cubical_persistence": {"diagrams": {"1": [[0.1, 0.4], [0.2, 0.5]]}},
        }
        for i in range(3)
    ]


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def write_cohort(root: Path, waveform_seconds: float = 8.0) -> None:
    """The ds005620 viewer files: subject records, clustering and Mapper graph."""
    for number, subject in enumerate(SUBJECTS):
        _write_json(root / "subjects" / f"{subject}.json", {
            "subject": subject,
            "n_channels": len(CHANNELS),
            "spatial": {c: _snapshot(number + k, waveform_seconds) for k, c in enumerate(CONDITIONS)},
            "topology_windows": {c: _windows(number + k) for k, c in enumerate(CONDITIONS)},
            "cubical_h1_bottleneck_distance_last_window": 0.2,
        })

    enriched = {
        c: {
            "clustering": {"n_clusters": 2, "n_noise": 0, "triangle_cluster_label": [i % 2 for i in range(len(TRIANGLES))]},
            "landscape": {"grid": [0.0, 0.25, 0.5], "curve": [0.0, 0.15, 0.0]},
        }
        for c in CONDITIONS
    }
    _write_json(root / "vortex_field_clustering_landscape.json",
                {"cohort_average": enriched, "subjects": {s: enriched for s in SUBJECTS}})

    nodes = [
        {
            "id": f"cube{i}",
            "size": 3,
            "awake_fraction": i / 3,
            "feature_mean": {"mean_plv": 0.4},
            "members": [{"subject": SUBJECTS[0], "condition": "awake", "window": 0, "start_s": 0.0}],
        }
        for i in range(4)
    ]
    _write_json(root / "mapper_graph.json", {
        "n_windows": 12,
        "n_subjects": len(SUBJECTS),
        "nodes": nodes,
        "edges": [{"source": f"cube{i}", "target": f"cube{i + 1}"} for i in range(3)],
    })


def _brain_graph() -> dict:
    return {
        "centroids": [[-20.0, 0.0, 0.0], [20.0, 0.0, 0.0], [0.0, 20.0, 10.0]],
        "edges": [{"source": 0, "target": 1, "weight": 0.8}, {"source": 1, "target": 2, "weight": -0.5}],
    }


def write_connectomes(drug_placebo_root: Path, labelled_root: Path) -> None:
    _write_json(drug_placebo_root / "fmri_connectome.json", {
        "n_subjects": 1,
        "n_subjects_with_graph_structure": 1,
        "subjects": [{"id": SUBJECTS[0], "conditions": {"drug": {"graph": _brain_graph()}, "placebo": {"graph": _brain_graph()}}}],
        "paired_stats": {"metrics": {"betti1": {"drug_mean": 1.0, "placebo_mean": 2.0, "paired_t_p": 0.5}}},
    })
    _write_json(labelled_root / "fmri_connectome_labeled.json", {
        "n_subjects": 1,
        "subjects": [{"id": SUBJECTS[0], "group": "made-up", "graph": {**_brain_graph(), "labels": ["a", "b", "c"]}}],
    })


def write_volume(dataset_root: Path) -> None:
    """A tiny 4D NIfTI-1 file (16x16x16, 3 frames) for the volumetric viewer."""
    nx = ny = nz = 16
    frames = 3
    header = bytearray(348)
    struct.pack_into("<i", header, 0, 348)
    struct.pack_into("<8h", header, 40, 4, nx, ny, nz, frames, 1, 1, 1)
    struct.pack_into("<2h", header, 70, 16, 32)  # float32
    struct.pack_into("<8f", header, 76, 1.0, 2.0, 2.0, 2.0, 1.0, 1.0, 1.0, 1.0)
    struct.pack_into("<f", header, 108, 352.0)  # data offset
    struct.pack_into("<f", header, 112, 1.0)  # scale slope
    struct.pack_into("<2h", header, 252, 0, 1)  # use the sform below
    struct.pack_into("<4f", header, 280, 2.0, 0.0, 0.0, -16.0)
    struct.pack_into("<4f", header, 296, 0.0, 2.0, 0.0, -16.0)
    struct.pack_into("<4f", header, 312, 0.0, 0.0, 2.0, -16.0)
    header[344:348] = b"n+1\0"
    values = [
        max(0.0, 8.0 - math.dist((x, y, z), (8, 8, 8))) * (1 + 0.1 * t)
        for t in range(frames) for z in range(nz) for y in range(ny) for x in range(nx)
    ]
    path = dataset_root / SUBJECTS[0] / "func" / f"{SUBJECTS[0]}_task-rest_bold.nii.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(bytes(header) + b"\0" * 4 + struct.pack(f"<{len(values)}f", *values), mtime=0))


def write_level_t(root: Path) -> None:
    """The window table behind the 3D cortex playback page."""
    root.mkdir(parents=True, exist_ok=True)
    fields = ["row_id", "subject_id", "task_label", "window_id", "window_start_s", "window_end_s",
              "q_net", "q_abs", "f_dress", "defect_density", "topology_quality",
              "null_method", "warnings", "source_file"]
    with (root / "sub-01_features_t.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for i in range(6):
            writer.writerow({
                "row_id": i, "subject_id": SUBJECTS[0], "task_label": "awake" if i < 3 else "sed",
                "window_id": i, "window_start_s": 10 * i, "window_end_s": 10 * i + 10,
                "q_net": 0.0001 * i, "q_abs": 0.001, "f_dress": 0.0002 * i, "defect_density": 0.01,
                "topology_quality": 0.9, "null_method": "none", "warnings": "", "source_file": "made-up",
            })
    _write_json(root / "manifest.json", {"processed_subjects": {SUBJECTS[0]: 6}, "failed_subjects": {}})
