# This code is part of KQCircuits
# Copyright (C) 2021 IQM Finland Oy
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
# License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
# version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with this program. If not, see
# https://www.gnu.org/licenses/gpl-3.0.html.
#
# The software distribution should follow IQM trademark policy for open-source software
# (meetiqm.com/iqm-open-source-trademark-policy). IQM welcomes contributions to the code.
# Please see our contribution agreements for individuals (meetiqm.com/iqm-individual-contributor-license-agreement)
# and organizations (meetiqm.com/iqm-organization-contributor-license-agreement).


from kqcircuits.elements.meander import Meander

from projects.coursework_sqnl.qubits.double_pads_sqnl import DoublePadsSQNL

from kqcircuits.pya_resolver import pya
from kqcircuits.util.parameters import Param, pdt, add_parameters_from
from projects.coursework_sqnl.junctions import SQNL_MANHATTAN_SINGLE_JUNCTION

from projects.coursework_sqnl.util.chip_base import SqnlChipBase, _get_num_meanders

_DOUBLE_PADS_SQNL_DRAWING_PARAMETERS = (
    "junction_type",
    "include_contact_pads",
    "finger_overlap",
    "pad_height",
    "pad_width",
    "pad_rounding_radius",
    "x_offset",
)


@add_parameters_from(
    DoublePadsSQNL,
    *_DOUBLE_PADS_SQNL_DRAWING_PARAMETERS,
    junction_type=SQNL_MANHATTAN_SINGLE_JUNCTION,
)
class SqnlSingle(SqnlChipBase):
    """The PCell declaration for a single-qubit SQNL chip.

    The SQNL single chip has one qubit coupled by one readout resonator to a horizontal feedline.

    Attributes:
        launchers: A dictionary where the keys are names of the launchers and values are tuples whose first elements
            are positions of the launchers.

        qubits_refpoints: A tuple containing the refpoints for the single qubit.

    """

    readout_coupling_lengths = Param(
        pdt.TypeList, "Readout resonator feedline coupling lengths", [700]  # 400 for q 6000
    )
    readout_feedline_gap = Param(
        pdt.TypeDouble,
        "Centerline distance between feedline and readout resonator coupling section",
        27,
        unit="um",
    )

    def _produce_qubits(self):
        """Produces one DoublePadsSQNL qubit in a predefined position.

        Returns:
            A tuple containing the refpoints of the single qubit.

        """
        # qubit = self.add_element(
        #     Swissmon,
        #     fluxline_type="none",
        #     arm_length=[146] * 4,
        #     arm_width=[24] * 4,
        #     gap_width=[24] * 4,
        #     island_r=2,
        #     cpl_length=[0, 140, 0],
        #     cpl_width=[60, 24, 60],
        #     cpl_gap=[110, 102, 110],
        #     cl_offset=[200, 200],
        # )
        qubit = self.add_element(
            DoublePadsSQNL,
            junction_type=self.junction_type,
            drive_position=[-450, 0],
            finger_overlap=self.finger_overlap,
            include_contact_pads=self.include_contact_pads,
            pad_width=self.pad_width,
            pad_height=self.pad_height,
            pad_rounding_radius=self.pad_rounding_radius,
            x_offset=self.x_offset,
        )
        qubit_spacing_y = 2600  # shortest y-distance between qubit centers on different sides of the feedline
        qubits_center_x = 5e3 + 400  # the x-coordinate around which qubits are centered
        y_a = float(self.feedline_y) + qubit_spacing_y / 2
        qb0_refpoints = self._produce_qubit(qubit, qubits_center_x, y_a, 2, "qb_0")
        return (qb0_refpoints,)

    def _produce_readout_resonator(self, total_length, coupling_length, pos_cplr, above_feedline, resonator_index=None):
        """Produces a readout resonator coupled to a qubit.

        The resonator starts from the feedline-side shorted end, goes along the feedline coupling section, and finally
        meanders to the qubit coupler port.

        Args:
            total_length: A float defining the total length of the resonator waveguide.
            coupling_length: A float defining the length of the part of the resonator coupled to the feedline.
            pos_cplr: A DPoint defining the qubit coupler port, which is the end of the resonator meander.
            above_feedline: A boolean value telling if the qubit is above the feedline or not.

        """
        # We define a factor depending on which side of the feedline the qubit is on. This lets us define all resonators
        # in the same way.
        if above_feedline:
            factor = 1
        else:
            factor = -1
        turn_radius = float(self.readout_turn_radius)
        distance_to_feedline = float(self.readout_feedline_gap)
        feedline_y = float(self.feedline_y)
        feedline_coupling_y = feedline_y + factor * distance_to_feedline
        short_end_x = pos_cplr.x - (coupling_length + 2 * turn_radius)
        short_end = pya.DPoint(
            short_end_x,
            feedline_y + factor * distance_to_feedline + factor * 2 * turn_radius,
        )
        meander_start = pya.DPoint(
            pos_cplr.x,
            feedline_y + factor * distance_to_feedline + factor * 2 * turn_radius,
        )
        # non-meandering part of the resonator
        coupler_waveguide = self._produce_waveguide(
            [
                short_end,
                pya.DPoint(short_end_x, feedline_coupling_y),
                pya.DPoint(pos_cplr.x, feedline_coupling_y),
                meander_start,
            ],
            term1=0,
            turn_radius=turn_radius,
        )
        if resonator_index is not None:
            self.refpoints[f"readout_{resonator_index}_short"] = short_end
        len_coupler = coupler_waveguide.length()
        # meandering part of the resonator
        meander_length = total_length - len_coupler
        w = float(self.readout_meander_width)
        num_meanders = _get_num_meanders(meander_length, turn_radius, w)
        direct_meander_length = meander_start.distance(pos_cplr)
        max_meanders = max(1, int(direct_meander_length / (2 * turn_radius) - 1))
        num_meanders = min(num_meanders, max_meanders)
        self.insert_cell(
            Meander,
            start_point=meander_start,
            end_point=pos_cplr,
            length=meander_length,
            meanders=num_meanders,
            r=turn_radius,
        )
