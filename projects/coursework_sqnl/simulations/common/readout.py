"""Shared sweep parsing and HFSS export for current chip readout workflows."""

import logging
import math

from kqcircuits.pya_resolver import pya
from kqcircuits.simulations.empty_simulation import EmptySimulation
from kqcircuits.simulations.port import EdgePort

from kqcircuits.simulations.export.ansys.ansys_export import export_ansys
from kqcircuits.simulations.export.simulation_export import export_simulation_oas
from kqcircuits.simulations.post_process import PostProcess
from projects.coursework_sqnl.simulations.export_paths import (
    add_kq_post_process_tool_metadata,
    make_simulation_bat_location_independent,
)


class FeedlineSParameterSimulationBase(EmptySimulation):
    """Place the two feedline ports before the simulation layers are split."""

    def _feedline_y(self):
        raise NotImplementedError("The chip variant must provide its feedline height.")

    def build(self):
        feedline_y = self._feedline_y()
        self.ports.append(EdgePort(1, pya.DPoint(self.box.left, feedline_y)))
        self.ports.append(EdgePort(2, pya.DPoint(self.box.right, feedline_y)))
        self.refpoints["crop_port_1"] = self.ports[0].signal_location
        self.refpoints["crop_port_2"] = self.ports[1].signal_location


def format_value(value):
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:g}".replace(".", "p").replace("-", "m")


def parse_values(value):
    """Parse a single value, comma list, or inclusive start:stop:step range."""
    if ":" not in value:
        values = [float(part.strip()) for part in value.split(",") if part.strip()]
    else:
        parts = [float(part.strip()) for part in value.split(":")]
        if len(parts) != 3:
            raise ValueError("Range syntax must be start:stop:step.")
        start, stop, step = parts
        if step <= 0:
            raise ValueError("Range step must be positive.")
        if stop < start:
            raise ValueError("Range stop must be greater than or equal to start.")
        count = int(math.floor((stop - start) / step + 1e-12)) + 1
        values = [start + i * step for i in range(count)]

    if not values:
        raise ValueError("At least one sweep value is required.")
    return values


def make_simulations(layout, args, make_simulation):
    simulations = []
    for resonator_length in parse_values(args.lengths):
        for coupling_length in parse_values(args.coupling_lengths):
            for gap in parse_values(args.gaps):
                simulations.append(make_simulation(layout, args, resonator_length, coupling_length, gap))
    logging.info("Exporting %d HFSS S-parameter case(s).", len(simulations))
    return simulations


def export_readout(simulations, export_path, args):
    """Write the standard KQCircuits HFSS workflow for readout cases."""
    export_simulation_oas(simulations, export_path)
    export_ansys(
        simulations,
        ansys_tool="hfss",
        path=export_path,
        exit_after_run=False,
        frequency=[args.frequency],
        max_delta_s=args.max_delta_s,
        sweep_start=args.sweep_start,
        sweep_end=args.sweep_end,
        sweep_count=args.sweep_count,
        sweep_type=args.sweep_type,
        maximum_passes=args.maximum_passes,
        mesh_size={} if args.gap_mesh_size is None else {"1t1_gap": args.gap_mesh_size},
        post_process=PostProcess("calculate_q_from_s.py") if args.with_kq_port_q else None,
    )
    if args.with_kq_port_q:
        add_kq_post_process_tool_metadata(export_path)
    make_simulation_bat_location_independent(export_path)
