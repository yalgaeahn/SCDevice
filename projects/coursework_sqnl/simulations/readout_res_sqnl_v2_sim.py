"""HFSS S-parameter export for the SQNL chip v2 in-situ readout resonator."""

import argparse
import logging
import sys
from pathlib import Path

from kqcircuits.pya_resolver import pya
from kqcircuits.simulations.port import EdgePort, InternalPort

from projects.coursework_sqnl.chips.sqnl_chip_v2 import SqnlSingleV2 as SqnlSingle
from projects.coursework_sqnl.chips.sqnl_chip_v2 import V1_QUBIT_SPACING_Y, V2_QUBIT_SPACING_Y
from projects.coursework_sqnl.junctions import SQNL_DIRECT_LEAD_SIM
from projects.coursework_sqnl.simulations.export_paths import create_or_empty_project_tmp_directory, PROJECT_TMP_PATH

from projects.coursework_sqnl.simulations.post_process.readout_summary import summarize_results

from projects.coursework_sqnl.simulations.common.chip_geometry import (
    copy_relevant_refpoints,
    exported_setting,
    first_value,
    get_cell_refpoints,
    load_exported_json,
    static_cell_for_simulation,
)

from projects.coursework_sqnl.simulations.common.readout_geometry import (
    point_inside_box,
    suppress_from_cell_cell_warning,
)
from projects.coursework_sqnl.simulations.common.readout import (
    FeedlineSParameterSimulationBase,
    format_value,
    parse_values,
    make_simulations as make_readout_simulations,
    export_readout,
)


def chip_default(name):
    return SqnlSingle.get_schema()[name].default


def first_chip_default(name):
    value = chip_default(name)
    return value[0] if isinstance(value, list) else value


class FeedlineSParameterSimulation(FeedlineSParameterSimulationBase):
    """Readout simulation using this chip variant's feedline position."""

    def _feedline_y(self):
        return chip_default("feedline_y")


def build_sqnl_chip_v2_cell(layout, args, resonator_length, coupling_length, gap):
    resonator_length = first_chip_default("readout_res_lengths")
    readout_res_lengths = [resonator_length]
    readout_coupling_lengths = [coupling_length]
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
        readout_feedline_gap=gap,
        readout_turn_radius=args.turn_radius,
        readout_meander_width=args.meander_width,
        feedline_y=chip_default("feedline_y"),
        feedline_x_distance=chip_default("feedline_x_distance"),
        use_readout_resonators=True,
        use_qubits=True,
    )
    return cell, readout_res_lengths, readout_coupling_lengths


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
    resonator_length,
    coupling_length,
    gap,
    readout_res_lengths,
    readout_coupling_lengths,
    crop_box,
):
    return {
        "resonator_index": 0,
        "resonator_length": resonator_length,
        "coupling_length": coupling_length,
        "feedline_resonator_gap": gap,
        "center_trace_width": args.center_trace_width,
        "gap_width": args.gap_width,
        "readout_res_lengths": readout_res_lengths,
        "readout_coupling_lengths": readout_coupling_lengths,
        "readout_short_type": "galvanic_term2_0",
        "crop_box": crop_box,
        "source_cell": "sqnl_chip_v2.SqnlSingleV2",
        "simulation_type": "in_situ_readout_feedline_2port_sparameter",
        "sim_junction_type": SQNL_DIRECT_LEAD_SIM,
        "circle_fit_included": False,
        "qubit_spacing_y": V2_QUBIT_SPACING_Y,
    }


def make_simulation(layout, args, resonator_length, coupling_length, gap):
    source_cell, readout_res_lengths, readout_coupling_lengths = build_sqnl_chip_v2_cell(
        layout,
        args,
        resonator_length,
        coupling_length,
        gap,
    )
    cell = static_cell_for_simulation(source_cell)
    refpoints = get_cell_refpoints(cell)
    crop_box = crop_box_for_chip_v2(refpoints, args)
    name = (
        f"sqnl_chip_v2_ro_s21_len_{format_value(readout_res_lengths[0])}"
        f"_cpl_{format_value(coupling_length)}_gap_{format_value(gap)}"
    )
    metadata = make_readout_metadata(
        args,
        readout_res_lengths[0],
        coupling_length,
        gap,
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
        "port_size": args.port_size,
        "extra_json_data": metadata,
    }

    with suppress_from_cell_cell_warning():
        simulation = FeedlineSParameterSimulation.from_cell(cell, **simulation_kwargs)
    copy_relevant_refpoints(simulation, refpoints)
    return simulation


def run_smoke_check(simulations, export_path, args):
    assert (export_path / "simulation.oas").exists(), "Missing simulation.oas."
    assert (export_path / "simulation.bat").exists(), "Missing simulation.bat."
    simulation_bat = (export_path / "simulation.bat").read_text(encoding="utf-8")
    assert ("calculate_q_from_s.py" in simulation_bat) == args.with_kq_port_q

    for simulation in simulations:
        exported = load_exported_json(export_path, simulation)
        assert exported["ansys_tool"] == "hfss"
        assert first_value(exported_setting(exported, "frequency")) == args.frequency
        assert exported_setting(exported, "sweep_start") == args.sweep_start
        assert exported_setting(exported, "sweep_end") == args.sweep_end
        assert exported_setting(exported, "sweep_count") == args.sweep_count
        assert exported_setting(exported, "sweep_type") == args.sweep_type
        assert exported_setting(exported, "max_delta_s") == args.max_delta_s
        assert exported_setting(exported, "maximum_passes") == args.maximum_passes
        expected_mesh_size = {} if args.gap_mesh_size is None else {"1t1_gap": args.gap_mesh_size}
        assert exported.get("mesh_size", {}) == expected_mesh_size

        ports = exported["ports"]
        assert len(ports) == 2, f"Expected exactly two feedline ports, got {len(ports)}."
        assert all(port["type"] == "EdgePort" for port in ports)
        assert not any(port["type"] == "InternalPort" for port in ports)
        assert not any(port.get("junction") for port in ports)

        edge_ports = [port for port in simulation.ports if isinstance(port, EdgePort)]
        internal_ports = [port for port in simulation.ports if isinstance(port, InternalPort)]
        assert len(edge_ports) == 2
        assert not internal_ports
        assert abs(edge_ports[0].signal_location.x - simulation.box.left) < 1e-9
        assert abs(edge_ports[1].signal_location.x - simulation.box.right) < 1e-9
        assert edge_ports[0].signal_location.y == chip_default("feedline_y")
        assert edge_ports[1].signal_location.y == chip_default("feedline_y")

        metadata = exported["parameters"]["extra_json_data"]
        assert metadata["source_cell"] == "sqnl_chip_v2.SqnlSingleV2"
        assert metadata["simulation_type"] == "in_situ_readout_feedline_2port_sparameter"
        assert metadata["circle_fit_included"] is False
        assert metadata["resonator_index"] == 0
        assert metadata["resonator_length"] == first_chip_default("readout_res_lengths")
        assert metadata["readout_res_lengths"][0] == first_chip_default("readout_res_lengths")
        assert metadata["readout_coupling_lengths"][0] == metadata["coupling_length"]
        assert metadata["readout_short_type"] == "galvanic_term2_0"
        assert metadata["qubit_spacing_y"] == V2_QUBIT_SPACING_Y

        for key in ("qb_0_port_cplr", "qb_0_base", "readout_0_short"):
            assert key in simulation.refpoints, f"Missing refpoint: {key}."
            assert point_inside_box(simulation.refpoints[key], simulation.box)
        assert simulation.refpoints["readout_0_short"].x < simulation.refpoints["qb_0_port_cplr"].x
        assert simulation.refpoints["readout_0_short"].y < simulation.refpoints["qb_0_port_cplr"].y
        qubit_lift = (V2_QUBIT_SPACING_Y - V1_QUBIT_SPACING_Y) / 2
        assert (
            abs(simulation.refpoints["qb_0_port_cplr"].y - simulation.refpoints["readout_0_short"].y - qubit_lift)
            < 1e-9
        )


def make_simulations(layout, args):
    return make_readout_simulations(layout, args, make_simulation)


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lengths", default=str(first_chip_default("readout_res_lengths")), help=argparse.SUPPRESS)
    parser.add_argument("--coupling-lengths", default=str(first_chip_default("readout_coupling_lengths")))
    parser.add_argument("--gaps", default=str(chip_default("readout_feedline_gap")))
    parser.add_argument("--frequency", type=float, default=6.00)
    parser.add_argument("--sweep-start", type=float, default=5.9)
    parser.add_argument("--sweep-end", type=float, default=6.1)
    parser.add_argument("--sweep-count", type=int, default=10001)
    parser.add_argument("--sweep-type", choices=["interpolating", "discrete", "fast"], default="discrete")
    parser.add_argument("--max-delta-s", type=float, default=0.01)
    parser.add_argument("--maximum-passes", type=int, default=8)
    parser.add_argument("--crop-half-width", type=float, default=1000)
    parser.add_argument("--crop-readout-margin", type=float, default=700)
    parser.add_argument("--crop-feedline-margin", type=float, default=500)
    parser.add_argument("--crop-qubit-margin", type=float, default=800)
    parser.add_argument("--center-trace-width", type=float, default=chip_default("a"))
    parser.add_argument("--gap-width", type=float, default=chip_default("b"))
    parser.add_argument("--gap-mesh-size", type=float, default=None)
    parser.add_argument("--turn-radius", type=float, default=chip_default("readout_turn_radius"))
    parser.add_argument("--meander-width", type=float, default=chip_default("readout_meander_width"))
    parser.add_argument("--port-size", type=float, default=200)
    parser.add_argument("--export-dir", type=Path)
    parser.add_argument("--with-kq-port-q", action="store_true")
    parser.add_argument("--smoke-check", action="store_true")
    parser.add_argument(
        "--summarize-only",
        action="store_true",
        help="Summarize existing S-parameter files without exporting or clearing the output directory",
    )
    parser.add_argument("--qc-min", type=float, default=50000)
    parser.add_argument("--qc-max", type=float, default=100000)
    return parser.parse_known_args()[0]


def main():
    args = parse_args()
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)

    if args.summarize_only:
        export_path = args.export_dir or PROJECT_TMP_PATH / (Path(__file__).stem + "_hfss")
        summarize_results(export_path, args.qc_min, args.qc_max)
        return

    export_path = args.export_dir or create_or_empty_project_tmp_directory(Path(__file__).stem + "_hfss")
    export_path.mkdir(parents=True, exist_ok=True)

    layout = pya.Layout()
    simulations = make_simulations(layout, args)
    export_readout(simulations, export_path, args)
    if args.smoke_check:
        run_smoke_check(simulations, export_path, args)


if __name__ == "__main__":
    main()
