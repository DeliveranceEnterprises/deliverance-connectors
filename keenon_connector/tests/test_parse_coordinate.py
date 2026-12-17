# SPDX-FileCopyrightText: 2026 Deliverance Enterprises
#
# SPDX-License-Identifier: MIT

"""Tests for the Keenon coordinate string parser."""

from __future__ import annotations

import math

import pytest

from keenon_connector.src.api.models import parse_coordinate


def test_reads_x_y_and_the_heading_in_radians() -> None:
    assert parse_coordinate("3.9,1.54,90") == (3.9, 1.54, math.radians(90))


@pytest.mark.parametrize("coordinate", ["0.01,-3.9,null", "0.01,-3.9,None", "0.01,-3.9,"])
def test_a_missing_heading_gives_no_yaw_but_keeps_the_position(coordinate: str) -> None:
    assert parse_coordinate(coordinate) == (0.01, -3.9, None)


@pytest.mark.parametrize("coordinate", ["", "1.0", "1.0,2.0", "a,b,c", "null,null,null"])
def test_an_unreadable_position_gives_none(coordinate: str) -> None:
    assert parse_coordinate(coordinate) is None
