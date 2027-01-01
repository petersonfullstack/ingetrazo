# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of the slabs and the rafts — their maps in colour, the mesh the
user chooses and what goes more where it is not enough, each mesh changed by
hand and held against the forces at once — and of the foundations, the
concrete walls and the stairs, with their bars drawn and changed."""
from __future__ import annotations

import copy
from dataclasses import replace

import numpy as np
import shapely
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QHeaderView, QLabel, QMessageBox, QSplitter,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from shapely.geometry import Polygon

from core import (calc_criteria, calc_design, calc_drawings, calc_footings, calc_raft,
                  calc_slab_bars, calc_slabs, calc_stairs)
from core.calc_checks import FAIL, PASS
from core.calc_design import Plan
from core.i18n import tr
from views.calc_dialogs import COLORS, bar_text, number_text
from views.design_dialogs import (WholeDialog, Working, checks_table, fitted,
                                  narrow, percent, pick_bar)
from views.field_view import FieldView, RodsView, size_colour
from views.result_dialogs import swatch

#: What each bar of a slab, a foundation, a wall or a stair is for.
WORDS = {
    "mesh": "Mesh", "more": "More where it is not enough",
    "support": "Over the beam", "edge": "At the edge", "hold": "Holds the top",
    "column": "Over the column", "keep": "Through the column",
    "joist": "Of the joists", "hole": "Round the opening",
    "ring": "Stirrups", "rim": "Closing rib", "flange": "Across the beam",
    "mesh_more": "More under the column", "top": "Top bars",
    "spread": "Across the top bars", "starter": "Starters",
    "strap_top": "Strap beam, top", "strap_low": "Strap beam, bottom",
    "strap_side": "Strap beam, skin", "strap_hoop": "Strap beam, stirrups",
    "foot_hoop": "Stirrups of the footing", "band": "Over the piles",
    "side": "Skin bars", "hoop": "Stirrups", "pile": "Of the pile",
    "pile_ring": "Stirrups of the pile", "up": "Upright", "along": "Along",
    "across": "Across", "foot": "More at the foot", "head": "More at the "
    "head", "end": "More at the end", "tie": "Ties between the faces",
    "top_across": "Top, across"}
SIGNED = ("mx", "my")
#: The bars shown in the place of a map: which face, and which way.
SHOWN = {"all": "All of them", "low": "Below", "high": "On top"}


class _Held(WholeDialog):
    """A window that keeps what is changed until it is put in the model."""

    def __init__(self, *args) -> None:
        self._key: tuple | None = None
        self._design = None
        self._changed = False
        self._chosen = -1
        #: The bars of the model and the results those here are of.
        self._from = None
        super().__init__(*args)

    def read(self) -> None:
        """What is shown is of the model as it is: read again when its bars
        or the results change; what was changed here is held against the new
        forces."""
        super().read()
        if self.whole is None:
            if not self._changed:
                self._design = None
            return
        g = self._group()
        now = g and (self._key, tuple(self.whole.marks.get(n)
                                      for n in g.pieces), self.whole.now[2])
        if now == self._from:
            return
        old, self._from = self._from, now
        if not self._changed:
            self._design, self._chosen = None, -1
        elif g is not None and old and old[2] != now[2]:
            self._held_again(g)

    def _held_again(self, g) -> None:
        """What was changed here against other forces."""
        raise NotImplementedError

    def go(self, key) -> None:
        if self._leaving():
            self._key, self._design = key, None
            self._changed, self._chosen = False, -1
        self.refresh()

    def _groups(self) -> list:
        """The pieces of the window."""
        raise NotImplementedError

    def _group(self):
        rows = self._groups()
        found = next((g for g in rows if g.key == self._key), None)
        if found is None and rows:
            found = rows[0]
            self._key, self._design, self._changed = found.key, None, False
        return found

    def _leaving(self) -> bool:
        """Whether what was changed may be left behind."""
        if not self._changed:
            return True
        said = QMessageBox.question(self, self.windowTitle(), tr(
            "The bars changed here are not in the model yet. Leave them?"))
        return said == QMessageBox.StandardButton.Yes

    def closeEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self._leaving():
            super().closeEvent(event)
        else:
            event.ignore()

    def _put(self, name: str) -> None:
        if self.give(Plan(**{name: [(self._group(), self._design)]}), True):
            self._changed = False

    def _undo(self) -> None:
        self._design, self._changed, self._chosen = None, False, -1
        self.later()

    def _stands(self, box, verdict) -> None:
        """How it stands, in a line."""
        label = QLabel()
        if verdict is None:
            label.setText(tr("no bars yet"))
        else:
            bad = verdict.fails
            worst = verdict.worst
            text = tr("{n} checks do not pass", n=len(bad)) if bad else \
                tr("It passes")
            if worst is not None:
                text += f" · {worst.title()}: {percent(worst.used)}"
            label.setText(f"<b>{text}</b>")
            label.setStyleSheet(f"color: {COLORS[FAIL if bad else PASS]}")
        box.addWidget(label)

    def _keeping(self, name: str) -> QWidget:
        keep = self.button(tr("Put in the model"), lambda: self._put(name),
                           tr("As bars of yours: the calculation does not "
                              "make them again unasked"), self._changed)
        keep.setObjectName("main")
        return self.row(None, self.button(
            tr("Undo what was changed"), self._undo, "", self._changed), keep)


# ---- slabs and rafts -----------------------------------------------------------------------------

class SlabsDialog(_Held):
    """The slabs of a storey, or a raft."""

    def __init__(self, window) -> None:
        self._what, self._which = "low_x", None
        self._panel = ""
        #: Of the bars shown, the face and the way, None for the two.
        self._face, self._turned_to = "all", None
        #: The two points between which the sag is measured.
        self._points: list | None = None
        self._base: dict = {}
        self._offers: list | None = None
        self._working: Working | None = None
        super().__init__(window, tr("Slabs: Maps and Bars"), (1460, 880))

    def _groups(self) -> list:
        return [g for g in self.whole.groups if g.of is not None and (
            g.kind == "slabs" or getattr(g.of, "kind", "") == "raft"
            and not g.why)]

    @staticmethod
    def _floor(g):
        return g.of if g.kind == "slabs" else g.of.floor

    def go(self, key) -> None:
        self._panel, self._offers, self._points = "", None, None
        super().go(key)

    # ---- what is drawn and changed --------------------------------------------------------------
    def _complete(self, g, sheets):
        """The bars with those meshes, held against the forces."""
        if g.kind == "slabs":
            return calc_slab_bars.completed(g.of, sheets, self.criteria)
        b = calc_footings.reached(g.of, self.whole.reach)
        return calc_raft.completed(b, sheets)

    def _load(self, g) -> None:
        if self._design is None:
            own = {n: self.whole.sets.get(n, ()) for n in g.pieces}
            sheets = calc_slab_bars.sheets_in(self._floor(g), own)
            self._design = self._complete(g, sheets) if sheets else \
                calc_slab_bars.Design([])
            if not sheets:
                self._design.verdict = None

    def _held_again(self, g) -> None:
        self._offers = None
        self._design = self._complete(g, self._design.sheets)

    def _set(self, sheets) -> None:
        g = self._group()
        self._design = self._complete(g, sheets)
        self._changed = True
        self._chosen = min(self._chosen, len(self._design.sheets) - 1)
        self.later()

    def fill(self, box) -> None:
        if not self.there(box):
            return
        g = self._group()
        if g is None:
            self.hint(box, tr("There are no slabs calculated."))
            box.addStretch(1)
            return
        self._load(g)
        floor = self._floor(g)
        verdict = self._design.verdict
        box.addWidget(self.row(
            tr("Slabs of"), self.choice(g.key, [
                (o.key, o.name) for o in self._groups()], self.go,
                tr("Slabs of")), self.button(tr("Report…"), lambda:
                                             self.report(g)),
            self.button(tr("Sag between two points"), self._sag_line, tr(
                "Click the two in the map")),
            None, tr("Show"), self.choice(self._what, [
                (k, tr(words)) for k, (words, _u) in
                calc_slabs.MAPS.items()] + [("bars", tr(
                    "The bars, by their size"))], self._show, tr("Show")),
            *(self._which_bars() if self._what == "bars" else (
                tr("Combination"), self.choice(self._which, [
                    (None, tr("The greatest of all"))] + [
                        (k, n) for k, n in enumerate(self._names(floor))],
                    self._of, tr("Combination"))))))
        self._stands(box, verdict)
        left, right = QWidget(), QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        view = self._view = FieldView()
        view.holders = [h.plan for h in floor.holders]
        maps = verdict if g.kind == "slabs" or verdict is None else \
            _Maps(verdict.told["maps"])
        if self._what == "bars":
            view.rods = [(s.d, s.bars(), k == self._chosen) for k, s in
                         enumerate(self._design.sheets) if self._face in (
                             "all", s.face) and self._runs(s, floor)
                         and (not self._panel or self._panel in
                              s.panel.split(" | "))]
            parts = [(f.name, f.area, np.zeros((1, 2)), np.zeros(1))
                     for f in floor.fields if not f.why]
        else:
            parts = [(f.name, f.area, at, values) for f, at, values in
                     calc_slabs.mapped(floor, maps, self._what, self._which)]
        view.chosen = self._panel
        view.asking = self._points is not None and len(self._points) < 2
        view.line = list(self._points or ())
        view.pointed.connect(self._pointed)
        view.meshes = [(s.region, bar_text(s.steel, s.d) + " " + tr(
            "every {cm} cm", cm=number_text(s.apart * 100, 1)),
            k == self._chosen) for k, s in enumerate(self._design.sheets)
            if k == self._chosen or s.use == "more"
            and self._what != "bars"]
        view.show_map(parts, calc_slabs.MAPS.get(self._what, ("", ""))[1],
                      self._what in SIGNED, 100.0 if self._what.startswith(
                          "used") else None)
        view.picked.connect(self._pick_panel)
        told = QLabel(tr("Move the mouse over it to read it; a click picks a "
                         "panel."))
        told.setObjectName("hint")
        view.told.connect(told.setText)
        side.addWidget(view, 1)
        side.addWidget(told)
        if self._points is not None:
            self.hint(side, self._sagged(floor, verdict))
        side = QVBoxLayout(right)
        side.setContentsMargins(6, 0, 0, 0)
        self._meshes(side, g, floor)
        self._table(side)
        checks_table(self, side, self._own(verdict))
        side.addWidget(self._keeping("slabs" if g.kind == "slabs"
                                     else "footings"))
        self.halves(box, left, right, (760, 700))

    def _own(self, verdict) -> list:
        if verdict is None:
            return []
        rows = getattr(verdict, "rows", None)
        if isinstance(rows, dict) and self._panel in rows:
            return rows[self._panel]
        return verdict.checks

    @staticmethod
    def _names(floor) -> list:
        return next((f.names for f in floor.fields if f.names), [])

    def _show(self, what) -> None:
        self._what = what
        self.later()

    # ---- the bars in the place of a map, and the sag between two points -------------------------
    def _which_bars(self) -> tuple:
        def take(name):
            def put(v) -> None:
                setattr(self, name, v)
                self.later()
            return put
        return (self.choice(self._face, [(k, tr(v)) for k, v in
                                         SHOWN.items()], take("_face"),
                            tr("Face")),
                self.choice(self._turned_to, [
                    (None, tr("both ways")), (0, tr("along")), (
                        1, tr("across"))], take("_turned_to"), tr("Way")))

    def _runs(self, s, floor) -> bool:
        """Whether bars run the way that is shown, of that of their panel."""
        if self._turned_to is None:
            return True
        f = next((f for f in floor.fields if f.name in s.panel.split(
            " | ")), floor.fields[0])
        off = abs((s.turn - f.turn + 90) % 180 - 90)
        return (off > 45) == bool(self._turned_to)

    def _sag_line(self) -> None:
        self._points = [] if self._points is None else None
        if self._points is not None and self._what == "bars":
            self._what = "sag"
        self.later()

    def _pointed(self, x: float, y: float) -> None:
        self._points.append((x, y))
        self.later()

    def _sagged(self, floor, verdict) -> str:
        if len(self._points) < 2:
            return tr("Click the first point, then the second.")
        got = calc_slabs.sag_between(floor, verdict if hasattr(
            verdict, "sags") else None, *self._points)
        if got is None:
            return tr("The sag is not known between those two points.")
        part = "—" if got["part"] > 99999 else f"l/{got['part']:.0f}"
        return tr("In {long} m it goes down {most} mm past the line between "
                  "the two ({part}), {at} m from the first; the two go down "
                  "{a} and {b} mm. In time, with its cracks.",
                  long=number_text(got["long"]), most=number_text(
                      got["most"], 1), part=part, at=number_text(got["at"]),
                  a=number_text(got["ends"][0], 1), b=number_text(
                      got["ends"][1], 1))

    def _of(self, which) -> None:
        self._which = which
        self.later()

    def _pick_panel(self, name: str) -> None:
        self._panel = "" if name == self._panel else name
        self.later()

    # ---- the mesh the user chooses ------------------------------------------------------------
    def _meshes(self, box, g, floor) -> None:
        plates = [f for f in floor.fields if not f.joists and not f.why]
        if not plates:
            return
        bars = self.criteria.bars("slab_bottom")
        if g.kind != "slabs":
            bars = sorted({*bars, *self.criteria.bars("foundation_main")},
                          key=lambda b: b[1])
        now = next((s for s in self._design.sheets if s.use == "mesh"
                    and (not self._panel or s.panel == self._panel)), None)
        base = self._base = self._base or {
            "face": "low", "bar": (now.steel, now.d) if now else bars[0],
            "x": now.apart if now else .15, "y": now.apart if now else .15}

        def keep(**change) -> None:
            self._base = {**base, **change}
            self.later()
        box.addWidget(self.row(
            f"<b>{tr('Mesh of yours')}</b>", self.choice(base["face"], [
                ("low", tr("below")), ("high", tr("on top"))],
                lambda v: keep(face=v), tr("Face")),
            pick_bar(self, bars, base["bar"], lambda v: keep(bar=v),
                     tr("Size")), tr("every"), narrow(self.number(
                         base["x"] * 100, lambda v: keep(x=v / 100), 5, 33,
                         "", 1, tr("Along")), 58), "×", narrow(self.number(
                             base["y"] * 100, lambda v: keep(y=v / 100), 5,
                             33, "", 1, tr("Across")), 58), "cm", self.button(
                                 tr("Use it"), self._use_base, tr(
                                     "It goes all over the panel picked, or "
                                     "over all of them; more bars go only "
                                     "where it is not enough")), None,
            self.button(tr("Fill where it lacks"), self._fill, tr(
                "More bars where those there are not enough"),
                bool(self._design.sheets) and g.kind == "slabs"),
            self.button(tr("Compare…"), self._compare, tr(
                "What each way of arming them comes to"),
                self._working is None)))
        if self._offers is not None:
            table = self.grid(box, [tr("Proposal"), "kg", tr("Result"), ""],
                              (0,))
            table.verticalHeader().setDefaultSectionSize(29)
            table.setRowCount(len(self._offers))
            table.setFixedHeight(44 + 30 * len(self._offers))
            for k, (words, d) in enumerate(self._offers):
                bad = d.verdict is None or bool(d.verdict.fails)
                for c, text in enumerate((words, number_text(d.kg, 0), tr(
                        "Does not pass") if bad else tr("It passes"))):
                    item = QTableWidgetItem(text)
                    if c == 2:
                        item.setForeground(QColor(COLORS[
                            FAIL if bad else PASS]))
                    table.setItem(k, c, item)
                table.setCellWidget(k, 3, self.button(
                    tr("Take"), lambda d=d: self._take(d)))
            fitted(table, (0,))
            table.horizontalHeader().setSectionResizeMode(
                3, QHeaderView.Fixed)
            table.setColumnWidth(3, 92)

    def _use_base(self) -> None:
        g, b = self._group(), self._base
        self._set(calc_slab_bars.based(
            self._floor(g), self._design.sheets, self.criteria, b["face"],
            (*b["bar"], b["x"], b["y"]), {self._panel} if self._panel
            else None))

    def _fill(self) -> None:
        g = self._group()
        self._set(calc_slab_bars.filled(self._floor(g), self._design.sheets,
                                        self.criteria))

    def _compare(self) -> None:
        g, b, c = self._group(), dict(self._base), self.criteria
        floor, now = self._floor(g), list(self._design.sheets)
        reach = self.whole.reach

        def work() -> list:
            if g.kind == "slabs":
                found = calc_slab_bars.options(floor, c)
                rows = [(tr("One mesh") if k == "mesh" else tr(
                    "A lighter mesh, and more where it is not enough"), d)
                    for k, d in found.items()]
                for _w, d in rows:
                    calc_slab_bars.judge(floor, d)
                start = found["mesh"].sheets
            else:
                base = calc_footings.reached(copy.deepcopy(g.of), reach)
                got = calc_raft.design(base, c)
                rows, start = [(tr("The lightest"), got)], got.sheets
            mine = calc_slab_bars.based(
                floor, now or start, c, b["face"], (*b["bar"], b["x"],
                                                    b["y"]))
            rows.append((tr("Yours: {bar} every {x} × {y} cm", bar=bar_text(
                *b["bar"]), x=number_text(b["x"] * 100, 1), y=number_text(
                    b["y"] * 100, 1)), self._complete(g, mine)))
            return sorted(rows, key=lambda r: (bool(
                r[1].verdict.fails), r[1].kg))
        self._working = Working(work, g.key)
        self._working.tell(self, self._compared)
        self.later()

    def _compared(self, rows) -> None:
        work, self._working = self._working, None
        if work is not None and work.wrong:
            self.wrong.setText(work.wrong)
        if work is not None and work.key == self._key:
            self._offers = rows
        self.later()

    def _take(self, d) -> None:
        self._design, self._changed, self._chosen = d, True, -1
        self.later()

    # ---- mesh by mesh -----------------------------------------------------------------------------
    def _table(self, box) -> None:
        rows = [(k, s) for k, s in enumerate(self._design.sheets)
                if not self._panel or self._panel in s.panel.split(" | ")]
        table = self._rows = self.grid(box, [
            tr("Bars"), tr("Panel"), tr("Face"), tr("Size"), tr("Every"),
            tr("Way"), "kg"], (0, 1))
        table.verticalHeader().setDefaultSectionSize(24)
        table.setRowCount(len(rows))
        for r, (k, s) in enumerate(rows):
            for c, text in enumerate((
                    tr(WORDS.get(s.use, s.use)), s.panel, tr(
                        "below") if s.face == "low" else tr("on top"),
                    bar_text(s.steel, s.d), number_text(s.apart * 100, 1)
                    + " cm", number_text(s.turn, 0) + "°", number_text(
                        s.kg, 1))):
                item = QTableWidgetItem(text)
                if c == 3:
                    item.setIcon(swatch(size_colour(s.d)))
                table.setItem(r, c, item)
            if k == self._chosen:
                table.selectRow(r)
        fitted(table, (0, 1))
        table.cellClicked.connect(lambda r, _c: self._pick(rows[r][0]))
        if not 0 <= self._chosen < len(self._design.sheets):
            self.hint(box, tr("A click on a mesh shows it in the map and lets "
                              "it be changed."))
            return
        s = self._design.sheets[self._chosen]
        use = ("rib_top" if s.face == "high" else "rib_low") \
            if s.use == "joist" else "slab_top" if s.face == "high" \
            else "slab_bottom"
        kinds = self.criteria.bars(use)
        box.addWidget(self.row(
            f"<b>{tr(WORDS.get(s.use, s.use))}</b>", pick_bar(
                self, kinds, (s.steel, s.d), lambda v: self._change(
                    steel=v[0], d=v[1]), tr("Size")), *(
                        (tr("every"), narrow(self.number(
                            s.apart * 100, lambda v: self._change(
                                apart=v / 100), 5, 40, "", 1, tr(
                                    "Every")), 58), "cm")
                        if s.lines is None else ()), None, self.button(
                            tr("Remove"), self._remove)))
        ends = list(s.legs)

        def bend(end: int):
            def put(v) -> None:
                ends[end] = v / 100
                self._change(leg=ends[0], leg_far=None if abs(
                    ends[0] - ends[1]) < 1e-4 else ends[1])
            return put
        bends = (tr("Bent ends"), *(narrow(self.number(
            v * 100, bend(k), 0, 60, "", 0, name, none="—"), 52)
            for k, (v, name) in enumerate(zip(ends, (
                tr("Bend at the start"), tr("Bend at the end"))))), "cm")
        if s.lines is not None:
            box.addWidget(self.row(*bends, None))
            return
        sheets = self._design.sheets
        pair = calc_slab_bars.mate(sheets, self._chosen)
        box.addWidget(self.row(
            tr("With another size between"), self.choice(
                None if pair is None else (
                    sheets[pair].steel, sheets[pair].d),
                [(None, tr("none"))] + [(b, bar_text(*b)) for b in kinds
                                        if b != (s.steel, s.d)],
                self._mix, tr("With another size between")), *bends, None))
        along, across = s.spans()
        places = []
        for name, (a, b), which in ((tr("Along"), along, 0), (
                tr("Width"), across, 1)):
            for k, (v, word) in enumerate(((a, tr("from")), (b, tr("to")))):
                places += [f"{name} {word}" if not k else word, narrow(
                    self.number((v - self._zero(s)[which]) * 100, self._limit(
                        which, k), -2000, 9999, "", 0, f"{name} {word}"), 62)]
        two = calc_slab_bars.beside(sheets, self._chosen)
        box.addWidget(self.row(*places, "cm", None, self.button(
            tr("Part in two"), self._part, tr("In two bands, each to be changed by "
                                       "itself")), self.button(
            tr("Join"), self._join, tr("With the ones beside them, with the "
                                       "heavier of the two"),
            two is not None and pair is None)))

    def _zero(self, s) -> tuple:
        """Where its places are counted from: the first corner of its
        panel."""
        floor = self._floor(self._group())
        f = next((f for f in floor.fields if f.name in s.panel.split(
            " | ")), floor.fields[0])
        at = np.array(f.area.exterior.coords)[:, :2]
        return tuple(float((at @ w).min()) for w in s.ways)

    def _limit(self, which: int, end: int):
        """What takes where the bars begin or end, along them or across."""
        def put(v) -> None:
            sheets, k = calc_slab_bars.alone(self._design.sheets,
                                             self._chosen)
            pair = self._other()
            s = sheets[k]
            places = [list(p) for p in s.spans()]
            places[which][end] = v / 100 + self._zero(s)[which]
            got = None if places[which][1] - places[which][0] < .05 else \
                calc_slab_bars.resized(self._floor(self._group()), s, *map(
                    tuple, places))
            if got is None:
                self.wrong.setText(tr("No bars are left between those "
                                      "places."))
                self.later()
                return
            sheets[k] = got
            self._again(sheets, k, pair)
        return put

    def _other(self) -> tuple | None:
        """The size that goes between the outer ones, of the bars picked and
        their mates."""
        sheets, k = self._design.sheets, self._chosen
        pair = calc_slab_bars.mate(sheets, k)
        if pair is None:
            return None
        inner = min(sheets[k], sheets[pair], key=lambda s: s.region.area)
        return inner.steel, inner.d

    def _again(self, sheets, k: int, pair) -> None:
        """The bars ``k`` in the place of those picked, with their ``pair``
        between them when they had one."""
        two = calc_slab_bars.mixed(sheets[k], pair) if pair else None
        if pair and two is None:
            self.wrong.setText(tr("Another size does not go between them: "
                                  "they are too few, or their outline is cut "
                                  "in pieces."))
        if two:
            sheets[k:k + 1] = two
        self._chosen = k
        self._set(sheets)

    def _mix(self, other) -> None:
        sheets, k = list(self._design.sheets), self._chosen
        pair = calc_slab_bars.mate(sheets, k)
        if other and pair is not None:    # in the place of its mate
            old = sheets[pair]
            sheets[pair] = replace(old, steel=other[0], d=other[1],
                                   deep=old.deep + (other[1] - old.d) / 2)
            self._set(sheets)
            return
        self._again(*calc_slab_bars.alone(self._design.sheets, self._chosen),
                    other)

    def _part(self) -> None:
        sheets, k = calc_slab_bars.alone(self._design.sheets, self._chosen)
        two = calc_slab_bars.parted(sheets[k])
        if two is None:
            self.wrong.setText(tr("They are too few to part."))
            return
        sheets[k:k + 1] = two
        self._chosen = k
        self._set(sheets)

    def _join(self) -> None:
        one = self._design.sheets[self._chosen]
        sheets = calc_slab_bars.joined(self._design.sheets, self._chosen)
        self._chosen = next((k for k, s in enumerate(sheets) if s.region
                             .buffer(.02).contains(one.region)
                             and s.face == one.face and s.use == one.use
                             and abs(s.turn - one.turn) < .1), -1)
        self._set(sheets)

    def _pick(self, k: int) -> None:
        self._chosen = -1 if k == self._chosen else k
        self.later()

    def _change(self, **change) -> None:
        sheets = list(self._design.sheets)
        old = sheets[self._chosen]
        pair = calc_slab_bars.mate(sheets, self._chosen)
        if pair is not None and "apart" in change:
            # As many of each size, one between two of the other.
            other = self._other()
            sheets, k = calc_slab_bars.alone(sheets, self._chosen)
            sheets[k] = replace(sheets[k], apart=change["apart"] / 2)
            self._again(sheets, k, other)
            return
        if "d" in change:                 # its face stays where it is
            change["deep"] = old.deep + (change["d"] - old.d) / 2
        sheets[self._chosen] = replace(old, **change)
        self._set(sheets)

    def _remove(self) -> None:
        sheets = list(self._design.sheets)
        sheets.pop(self._chosen)
        self._chosen = -1
        self._set(sheets)


class _Maps:
    """The maps of a raft as those of a floor."""

    def __init__(self, maps) -> None:
        self.maps = maps


# ---- foundations, walls and stairs -----------------------------------------------------------------

def uses_of(kind: str, use: str) -> tuple:
    """The uses of the criteria a bar of a piece takes its sizes from."""
    if kind == "stairs":
        return ("stair",)
    if kind == "walls":
        return ("wall_level",) if use in ("along", "end") else ("wall_up",)
    if use.endswith("hoop"):
        return ("foundation_stirrup",)
    if use in ("ring", "pile_ring"):
        return "foundation_stirrup", "column_stirrup"
    if use.startswith("strap"):
        return ("foundation_beam",)
    if use in ("starter", "pile"):
        return "column_main", "foundation_main"
    return "foundation_main", "slab_bottom"


class PiecesDialog(_Held):
    """A foundation, a concrete wall or a stair with its bars."""

    KINDS = ("footings", "walls", "stairs")

    def __init__(self, window) -> None:
        self._part, self._face = 0, "used"
        #: Of a stair, the map that is shown in the place of its bars, and
        #: which of the flights that are over one another.
        self._field, self._turn = "", 0
        super().__init__(window, tr("Foundations, Walls and Stairs"),
                         (1400, 860))

    def _groups(self) -> list:
        return [g for g in self.whole.groups if g.kind in self.KINDS
                and g.of is not None and getattr(g.of, "kind", "") != "raft"]

    def go(self, key) -> None:
        self._part = 0
        super().go(key)

    def _load(self, g) -> None:
        if self._design is None:
            own = {n: self.whole.sets.get(n, ()) for n in g.pieces}
            rods = calc_footings.read_back(g.of, own)
            self._hold(g, rods)

    def _held_again(self, g) -> None:
        self._hold(g, self._design.rods)

    def _hold(self, g, rods) -> None:
        verdict = calc_design.judged(self.whole, g, rods) if rods or g.why \
            else None
        self._design = calc_footings.Design(rods, verdict)

    def fill(self, box) -> None:
        if not self.there(box):
            return
        g = self._group()
        if g is None:
            self.hint(box, tr("There are neither foundations nor concrete "
                              "walls nor stairs calculated."))
            box.addStretch(1)
            return
        self._load(g)
        box.addWidget(self.row(
            tr("Piece"), self.choice(g.key, [
                (o.key, o.name) for o in self._groups()], self.go,
                tr("Piece")), self.button(tr("Report…"), lambda:
                                          self.report(g)),
            self.button(tr("Work out again"), self._again, tr(
                "The bars the calculation gives it"), not g.why), None))
        if g.why:
            self.hint(box, g.why)
        elif getattr(g.of, "kind", "") in ("footing", "strap"):
            self._made(box, g.of)
        self._stands(box, self._design.verdict)
        left, right = QWidget(), QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        self._drawn(side, g)
        side = QVBoxLayout(right)
        side.setContentsMargins(6, 0, 0, 0)
        self._table(side)
        checks_table(self, side, self._design.verdict.checks
                     if self._design.verdict is not None else [])
        side.addWidget(self._keeping("others" if g.kind in calc_design.ALONE
                                     else "footings"))
        self.halves(box, left, right, (640, 740))

    def _made(self, box, b) -> None:
        """How this footing is made, as all of them or its own."""
        k = b.rules

        def put(**change) -> None:
            own = {**self.criteria.own(b.pieces[0]).get("footing", {}),
                   **change}
            own = {n: v for n, v in own.items()
                   if v != self.criteria["footing"][n]}
            if self.apply(calc_criteria.keep(self._scene, calc_criteria
                                             .with_piece(
                    self.criteria, "foundation", b.pieces[0],
                    footing=own or None))):
                self.read()
                self._again()
        ticks = [self.check(k[key], lambda on, key=key: put(**{key: on}), text)
                 for key, text in (("top", tr("Mesh on top")), (
                     "belt", tr("Bars round its sides")))]
        plain = self.check(k["plain"], lambda on: put(plain=on), tr(
            "Plain concrete")) if b.kind == "footing" else self.check(
                k["halves"], lambda on: put(halves=on), tr(
                    "Strap beam a tie past its half"))
        each = isinstance(k["bend"], (list, tuple))
        ends = list(k["bend"]) if each else [k["bend"]] * 4
        kind = "each" if each else "whole" if k["bend"] < 0 else "none" \
            if k["bend"] == 0 else "own"
        bend = [tr("Bottom bars"), self.choice(kind, [
            ("whole", tr("bent up the whole side")), ("none", tr(
                "straight")), ("own", tr("bent by so much")), (
                    "each", tr("each end by itself"))], lambda v: put(bend={
                        "whole": -1.0, "none": 0.0, "own": .15,
                        "each": ends}[v]), tr("Bottom bars"))]
        if kind == "own":
            bend.append(self.number(k["bend"] * 100, lambda v: put(
                bend=v / 100), 1, 200, " cm", 0, tr("Their bend")))
        box.addWidget(self.row(plain, *(() if b.plain else (*ticks, *bend)),
                               None))
        if each and not b.plain:
            names = [f"{way} · {end}" for way in (tr("Along"), tr("Across"))
                     for end in (tr("at the start"), tr("at the end"))]

            def one(n: int):
                return lambda v: put(bend=[v / 100 if i == n else e
                                           for i, e in enumerate(ends)])
            box.addWidget(self.row(*(w for n, name in enumerate(names)
                                     for w in (name, self.number(
                                         ends[n] * 100 if ends[n] >= 0
                                         else -1, one(n), -1, 200, " cm", 0,
                                         name))), None))
            self.hint(box, tr("0 is straight and -1 up the whole side."))

    def _again(self) -> None:
        g = self._group()
        if g.kind in calc_design.ALONE:
            got = calc_design.ALONE[g.kind].design(g.of, self.criteria)
        else:
            got = calc_footings.design(calc_footings.reached(
                g.of, self.whole.reach), self.criteria)
        self._design, self._changed, self._chosen = got, True, -1
        self.later()

    # ---- drawn -------------------------------------------------------------------------------------
    def _drawn(self, box, g) -> None:
        views = QSplitter(Qt.Vertical)
        rods = [(k, r.use, [np.asarray(v, float) for v in r.lines])
                for k, r in enumerate(self._design.rods)]
        if g.kind == "walls":
            self._wall(box, views, g.of, rods)
        elif g.kind == "stairs" and self._field_row(box, g.of):
            self._stair_map(box, g.of)
            return
        else:
            rings, way, sides = calc_drawings.outlines(g)
            side = np.array((-way[1], way[0]))
            for title, flat, shown in (
                    (tr("From above"), lambda p: p[:, :2], rings),
                    (tr("From its side"), lambda p: np.column_stack(
                        [p[:, :2] @ way, p[:, 2]]), sides[0]),
                    (tr("Across"), lambda p: np.column_stack(
                        [p[:, :2] @ side, p[:, 2]]), sides[1])):
                view = RodsView(title)
                view.show_bars(shown, [(k, u, [flat(v) for v in lines])
                                       for k, u, lines in rods],
                               self._chosen)
                view.picked.connect(self._pick)
                views.addWidget(view)
        box.addWidget(views, 1)

    def _field_row(self, box, g) -> bool:
        """What is shown of a stair; whether it is a map."""
        if not g.fields:
            return False

        def take(name):
            def put(v) -> None:
                setattr(self, name, v)
                self.later()
            return put
        turns = calc_stairs.turns_of(g.piece)
        self._turn = min(self._turn, len(turns) - 1)
        box.addWidget(self.row(tr("Show"), self.choice(self._field, [
            ("", tr("The bars"))] + [(k, tr(words)) for k, (words, _u) in
                                     calc_stairs.MAPS.items()], take(
                "_field"), tr("Show")), *((tr("Flights"), self.choice(
                    self._turn, [(k, tr("from {a} to {b} m", a=number_text(
                        a), b=number_text(b))) for k, (a, b, _p) in
                        enumerate(turns)], take("_turn"), tr("Flights")))
                    if self._field and len(turns) > 1 else ()), None))
        return bool(self._field)

    def _stair_map(self, box, g) -> None:
        """The forces or the sag of a stair, from above."""
        view = self._view = FieldView()
        words, unit = calc_stairs.MAPS[self._field]
        _a, _b, plates = calc_stairs.turns_of(g.piece)[self._turn]
        f = g.fields
        # A flight that turns is one, whatever facets it is worked out by.
        lots = {k: [k] for k in plates}
        for first, last, *_arc in g.piece.arcs:
            mine = [k for k in range(first, last) if lots.pop(k, None)]
            if mine:
                lots[first] = mine
        parts = []
        for n, (_k, lot) in enumerate(sorted(lots.items())):
            on = np.isin(f["plate"], lot)
            if on.any():
                parts.append((str(n + 1), shapely.union_all([
                    Polygon(g.piece.plates[k].analysed[:, :2]).buffer(1e-4)
                    for k in lot]), f["at"][on], f[self._field][on]))
        view.show_map(parts, unit, self._field in ("along", "across", "sag"))
        told = QLabel(tr("Move the mouse over it to read it."))
        told.setObjectName("hint")
        view.told.connect(told.setText)
        box.addWidget(view, 1)
        box.addWidget(told)

    def _wall(self, box, views, w, rods) -> None:
        self._part = min(self._part, len(w.parts) - 1)
        p = w.parts[self._part]
        s = p.shell
        maps = getattr(self._design.verdict, "maps", {}).get(self._part, {})
        keys = [("left", "up"), ("left", "along"), ("right", "up"),
                ("right", "along")]
        names = {("left", "up"): tr("outer face, upright"), (
            "left", "along"): tr("outer face, level"), ("right", "up"): tr(
                "inner face, upright"), ("right", "along"): tr(
                    "inner face, level")}
        if self._face not in keys:
            self._face = keys[0]

        def face(v) -> None:
            self._face = v
            self.later()

        def part(v) -> None:
            self._part = v
            self.later()
        box.addWidget(self.row(tr("Used of the bars"), self.choice(
            self._face, [(k, names[k]) for k in keys], face, tr(
                "Used of the bars")), *((tr("Stretch"), self.choice(
                    self._part, [(k, str(k + 1)) for k in range(len(
                        w.parts))], part, tr("Stretch"))) if len(
                            w.parts) > 1 else ()), None))
        view = FieldView()
        if self._face in maps:
            view.show_map([(w.name, p.outline, p.at, maps[self._face]
                            * 100)], "%", False, 100.0)
        views.addWidget(view)
        wanted = 1 if self._face[0] == "left" else -1
        flat = []
        for k, use, lines in rods:
            here = []
            for v in lines:
                u = (v[:, :2] - s.a) @ s.way
                off = (v[:, :2] - s.a) @ s.left
                j = len(v) // 2
                if abs(off[j]) < w.t and u.max() > -.5 and u.min() \
                        < s.long + .5 and (off[j] * wanted > 0
                                           or use == "tie"):
                    here.append(np.column_stack([u, v[:, 2] - s.z[0]]))
            if here:
                flat.append((k, use, here))
        rods_view = RodsView(names[self._face].split(",")[0].strip())
        rods_view.show_bars(
            [np.array(p.outline.exterior.coords)], flat, self._chosen,
            [np.array(g.coords) for g in p.outline.interiors])
        rods_view.picked.connect(self._pick)
        views.addWidget(rods_view)

    # ---- changed -------------------------------------------------------------------------------------
    def _table(self, box) -> None:
        rods = self._design.rods
        table = self.grid(box, [tr("Bars"), tr("How many"), tr("Size"), tr(
            "Every"), "kg"], (0,))
        table.verticalHeader().setDefaultSectionSize(24)
        table.setRowCount(len(rods))
        for k, r in enumerate(rods):
            for c, text in enumerate((
                    tr(WORDS.get(r.use, r.use)), str(len(r.lines)), bar_text(
                        r.steel, r.d), number_text(r.apart * 100, 1) + " cm"
                    if r.apart else "—", number_text(r.kg, 1))):
                table.setItem(k, c, QTableWidgetItem(text))
        if 0 <= self._chosen < len(rods):
            table.selectRow(self._chosen)
        fitted(table, (0,))
        table.cellClicked.connect(lambda r, _c: self._pick(r))
        if not 0 <= self._chosen < len(rods):
            self.hint(box, tr("A click on the bars, here or in the drawing, "
                              "lets them be changed."))
            return
        r = rods[self._chosen]
        kinds = sorted({q for use in uses_of(self._group().kind, r.use)
                        for q in self.criteria.bars(use)},
                       key=lambda b: (b[1], b[0]))
        even = len({len(v) for v in r.lines}) == 1 and r.apart and len(
            r.lines) > 1
        box.addWidget(self.row(
            f"<b>{tr(WORDS.get(r.use, r.use))}</b>", pick_bar(
                self, kinds, (r.steel, r.d), lambda v: self._change(
                    v[0], v[1], None), tr("Size")), *((tr("how many"), narrow(
                        self.number(len(r.lines), lambda v: self._change(
                            r.steel, r.d, int(v)), 2, 999, "", 0, tr(
                                "How many")), 62)) if even else ()), None,
            self.button(tr("Remove"), self._remove)))

    def _pick(self, k: int) -> None:
        self._chosen = -1 if k == self._chosen else k
        self.later()

    def _set(self, rods) -> None:
        self._hold(self._group(), rods)
        self._changed = True
        self.later()

    def _change(self, steel, d, count) -> None:
        rods = list(self._design.rods)
        rods[self._chosen] = calc_footings.remade(rods[self._chosen], steel,
                                                  d, count)
        self._set(rods)

    def _remove(self) -> None:
        rods = list(self._design.rods)
        rods.pop(self._chosen)
        self._chosen = -1
        self._set(rods)
