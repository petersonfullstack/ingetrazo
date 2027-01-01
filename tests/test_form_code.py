# SPDX-License-Identifier: GPL-3.0-or-later
"""Kinds of slab, of foundation and of beam (core/form_code.py and
views/form_dialogs.py): sizes against the codes, and in the model."""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import (QComboBox, QLabel, QLineEdit, QTableWidget)

from core import bim_link, bim_place, bim_types, form_code
from core.history import History, SetPluginDataCommand
from core.scene import Scene
from core import levels
from tests.test_bim_phases import _named, _press, _Window
from tests.test_steel_code import real
from views import form_dialogs


def _bad(checks) -> set:
    return {c.name for c in checks if c.result == "fail"}


# ---- the codes ---------------------------------------------------------------------

def test_every_kind_starts_within_the_code() -> None:
    for sort in form_code.SLABS:
        sizes = form_code.sizes_of(sort)
        assert not _bad(form_code.slab_checks(sort, sizes)), sort
        assert set(form_code.SLABS[sort].fields) <= set(form_code.WORDS)
        assert set(form_code.SLABS[sort].fields) <= set(sizes), sort
    for sort, what in form_code.FOOTINGS.items():
        assert not _bad(form_code.foot_checks(sort, what.sizes)), sort
        assert set(what.fields) == set(what.sizes) and set(what.fields) <= (
            set(form_code.FOOT_WORDS)), sort


def test_ribs_and_toppings_of_nbr_6118() -> None:
    """13.2.4.2: 4 cm and a fifteenth of the room between ribs, ribs of 5 cm."""
    s = form_code.sizes_of("waffle", {"topping": .04})
    # The room at the topping is 63 cm: 4,2 cm are asked.
    check = form_code.slab_checks("waffle", s)[0]
    assert (check.result, round(check.limit, 4)) == ("fail", .042)
    assert _bad(form_code.slab_checks("clay", form_code.sizes_of(
        "clay", {"topping": .03, "rib": .04, "foot_width": .10}))) == {
        "Topping over the ribs", "Width of the ribs", "Joist foot, width"}

    def far(spacing: float) -> str:
        found = form_code.slab_checks("foam", form_code.sizes_of(
            "foam", {"spacing": spacing, "topping": .08}))
        return next((c.note for c in found
                     if c.name.startswith("Axis")), "")
    assert (far(.65), "beams, are to be" in far(.80),
            "solid slab" in far(1.2)) == ("", True, True)
    assert form_code.slab_notes("clay", form_code.sizes_of(
        "clay", {"rib": .07}))


def test_clay_blocks_weigh_what_the_table_says() -> None:
    # H 12/30/20: 3,8 kg in 7,2 litres.
    assert form_code.clay_weight(.12) == round(3.8 * 9.81e-3 / .0072, 2)
    assert form_code.clay_weight(.125) == form_code.clay_weight(.12)


def test_foundations_of_nbr_6122() -> None:
    base = form_code.FOOTINGS["caisson"].sizes
    assert _bad(form_code.foot_checks("caisson", {
        **base, "bell_height": .60})) == {"Slope of the base, degrees"}
    assert _bad(form_code.foot_checks("caisson", {
        **base, "bell_height": 1.9, "bell_foot": .1, "diameter": .6})) == {
        "Height of the base", "Straight foot of the base",
        "Shaft a person goes down"}
    assert _bad(form_code.foot_checks("pad", {
        "width": .5, "length": 1.0, "thickness": .3})) == {
        "Least side of a footing"}
    cap = {**form_code.FOOTINGS["cap"].sizes, "spacing": .75}
    assert _bad(form_code.foot_checks("cap", cap)) == {"Pile to pile"}
    assert not _bad(form_code.foot_checks("cap", cap, "precast"))


# ---- in the model --------------------------------------------------------------------

class _House:
    """A storey of 4 x 5 m: four columns, four beams, a slab."""

    def __init__(self) -> None:
        self.scene = Scene()
        self.history = History(self.scene)
        self.history.execute(SetPluginDataCommand(
            levels.KEY, levels.payload([
                {"id": "g", "name": "Ground", "z": 0.0},
                {"id": "a", "name": "First", "z": 3.0}])))
        self.ids = self.run(bim_link.BimCommand(self._make))
        self.link = self.scene.bim

    def run(self, step):
        assert self.history.execute(step), (self.history.last_rejected,
                                            self.history.last_error)
        return step.result

    @staticmethod
    def _make(link, _scene):
        level = link.levels()[0]["id"]
        corners = ((0, 0), (4, 0), (4, 5), (0, 5))
        out = {f"c{k}": link.run("column_create", position=at, level=level,
                                 height=3)["id"]
               for k, at in enumerate(corners)}
        for k, a in enumerate(corners):
            out[f"v{k}"] = link.run(
                "beam_create", start=a, end=corners[(k + 1) % 4],
                level=level, top_offset=3)["id"]
        out["slab"] = link.run("floor_create", boundary=corners, level=level,
                               offset=3, structural=True)["id"]
        return out

    def select(self, *names) -> None:
        self.scene.selection.clear()
        self.scene.selection.update(self.link.shown[self.link.id_of(
            self.ids[n])].group for n in names)

    def slabs(self) -> list:
        return self.link.query("slab_list")["slabs"]


@real
def test_every_kind_of_slab_is_made() -> None:
    f = _House()
    for sort in form_code.SLABS:
        sizes = form_code.sizes_of(sort)
        f.run(form_code.use_slab(sort, sizes, [f.ids["slab"]]))
        got = f.link.query("type_get", type=f.link.row(f.link.id_of(
            f.ids["slab"]))["type"])
        deep = sum(x["thickness"] for x in got["params"]["layers"])
        assert abs(deep - form_code.depth(sizes)) < 1e-6, sort
        if sort == "solid":
            assert not f.slabs()
            continue
        row, = f.slabs()
        assert row["drawn"] and row["rooms"] > 0, (sort, row)
        assert 0 < row["concrete"] < row["area"] * deep, sort
        # Again, no type more.
        n = len(f.link.types("floor"))
        f.run(form_code.use_slab(sort, sizes, [f.ids["slab"]]))
        assert len(f.link.types("floor")) == n, sort


@real
def test_a_slab_of_joists_goes_from_beam_to_beam() -> None:
    f = _House()
    f.run(form_code.use_slab("clay", form_code.sizes_of(
        "clay", {"lattice": "TR 8644"}), [f.ids["slab"]]))
    row, = f.slabs()
    assert round(row["span"]) == 0 and len(row["joists"]) == 1
    wide = f.link.query("type_get", type=f.link.row(f.link.id_of(
        f.ids["v0"]))["type"])["params"]["width"]
    # From face to face of the beams and 5 cm onto each.
    want = 4.0 - wide + .10
    assert abs(row["joists"][0]["length"] - want) < .011
    f.select("slab")
    command = bim_place.act("slab_turn", f.scene, 0.0)
    f.run(command)
    row, = f.slabs()
    assert round(row["span"]) == 90 and row["joists"][0]["length"] > 4.7
    # The next one drawn is of that kind.
    assert f.link.next["floor"] == f.link.row(f.link.id_of(
        f.ids["slab"]))["type"]


@real
def test_what_the_check_of_bars_does_not_know_is_told() -> None:
    from core import bim_members
    f = _House()
    f.run(form_code.use_slab("clay", form_code.sizes_of("clay"),
                             [f.ids["slab"]]))
    f.run(bim_link.BimCommand(lambda link, _s: link.run(
        "beam_depths_set", beams=[f.ids["v0"]], start=.8, end=.5)))
    known = bim_members.read(f.link).all
    assert "joists" in known[f.ids["slab"]].why
    assert "depth" in known[f.ids["v0"]].why
    assert not known[f.ids["v1"]].why


@real
def test_a_slab_slopes_from_the_tool() -> None:
    f = _House()
    what = bim_place.PLACES["slab_slope"]
    values = {o.key: o.default for o in what.options}
    step = bim_place.place(what, [(0, 0), (4, 0)], 3.0, values)
    assert not f.history.execute(step)
    assert "Select one slab" in f.history.last_rejected
    f.select("slab")
    f.run(bim_place.place(what, [(0, 0), (4, 0)], 3.0, {**values,
                                                        "rise": .8}))
    params = f.link.query("element_get", id=f.ids["slab"])["params"]
    assert [round(v, 6) for v in params["slope"]] == [.2, 0]
    # Level along X and 10 % up to +Y; the other side, down.
    what = bim_place.PLACES["slab_line"]
    for y, slope in ((3, .1), (-3, -.1)):
        f.run(bim_place.place(what, [(0, 0), (4, 0), (1, y)], 3.0, {
            "slope": 10.0}))
        params = f.link.query("element_get", id=f.ids["slab"])["params"]
        assert [round(v, 6) for v in params["slope"]] == [0, slope]
    assert not f.history.execute(bim_place.place(
        what, [(0, 0), (4, 0), (2, 0)], 3.0, {"slope": 10.0}))
    assert f.history.undo() and f.history.undo()
    what = bim_place.PLACES["slab_three"]
    f.run(bim_place.place(what, [(0, 0), (4, 0), (0, 5)], 3.0, {
        "z1": 3.0, "z2": 3.0, "z3": 4.0}))
    params = f.link.query("element_get", id=f.ids["slab"])["params"]
    assert [round(v, 6) for v in params["slope"]] == [0, .2]
    assert f.history.undo() and f.history.undo()
    assert f.link.query("element_get", id=f.ids["slab"])["params"].get(
        "slope") is None


@real
def test_a_beam_is_drawn_by_its_face_or_aside() -> None:
    """By its left face the whole of it is at the right of the line."""
    from core import bim_members
    f = _House()
    what = bim_place.PLACES["beam"]
    values = {o.key: o.default for o in what.options}

    def drawn(**more):
        before = set(f.link.project["elements"])
        f.run(bim_place.place(what, [(0, 9), (4, 9)], 3.0, {**values, **more}))
        (n,) = set(f.link.project["elements"]) - before
        return f.link.query("element_get", id=int(n))["params"], \
            bim_members.read(f.link).all[int(n)]
    for side, sign in (("center", 0), ("left", -1), ("right", 1)):
        params, beam = drawn(lateral=side)
        assert params["lateral"].lower() == side
        ys = beam.plan()[:, 1]
        assert (ys.min() + ys.max()) / 2 == pytest.approx(
            9 + sign * beam.width / 2)
    params, _beam = drawn(aside=.25)
    assert params["start"][1] == pytest.approx(9.25)


@real
@pytest.mark.parametrize("sort", list(form_code.FOOTINGS))
def test_every_kind_of_foundation_is_made(sort) -> None:
    f = _House()
    what = form_code.FOOTINGS[sort]
    # The column in the corner is found wherever it is in the list.
    columns = [f.ids[c] for c in ("c1", "c0", "c3")[:what.columns]]
    if what.columns:
        with pytest.raises(form_code.NoSort):
            form_code.make_footing(sort, what.sizes, columns[:-1])
    made = f.run(form_code.make_footing(sort, what.sizes, columns,
                                        layout="hexagon_center"))
    if not what.columns:
        key = {"caisson": "pile", "cap": "pile_cap", "raft": "raft",
               "strip": "strip_footing", "grade": "strip_footing"}.get(
                   sort, "footing")
        place = bim_place.PLACES[key]
        at = {"raft": [(10, 10), (14, 10), (14, 14), (10, 14)]}.get(
            key, [(10, 10), (14, 10)][:2 if key == "strip_footing" else 1])
        made = f.run(bim_place.place(place, at, 0.0, {
            o.key: o.default for o in place.options}))
        assert made
    rows = f.link.query("foundation_list")["foundations"]
    kinds = sorted(r["kind"] for r in rows)
    assert kinds == {
        "pad": ["pad"], "pyramid": ["pad"], "combined": ["pad"],
        "combined_beam": ["strip"], "strap": ["pad", "pad"],
        "strip": ["strip"], "grade": ["strip"], "raft": ["slab"],
        "eccentric": ["pad"], "eccentric_pyramid": ["pad"],
        "trapezoid": ["slab"], "corner": ["pad"] * 3,
        "caisson": ["pile"], "cap": ["pile"] * 7 + ["pile_cap"]}[sort]
    assert all(r["volume"] > 0 for r in rows)
    if sort == "corner":
        at = [f.link.query("element_get", id=r["id"])["params"]["shape"][
            "Pad"]["position"] for r in rows]
        # That of c0, from both boundaries inwards; the others on their own.
        first, *others = sorted(at, key=lambda p: p[0] + p[1])
        assert sorted(others) == [[0, 5], [4, 0]]
        assert .5 < first[0] < .7 and abs(first[0] - first[1]) < 1e-6


@real
def test_one_cap_goes_under_several_columns() -> None:
    f = _House()
    sizes = {**form_code.FOOTINGS["cap"].sizes, "spacing": 1.5}
    made = f.run(form_code.make_footing(
        "cap", sizes, [f.ids["c0"], f.ids["c1"]], layout="grid",
        count=(4, 2)))
    assert len(made) == 1
    got = f.link.query("element_get", id=bim_link.number(made[0]))["params"]
    at = got["shape"]["Pad"]
    assert [round(v, 6) for v in at["position"]] == [2, 0]
    assert round(at["rotation_deg"], 6) == 0
    kinds = [r["kind"] for r in f.link.query("foundation_list")["foundations"]]
    assert (kinds.count("pile_cap"), kinds.count("pile")) == (1, 8)


@real
def test_twin_joists_are_twice_as_many() -> None:
    count = []
    for twin in (False, True):
        f = _House()
        sizes = form_code.sizes_of("clay", {"twin": twin})
        f.run(form_code.use_slab("clay", sizes, [f.ids["slab"]]))
        row, = f.slabs()
        run = sum(j["length"] * j["count"] for j in row["joists"])
        count.append(row["precast"] / run)
        assert len(row["joists"]) == 1 and row["joists"][0]["count"] % (
            2 if twin else 1) == 0
    assert abs(count[0] - count[1]) < 1e-9


def test_the_edges_of_an_eave() -> None:
    square = [[0, 0], [4, 0], [4, 3], [0, 3]]
    assert form_code.eave(square, .5) == [
        [-.5, -.5], [4.5, -.5], [4.5, 3.5], [-.5, 3.5]]
    assert form_code.eave(square[::-1], .5, ("right",)) == [
        [0, 3], [4.5, 3], [4.5, 0], [0, 0]]
    # An L, one point in the middle of a side: only what looks up moves.
    ring = [[0, 0], [2, 0], [4, 0], [4, 2], [2, 2], [2, 4], [0, 4]]
    assert form_code.eave(ring, 1, ("up",)) == [
        [0, 0], [2, 0], [4, 0], [4, 3], [2, 3], [2, 5], [0, 5]]


@real
def test_joists_go_on_to_the_free_edge() -> None:
    f = _House()
    f.run(form_code.use_slab("foam", form_code.sizes_of("foam"),
                             [f.ids["slab"]]))
    f.link  # the shorter span is along x
    before = f.slabs()[0]
    f.run(form_code.make_eave([f.ids["slab"]], .8, ("right",)))
    row = f.slabs()[0]
    assert abs(row["area"] - before["area"] - .8 * 5) < .2
    # From the beam at x = 4 on, joists of the eave: they rest on it alone.
    short = min(j["length"] for j in row["joists"])
    assert .7 < short < .85, row["joists"]


@real
def test_an_eave_leaves_a_sloping_slab_where_it_is() -> None:
    f = _House()
    slab = f.ids["slab"]
    f.run(bim_link.BimCommand(lambda link, _s: link.run(
        "floor_slope_set", id=slab, points=[[0, 0, 3], [4, 0, 4],
                                            [0, 5, 3]])))

    def high() -> tuple:
        p = f.link.shown[f.link.id_of(slab)].points
        return tuple(max(q[2] for q in p if abs(q[0] - x) < 1e-3)
                     for x in {round(float(v), 3) for v in p[:, 0]} if (
                         abs(x - 4) < 1e-3))
    before = high()
    f.run(form_code.make_eave([slab], .6, ("left",)))
    assert before and abs(high()[0] - before[0]) < 1e-6


@real
def test_the_strap_beam_is_wider_than_the_side_across_it() -> None:
    f = _House()
    c = [f.ids["c0"], f.ids["c1"]]
    x, y = form_code.column_sides(f.link, c[0])
    assert form_code.across_beam(f.link, "strap", c) == y
    assert form_code.across_beam(f.link, "strap", [
        f.ids["c0"], f.ids["c3"]]) == x
    # Of a corner, the column in it, wherever it is in the list.
    three = [f.ids["c1"], f.ids["c0"], f.ids["c3"]]
    assert form_code.across_beam(f.link, "corner", three) == max(x, y)
    s = {**form_code.FOOTINGS["strap"].sizes, "beam_width": .30}
    bad = [k.name for k in form_code.foot_checks("strap", s, across=.40)
           if k.result == "fail"]
    assert bad == ["Width of the beam"]


@real
def test_a_grade_beam_goes_under_the_walls() -> None:
    f = _House()
    wall = f.run(bim_link.BimCommand(lambda link, _s: link.run(
        "wall_create", start=[0, 0], end=[4, 0],
        level=link.levels()[0]["id"])["id"]))
    made = f.run(form_code.make_footing(
        "grade", form_code.FOOTINGS["grade"].sizes, walls=[wall]))
    row, = f.link.query("foundation_list")["foundations"]
    assert len(made) == 1 and (row["width"], row["depth"]) == (.2, .4)


@real
def test_piles_in_a_line_and_in_rows() -> None:
    for layout, count, piles in (("line", (3, 2), 3), ("grid", (4, 3), 12)):
        f = _House()
        f.run(form_code.make_footing("cap", form_code.FOOTINGS["cap"].sizes,
                                     layout=layout, count=count))
        place = bim_place.PLACES["pile_cap"]
        f.run(bim_place.place(place, [(10, 10)], 0.0, {
            o.key: o.default for o in place.options}))
        rows = f.link.query("foundation_list")["foundations"]
        assert sum(r["kind"] == "pile" for r in rows) == piles


# ---- the windows -----------------------------------------------------------------------

class _Views(_Window):
    def __init__(self, scene, history) -> None:
        super().__init__(scene, history)
        self.viewport.notify_scene_changed = lambda: None

    def shown_viewports(self):
        return []


def _says(dialog) -> str:
    return " ".join(w.text() for w in dialog.findChildren(QLabel))


def _choose(dialog, name: str, text: str) -> None:
    box = _named(dialog, QComboBox, name)[0]
    k = next(k for k in range(box.count()) if text in box.itemText(k))
    box.activated.emit(k)
    dialog.refresh()


def _type(dialog, name: str, text: str) -> None:
    edit = _named(dialog, QLineEdit, name)[0]
    edit.setText(text)
    edit.editingFinished.emit()
    dialog.refresh()


@real
def test_the_window_of_slabs() -> None:
    f = _House()
    f.select("slab")
    dialog = form_dialogs.SlabsDialog(_Views(f.scene, f.history))
    assert "within the code" in _says(dialog)
    _type(dialog, "Topping", "3")
    dialog = _again(dialog)
    assert "13.2.4.2" in _says(dialog) and "within" not in _says(dialog)
    _type(dialog, "Topping", "5")
    _type(dialog, "Lattice girder", "TR 12645")
    _press(dialog, "Use in the selected (1)")
    row, = f.slabs()
    assert abs(row["concrete"] + row["voids"] - row["area"] * .17) < 1e-6
    tables = f.link.query("slab_list")["tables"]
    assert any("TR 12645" in cell for t in tables for r in t["rows"]
               for cell in r)
    listed = form_dialogs.ListDialog(_Views(f.scene, f.history), "slab_list")
    assert len(listed.findChildren(QTableWidget)) == 3


def _again(dialog):
    """The same window, without the labels that wait to be taken away."""
    new = type(dialog)(dialog._window)
    new._sort, new._own = dialog._sort, dialog._own
    new.refresh()
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    return new


@real
def test_the_window_of_foundations() -> None:
    f = _House()
    f.select("c0", "c1")
    dialog = form_dialogs.FoundationsDialog(_Views(f.scene, f.history))
    _choose(dialog, "Kind", "Boundary")
    assert "Columns selected: 2" in _says(dialog)
    first = dialog.columns[0]
    _press(dialog, "It is the other one")
    dialog.refresh()
    assert dialog.columns[1] == first
    _press(dialog, "Make the footing")
    rows = f.link.query("foundation_list")["foundations"]
    assert len(rows) == 2
    # The pad starts at the boundary, past the second column.
    pads = [f.link.query("element_get", id=r["id"])["params"]["shape"]["Pad"]
            ["position"][0] for r in rows]
    assert max(pads) > 3.2 and min(pads) < 1.0
    f.scene.selection.clear()
    dialog.refresh()
    _press(dialog, "Make the footing")
    assert "column at the boundary" in dialog.wrong.text()
    _choose(dialog, "Kind", "Eccentric Footing")
    f.select("c2")
    dialog.refresh()
    _type(dialog, "Past the column, left", "150")
    _press(dialog, "Make the footing")
    assert len(f.link.query("foundation_list")["foundations"]) == 3


@real
def test_the_window_of_beams() -> None:
    f = _House()
    dialog = form_dialogs.BeamsDialog(_Views(f.scene, f.history))
    assert "Select the beams first" in _says(dialog)
    f.select("v0")
    dialog.refresh()
    beam = bim_link.BimLink.id_of(f.link, f.ids["v0"])

    def z() -> tuple:
        p = f.link.shown[beam].points
        return round(float(p[:, 2].min()), 3), round(float(p[:, 2].max()), 3)
    low, high = z()
    _press(dialog, "Inverted")
    assert z()[1] > high and "Changed: 1" in dialog._told
    _press(dialog, "Under it")
    dialog.refresh()
    _type(dialog, "At its start", "80")
    _type(dialog, "At its start: length", "100")
    _press(dialog, "Change the depths")
    # At the column's face, 10 cm in: 80 cm less a tenth of the 40 it loses.
    assert abs((z()[1] - z()[0]) - .76) < 2e-3
    _press(dialog, "One depth again")
    assert abs((z()[1] - z()[0]) - (high - low)) < 2e-3


@real
def test_plans_of_a_level_follow_the_model() -> None:
    f = _House()
    f.run(form_code.use_slab("waffle", form_code.sizes_of("waffle"),
                             [f.ids["slab"]]))
    f.run(form_code.make_footing("combined", form_code.FOOTINGS[
        "combined"].sizes, [f.ids["c0"], f.ids["c1"]]))
    level = f.link.levels()[0]["id"]
    for kind, key in (("slab_plan", "slabs"),
                      ("foundation_plan", "foundations")):
        view = f.run(bim_link.BimCommand(lambda link, _s, k=kind: link.run(
            "view_create", kind=k, level=level)["id"]))
        params = f.link.query("view_get", view=view)["params"]
        assert params["structure"][key]["level"] == level


def test_what_goes_between_the_joists():
    """A block of concrete weighs as the code says; a mould that is taken
    away leaves nothing."""
    sizes = {**form_code.sizes_of("clay"), "sort": "concrete"}
    filler = form_code._system("clay", sizes)["filler"]
    assert filler["weight"] == 14.0
    assert "filler" not in form_code._system("clay", {**sizes,
                                                      "sort": "mould"})
    names = {form_code.slab_name("clay", {**sizes, "sort": k})
             for k in form_code.FILLERS}
    assert len(names) == len(form_code.FILLERS)
