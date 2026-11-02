"""S21 notch summary shared by chip v1 and v2 readout workflows.

Qc is an approximate notch-depth/bandwidth estimate, not a complex circle fit.
"""

import csv
import json
import math
from pathlib import Path

import numpy as np


def simulation_name_from_snp(path):
    return path.stem.replace("_project_SMatrix", "").replace("_SMatrix", "")


def load_parameters(export_path, simulation_name):
    json_path = export_path / f"{simulation_name}.json"
    if not json_path.exists():
        return {}
    with open(json_path, "r", encoding="utf-8-sig") as file:
        return json.load(file).get("parameters", {})


def metadata_from_parameters(parameters):
    metadata = parameters.get("extra_json_data") or {}
    return metadata if isinstance(metadata, dict) else {}


def crossing_frequency(frequency, power, index, target, direction):
    stop = 0 if direction < 0 else len(power) - 1
    i = index
    while i != stop:
        j = i + direction
        if (power[i] <= target <= power[j]) or (power[j] <= target <= power[i]):
            if abs(power[j] - power[i]) < 1e-30:
                return float(frequency[i])
            return float(
                frequency[i]
                + (target - power[i])
                / (power[j] - power[i])
                * (frequency[j] - frequency[i])
            )
        i = j
    return None


def estimate_notch_metrics(frequency_ghz, s21, qc_min, qc_max):
    power = np.abs(s21) ** 2
    index = int(np.argmin(power))
    edge_count = max(2, len(power) // 10)
    baseline = max(
        float(np.median(np.concatenate([power[:edge_count], power[-edge_count:]]))),
        float(np.max(power)),
    )

    target = power[index] + 0.5 * (baseline - power[index])
    left = crossing_frequency(frequency_ghz, power, index, target, -1)
    right = crossing_frequency(frequency_ghz, power, index, target, 1)
    bandwidth = None if left is None or right is None else right - left
    ql = (
        None
        if bandwidth is None or bandwidth <= 0
        else float(frequency_ghz[index] / bandwidth)
    )

    s21_min = math.sqrt(max(float(power[index] / baseline), 0.0))
    qc = None if ql is None or s21_min >= 1 else float(ql / max(1e-12, 1 - s21_min))
    return {
        "f0_ghz": float(frequency_ghz[index]),
        "ql": ql,
        "qc_estimate": qc,
        "qc_in_target": bool(qc is not None and qc_min <= qc <= qc_max),
        "notch_depth_db": float(10 * math.log10(max(power[index] / baseline, 1e-300))),
    }


def summarize_results(export_path, qc_min, qc_max):
    import skrf as rf  # pylint: disable=import-outside-toplevel

    export_path = Path(export_path)
    rows = []
    for snp_path in sorted(export_path.glob("*_SMatrix.s*p")):
        sim_name = simulation_name_from_snp(snp_path)
        metadata = metadata_from_parameters(load_parameters(export_path, sim_name))
        network = rf.Network(str(snp_path))
        rows.append(
            {
                "simulation_name": sim_name,
                "resonator_index": metadata.get("resonator_index"),
                "resonator_length": metadata.get("resonator_length"),
                "coupling_length": metadata.get("coupling_length"),
                "feedline_resonator_gap": metadata.get("feedline_resonator_gap"),
                **estimate_notch_metrics(
                    network.f / 1e9, network.s[:, 1, 0], qc_min, qc_max
                ),
            }
        )

    if not rows:
        raise FileNotFoundError(f"No *_SMatrix.sNp files found in {export_path}")

    fieldnames = [
        "simulation_name",
        "resonator_index",
        "resonator_length",
        "coupling_length",
        "feedline_resonator_gap",
        "f0_ghz",
        "ql",
        "qc_estimate",
        "qc_in_target",
        "notch_depth_db",
    ]
    with open(
        export_path / "readout_resonator_summary.csv", "w", encoding="utf-8", newline=""
    ) as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    with open(
        export_path / "readout_resonator_summary.json", "w", encoding="utf-8"
    ) as file:
        json.dump(rows, file, indent=4)
