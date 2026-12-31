# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of the slabs and the rafts — their maps in colour, the mesh the
user chooses and what goes more where it is not enough, each mesh changed by
hand and held against the forces at once — and of the foundations, the
concrete walls and the stairs, with their bars drawn and changed."""
from __future__ import annotations

import copy

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QHeaderView, QLabel, QMessageBox, QSplitter,
                               QTableWidgetItem, QVBoxLayout, QWidget)
from shapely.geometry import MultiPoint

from core import (calc_design, calc_footings, calc_raft, calc_slab_bars,
                  calc_slabs)
from core.calc_checks import FAIL, PASS
from core.calc_design import Plan
from core.i18n import tr
from views.calc_dialogs import COLORS, bar_text, number_text
from views.design_dialogs import (WholeDialog, Working, checks_table, fitted,
                                  narrow, percent, pick_bar)
from views.field_view import FieldView, RodsView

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
        self._panel, self._offers = "", None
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
            None, tr("Show"), self.choice(self._what, [
                (k, tr(words)) for k, (words, _u) in
                calc_slabs.MAPS.items()], self._show, tr("Show")),
            tr("Combination"), self.choice(self._which, [
                (None, tr("The greatest of all"))] + [
                    (k, n) for k, n in enumerate(self._names(floor))],
                self._of, tr("Combination"))))
        self._stands(box, verdict)
        left, right = QWidget(), QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        view = self._view = FieldView()
        view.holders = [h.plan for h in floor.holders]
        maps = verdict if g.kind == "slabs" or verdict is None else \
            _Maps(verdict.told["maps"])
        parts = [(f.name, f.area, at, values) for f, at, values in
                 calc_slabs.mapped(floor, maps, self._what, self._which)]
        view.chosen = self._panel
        view.meshes = [(s.region, bar_text(s.steel, s.d) + " " + tr(
            "every {cm} cm", cm=number_text(s.apart * 100, 1)),
            k == self._chosen) for k, s in enumerate(self._design.sheets)
            if k == self._chosen or s.use == "more"]
        view.show_map(parts, calc_slabs.MAPS[self._what][1],
                      self._what in SIGNED, 100.0 if self._what.startswith(
                          "used") else None)
        view.picked.connect(self._pick_panel)
        told = QLabel(tr("Move the mouse over it to read it; a click picks a "
                         "panel."))
        told.setObjectName("hint")
        view.told.connect(told.setText)
        side.addWidget(view, 1)
        side.addWidget(told)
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
                table.setItem(r, c, QTableWidgetItem(text))
            if k == self._chosen:
                table.selectRow(r)
        fitted(table, (0, 1))
        table.cellClicked.connect(lambda r, _c: self._pick(rows[r][0]))
        if not 0 <= self._chosen < len(self._design.sheets):
            self.hint(box, tr("A click on a mesh shows it in the map and lets "
                              "it be changed."))
            return
        s = self._design.sheets[self._chosen]
        use = "slab_top" if s.face == "high" else "slab_bottom"
        kinds = sorted({*self.criteria.bars(use), *self.criteria.bars(
            "beam_main" if s.use == "joist" else use)}, key=lambda b: b[1])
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

    def _pick(self, k: int) -> None:
        self._chosen = -1 if k == self._chosen else k
        self.later()

    def _change(self, **change) -> None:
        from dataclasses import replace
        sheets = list(self._design.sheets)
        old = sheets[self._chosen]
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

class PiecesDialog(_Held):
    """A foundation, a concrete wall or a stair with its bars."""

    KINDS = ("footings", "walls", "stairs")

    def __init__(self, window) -> None:
        self._part, self._face = 0, "used"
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
        else:
            rings, way, sides = _shape(g)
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
        kinds = sorted({*self.criteria.bars("foundation_main"),
                        *self.criteria.bars("slab_bottom"),
                        *self.criteria.bars("column_main")},
                       key=lambda b: b[1])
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


def _shape(g) -> tuple:
    """The outlines of a piece from above, the way it is seen along, and its
    outlines from that side and across."""
    b = g.of
    if g.kind == "stairs":
        plates = [np.asarray(p.ring, float) for p in b.piece.plates]
        way = b.piece.plates[0].way
        out = np.array((-way[1], way[0]))
        sides = []
        for axis in (way, out):
            rows = []
            for r in plates:
                n = np.cross(r[1] - r[0], r[2] - r[1])
                n = n / (np.linalg.norm(n) or 1) * b.h / 2
                both = np.concatenate([r + n, (r - n)[::-1]])
                flat = np.column_stack([both[:, :2] @ axis, both[:, 2]])
                hull = MultiPoint(flat).convex_hull
                if hull.geom_type == "Polygon":
                    rows.append(np.array(hull.exterior.coords))
            sides.append(rows)
        return [r[:, :2] for r in plates], way, sides
    if getattr(b, "kind", "") == "strip":
        way, half = b.left, b.width / 2
        a, e = np.array(b.a), np.array(b.b)
        ring = np.array([a - way * half, e - way * half, e + way * half,
                         a + way * half])
        rings = [ring]
    else:
        ring = np.array(b.plan.exterior.coords)
        way = calc_footings.ways_of(b)[0] if b.posts else np.array((1.0, 0))
        rings = [ring, *(np.array(p.plan.exterior.coords) for p in b.posts),
                 *(np.array(calc_footings.Point(p.at).buffer(
                     p.size / 2).exterior.coords) for p in b.piles)]
    out, sides = np.array((-way[1], way[0])), []
    for axis in (way, out):
        u = ring @ axis
        rows = [np.array([(u.min(), b.z[0]), (u.max(), b.z[0]), (
            u.max(), b.z[1]), (u.min(), b.z[1])])]
        for p in b.posts:
            v = np.array(p.plan.exterior.coords) @ axis
            rows.append(np.array([(v.min(), b.z[1]), (v.max(), b.z[1]), (
                v.max(), b.z[1] + .8), (v.min(), b.z[1] + .8)]))
        for p in b.piles:
            c = float(np.array(p.at) @ axis)
            low = max(p.z[0], b.z[0] - 1.5)
            rows.append(np.array([(c - p.size / 2, low), (c + p.size / 2,
                                                          low), (
                c + p.size / 2, p.z[1]), (c - p.size / 2, p.z[1])]))
        sides.append(rows)
    return rings, way, sides
