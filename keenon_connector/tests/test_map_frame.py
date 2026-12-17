# SPDX-FileCopyrightText: 2026 Deliverance Enterprises
#
# SPDX-License-Identifier: MIT

"""Tests for how a Keenon map is placed in InOrbit."""

from __future__ import annotations

import io
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from PIL import Image

from keenon_connector.src.api.models import (
    KEENON_MAP_RESOLUTION,
    RobotState,
    keenon_map_frame,
    rotate_png_180,
)
from keenon_connector.src.connector import KeenonConnector

# The map of an S100 as Keenon sent it, and the position of that robot.
S100_ORIGIN = {"isDynamic": True, "width": 482, "height": 448, "originX": -15.6, "originY": -12.05}
S100_POSE = (0.15, -3.47)


def _png(width: int, height: int, pixels: dict | None = None) -> bytes:
    img = Image.new("RGB", (width, height), (255, 255, 255))
    for xy, colour in (pixels or {}).items():
        img.putpixel(xy, colour)
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def _pixel(png: bytes, xy: tuple[int, int]) -> tuple[int, int, int]:
    with Image.open(io.BytesIO(png)) as img:
        return img.convert("RGB").getpixel(xy)


def test_rotating_turns_the_image_half_a_turn() -> None:
    png = _png(4, 3, {(0, 0): (255, 0, 0), (3, 2): (0, 0, 255)})

    turned = rotate_png_180(png)

    assert _pixel(turned, (3, 2)) == (255, 0, 0)  # the top-left pixel is now bottom-right
    assert _pixel(turned, (0, 0)) == (0, 0, 255)


def test_a_centred_map_is_published_as_it_comes() -> None:
    png = _png(4000, 4000)
    origin = {"isDynamic": False, "width": 4000, "height": 4000, "originX": 100.0, "originY": 100.0}

    image, origin_x, origin_y = keenon_map_frame(png, origin)

    assert image == png
    assert (origin_x, origin_y) == (-100.0, -100.0)  # the centre of the image is (0, 0)


def test_a_dynamic_origin_turns_the_map_and_uses_the_origin_keenon_sent() -> None:
    png = _png(482, 448, {(0, 0): (255, 0, 0)})

    image, origin_x, origin_y = keenon_map_frame(png, S100_ORIGIN)

    assert (origin_x, origin_y) == (-15.6, -12.05)
    assert _pixel(image, (481, 447)) == (255, 0, 0)


def test_the_s100_pose_falls_where_the_vendor_formula_puts_it() -> None:
    # The vendor formula, from the image origin at the top-left corner and with y down:
    #   px_x = -20 * x + W + 20 * originX     px_y = 20 * y - 20 * originY
    width, height = S100_ORIGIN["width"], S100_ORIGIN["height"]
    x, y = S100_POSE
    vendor_x = -20 * x + width + 20 * S100_ORIGIN["originX"]
    vendor_y = 20 * y - 20 * S100_ORIGIN["originY"]
    assert (round(vendor_x), round(vendor_y)) == (167, 172)  # upper left of the picture

    _, origin_x, origin_y = keenon_map_frame(_png(width, height), S100_ORIGIN)
    # InOrbit puts a pose at ((x - origin_x) / res, (y - origin_y) / res) from the
    # bottom-left corner of the published image, which is turned half a turn.
    published_x = (x - origin_x) / KEENON_MAP_RESOLUTION
    published_up = (y - origin_y) / KEENON_MAP_RESOLUTION
    assert published_x == pytest.approx(width - vendor_x)
    assert published_up == pytest.approx(vendor_y)  # vendor_y from the top equals up from the bottom, turned


@pytest.mark.parametrize(
    "origin",
    [
        None,
        {},
        {"isDynamic": True, "width": 100, "height": 100, "originX": 1.0, "originY": 1.0},  # another size
        {"isDynamic": True, "width": 482, "height": 448},  # no origin
        {"isDynamic": "yes", "width": 482, "height": 448, "originX": 1.0, "originY": 1.0},
    ],
)
def test_without_a_usable_dynamic_origin_the_map_is_treated_as_centred(origin) -> None:
    png = _png(482, 448)

    image, origin_x, origin_y = keenon_map_frame(png, origin)

    assert image == png
    assert (origin_x, origin_y) == pytest.approx((-12.05, -11.2))


async def test_fetch_robot_map_publishes_the_turned_map_of_an_s100() -> None:
    connector = KeenonConnector.__new__(KeenonConnector)
    connector._robot_states = {"robot-1": RobotState(robot_type="food", floor="1", scene_name="Scene")}
    connector._logger = logging.getLogger("test")
    connector._api_client = SimpleNamespace(
        get_map_with_origin=AsyncMock(return_value=(_png(482, 448, {(0, 0): (255, 0, 0)}), S100_ORIGIN))
    )

    config = await connector.fetch_robot_map("robot-1", "UlXApW")

    assert (config.origin_x, config.origin_y) == (-15.6, -12.05)
    assert config.resolution == KEENON_MAP_RESOLUTION
    assert _pixel(config.image, (481, 447)) == (255, 0, 0)


async def test_fetch_robot_map_gives_nothing_without_an_image() -> None:
    connector = KeenonConnector.__new__(KeenonConnector)
    connector._robot_states = {"robot-1": RobotState(robot_type="food", floor="1")}
    connector._logger = logging.getLogger("test")
    connector._api_client = SimpleNamespace(get_map_with_origin=AsyncMock(return_value=(None, None)))

    assert await connector.fetch_robot_map("robot-1", "UlXApW") is None
