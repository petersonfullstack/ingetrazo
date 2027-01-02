# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of the Calculation tab: the criteria of the project, the bars
checked against the code, and the bars of one piece."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QHeaderView, QLabel, QSplitter,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from core import (calc_criteria, calc_design, calc_memo,
                  calc_store, rebar_check, rebar_code)
from core import nbr6118 as code
from core.bim_bars import bar_sets
from core.bim_members import GROUP
from core.calc_checks import FAIL, FORCE, PASS, RESULTS, UNVERIFIED
from core.i18n import tr
from core.units import localized
from views.engine_dialog import EngineDialog

#: The colour each result is written in.
COLORS = {FAIL: "#d64545", FORCE: "#c98a1b", UNVERIFIED: "#7d8794",
          PASS: "#2e9d62"}
LAYOUTS = {"Longitudinal": "Main bars", "Stirrups": "Stirrups",
           "Ties": "Ties", "Sides": "Skin bars",
           "SlabStraight": "Mesh of the slab", "SlabTrim": "Bars round holes"}
FACES = {"Top": "Top bars", "Bottom": "Bottom bars",
         "Perimeter": "Main bars"}


def number_text(value: float, places: int = 2) -> str:
    return localized(f"{value:.{places}f}")


def bar_text(steel: str, diameter: float) -> str:
    size = f"{diameter * 1000:.1f}".rstrip("0").rstrip(".")
    return f"ø {localized(size)} mm {steel}".strip()


class CalcDialog(EngineDialog):
    """A window that also reads what the document keeps of the design."""

    def _now(self) -> tuple | None:
        now, kept = super()._now(), self._scene.calc_results
        return now and (*now, json.dumps(
            self._scene.plugin_data.get(calc_store.KEY), sort_keys=True),
            kept and (kept.mark, id(kept)), id(self._scene.bim.working))

    def apply(self, command) -> bool:
        """``command`` done as one step to undo."""
        self.wrong.clear()
        if self._window.viewport.scene is not self._scene:
            self.wrong.setText(tr("This window is of another project: bring "
                                  "it to the front first"))
            return False
        done = self._window.run_bim(command)
        if not done:
            history = self._window.viewport.history
            self.wrong.setText(history.last_rejected or history.last_error)
        self.later()
        return done

    def to_criteria(self) -> None:
        """The window of the criteria of the project."""
        from views.criteria_dialog import CriteriaDialog
        opened(self._window, CriteriaDialog)


def opened(window, kind, *args) -> CalcDialog:
    """The window of that kind of the document in front: the one there is
    already, or a new one."""
    for d in window.findChildren(kind):
        if d.isVisible() and d._scene is window.viewport.scene:
            d.raise_()
            d.activateWindow()
            return d
    made = kind(window, *args)
    made.show()
    return made


# ---- the check -------------------------------------------------------------------

class CheckDialog(CalcDialog):
    """Every piece on the left, the worst first; on the right what was
    verified of the one picked, here or in the model."""

    def __init__(self, window) -> None:
        self.criteria = calc_criteria.of(window.viewport.scene)
        self._reports: list = []
        self._for = None
        #: What was found of each piece, for those that do not change.
        self._kept: dict = {}
        self._picked: int | None = None
        self._chosen: tuple = ()
        self._only = None
        super().__init__(window, tr("Check Reinforcement"), (1300, 700))
        self.finished.connect(self._unmark)

    # ---- what is shown ---------------------------------------------------------------
    def read(self) -> None:
        self.criteria = calc_criteria.of(self._scene)
        kept = self._scene.calc_results
        state = (self.link.project["revision"], self.link.phase, json.dumps(
            self._scene.plugin_data.get(calc_store.KEY), sort_keys=True),
            kept and kept.mark)
        if state != self._for:
            self._for = state
            whole = calc_design.read(self._scene)
            if whole is not None and whole.looking() is not None:
                self._for = None          # read again when they are known
                QTimer.singleShot(400, self, self.later)
            self._reports = [] if self.criteria is None else \
                rebar_check.check(self.link, self.criteria, self._kept,
                                  whole and whole.checks(False))
            self._mark()
        there = {r.piece for r in self._reports}
        chosen = tuple(n for n in self.selected() if n in there)
        if chosen != self._chosen:
            self._chosen = chosen
            if len(chosen) == 1:
                self._picked = chosen[0]
                if self._only and self._report().result != self._only:
                    self._only = None
        if self._picked not in there:
            self._picked = self._reports[0].piece if self._reports else None

    def _report(self):
        return next((r for r in self._reports if r.piece == self._picked),
                    None)

    def _mark(self) -> None:
        """The pieces that do not pass, in red in the model and in the
        plans."""
        self._scene.calc_failed = frozenset(
            r.piece for r in self._reports if r.result == FAIL)
        for view in self._window.shown_viewports():
            view.update()

    def _unmark(self) -> None:
        self._scene.calc_failed = frozenset()
        for view in self._window.shown_viewports():
            view.update()

    def fill(self, box) -> None:
        if self.criteria is None:
            self.hint(box, tr("Confirm the project's criteria first: the "
                              "check needs the concrete and the exposure."))
            box.addWidget(self.row(self.button(
                tr("Project Criteria"), self.to_criteria), None))
            box.addStretch(1)
            return
        box.addWidget(self._summary())
        if not self._reports:
            self.hint(box, tr("There are no concrete pieces in the project."))
            box.addStretch(1)
            return
        halves = QSplitter()
        halves.setChildrenCollapsible(False)
        left, right = QWidget(), QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        side.addWidget(self._pieces())
        self._one(QVBoxLayout(right))
        right.layout().setContentsMargins(6, 0, 0, 0)
        halves.addWidget(left)
        halves.addWidget(right)
        halves.setStretchFactor(1, 1)
        halves.setSizes([330, 930])
        box.addWidget(halves, 1)

    def _summary(self) -> QWidget:
        count = {r: sum(x.result == r for x in self._reports)
                 for r in RESULTS}
        parts = [self.choice(self._only, [
            (None, tr("All the pieces") + f" ({len(self._reports)})"), *(
                (r, f"{tr(RESULTS[r])} ({count[r]})") for r in RESULTS)],
            self._filter, tr("Show")), None]
        mending = [r for r in self._reports if any(
            c.result == FAIL and c.fix for c in r.checks)]
        parts.append(self.button(
            tr("Put right all that can be ({n})", n=len(mending)),
            lambda: self._mend(mending), tr(
                "Cover, laps, anchorage, hooks and stirrups, where there is "
                "a single way to; one step to undo."), bool(mending)))
        return self.row(*parts)

    def _filter(self, only) -> None:
        self._only = only
        self.refresh()

    def _pieces(self) -> QTableWidget:
        shown = [r for r in self._reports
                 if self._only in (None, r.result)]
        table = QTableWidget(len(shown), 2)
        table.setHorizontalHeaderLabels([tr("Piece"), tr("Result")])
        table.verticalHeader().hide()
        table.setShowGrid(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setSelectionMode(QTableWidget.SingleSelection)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeToContents)
        for k, r in enumerate(shown):
            bad = r.count(FAIL)
            table.setItem(k, 0, QTableWidgetItem(r.name))
            item = QTableWidgetItem(tr(RESULTS[r.result]) + (
                f" ({bad})" if bad else ""))
            item.setForeground(QColor(COLORS[r.result]))
            table.setItem(k, 1, item)
            if r.piece == self._picked:
                table.selectRow(k)
                table.scrollToItem(item)
        table.itemSelectionChanged.connect(lambda: self._pick(
            shown[table.currentRow()].piece))
        return table

    def _pick(self, piece: int) -> None:
        """The piece picked in the list, selected and looked at in the
        model too."""
        if piece == self._picked:
            return
        self._picked = piece
        link, viewport = self.link, self._window.viewport
        i = link.id_of(piece)
        if viewport.scene is self._scene and i in link.shown:
            self._chosen = (piece,)
            self._scene.selection.clear()
            self._scene.selection.add(link.shown[i].group)
            viewport.notify_scene_changed()
            self._window._on_zoom_selection()
        self.later()

    def _one(self, box) -> None:
        report = self._report()
        if report is None:
            return
        title = QLabel(f"<b>{report.name}</b>")
        fixes = list(dict.fromkeys(c.fix for c in report.checks
                                   if c.result == FAIL and c.fix))
        row = [title, None]
        row += [self.button(tr(rebar_code.FIXES[k]), lambda k=k: self.apply(
            rebar_code.fix(self.criteria, {report.piece: (k,)})),
            tr("Puts the bars of this piece right")) for k in fixes]
        row.append(self.button(tr("Bars of the piece…"), lambda: BarsDialog(
            self._window, report.piece).show()))
        box.addWidget(self.row(*row))
        checks = report.ordered()
        table = QTableWidget(len(checks), 6)
        table.setHorizontalHeaderLabels([
            tr("Result"), tr("Verified"), tr("Value"), tr("Limit"),
            "NBR 6118", tr("Note")])
        table.verticalHeader().hide()
        table.setShowGrid(False)
        table.setWordWrap(True)
        table.verticalHeader().setMinimumSectionSize(28)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        head = table.horizontalHeader()
        head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for c in (0, 2, 3, 4):
            head.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        for c in (1, 5):                  # the room there is, by halves
            head.setSectionResizeMode(c, QHeaderView.Stretch)
        for k, c in enumerate(checks):
            clause = calc_memo.clause_text(c.clause) or tr(
                "of the program")
            for col, text in enumerate((
                    tr(RESULTS[c.result]), c.title(), c.shown(c.value),
                    c.limit_text(), clause, c.note)):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if col == 0:
                    item.setForeground(QColor(COLORS[c.result]))
                table.setItem(k, col, item)
        table.resizeRowsToContents()
        box.addWidget(table, 1)

    def _mend(self, reports) -> None:
        self.apply(rebar_code.fix(self.criteria, {
            r.piece: {c.fix for c in r.checks if c.result == FAIL and c.fix}
            for r in reports}))


# ---- the bars of a piece --------------------------------------------------------------

class BarsDialog(CalcDialog):
    """The sets of bars of one piece, changed by hand: the lengths that were
    the code's follow the bar."""

    def __init__(self, window, piece: int | None = None) -> None:
        self._piece = piece
        super().__init__(window, tr("Bars of the Piece"), (980, 420))

    def read(self) -> None:
        self.criteria = calc_criteria.of(self._scene)
        rows = self.link.project["elements"]
        one = [n for n in self.selected() if str(n) in rows]
        if len(one) == 1:
            self._piece = one[0]
        if str(self._piece) not in rows:
            self._piece = None

    def fill(self, box) -> None:
        if self.criteria is None:
            self.hint(box, tr("Confirm the project's criteria first: the "
                              "lengths of the bars come from them."))
            box.addWidget(self.row(self.button(
                tr("Project Criteria"), self.to_criteria), None))
            box.addStretch(1)
            return
        if self._piece is None:
            self.hint(box, tr("Select a piece in the model."))
            box.addStretch(1)
            return
        row = self.link.project["elements"][str(self._piece)]
        kind = next(t["name"] for t in self.link.project["types"]
                    if t["id"] == row["type"])
        box.addWidget(QLabel(f"<b>{row['mark'] or kind} [{self._piece}]</b>"))
        group = GROUP.get(row["category"])
        if group in calc_criteria.GROUPS:
            box.addWidget(self._own(group))
        if self._on_ground(row):
            box.addWidget(self._ground())
        sets = bar_sets(self.link, [self._piece])
        if not sets:
            self.hint(box, tr("It has no bars yet: Structure › "
                              "Reinforcement puts the typical ones."))
            box.addStretch(1)
            return
        table = self.grid(box, [
            tr("Bars"), tr("Bar"), tr("How many"), tr("Every"), tr("Cover"),
            tr("Lap"), tr("Pieces"), tr("Weight"), ""])
        for s in sets:
            self._set(table, s)
        total = sum(s.weight for s in sets)
        self.hint(box, tr("{weight} kg of steel in the piece",
                          weight=number_text(total, 1)))

    def _on_ground(self, row) -> bool:
        """Whether the piece stands on the ground itself: not on piles."""
        if row["category"] not in ("foundation", "pile"):
            return False
        kind = self.link.query("type_get", type=row["type"])["params"]["kind"]
        return kind == "Caisson" if row["category"] == "pile" \
            else kind != "PileCap"

    def _ground(self) -> QWidget:
        """What the ground takes under this foundation alone."""
        c, piece = self.criteria, self._piece
        whole = calc_criteria.soil(self._scene).get("pressure")
        text = tr("Admissible pressure under it")
        return self.row(text, self.number(
            c.own(piece).get("pressure") or 0.0, lambda v: self.apply(
                calc_criteria.keep(self._scene, calc_criteria.with_piece(
                    c, "foundation", piece, pressure=v or None))), 0.0,
            5000.0, " kN/m²", 0, text, tr("of the project ({q} kN/m²)",
                                          q=number_text(whole, 0))
            if whole else tr("not given")), None)

    def _own(self, group: str) -> QWidget:
        """The concrete, the exposure and the cover of this piece alone."""
        c, piece = self.criteria, self._piece
        own = c.own(piece)
        usual = calc_criteria.Criteria({**c.data, "pieces": {}}, c.sorts)

        def put(**what) -> None:
            try:
                new = calc_criteria.with_piece(c, group, piece, **what)
            except calc_criteria.Refused as why:
                self.wrong.setText(str(why))
                self.later()
                return
            self.apply(rebar_code.change(self._scene, new))
        return self.row(
            tr("Concrete"), self.choice(own.get("grade"), [
                (None, tr("of the project (C{grade})",
                          grade=usual.grade(group, piece))),
                *((g, f"C{g}") for g in code.GRADES)],
                lambda g: put(grade=g), tr("Concrete")),
            tr("Aggressiveness"), self.choice(own.get("exposure"), [
                (None, tr("of the project ({k})", k=calc_criteria.class_name(
                    usual.exposure(group, piece)))),
                *((k, calc_criteria.class_name(k)) for k in code.CLASSES)],
                lambda k: put(exposure=k), tr("Aggressiveness")),
            tr("Cover, at least"), self.number(
                (own.get("cover") or 0.0) * 100, lambda v: put(
                    cover=v / 100 or None), 0.0, 15.0, " cm", 1,
                tr("Cover, at least"), tr("of the code")),
            *(() if group == "foundation" else (tr("In a fire"), self.choice(
                own.get("fire"), [
                    (None, tr("of the project")), (0, tr("exempt")),
                    *((t, f"{t} min") for t in (30, 60, 90, 120, 180))],
                lambda t: put(fire=t), tr("In a fire")))), None)

    def _set(self, table, s) -> None:
        kind = rebar_check.layout_of(s)
        if not kind:
            return
        layout = s.set["layout"][kind]
        name = tr(FACES[layout["face"]] if kind == "Longitudinal"
                  else LAYOUTS.get(kind, "Bars"))
        if kind == "SlabStraight":
            name = tr("Top bars" if layout["top"] else "Bottom bars") + (
                f" · {layout['angle_deg']:.0f}°")
        now = (s.grade or "?", s.diameter)
        known = sorted({now} | {(g, d) for g, all_ in code.DIAMETERS.items()
                                if g != "CA-25" for d in all_},
                       key=lambda b: (b[1], b[0]))
        many = every = "—"
        if s.set.get("faces"):
            many = " · ".join(str(f["count"]) for f in s.set["faces"])
        elif layout.get("count"):
            many = self.number(
                layout["count"], lambda v: self.apply(rebar_code.set_layout(
                    self.criteria, s, count=int(v))), 1, 200, "", 0,
                tr("How many"))
        if layout.get("spacing"):
            every = self.number(
                layout["spacing"] * 100, lambda v: self.apply(
                    rebar_code.set_layout(self.criteria, s, spacing=v / 100)),
                2.0, 100.0, " cm", 1, tr("Every"))
        splice = s.set.get("splice")
        self.line(
            table, name, self.choice(now, [(b, bar_text(*b)) for b in known],
                                     lambda b: self.apply(rebar_code.set_bar(
                                         self.criteria, s, *b)), tr("Bar")),
            many, every, self.number(
                s.set["cover"] * 100, lambda v: self.do(
                    "element_set", id=int(s.id), params={"cover": v / 100}),
                0.0, 30.0, " cm", 1, tr("Cover")),
            self.number(splice["lap"] * 100, lambda v: self.do(
                "element_set", id=int(s.id), params={"splice": {
                    **splice, "lap": v / 100}}), 5.0, 600.0, " cm", 0,
                tr("Lap")) if splice else "—",
            str(len(s.bars)), number_text(s.weight, 1) + " kg",
            self.small("delete", tr("Remove"), lambda: self.apply(
                rebar_code.remove(s))))
