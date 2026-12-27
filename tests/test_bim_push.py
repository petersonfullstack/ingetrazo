# SPDX-License-Identifier: GPL-3.0-or-later
"""Push/Pull on the elements (core/bim_push.py): the face pulled says what
changes, and the element goes on being one."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from core import bim_engine, bim_link, bim_make, bim_place, bim_push, bim_walls
from core.history import History
from core.scene import Scene

os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(bim_engine.find_engine() is None,
                                reason="the BIM engine is not installed")

SQUARE = [(0, 0), (4, 0), (4, 3), (0, 3)]


@pytest.fixture
def push():
    """``push(command, normal, point, distance)``: the box of the element the
    command made, before and after; then all undone."""
    scene = Scene()
    history = History(scene)

    def run(command, normal, point, distance):
        assert history.execute(command), history.last_rejected
        made = command.result
        i = made[0] if isinstance(made, list) else made
        link = scene.bim

        def box():
            points = link.shown[i].points
            return [*points.min(0).round(3), *points.max(0).round(3)]
        before = box()
        pushed = bim_push.push(link, i, normal, point, distance)
        assert history.execute(pushed), history.last_rejected
        after = box()
        history.undo()
        assert box() == before
        history.undo()
        return before, after
    yield run
    bim_link.close(scene)


def _placed(key, points, **values):
    what = bim_place.PLACES[key]
    return bim_place.place(what, points, 0.0, {
        o.key: o.default for o in what.options} | values)


def _wall():
    return bim_walls.add_wall((0, 0), (5, 0), 0.0)


@pytest.mark.parametrize("command, normal, point, distance, changed", [
    (_wall, (0, 0, 1), (2, 0, 3), 1.0, {5: 4.0}),
    (_wall, (0, 0, 1), (2, 0, 3), -0.5, {5: 2.5}),
    (_wall, (0, 0, -1), (2, 0, 0), 0.4, {2: -0.4}),
    (_wall, (1, 0, 0), (5, 0, 1), 2.0, {3: 7.0}),
    (_wall, (-1, 0, 0), (0, 0, 1), 1.0, {0: -1.0}),
    (_wall, (0, 1, 0), (2, 0.075, 1), 0.5, {1: 0.425, 4: 0.575}),
    (lambda: bim_make.floor(SQUARE, 0.0), (0, 0, 1), (2, 1, 0), 0.2,
     {2: 0.05, 5: 0.2}),
    (lambda: bim_make.floor(SQUARE, 0.0), (1, 0, 0), (4, 1, -.05), 1.5,
     {3: 5.5}),
    (lambda: bim_make.floor(SQUARE, 0.0), (0, -1, 0), (2, 0, -.05), -1.0,
     {1: 1.0}),
    (lambda: bim_make.roof(SQUARE, 0.0, slope=0, overhang=0.5), (1, 0, 0),
     (4.5, 1, 0.05), 1.0, {3: 5.5}),
    (lambda: _placed("column", [(2, 2)]), (0, 0, 1), (2, 2, 3), 0.6,
     {5: 3.6}),
    (lambda: _placed("beam", [(0, 0), (4, 0)]), (1, 0, 0), (4, 0, 2.8), 1.0,
     {3: 5.0}),
    (lambda: _placed("beam", [(0, 0), (4, 0)]), (0, 0, 1), (2, 0, 3), -0.5,
     {2: 2.1, 5: 2.5}),
    (lambda: _placed("raft", SQUARE), (0, 1, 0), (2, 3, -.1), 0.5,
     {4: 3.5})])
def test_the_side_pulled_is_the_one_that_moves(push, command, normal, point,
                                              distance, changed):
    before, after = push(command(), normal, point, distance)
    for k, (was, now) in enumerate(zip(before, after)):
        assert now == pytest.approx(changed.get(k, was), abs=2e-3), k


def test_a_sloped_outline_keeps_its_corners_on_their_sides():
    outline = [[0, 0], [4, 0], [3, 3], [0, 3]]
    pulled = bim_push._edge_out(outline, (0, 1, 0), (1.5, 3, 0), 3.0)
    assert pulled == [[0, 0], [4, 0], [2, 6], [0, 6]]


@pytest.mark.parametrize("face, normal, guide, way, far", (
    ([(-.1, -.1, 3), (.1, -.1, 3), (.1, .1, 3), (-.1, .1, 3)], (0, 0, 1),
     (2, 0, 3.45), (1, 0, 0), 0.45),
    ([(.1, -.1, 0), (.1, .1, 0), (.1, .1, 3), (.1, -.1, 3)], (1, 0, 0),
     (1.5, 0, 1.0), (0, 0, 1), 1.4)))
def test_an_element_is_pulled_up_to_a_guide(face, normal, guide, way,
                                            far) -> None:
    """The dashed line of the Tape Measure stops it, as it does a face
    modelled freely."""
    from types import SimpleNamespace

    import numpy as np
    from PySide6.QtGui import QVector3D

    from core.guide import Guide
    from tools.push_elements import PushTool
    scene = Scene()
    history = History(scene)
    try:
        assert history.execute(_placed("column", [(0, 0)]))
        i, = scene.bim.shown
        scene.guides.append(Guide(QVector3D(*guide), QVector3D(*way)))
        # Seen square from the front, 100 pixels to a metre.
        viewport = SimpleNamespace(
            scene=scene, pick_group=lambda *_a: None,
            pick_face_placement=lambda *_a: (None, None),
            pick_face_any=lambda *_a: (None, None),
            _world_to_pixel=lambda p: (p.x() * 100, -p.z() * 100),
            _pixel_to_ray=lambda x, y: (QVector3D(x / 100, -50, -y / 100),
                                        QVector3D(0, 1, 0)))
        tool = PushTool()
        tool._element = (i, np.array(face, dtype=float),
                         np.array(normal, dtype=float), None)
        at = SimpleNamespace(x=lambda: guide[0] * 100 + 3,
                             y=lambda: -guide[2] * 100 - 2)
        got = tool._reference(SimpleNamespace(viewport=viewport, screen=at))
        assert got == pytest.approx(far, abs=1e-4)
        assert tool._inference_kind == "guide_line"
    finally:
        bim_link.close(scene)
