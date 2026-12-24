# SPDX-License-Identifier: GPL-3.0-or-later
"""A shape dragged by Move arrives whole, and the arrow keys lock an axis the
view can show.

The live preview stepped every corner along and stepped it back before the
move was made: in single precision a corner came back a hair off, the move —
which goes by position — did not find it, and it stayed behind. A freehand
outline of 40 m lost 6 to 39 of its 75 corners on every drag."""
from __future__ import annotations

import math
import os
import random

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D as V
from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def win():
    from views.main_window import MainWindow
    w = MainWindow()
    w.resize(1200, 800)
    yield w
    w._saved_version = w.viewport.scene.version
    w.close()


@pytest.mark.parametrize("radius, x", [(8, 0), (40, 120), (200, 300)])
def test_every_corner_of_a_freehand_shape_moves(win, radius, x):
    from tools.move import MoveTool
    vp, mesh = win.viewport, win.viewport.scene.mesh
    rnd = random.Random(radius)
    mesh.add_face([
        V(x + radius * (0.8 + 0.2 * rnd.random()) * math.cos(a),
          radius * (0.8 + 0.2 * rnd.random()) * math.sin(a), 0)
        for a in (i * math.tau / 75 for i in range(75))])
    verts = list(mesh.vertices)
    before = [V(v.position) for v in verts]
    tool = MoveTool()
    tool._positions, tool._verts = [V(p) for p in before], list(verts)
    for k in range(1, 150):
        tool._apply_preview(vp, V(radius * 0.7 * k / 150 + rnd.random() / 99,
                                  radius * 0.3 * math.sin(k / 20), 0))
    tool._revert_preview(vp)
    assert [v.position for v in verts] == before     # exactly
    tool._apply_preview(vp, V(1, 2, 0))
    delta = V(radius * 0.7, radius * 0.1, 0)
    tool._commit(vp, delta)
    assert [v.position for v in verts] == [p + delta for p in before]
    vp.history.undo()
    vp.scene.mesh.__init__()


@pytest.mark.parametrize("view, right, left, up", [
    ("iso", "x", "y", "z"), ("top", "x", "y", "y"), ("front", "x", "x", "z"),
    ("right", "y", "y", "z")])
def test_an_arrow_locks_an_axis_the_view_shows(win, view, right, left, up):
    vp = win.viewport
    vp.camera.set_view(view)
    for key, axis in (("right", right), ("left", left), ("up", up)):
        vp.axis_lock = None
        vp._toggle_axis_lock(key)
        assert vp.axis_lock == axis
        vp._toggle_axis_lock(key)                 # the same arrow frees it
        assert vp.axis_lock is None
