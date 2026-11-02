"""Eigenmode export for an SQNL chip v2 qubit/readout/feedline crop."""

import argparse
import logging
import sys
from pathlib import Path

from kqcircuits.pya_resolver import pya
from kqcircuits.simulations.empty_simulation import EmptySimulation
from kqcircuits.simulations.port import EdgePort

from projects.coursework_sqnl.chips.sqnl_chip_v2 import SqnlSingleV2 as SqnlSingle
from projects.coursework_sqnl.chips.sqnl_chip_v2 import V1_QUBIT_SPACING_Y, V2_QUBIT_SPACING_Y
from projects.coursework_sqnl.junctions import SQNL_DIRECT_LEAD_SIM
from projects.coursework_sqnl.junctions.direct_lead_sim import (
    DIRECT_LEAD_ATTACH_SPAN_UM,
    JUNCTION_TERMINAL_MODEL,
    SURROGATE_PADS_ENABLED,
)
from projects.coursework_sqnl.simulations.common.readout_geometry import (
    format_value,
    point_inside_box,
    suppress_from_cell_cell_warning,
)
from projects.coursework_sqnl.simulations.transmon_targets import JUNCTION_INDUCTANCE_H

from projects.coursework_sqnl.simulations.common.chip_geometry import (
    copy_relevant_refpoints,
    exported_gds_layer_counts,
    exported_setting,
    first_value,
    get_cell_refpoints,
    load_exported_json,
    recursive_shape_count,
    static_cell_for_simulation,
)

from projects.coursework_sqnl.simulations.common import eigenmode
from projects.coursework_sqnl.simulations.common.eigenmode import (
    pyepr_post_process,
    target_metadata,
    selected_modes,
    find_junction_refpoints,
    add_junction_internal_port,
)

EIGENMODE_DEFAULTS = {
    "fast": {
        "min_frequency": 3.5,
        "n_modes": 3,
        "max_delta_f": 0.05,
        "maximum_passes": 6,
        "minimum_passes": 1,
        "minimum_converged_passes": 1,
        "mesh_gap": 30,
        "simulation_flags": [],
    },
    "pyepr": {
        "min_frequency": 4.5,
        "n_modes": 2,
        "max_delta_f": 0.01,
        "maximum_passes": 9,
        "minimum_passes": 1,
        "minimum_converged_passes": 1,
        "mesh_gap": 30,
        "simulation_flags": ["pyepr"],
    },
}


def chip_default(name):
    return SqnlSingle.get_schema()[name].default


def first_chip_default(name):
    value = chip_default(name)
    return value[0] if isinstance(value, list) else value


def selected_readout_parameters(args):
    selected_length = first_chip_default("readout_res_lengths")
    return selected_length, [selected_length], [args.coupling_length]


def build_sqnl_chip_v2_cell(layout, args):
    selected_length, readout_res_lengths, readout_coupling_lengths = selected_readout_parameters(args)
    cell = SqnlSingle.create(
        layout,
        name_chip="BASIC",
        with_grid=False,
        junction_type=SQNL_DIRECT_LEAD_SIM,
        name_mask="SQNL",
        name_copy=None,
        a=args.center_trace_width,
        b=args.gap_width,
        readout_res_lengths=readout_res_lengths,
        readout_coupling_lengths=readout_coupling_lengths,
        readout_feedline_gap=args.gap,
        readout_turn_radius=args.turn_radius,
        readout_meander_width=args.meander_width,
        feedline_y=chip_default("feedline_y"),
        feedline_x_distance=chip_default("feedline_x_distance"),
        use_readout_resonators=True,
        use_qubits=True,
        use_feedline=args.use_feedline,
    )
    return cell, selected_length, readout_res_lengths, readout_coupling_lengths


def crop_box_for_chip_v2(refpoints, args):
    cplr = refpoints["qb_0_port_cplr"]
    base = refpoints["qb_0_base"]
    readout_short = refpoints.get("readout_0_short", cplr)
    readout_margin = max(args.crop_readout_margin, args.meander_width / 2 + args.turn_radius)

    left = min(cplr.x - args.crop_half_width, readout_short.x - readout_margin)
    right = cplr.x + args.crop_half_width

    if left < refpoints["W_port"].x or right > refpoints["E_port"].x:
        raise ValueError("Crop x range must stay inside the straight W-E feedline segment.")

    feedline_y = chip_default("feedline_y")
    return pya.DBox(
        pya.DPoint(left, feedline_y - args.crop_feedline_margin),
        pya.DPoint(right, base.y + args.crop_qubit_margin),
    )


def make_readout_metadata(
    args,
    mode,
    resonator_length,
    readout_res_lengths,
    readout_coupling_lengths,
    crop_box,
):
    return {
        "resonator_index": 0,
        "resonator_length": resonator_length,
        "coupling_length": args.coupling_length,
        "feedline_resonator_gap": args.gap,
        "use_feedline": args.use_feedline,
        "center_trace_width": args.center_trace_width,
        "gap_width": args.gap_width,
        "readout_res_lengths": readout_res_lengths,
        "readout_coupling_lengths": readout_coupling_lengths,
        "readout_short_type": "galvanic_term2_0",
        "crop_box": crop_box,
        "source_cell": "sqnl_chip_v2.SqnlSingleV2",
        "eigenmode_mode": mode,
        "qubit_spacing_y": V2_QUBIT_SPACING_Y,
        **target_metadata(args.junction_capacitance_ff),
    }


def make_simulation(layout, args, mode):
    source_cell, selected_length, readout_res_lengths, readout_coupling_lengths = build_sqnl_chip_v2_cell(layout, args)
    cell = static_cell_for_simulation(source_cell)
    refpoints = get_cell_refpoints(cell)
    crop_box = crop_box_for_chip_v2(refpoints, args)
    feedline_suffix = "" if args.use_feedline else "_nofeedline"
    name = (
        f"sqnl_chip_v2_eigen_{mode}_len_{format_value(selected_length)}"
        f"_cpl_{format_value(args.coupling_length)}_gap_{format_value(args.gap)}"
        f"{feedline_suffix}"
    )
    metadata = make_readout_metadata(
        args,
        mode,
        selected_length,
        readout_res_lengths,
        readout_coupling_lengths,
        crop_box,
    )
    simulation_kwargs = {
        "margin": 0,
        "box": crop_box,
        "ground_grid_box": crop_box,
        "name": name,
        "face_stack": ["1t1"],
        "use_ports": True,
        "extra_json_data": metadata,
    }
    if mode == "pyepr":
        simulation_kwargs.update(
            {
                "tls_layer_thickness": 5e-3,
                "tls_sheet_approximation": True,
            }
        )

    with suppress_from_cell_cell_warning():
        simulation = EmptySimulation.from_cell(cell, **simulation_kwargs)
    copy_relevant_refpoints(simulation, refpoints)
    add_junction_internal_port(simulation, refpoints, args)
    return simulation


def run_smoke_check(simulation, export_path, mode, settings, args):
    assert (export_path / "simulation.oas").exists(), "Missing simulation.oas."
    assert (export_path / "simulation.bat").exists(), "Missing simulation.bat."
    simulation_bat = (export_path / "simulation.bat").read_text(encoding="utf-8")
    assert ("run_pyepr_t1_estimate.py" in simulation_bat) == (mode == "pyepr")
    if mode == "pyepr":
        assert "python_sitecustomize" in simulation_bat

    exported = load_exported_json(export_path, simulation)
    assert exported["ansys_tool"] == "eigenmode"
    assert exported_setting(exported, "n_modes") == settings["n_modes"]
    assert exported_setting(exported, "min_frequency") == settings["min_frequency"]
    assert exported_setting(exported, "max_delta_f") == settings["max_delta_f"]
    assert exported.get("mesh_size", exported["parameters"].get("mesh_size")) == {"1t1_gap": settings["mesh_gap"]}
    flags = exported.get("simulation_flags") or exported["parameters"].get("simulation_flags")
    assert ([] if flags is None else flags) == settings["simulation_flags"]
    gds_layer_counts = exported_gds_layer_counts(export_path, exported)
    missing_layers = [
        layer_name
        for layer_name in ("1t1_signal_1", "1t1_signal_2", "1t1_gap", "1t1_ground")
        if gds_layer_counts.get(layer_name, 0) == 0
    ]
    assert not missing_layers, f"Exported GDS has no shapes on layers: {missing_layers}."

    ports = exported["ports"]
    assert len(ports) == 1, f"Expected only one junction port, got {len(ports)}."
    assert ports[0]["type"] == "InternalPort"
    assert ports[0]["junction"] is True
    assert abs(ports[0]["inductance"] - JUNCTION_INDUCTANCE_H) < 1e-15
    assert not any(port["type"] == "EdgePort" for port in ports)

    parameters = exported["parameters"]
    tls_thickness = first_value(parameters.get("tls_layer_thickness", [0.0]))
    if mode == "pyepr":
        assert parameters["tls_sheet_approximation"] is True
        assert abs(tls_thickness - 5e-3) < 1e-12
    else:
        assert parameters["tls_sheet_approximation"] is False
        assert abs(tls_thickness) < 1e-12

    metadata = parameters["extra_json_data"]
    assert metadata["source_cell"] == "sqnl_chip_v2.SqnlSingleV2"
    assert metadata["eigenmode_mode"] == mode
    assert metadata["use_feedline"] == args.use_feedline
    assert metadata["resonator_length"] == first_chip_default("readout_res_lengths")
    assert metadata["readout_res_lengths"][0] == first_chip_default("readout_res_lengths")
    assert metadata["readout_short_type"] == "galvanic_term2_0"
    assert metadata["qubit_spacing_y"] == V2_QUBIT_SPACING_Y
    assert metadata["sim_junction_type"] == SQNL_DIRECT_LEAD_SIM
    assert metadata["junction_terminal_model"] == JUNCTION_TERMINAL_MODEL
    assert metadata["surrogate_pads_enabled"] is False

    for key in ("qb_0_base", "qb_0_port_cplr", "readout_0_short"):
        assert point_inside_box(simulation.refpoints[key], simulation.box)
    for key in simulation.extra_json_data["junction_refpoints"]:
        assert point_inside_box(simulation.refpoints[key], simulation.box)

    assert simulation.refpoints["readout_0_short"].x < simulation.refpoints["qb_0_port_cplr"].x
    assert simulation.refpoints["readout_0_short"].y < simulation.refpoints["qb_0_port_cplr"].y
    qubit_lift = (V2_QUBIT_SPACING_Y - V1_QUBIT_SPACING_Y) / 2
    assert abs(simulation.refpoints["qb_0_port_cplr"].y - simulation.refpoints["readout_0_short"].y - qubit_lift) < 1e-9
    assert (
        abs(
            simulation.refpoints[simulation.extra_json_data["junction_refpoints"][0]].distance(
                simulation.refpoints[simulation.extra_json_data["junction_refpoints"][1]]
            )
            - DIRECT_LEAD_ATTACH_SPAN_UM
        )
        < 1e-3
    )
    assert not any(isinstance(port, EdgePort) for port in simulation.ports)


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["fast", "pyepr", "both"], default="pyepr")
    parser.add_argument("--coupling-length", type=float, default=first_chip_default("readout_coupling_lengths"))
    parser.add_argument("--gap", type=float, default=chip_default("readout_feedline_gap"))
    parser.add_argument("--turn-radius", type=float, default=chip_default("readout_turn_radius"))
    parser.add_argument("--meander-width", type=float, default=chip_default("readout_meander_width"))
    parser.add_argument("--crop-half-width", type=float, default=1000)
    parser.add_argument("--crop-readout-margin", type=float, default=700)
    parser.add_argument("--crop-feedline-margin", type=float, default=500)
    parser.add_argument("--crop-qubit-margin", type=float, default=800)
    parser.add_argument("--center-trace-width", type=float, default=chip_default("a"))
    parser.add_argument("--gap-width", type=float, default=chip_default("b"))
    parser.add_argument("--junction-capacitance-ff", type=float, default=0.1)
    parser.add_argument("--min-frequency", type=float)
    parser.add_argument("--n-modes", type=int)
    parser.add_argument("--max-delta-f", type=float)
    parser.add_argument("--maximum-passes", type=int)
    parser.add_argument("--minimum-passes", type=int)
    parser.add_argument("--minimum-converged-passes", type=int)
    parser.add_argument("--mesh-gap", type=float)
    parser.add_argument("--export-dir", type=Path)
    parser.add_argument("--no-feedline", dest="use_feedline", action="store_false")
    parser.set_defaults(use_feedline=True)
    parser.add_argument("--smoke-check", action="store_true")
    return parser.parse_known_args()[0]


def mode_settings(args, mode):
    return eigenmode.mode_settings(args, mode, EIGENMODE_DEFAULTS)


def prepare_export_path(args, mode):
    return eigenmode.prepare_export_path(args, mode, __file__)


def export_mode(args, mode):
    return eigenmode.export_mode(
        args,
        mode,
        mode_settings(args, mode),
        prepare_export_path(args, mode),
        make_simulation,
        run_smoke_check,
    )


def main():
    args = parse_args()
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)

    for mode in selected_modes(args):
        export_mode(args, mode)


if __name__ == "__main__":
    main()
