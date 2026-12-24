# SPDX-License-Identifier: GPL-3.0-or-later
"""Entity Info says the size of what is selected."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QMatrix4x4, QVector3D as V
from PySide6.QtWidgets import QApplication

from core.units import fmt_len

_app = QApplication.instance() or QApplication([])


@pytest.fixture
def win():
    from views.main_window import MainWindow
    w = MainWindow()
    yield w
    w._saved_version = w.viewport.scene.version
    w.close()


def _shown(win, *selected):
    from core.i18n import tr
    info = win.tray.entity_info
    win.viewport.scene.selection = set(selected)
    lines = info._describe(list(selected)).split("<br>")
    names = {tr(n): n for n in ("Width (X)", "Depth (Y)", "Height (Z)",
                                "Cell size")}
    return {names[k]: v for k, _s, v in (x.partition(": ") for x in lines)
            if k in names}


def _size(x, y, z=0.0):
    return {n: fmt_len(s) for n, s in (("Width (X)", x), ("Depth (Y)", y),
                                       ("Height (Z)", z)) if s}


def test_a_typed_terrain_reads_its_size_and_its_real_cells(win):
    from tools.terrain import TerrainGridTool
    tool = TerrainGridTool()
    tool.cell, tool.start_point = 1.0, V(3, 4, 0)
    assert tool.on_value(win.viewport, (1000.0, 500.0))
    # 64 cells a side at most: of 15.6 m here, not the 1 m asked.
    assert _shown(win, win.viewport.scene.groups[-1]) == {
        **_size(1000, 500), "Cell size": f"{fmt_len(15.625)} × "
                                        f"{fmt_len(7.8125)}"}


def test_a_turned_component_keeps_its_own_size(win):
    from core.group import Group
    from core.mesh import Mesh
    mesh = Mesh()
    base = [V(0, 0, 0), V(4, 0, 0), V(4, 2, 0), V(0, 2, 0)]
    mesh.add_face(base)
    mesh.add_face([p + V(0, 0, 3) for p in base])
    group = Group(mesh, name="door")
    assert _shown(win, group) == _size(4, 2, 3)
    group.xform = QMatrix4x4()
    group.xform.rotate(30, 0, 0, 1)
    win.viewport.scene.version += 1
    assert _shown(win, group) == _size(4, 2, 3)


def test_a_face_reads_its_size(win):
    face = win.viewport.scene.mesh.add_face(
        [V(0, 0, 0), V(6, 0, 0), V(6, 4, 0), V(0, 4, 0)])
    assert _shown(win, face) == _size(6, 4)
