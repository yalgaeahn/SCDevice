"""Write a named Maxwell matrix in fF from a TC3Q KQCircuits Q3D result."""

import argparse
import csv
import json
import math
from pathlib import Path


def maxwell_ff(data, nets):
    keys = {f"C_{i}_{j}" for i in nets for j in nets}
    if keys != {k for k in data if k.startswith("C_")}:
        raise ValueError("Q3D signal nets differ from net_map.json; inspect the AEDT excitations")
    rows = []
    for net_i in nets:
        row = []
        for net_j in nets:
            (value,) = data[f"C_{net_i}_{net_j}"]
            if not math.isfinite(value):
                raise ValueError(f"Invalid capacitance for {net_i}, {net_j}")
            row.append(value * 1e15)
        diag = nets.index(net_i)
        total = math.fsum(row)
        rows.append([total if j == diag else -x for j, x in enumerate(row)])
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path, help="KQCircuits *_project_results.json")
    args = parser.parse_args()
    folder = args.result.parent
    nets = json.loads((folder / "net_map.json").read_text())["nets"]
    data = json.loads(args.result.read_text())["Cdata"]
    rows = maxwell_ff(data, list(nets))
    labels = [v["label"] for v in nets.values()]
    with (folder / "tc3q_maxwell_fF.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["conductor", *labels])
        writer.writerows([label, *row] for label, row in zip(labels, rows))


if __name__ == "__main__":
    main()
