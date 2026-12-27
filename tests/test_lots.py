# SPDX-License-Identifier: GPL-3.0-or-later
"""Lots (core/lots.py): a block divided, measured and changed."""
from __future__ import annotations

import pytest
import shapely
from PySide6.QtWidgets import QApplication

from core import lots, roads
from tests.test_roads import _add, _hill, _model


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def _areas(d):
    return [lots.measures(lot)["area"] for lot in d["lots"]]


def _block(history, terrain, outline, **values):
    command = lots.AddBlockCommand(terrain, outline, **values)
    assert history.execute(command), history.last_rejected
    return command.group


def test_a_block_is_two_rows_of_lots_numbered_round_it():
    _s, history, terrain = _model()
    block = _block(history, terrain, [(10, 5), (60, 5), (60, 55), (10, 55)],
                   front=10, deep=25)
    d = lots.data(block)
    assert [lot["name"] for lot in d["lots"]] == [
        str(k) for k in range(1, 11)]
    assert _areas(d) == pytest.approx([250.0] * 10)
    # The sixth stands behind the fifth: up one side, back down the other.
    fifth, sixth = (shapely.Polygon(d["lots"][k]["pts"]) for k in (4, 5))
    assert fifth.intersection(sixth).length == pytest.approx(10)


@pytest.mark.parametrize("wide, count", ((55, 10), (57, 12)))
def test_what_is_left_of_a_row_is_a_lot_only_when_it_is_wide_enough(
        wide, count):
    outline = [(0, 0), (wide, 0), (wide, 50), (0, 50)]
    made = lots.divided(outline, 10, 25)
    assert len(made) == count
    assert sum(shapely.Polygon(p).area for p in made) == pytest.approx(
        wide * 50, rel=1e-4)


def test_a_block_closed_by_roads_is_what_they_leave():
    _s, history, terrain = _model(_hill)
    for pis in ([(6, 12, 0), (74, 12, 0)], [(6, 48, 0), (74, 48, 0)],
                [(16, 4, 0), (16, 56, 0)], [(64, 4, 0), (64, 56, 0)]):
        _add(history, terrain, pis)
    outline = lots.enclosed(terrain, (40, 30))
    assert outline
    d = roads.data(roads.roads_of(terrain)[0])
    half = roads.half_width(d)
    x0, y0, x1, y1 = shapely.Polygon(outline).bounds
    assert (x0, y0, x1, y1) == pytest.approx(
        (16 + half, 12 + half, 64 - half, 48 - half), abs=0.05)
    assert lots.enclosed(terrain, (3, 3)) is None
    block = _block(history, terrain, outline, front=9, deep=20)
    assert sum(_areas(lots.data(block))) == pytest.approx(
        shapely.Polygon(outline).area, rel=1e-3)


def test_lots_joined_and_split_keep_their_ground_and_their_street():
    _s, history, terrain = _model()
    block = _block(history, terrain, [(10, 5), (60, 5), (60, 55), (10, 55)],
                   front=10, deep=25)
    d = lots.data(block)
    assert lots.joined(d, {"1", "3"}) is None      # they do not touch
    one = lots.joined(d, {"1", "2"})
    assert history.execute(lots.EditBlockCommand(terrain, block, lots=one))
    d = lots.data(block)
    assert _areas(d)[0] == pytest.approx(500)
    two = lots.split(d, "1")
    assert [lot["name"] for lot in two][:2] == ["1", "1A"]
    for lot in two[:2]:
        shape = shapely.Polygon(lot["pts"])
        assert shape.area == pytest.approx(250)
        assert shape.bounds[1] == pytest.approx(5)   # both on the street
    history.undo()
    assert len(lots.data(block)["lots"]) == 10


def test_the_lines_of_the_lots_follow_the_ground():
    from PySide6.QtGui import QVector3D

    from core.terrain_mesh import DeformTerrainCommand
    _s, history, terrain = _model()
    block = _block(history, terrain, [(20, 10), (60, 10), (60, 50), (20, 50)])
    top = max(v.position.z() for v in block.mesh.vertices)
    assert top == pytest.approx(lots.ABOVE)
    assert history.execute(DeformTerrainCommand(
        terrain.mesh, QVector3D(40, 30, 0), 10, 2.0, None))
    assert max(v.position.z() for v in block.mesh.vertices) > 1.5
    history.undo()
    assert max(v.position.z() for v in block.mesh.vertices) == pytest.approx(
        lots.ABOVE)
