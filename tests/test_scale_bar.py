# SPDX-License-Identifier: GPL-3.0-or-later
"""The view's scale bar: as long as it says, and the grid's squares."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QVector3D as V
from PySide6.QtWidgets import QApplication

from core import scale_bar as sb

_app = QApplication.instance() or QApplication([])


@pytest.mark.parametrize("px, unit, metres", [
    (100.0, "m", 1.0), (34.0, "m", 2.0), (1.0, "m", 100.0),
    (0.2, "m", 500.0), (1000.0, "m", 0.1), (100.0, "ft", 1.2192 / 2)])
def test_the_longest_round_length_that_fits(px, unit, metres):
    assert sb.round_length(px, unit) == pytest.approx(metres)


@pytest.mark.parametrize("metres, unit, text", [
    (50.0, "m", "50 m"), (0.5, "m", "0.5 m"), (2.0, "cm", "200 cm")])
def test_the_number_has_only_the_decimals_it_needs(metres, unit, text):
    assert sb.short_length(metres, unit).replace(",", ".") == text


@pytest.fixture
def vp():
    from views.main_window import MainWindow
    w = MainWindow()
    w.resize(1200, 800)
    yield w.viewport
    w._saved_version = w.viewport.scene.version
    w.close()


@pytest.mark.parametrize("perspective", [False, True])
@pytest.mark.parametrize("distance", [10.0, 60.0, 900.0])
def test_the_bar_measures_what_it_says(vp, perspective, distance):
    cam = vp.camera
    cam.set_view("top")
    cam.perspective, cam.distance, cam.target = perspective, distance, V()
    cam.aspect = vp.width() / vp.height()      # as the first paint sets it
    metres, pixels, words = vp._scale_bar()
    a, b = vp._world_to_pixel(V()), vp._world_to_pixel(V(metres, 0, 0))
    assert b[0] - a[0] == pytest.approx(pixels, abs=0.6)
    from core.grid import grid_of
    from core.units import model_unit
    step, _plan = vp._grid_step(grid_of(vp.scene))
    assert sb.short_length(step, model_unit()) in words
    assert sb.short_length(5 * step, model_unit()) in words


def test_no_bar_where_the_view_has_no_one_scale(vp):
    cam = vp.camera
    cam.set_view("iso")
    cam.perspective = True
    assert vp._scale_bar()[0] is None           # only the grid's square
    cam.set_view("front")
    assert vp._scale_bar() is None
    cam.perspective = False
    metres, pixels, words = vp._scale_bar()
    a, b = vp._world_to_pixel(V()), vp._world_to_pixel(V(0, 0, metres))
    assert a[1] - b[1] == pytest.approx(pixels, abs=0.6) and words == ""
