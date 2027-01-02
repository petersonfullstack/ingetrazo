# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows that work the structure out and show what came of it: the
calculation, step by step and piece by piece, and the forces, the reactions
and the movements it left."""
from __future__ import annotations

import queue
import time

import numpy as np
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHeaderView,
                               QLabel, QProgressBar, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from core import (calc_answer, calc_columns, calc_criteria, calc_design,
                  calc_model, calc_quake, calc_run, calc_sway)
from core.calc_answer import MY, MZ, N, VY, VZ, Answer
from core.calc_checks import FAIL, PASS
from core.calc_model import STOPS
from core.calc_run import answer_of
from core.calc_store import SetResultsCommand
from core.calc_wind import PLAIN
from core.i18n import tr
from core.units import localized
from views import calc_diagram
from views.calc_diagram import WHATS, DiagramView, Shown
from views.calc_dialogs import number_text, opened
from views.load_dialogs import AMBER, GREEN, RED, ModelDialog

#: How a piece stands: its words, its colour, and whether it is hatched.
STANDS = {"wait": ("Waiting", "#c3c8cf", False),
          calc_run.READY: ("Forces ready", "#7d8794", False),
          PASS: ("It passes", GREEN, False), FAIL: ("Does not pass", RED,
                                                    False),
          calc_run.STALE: ("Out of date", AMBER, True)}
#: What the greatest of the forces are called in the list, and their units.
WORST = {"bottom": ("M+", "kNm"), "top": ("M−", "kNm"), "shear": ("V", "kN"),
         "axial": ("N", "kN"), "my": ("My", "kNm"), "mz": ("Mz", "kNm")}
KINDS = {"ultimate": "Ultimate", "rare": "Service, rare",
         "frequent": "Service, frequent", "quasi": "Service, almost permanent"}
#: What each row of a column or of a support has the most or the least of.
WHY = {"most": "Most N", "least": "Least N", "my": "My", "mz": "Mz"}
FEET = {"most": "Most Fz", "least": "Least Fz", "mx": "Mx", "my": "My"}


def plain(value: float, places: int = 1) -> str:
    """A number that is never minus zero."""
    text = f"{value:.{places}f}"
    return localized(text if float(text) else f"{0:.{places}f}")


def worst_text(row: dict) -> str:
    """The greatest forces of a piece in a line."""
    parts = []
    for key, (value, whose) in row["worst"].items():
        name, unit = WORST[key]
        value = max(-value, 0.0) if key == "top" else value
        if row["kind"] == "slabs":
            unit += "/m"
        parts.append(f"{name} {localized(f'{value:.1f}')} {unit}")
    whose = {w for _v, w in row["worst"].values()}
    return " · ".join(parts) + (f" · {whose.pop()}" if len(whose) == 1
                                else "")


def swatch(color: str, hatched: bool = False) -> QIcon:
    made = QPixmap(14, 14)
    made.fill(Qt.transparent)
    p = QPainter(made)
    p.setPen(QColor(color))
    p.setBrush(QBrush(QColor(color), Qt.BDiagPattern if hatched
                      else Qt.SolidPattern))
    p.drawRect(1, 1, 11, 11)
    p.end()
    return QIcon(made)


def judged(s, w: dict | None) -> list[tuple]:
    """What is to be known of how the whole stands: text and colour, the worst
    first."""
    if w is None:
        return [(tr("Worked out by an earlier version: calculate again."),
                 AMBER)]
    out = []
    if not any(c.nature == "wind" for c in s.cases):
        out.append((tr("No wind in it: say it in Calculation › Wind and "
                       "Stability."), AMBER))
    if w["period"] and w["period_about"]:
        late = w["period"] > calc_sway.SLOW
        text = tr("It swings in {u} s by its height (NBR 6123, Table 31), in "
                  "{t} s by the frame alone.", t=number_text(w["period"], 2),
                  u=number_text(w["period_about"], 2))
        if late:
            text += " " + tr("Over 1 s the gusts count (section 9): with few "
                             "walls to stiffen it, look at it apart.")
        out.append((text, AMBER if late else GREEN))
    few = w["storeys"] < calc_sway.STOREYS
    worst = [r["gz"] or 99 for r in w["cases"].values()
             if few or r["storeys"] >= calc_sway.STOREYS]
    hows = {r["how"] for r in w["cases"].values()}
    done = tr("worked out with P-Δ.")
    if worst and w["kind"] == "concrete" and not few:
        most = max(worst)
        text = tr("nodes held fixed.") if most <= calc_sway.FIXED else tr(
            "nodes that move.") if most <= calc_sway.MOST else tr(
                "nodes that move, over 1.30: better to stiffen it.")
        if "gz" in hows:
            text += " " + tr("Pushed sideways by 0.95·γz (15.7.2)") + "."
        if "pdelta" in hows:
            text += " " + done[0].upper() + done[1:]
        out.append((tr("γz up to {z}: ", z="∞" if most >= 99 else number_text(
            most, 3)) + text, GREEN if most <= calc_sway.FIXED else AMBER
            if most <= calc_sway.MOST else RED))
    elif worst and w["kind"] == "concrete":
        over = [r for r in w["cases"].values() if r["alpha"]
                > r["alpha_limit"]]
        out.append((tr("Under four storeys it goes by α: ") + (tr(
            "over its limit, ") if over else tr("nodes held fixed") + (
                ", " if "pdelta" in hows else ".")) + (
                    done if "pdelta" in hows else ""),
            AMBER if over else GREEN))
    elif worst:
        out.append((calc_sway.words("steel"), AMBER))
    if w.get("steel"):
        out.append((calc_sway.of_steel(w["steel"]), GREEN if w["steel"][
            "class"] == "small" else AMBER if w["steel"]["class"]
            == "medium" else RED))
    if any(r.get("few") for r in w["cases"].values()):
        text = tr("P-Δ took what cracks as softer by NBR 6118, 15.7.3, "
                  "which is of four storeys up: stiffen it, or look at "
                  "its forces sideways apart.")
        if w.get("light"):
            text += " " + tr(
                "In {names} NSd is under 0.1·Ac·fcd, where the code asks "
                "for it to be looked at column by column.",
                names=", ".join(w["light"][:6]) + (
                    "…" if len(w["light"]) > 6 else ""))
        out.append((text, RED))
    whole, between = w["limits"]
    bad = [r for r in w["drift"] if between and r["between"] > r["high"]
           / between or r["whole"] > w["high"] / whole]
    if w["drift"]:
        out.append((tr("It drifts more than it may in {n} places.",
                       n=len(bad)), RED) if bad else (tr(
                           "It drifts less than H/{a}{more}.", a=whole,
                           more=tr(" and Hi/{b}", b=between) if between
                           else ""), GREEN))
    order = {RED: 0, AMBER: 1, GREEN: 2}
    return sorted(out, key=lambda r: order[r[1]])


# ---- the calculation -------------------------------------------------------------------------

class CalculateDialog(ModelDialog):
    """Each step with how far it is, each piece as it is done."""

    def __init__(self, window) -> None:
        self.run: calc_run.Run | None = None
        #: How far each step is, 0 to 1; None while it has not begun.
        self._part: dict = {}
        self._rows: list = []
        self._said = ("", "")
        self._began = 0.0
        self._took = 0.0
        self._results = None
        self._bars: dict = {}
        self._table = self._clock = self._head = None
        #: Of the document it is of, which may not be the one in front when
        #: it ends.
        self._history = window.viewport.history
        super().__init__(window, tr("Calculate"), (1240, 800))
        self._poll = QTimer(self)
        self._poll.setInterval(60)
        self._poll.timeout.connect(self._hear)
        self.finished.connect(self._leave)

    # ---- what there is --------------------------------------------------------------------
    def read(self) -> None:
        if self.run is not None:          # what it is of stays till it ends
            return
        super().read()
        kept = self._scene.calc_results
        self.state = calc_run.state(self._scene, self.structure)
        self._changed, self._worth = set(), {}
        if kept is not None and self.structure is not None:
            _s, answer, late = answer_of(self._scene)
            self._rows = kept.summary["pieces"] if late or answer is None \
                else calc_run.rows(self.structure, kept, answer)
            self._part = dict.fromkeys(calc_run.STEPS, 1.0)
            if self.state == "stale":
                self._changed = calc_run.changed(self.structure, kept)
        else:
            self._rows, self._part = [], {}
        self._judge()
        self._tones()

    def _judge(self) -> None:
        """What the bars there are are worth, by piece: whether each passes
        and what rules it."""
        self._worth = {}
        whole = calc_design.read(self._scene) if self.run is None \
            and self.state == "current" else None
        if whole is None:
            return
        if whole.looking() is not None:
            QTimer.singleShot(400, self, self.later)
        for g in whole.groups:
            found = whole.known(g)
            for n in g.pieces if found else ():
                own = [c for c in found.checks.get(n, ())
                       if c.used is not None]
                if own:
                    worst = max(own, key=lambda c: c.used)
                    good = all(c.result != FAIL for c in found.checks[n])
                    self._worth[n] = (PASS if good else FAIL, tr(
                        "{used} %, {what}", used=round(worst.used * 100),
                        what=worst.title().lower()))

    def _leave(self) -> None:
        self._poll.stop()
        if self.run is not None:
            self.run.stop()
            self.run = None
            if self.link is not None:
                self.link.working = None
        self._scene.calc_shown = None
        for view in self._window.shown_viewports():
            view.update()

    def _tones(self) -> None:
        """The colour of each piece, in the plan and over the model."""
        how = calc_run.READY if self.run or self.state == "current" \
            else calc_run.STALE
        done = {n for r in self._rows for n in r["pieces"]}
        self._tone = {}
        s = self.structure
        if s is None or not (self._rows or self.run):
            self._scene.calc_shown = None
            return
        for b in s.bars.values():
            key = how if b.piece in done else "wait"
            key = self._worth.get(b.piece, (key,))[0]
            self._tone[b.piece] = STANDS[key][1:]
        for p in s.panels:
            key = how if p.piece in done else "wait"
            self._tone[p.piece] = STANDS[key][1:]
        by: dict = {}
        for b in s.bars.values():
            if b.kind != "rib":
                by.setdefault(self._tone[b.piece][0], []).append(
                    (s.nodes[b.i], s.nodes[b.j]))
        self._scene.calc_shown = Shown([
            (np.array(rows, float), ink, 3.0) for ink, rows in by.items()])
        for view in self._window.shown_viewports():
            view.update()

    # ---- the window ---------------------------------------------------------------------------
    def fill(self, box) -> None:
        self._table = self._clock = self._head = None
        if not self.ready(box):
            return
        stops = [p for p in self.structure.problems if p.weight == STOPS]
        going = self.run is not None
        self._head, self._clock = QLabel(), QLabel()
        self._head.setWordWrap(True)
        go = self.button(tr("Cancel") if going else tr("Calculate"),
                         self._cancel if going else self.begin, tr(
                             "What was worked out before stays") if going
                         else "", going or not stops)
        go.setObjectName("" if going else "main")
        forces = self.button(tr("Forces and Diagrams"), self._open, tr(
            "The diagrams, the reactions and the movements"),
            self._scene.calc_results is not None and not going)
        box.addWidget(self.row(go, forces, self._clock, None, tr(
            "How the work goes up"), self.choice(
                self.criteria["built"], [(k, tr(v)) for k, v in
                                         calc_criteria.BUILT.items()],
                self._built, tr("How the work goes up"))))
        box.addWidget(self._head)
        left = QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        self._steps(side)
        self._pieces(side)
        self.halves(box, left, self._right(), (600, 620))
        self._show_head(stops)
        self._show_steps()

    def _right(self) -> QWidget:
        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(6, 0, 0, 0)
        side.addWidget(self.row(tr("Storey"), self.storey_choice(), None, *(
            w for key, (words, ink, late) in STANDS.items()
            for w in self._key(words, ink, late))))
        plan = self.plan()
        plan.tones = self._tone
        side.addWidget(plan, 1)
        return right

    @staticmethod
    def _key(words, ink, late) -> list:
        mark = QLabel()
        mark.setPixmap(swatch(ink, late).pixmap(QSize(14, 14)))
        return [mark, tr(words)]

    def _built(self, how: str) -> None:
        from core.calc_criteria import changed, keep
        if self.run is not None:
            self.wrong.setText(tr("Cancel the calculation first"))
            self.later()
            return
        self.try_to(lambda: keep(self._scene, changed(
            self.criteria, built=how)[0]))

    def _steps(self, box) -> None:
        self._bars = {}
        for key, words in calc_run.STEPS.items():
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setFixedSize(190, 7)
            bar.setAccessibleName(tr(words))
            told = QLabel()
            told.setMinimumWidth(210)
            self._bars[key] = (bar, told)
            row = self.row(QLabel(tr(words)), None, told, bar)
            row.setFixedHeight(22)
            box.addWidget(row)

    def _pieces(self, box) -> None:
        table = QTableWidget(0, 4)
        table.setHorizontalHeaderLabels([tr("Piece"), tr("Storey"), tr(
            "Greatest forces"), tr("How it stands")])
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(24)
        table.setShowGrid(False)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        head = table.horizontalHeader()
        for c in range(4):
            head.setSectionResizeMode(c, QHeaderView.Stretch if c == 2
                                      else QHeaderView.ResizeToContents)
        self._table = table
        self._names = {st.key: st.name for st in self.structure.storeys}
        for r in self._rows:
            self._add(r)
        table.cellClicked.connect(self._clicked)
        table.cellDoubleClicked.connect(lambda r, _c: self._open(
            self._rows[r]))
        box.addWidget(table, 1)
        self.hint(box, tr("Two clicks on a piece open its diagrams, also "
                          "while the others are worked out."))

    def _add(self, row: dict) -> None:
        table = self._table
        k = table.rowCount()
        table.insertRow(k)
        late = self.run is None and self.state == "stale"
        words, ink, hatched = STANDS[calc_run.STALE if late
                                     else calc_run.READY]
        words = tr("It changed") if late and set(row["pieces"]) & \
            self._changed else tr(words)
        short = words if late else tr("no bars yet") if row["kind"] \
            != "slabs" else tr("Not verified")
        said = self._worth.get(row["pieces"][0])
        if said is not None:
            short, ink = said[1], STANDS[said[0]][1]
            words = f"{tr(STANDS[said[0]][0])}: {short}"
        for c, text in enumerate((row["name"], self._names.get(
                row["storey"], "—"), worst_text(row), short)):
            item = QTableWidgetItem(text)
            item.setToolTip(words if c == 3 else text)
            if c == 3:
                item.setIcon(swatch(ink, hatched))
            table.setItem(k, c, item)

    def _clicked(self, r: int, _c: int) -> None:
        row = self._rows[r]
        if row["storey"] in self._names:
            self._storey = row["storey"]
        self.picked = row["pieces"][0]
        self.show_piece(self.picked)
        plan = self._plan
        plan.show_storey(self.structure, self._storey)
        plan.chosen = {self.picked}
        plan.update()

    def pick(self, piece: int) -> None:
        """A piece clicked in the plan: its row, and itself in the model."""
        self.picked = piece
        self.show_piece(piece)
        self._plan.chosen = {piece}
        self._plan.update()
        for k, r in enumerate(self._rows):
            if piece in r["pieces"]:
                self._table.selectRow(k)
                self._table.scrollToItem(self._table.item(k, 0))
                break

    def _open(self, row: dict | None = None) -> None:
        if self._scene.calc_results is None and self._results is None:
            return
        dialog = opened(self._window, ResultsDialog)
        if row is not None:
            dialog.go(row)

    # ---- how far it is -----------------------------------------------------------------------
    def _show_head(self, stops) -> None:
        text, ink = self._said
        if not text:
            kept = self._scene.calc_results
            if stops:
                text, ink = tr("{n} things keep it from being calculated: "
                               "Calculation › Check the Structure.",
                               n=len(stops)), RED
            elif self.run is not None:
                text, ink = tr("Calculating…"), ""
            elif kept is None:
                text, ink = tr("Not calculated yet. The beams, columns and "
                               "slabs are worked out; the foundations come "
                               "with their own step."), ""
            elif self.state == "stale" and not self._changed:
                text, ink = tr("Out of date: how it is worked out changed, or "
                               "a piece was taken away. Calculate again."), \
                    AMBER
            elif self.state == "stale":
                text, ink = tr(
                    "Out of date: {n} pieces changed since {when}, and the "
                    "forces of all of them with it. Calculate again.",
                    n=len(self._changed), when=_when(kept)), AMBER
            else:
                weighs = {c.id for c in self.structure.cases
                          if c.nature in ("dead", "use")}
                put, back = (sum(v[k] for i, v in kept.summary[
                    "sums"].items() if i in weighs) for k in (0, 1))
                text, ink = tr(
                    "Up to date, worked out in {when}: {put} kN of weights, "
                    "{back} kN at the supports. The bars come next: Calculation "
                    "› Design the Structure.", when=_when(kept),
                    put=number_text(put, 1), back=number_text(back, 1)), GREEN
                bad = [t for t, i in judged(self.structure, kept.summary.get(
                    "sway")) if i != GREEN]
                text = " ".join([text, *kept.summary["notes"], *bad])
                ink = AMBER if bad else ink
        self._head.setText(f"<b>{text}</b>")
        self._head.setStyleSheet(f"color: {ink}" if ink else "")
        self._show_clock()

    def _show_clock(self) -> None:
        if self._clock is None:
            return
        took = time.monotonic() - self._began if self.run else self._took
        self._clock.setText(tr("{n} s", n=localized(f"{took:.1f}"))
                            if took else "")

    def _show_steps(self) -> None:
        s = self.structure
        kinds = {"beams": ("beams", len(s.lines)), "columns": (
            "columns", len(s.stacks)), "slabs": ("slabs", len(s.panels))}
        stops = sum(p.weight == STOPS for p in s.problems)
        told = {
            "read": tr("{a} storeys, {b} beams, {c} columns, {d} panels",
                       a=sum(not st.alone for st in s.storeys),
                       b=len(s.lines), c=len(s.stacks), d=len(s.panels)),
            "check": tr("{n} to put right", n=stops) if stops
            else tr("nothing in the way"),
            "loads": tr("{n} kN in {m} cases", n=number_text(sum(sum(
                r[k] for k in calc_model.TABLE) for r in s.table), 0),
                m=len(s.cases))}
        for key, (bar, label) in self._bars.items():
            part = self._part.get(key)
            bar.setValue(round(100 * (part or 0.0)))
            if part is None:
                label.setText("")
            elif key in told:
                label.setText(told[key])
            elif key in kinds:
                n = kinds[key][1]
                label.setText(tr("{k} of {n}", k=round(part * n), n=n))
            else:
                label.setText(tr("done") if part >= 1 else
                              f"{round(part * 100)} %")

    # ---- going ----------------------------------------------------------------------------------
    def begin(self) -> None:
        if self.run is not None:
            return
        self._said = ("", "")
        self._began, self._took = time.monotonic(), 0.0
        self.read()                       # as it is at this moment
        s = self.structure
        if s is None or any(p.weight == STOPS for p in s.problems):
            self.later()
            return
        self._rows, self._results = [], None
        self._part = dict.fromkeys(("read", "check", "loads"), 1.0)
        self.run = calc_run.Run(s)
        self._tones()
        self.refresh()
        self.run.start()
        self._poll.start()

    def _cancel(self) -> None:
        if self.run is not None:
            self.run.stop()

    def _hear(self) -> None:
        run, news = self.run, False
        if run is None:
            return
        if self.link is None:             # its document was closed
            self.close()
            return
        until = time.monotonic() + .03    # the window answers meanwhile
        while time.monotonic() < until:
            try:
                what, *more = run.events.get_nowait()
            except queue.Empty:
                break
            if what == "step":
                self._part[more[0]] = more[1]
            elif what == "answer":
                self._results = more[0]
                self.link.working = (more[0], run.s)
            elif what == "piece":
                self._rows.append(more[0])
                if self._table is not None:
                    self._add(more[0])
                news = True
            else:
                self._end(what, *more)
                return
        self._show_steps()
        self._show_clock()
        if news:
            self._tones()
            self._table.scrollToBottom()
            self._plan.tones = self._tone
            self._plan.update()

    def _end(self, what: str, *more) -> None:
        run, self.run = self.run, None
        self._poll.stop()
        self._took = time.monotonic() - self._began
        self._results = self.link.working = None
        if what == "done":
            self.link.worked = (more[0].mark, run.s)
            first = self._scene.calc_results is None
            if self._history.execute(SetResultsCommand(more[0])):
                if first:
                    self._by_piece()
                self._window.viewport.notify_scene_changed()
            else:
                self._said = (self._history.last_error or "", RED)
        elif what == "stopped":
            self._said = (tr("Cancelled: what was worked out before stays."),
                          AMBER)
        else:
            text, pieces = more
            self._said = (text, RED)
            if pieces:
                self.picked = pieces[0]
                self.show_piece(pieces[0])
        self.later()

    def _by_piece(self) -> None:
        """A structure is seen from then on by the colours of its pieces, as
        on its sheets, if nobody chose another look."""
        from core.style import BUILTIN_STYLES
        now = getattr(self._scene, "display_style", None)
        if getattr(now, "name", "") == "Default":
            self._window._apply_display_style(next(
                s for s in BUILTIN_STYLES if s.color_by_kind and not s.bars))


def _when(results) -> str:
    day, _, hour = results.summary["when"].partition(" ")
    year, month, date = day.split("-")
    return f"{date}/{month}/{year} {hour}"


# ---- what came of it ---------------------------------------------------------------------------

class ResultsDialog(ModelDialog):
    """The forces of each piece, the reactions and the movements; of a
    calculation still going, once they can be read."""

    lazy = True

    def __init__(self, window) -> None:
        self._line = self._stack = ""
        self._what = {"beams": "moment", "columns": "axial"}
        #: What is shown: ``env:kind``, ``combo:kind:id`` or ``case:id``.
        self._which = "env:ultimate"
        self._over = True
        #: A second diagram of a beam, which signs are drawn, and how high a
        #: unit of each force is over the model, m (none: the greatest 1 m).
        self._also = ""
        self._signs = {"-", "+"}
        self._metre: dict = {}
        #: Of the deformed structure: under what, how many times, and of which
        #: storey.
        self._bent, self._times, self._part = "case:own", 0.0, ""
        self.answer: Answer | None = None
        super().__init__(window, tr("Forces and Diagrams"), (1280, 820), [
            (tr("Beams"), "beams"), (tr("Structural columns"), "columns"),
            (tr("Slabs"), "slabs"), (tr("Reactions"), "supports"),
            (tr("Movements"), "movements"), (tr("Deformed"), "deformed"),
            (tr("Stability"), "stability")])
        self.finished.connect(self._leave)
        self.tabs.currentChanged.connect(lambda _k: self._draw_over())

    def read(self) -> None:
        self.criteria = calc_criteria.of(self._scene)
        s, self.answer, self.late = answer_of(self._scene)
        self.structure = s
        if s is None:
            return
        if self._storey not in {st.key for st in s.storeys}:
            self._storey = next((st.key for st in s.storeys if any(
                ln.storey == st.key for ln in s.lines)), s.storeys[0].key)
        here = [ln.name for ln in s.lines if ln.storey == self._storey]
        if self._line not in here:
            self._line = here[0] if here else ""
        if self._stack not in {k.name for k in s.stacks}:
            self._stack = s.stacks[0].name if s.stacks else ""

    def _leave(self) -> None:
        self._scene.calc_shown = None
        for view in self._window.shown_viewports():
            view.update()

    def go(self, row: dict) -> None:
        """To a piece of the list of the calculation."""
        page = {"beams": 0, "columns": 1, "slabs": 2}[row["kind"]]
        if any(st.key == row["storey"] for st in getattr(
                self.structure, "storeys", ())):
            self._storey = row["storey"]
        if page == 0:
            self._line = row["name"]
        elif page == 1:
            self._stack = row["name"]
        self.picked = row["pieces"][0]
        self.tabs.setCurrentIndex(page)
        self.refresh()

    def _now(self) -> tuple | None:
        """What is selected in the model changes nothing here."""
        now = super()._now()
        return now and (*now[:2], *now[3:])

    def refresh(self) -> None:
        super().refresh()
        self._draw_over()

    # ---- what every page has ------------------------------------------------------------------
    def there(self, box) -> bool:
        if self.answer is None:
            self.hint(box, tr("Out of date, and the structure it was worked "
                              "out for is no longer here: calculate again.")
                      if self._scene.calc_results is not None
                      else tr("Nothing was calculated yet."))
            box.addWidget(self.row(self._calculate(), None))
            box.addStretch(1)
            return False
        if self.late:
            label = QLabel("<b>" + tr(
                "Out of date: the structure changed since. These are the "
                "forces of what it was; calculate again.") + "</b>")
            label.setStyleSheet(f"color: {AMBER}")
            box.addWidget(self.row(label, None, self._calculate()))
        return True

    def _calculate(self) -> QWidget:
        return self.button(tr("Calculate"), lambda: opened(self._window,
                                                           CalculateDialog))

    def storey_choice(self) -> QWidget:
        s = self.structure
        rows = [st for st in reversed(s.storeys) if any(
            ln.storey == st.key for ln in s.lines) or any(
                p.storey == st.key for p in s.panels)]
        return self.choice(self._storey, [
            (st.key, st.name if st.alone else
             f"{st.name} · {number_text(st.z, 2)} m") for st in rows],
            self._to_storey, tr("Storey"))

    def _set(self, name: str, value) -> None:
        setattr(self, name, value)
        self.later()

    def _whats(self, page: str, names) -> QComboBox:
        def take(what) -> None:
            self._what[page] = what
            self.later()
        return self.choice(self._what[page], [
            (k, tr(WHATS[k][0])) for k in names], take, tr("What is drawn"))

    def _whiches(self, steel: bool, column: bool = False) -> QComboBox:
        """The envelopes, the cases one by one and the combinations."""
        rows = [(f"env:{k}", f"{tr('Envelope')} · {tr(v)}")
                for k, v in KINDS.items()]
        rows += [(f"case:{i}", f"{tr('Case')} · "
                  f"{self.answer.summary['names'].get(i, i)}")
                 for i in self.answer.order if not i.startswith(PLAIN)]
        cases = self.structure.cases
        for kind in KINDS:
            found, _f = self.answer.combos(kind, steel, column)
            rows += [(f"combo:{kind}:{c.id}", f"{c.id} · {c.text(cases)}")
                     for c in found]
        if self._which not in {k for k, _t in rows}:
            self._which = "env:ultimate"
        combo = self.choice(self._which, rows, lambda v: self._set(
            "_which", v), tr("Under what"))
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(34)
        combo.view().setMinimumWidth(560)
        return combo

    def _curves(self, of, what: str) -> tuple:
        """What is drawn of a line: the curves and whose each place is."""
        col = WHATS[what][1]
        how, _, rest = self._which.partition(":")
        if how != "env":
            return [self.answer.summed(of, self._which)[:, col]], ()
        low, high, i, j = self.answer.envelope(of, col, rest)
        found, _f = self.answer.combos(rest, of.steel, of.column)
        return [low, high], [[found[k].id for k in i],
                             [found[k].id for k in j]]

    def _kind(self) -> str:
        """The kind of combinations the tables are of."""
        how, _, rest = self._which.partition(":")
        return rest.partition(":")[0] if how != "case" else "ultimate"

    def _drawn(self, box, page: str) -> None:
        """How the diagrams are drawn: their signs, and over the model."""
        cells = []
        if page == "beams":
            def sign(k, on) -> None:
                now = (self._signs | {k}) if on else (self._signs - {k})
                self._set("_signs", now or {"-", "+"} - {k})
            cells = [self.check(k in self._signs, lambda on, k=k: sign(k, on),
                                tr(words)) for k, words in (
                                    ("-", "Negative"), ("+", "Positive"))]
        for what in filter(None, (self._what[page], self._also
                                  if page == "beams" else "")):
            unit = WHATS[what][2]

            def size(v, what=what) -> None:
                self._metre[what] = v
                self.later()
            cells += [f"{tr(WHATS[what][0])}: 1 {unit} =", self.number(
                self._metre.get(what, 0.0), size, 0.0, 10.0, " m", 3, tr(
                    "Scale of {what}", what=tr(WHATS[what][0])), tr("fitted"))]
        box.addWidget(self.row(*cells, None, self._over_choice()))

    def _over_choice(self) -> QWidget:
        return self.check(self._over, lambda on: self._set("_over", on),
                          tr("Draw it on the model"))

    def _draw_over(self) -> None:
        """The diagram of the storey over the model."""
        shown, page = None, self._pages[self.tabs.currentIndex()][1]
        if self.answer is not None and page == "deformed":
            shown = calc_diagram.deformed(
                self.structure, self.answer, self._bent, self._times,
                self._part)[0]
        elif self.answer is not None and self._over and page in self._what:
            how, _, rest = self._which.partition(":")
            beams = page == "beams"
            shown = calc_diagram.Shown()
            for what in filter(None, (self._what[page], self._also
                                      if beams else "")):
                one = calc_diagram.over_model(
                    self.structure, self.answer, self._storey, what,
                    None if how == "env" else self._which,
                    rest if how == "env" else "ultimate", not beams,
                    self._metre.get(what, 0.0),
                    self._signs if beams else ("-", "+"))
                shown.lines += one.lines
                shown.words += one.words
        self._scene.calc_shown = shown
        for view in self._window.shown_viewports():
            view.update()

    def _diagram(self, of, what, upright=False) -> DiagramView:
        view = DiagramView()
        curves, whose = self._curves(of, what)
        if not upright:
            curves = calc_diagram.one_sign(curves, self._signs)
        view.show_line(of, what, curves, whose, upright)
        return view

    def pick(self, piece: int) -> None:
        s = self.structure
        self.picked = piece
        for ln in s.lines:
            if piece in ln.pieces:
                self._line = ln.name
                self.tabs.setCurrentIndex(0)
        for stack in s.stacks:
            if piece in stack.pieces:
                self._stack = stack.name
                self.tabs.setCurrentIndex(1)
        if any(p.piece == piece for p in s.panels):
            self.tabs.setCurrentIndex(2)
        self.show_piece(piece)
        self.later()

    # ---- beams --------------------------------------------------------------------------------------
    def beams(self, box) -> None:
        if not self.there(box):
            return
        s, a = self.structure, self.answer
        here = [ln for ln in s.lines if ln.storey == self._storey]
        line = next((ln for ln in here if ln.name == self._line), None)
        if line is None:
            box.addWidget(self.row(tr("Storey"), self.storey_choice(), None))
            self.hint(box, tr("No beams in this storey."))
            box.addStretch(1)
            return
        of = a.line(line)
        names = [ln.name for ln in here]
        k = names.index(line.name)

        def step(by) -> None:
            self._to_line(here[(k + by) % len(here)])
        box.addWidget(self.row(
            tr("Storey"), self.storey_choice(), tr("Beam"),
            self.small("arrow-left", tr("The beam before"), lambda: step(-1)),
            self.choice(line.name, [(n, n) for n in names], lambda n:
                        self._to_line(here[names.index(n)]), tr("Beam")),
            self.small("chevron-right", tr("The next beam"),
                       lambda: step(1)),
            self._whats("beams", calc_diagram.BEAM), tr("with"),
            self.choice(self._also, [("", "—"), *(
                (k, tr(WHATS[k][0])) for k in calc_diagram.BEAM
                if k != self._what["beams"])], lambda v: self._set(
                    "_also", v), tr("A second diagram")),
            self._whiches(of.steel), None))
        self._drawn(box, "beams")
        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(6, 0, 0, 0)
        side.addWidget(self._diagram(of, self._what["beams"]), 3)
        if self._also and self._also != self._what["beams"]:
            side.addWidget(self._diagram(of, self._also), 3)
        kind = self._kind()
        table = self.grid(side, [tr("Span"), tr("Cross section"), tr(
            "M− at the start"), "M+", tr("M− at the end"), "V", "T", tr(
                "Goes down")], (0,))
        for n, r in enumerate(a.spans(of, kind)):
            bar = s.bars[of.bar[abs(of.x - (r["from"] + r["to"]) / 2
                                    ).argmin()]]
            size = f"{localized(f'{r["to"] - r["from"]:.2f}')} m"
            if not r["both"]:
                size += " · " + tr("cantilever")
            self.line(
                table, f"{n + 1} · {size}", " x ".join(number_text(
                    v * 100, 0) for v in bar.section.size),
                *(self._peak(r["top"][0], "kNm"), self._peak(
                    r["bottom"], "kNm"), self._peak(r["top"][1], "kNm"),
                  self._peak(r["shear"], "kN"),
                  self._peak(r["torsion"], "kNm")),
                self._peak(a.sag(of, of.within(r["from"], r["to"]), r[
                    "both"], "rare"), "mm", 1000))
        self.hint(side, tr(
            "{kind}, kNm and kN, with the combination of each. Going down: "
            "elastic, rare combination, without cracking or creep, which come "
            "with the design of the beam.", kind=tr(KINDS[kind])))
        self.halves(box, self.plan(), right, (380, 860))

    @staticmethod
    def _peak(p, unit: str, k: float = 1.0) -> str:
        if p is None:
            return "—"
        return f"{plain(p.value * k)} {unit} · {p.combination}"

    def _to_line(self, line) -> None:
        self._line, self.picked = line.name, line.pieces[0]
        self.show_piece(self.picked)
        self.later()

    # ---- columns ------------------------------------------------------------------------------------
    def columns(self, box) -> None:
        if not self.there(box):
            return
        s, a = self.structure, self.answer
        names = [k.name for k in s.stacks if a.lifts(k)]
        stack = next((k for k in s.stacks if k.name == self._stack
                      and a.lifts(k)), None)
        if stack is None:
            self.hint(box, tr("No columns in the structure."))
            box.addStretch(1)
            return
        of = a.stack(stack)

        def to(name) -> None:
            self._stack = name
            self.picked = next(k for k in s.stacks
                               if k.name == name).pieces[0]
            self.show_piece(self.picked)
            self.later()

        def step(by) -> None:
            to(names[(names.index(stack.name) + by) % len(names)])
        box.addWidget(self.row(
            tr("Storey"), self.storey_choice(), tr("Column"),
            self.small("arrow-left", tr("The column before"),
                       lambda: step(-1)),
            self.choice(stack.name, [(n, n) for n in names], to, tr(
                "Column")), self.small("chevron-right", tr(
                    "The next column"), lambda: step(1)),
            self._whats("columns", calc_diagram.COLUMN),
            self._whiches(of.steel, True), None))
        self._drawn(box, "columns")
        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(6, 0, 0, 0)
        kind = self._kind()
        table = self.grid(side, [tr("Storey"), tr("Cross section"), tr(
            "Buckling length"), tr("At"), tr("For"), tr("Combination"), "N",
            "My", "Mz", "Vz", "Vy"], (4,))
        floors = {st.key: st.name for st in s.storeys}
        lengths = calc_columns.buckling(s, self._scene)
        for lift in reversed(a.lifts(stack)):
            bar = s.bars[lift.bar]
            one, other = lengths[lift.bar]
            for k, r in enumerate(a.worst(a.lift(lift), kind)):
                f = r["f"]
                self.line(
                    table, floors.get(lift.storey, "—") if not k else "",
                    " x ".join(number_text(v * 100, 0) for v in
                               bar.section.size) if not k else "",
                    f"{number_text(one.length, 2)} / "
                    f"{number_text(other.length, 2)} m" if not k else "",
                    tr("top") if r["end"] == "top" else tr("foot"),
                    ", ".join(tr(WHY[w]) for w in r["why"]),
                    r["combination"], *(f"{plain(f[c])} {u}" for c, u in (
                        (N, "kN"), (MY, "kNm"), (MZ, "kNm"), (VZ, "kN"),
                        (VY, "kN"))))
        side.setStretch(0, 1)
        self.hint(side, tr(
            "{kind}. N is negative in compression. My bends it across its "
            "depth, Mz across its width. Buckling lengths across the width "
            "and across the depth, NBR 6118, 15.6; the moments of the second "
            "order come with the design of the column.",
            kind=tr(KINDS[kind])))
        self.halves(box, self._diagram(of, self._what["columns"], True),
                    right, (270, 970))

    # ---- slabs -----------------------------------------------------------------------------------------
    def slabs(self, box) -> None:
        if not self.there(box):
            return
        s, a = self.structure, self.answer
        kind = self._kind()
        box.addWidget(self.row(
            tr("Storey"), self.storey_choice(), self.choice(
                f"env:{kind}", [(f"env:{k}", tr(v)) for k, v in
                                KINDS.items()], lambda v: self._set(
                                    "_which", v), tr("Under what")), None))
        left = QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        table = self.grid(side, [tr("Slab panel"), tr("Thickness"), tr(
            "M+ along x"), tr("M+ along y"), tr("M− along x"), tr(
                "M− along y"), "V", tr("Goes down")], (0,))
        for p in s.panels:
            if p.storey != self._storey:
                continue
            got = a.panel(p, kind)
            deep = self._peak(a.under(p, "rare"), "mm", 1000)
            thick = f"{number_text(p.slab.thickness * 100, 1)} cm"
            if p.angle is None:
                self.line(table, p.name, thick, *(self._peak(
                    got[side_, way][0], "kNm/m") for side_ in (
                        "bottom", "top") for way in "xy"),
                    self._peak(got["shear"], "kN/m"), deep)
                continue
            most = {k: f"{number_text(v[1], 1)} · {v[0].combination}"
                    for k, v in got.items()}
            self.line(table, f"{p.name} · {tr('joists')}", thick,
                      most.get("bottom", "—"), "—", most.get("top", "—"), "—",
                      most.get("shear", "—"), deep)
        self.hint(side, tr(
            "{kind}, on a metre of slab. Along x and y of each slab; of "
            "joists, along them. The moments at a column are of its axis. "
            "Going down: under what holds the slab, elastic, rare "
            "combination.", kind=tr(KINDS[kind])))
        self.halves(box, left, self.plan(), (840, 400))

    # ---- supports --------------------------------------------------------------------------------------
    def supports(self, box) -> None:
        if not self.there(box):
            return
        a = self.answer
        box.addWidget(self.row(self._whiches(False, True), None))
        how, _, rest = self._which.partition(":")
        names = {c.id: c for c in self.structure.cases}
        if how == "env":
            self._envelope(box, rest)
            return
        table = self.grid(box, [tr("Column"), "Fz (kN)", "Fx (kN)",
                                "Fy (kN)", "Mx (kNm)", "My (kNm)"], (0,))
        if how == "case":
            rows = [float(i == rest) for i in a.order]
        else:
            kind, _, name = rest.partition(":")
            one = next(k for k, c in enumerate(a.combos(kind, False, True)[0])
                       if c.id == name)
            # The same one, each column with the factors of its code.
            by = [a.combos(kind, steel, True)[1] for steel in (False, True)]
        whole = [0.0] * 3
        for foot in a.feet():
            f = (rows if how == "case" else by[foot["steel"]][one]) @ foot["f"]
            self.line(table, foot["name"], *(plain(f[k])
                                             for k in (2, 0, 1, 3, 4)))
            for k in range(3):
                whole[k] += f[k]
        self.line(table, tr("The whole"), *(plain(whole[k])
                                               for k in (2, 0, 1)), "", "")
        if how == "case":
            put, back = a.summary["sums"][rest]
            self.hint(box, tr(
                "{case}: {put} kN put on the structure, {back} kN at its "
                "supports.", case=names[rest].name if rest in names else rest,
                put=number_text(put, 1), back=number_text(back, 1)))
        self._less(box)

    def _less(self, box) -> None:
        if any(b.section.steel for b in self.structure.bars.values()
               if b.kind == "column"):
            self.hint(box, tr("Columns of steel with the factors of NBR "
                              "8800, the others with those of NBR 6118."))
        if any(c.less != 1 for c in self.structure.cases):
            self.hint(box, tr("With the use of many floors reduced (NBR 6120, "
                              "6.12)."))

    def _envelope(self, box, kind: str) -> None:
        a = self.answer
        table = self.grid(box, [tr("Column"), tr("For"), tr("Combination"),
                                "Fz (kN)", "Fx (kN)", "Fy (kN)", "Mx (kNm)",
                                "My (kNm)"], (1,))
        for foot in a.feet():
            seen: dict = {}
            for why, (whose, f) in a.foot(foot, kind).items():
                seen.setdefault(whose, ([], f))[0].append(tr(FEET[why]))
            for k, (whose, (whys, f)) in enumerate(seen.items()):
                self.line(table, "" if k else foot["name"], ", ".join(whys),
                          whose, *(plain(f[c]) for c in (2, 0, 1, 3, 4)))
        self.hint(box, tr(
            "{kind}: what each foundation takes, Fz down on it. The soil is "
            "checked with the service ones (NBR 6122). Mx and My turn about "
            "x and y of the project.", kind=tr(KINDS[kind])))
        self._less(box)

    # ---- movements ------------------------------------------------------------------------------------
    def movements(self, box) -> None:
        if not self.there(box):
            return
        s, a = self.structure, self.answer
        table = self.grid(box, [tr("Storey"), tr("Goes down, almost "
                                                 "permanent"), tr(
            "Goes down, rare"), tr("Where"), tr(
                "Columns go down, rare")], (0,))
        kept = {st.key: [a.storey_down(st, k) for k in ("quasi", "rare")]
                for st in s.storeys}
        for st in reversed(s.storeys):
            quasi, rare = kept[st.key]
            if quasi is None or rare is None:
                continue
            shorts = []
            for stack in s.stacks:
                for lift in a.lifts(stack):
                    if lift.storey == st.key:
                        of = a.lift(lift)
                        low = a.peaks(of, calc_answer.UX, "rare")[0]
                        shorts.append((-low.value, stack.name))
            most = max(shorts, default=None)
            self.line(table, st.name, f"{number_text(quasi[0] * 1000, 1)} mm "
                      f"· {quasi[2]}", f"{number_text(rare[0] * 1000, 1)} mm "
                      f"· {rare[2]}", self._where(s, st, rare[1]),
                      f"{number_text(most[0] * 1000, 2)} mm · {most[1]}"
                      if most else "—")
        self.hint(box, tr(
            "Elastic, of the whole section, without cracking or creep: the "
            "deflection that is held against the limits of the code comes "
            "with the design of each piece. Built floor by floor, a storey "
            "goes down from where it was laid level. How far it drifts is in "
            "the page of Stability."))

    def deformed(self, box) -> None:
        """The structure as it moves, over the model."""
        if not self.there(box):
            return
        s, a = self.structure, self.answer
        cases = s.cases
        rows = [(f"case:{i}", f"{tr('Case')} · {a.summary['names'].get(i, i)}")
                for i in a.order if not i.startswith(PLAIN)]
        for kind in KINDS:
            rows += [(f"combo:{kind}:{c.id}", f"{c.id} · {c.text(cases)}")
                     for c in a.combos(kind)[0]]
        if self._bent not in {k for k, _t in rows}:
            self._bent = rows[0][0]
        under = self.choice(self._bent, rows, lambda v: self._set(
            "_bent", v), tr("Under what"))
        under.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        under.setMinimumContentsLength(34)
        under.view().setMinimumWidth(560)
        _shown, times, moved = calc_diagram.deformed(
            s, a, self._bent, self._times, self._part)
        box.addWidget(self.row(
            tr("Under what"), under, tr("Enlarged"), self.number(
                self._times, lambda v: self._set("_times", v), 0, 100000,
                " x", 0, tr("Enlarged"), f"{number_text(times, 0)} x"),
            tr("Storey"), self.choice(self._part, [("", tr("all of them")), *(
                (st.key, st.name) for st in reversed(s.storeys))],
                lambda v: self._set("_part", v), tr("Storey")), None))
        table = self.grid(box, [tr("Storey"), tr("Goes down, the most"), tr(
            "Goes aside, the most")], (0,))
        for st in reversed(s.storeys):
            if not self._part or st.key == self._part:
                down, aside = moved[st.key]
                self.line(table, st.name, f"{number_text(down * 1000, 1)} mm",
                          f"{number_text(aside * 1000, 1)} mm")
        self.hint(box, tr(
            "Drawn over the model: in grey where it was, in blue as it goes, "
            "enlarged. Elastic, without cracking or creep."))

    # ---- stability -----------------------------------------------------------------------------
    def stability(self, box) -> None:
        if not self.there(box):
            return
        s, w = self.structure, self.answer.summary.get("sway")
        for text, ink in judged(s, w):
            label = QLabel(f"<b>{text}</b>")
            label.setWordWrap(True)
            label.setStyleSheet(f"color: {ink}")
            box.addWidget(label)
        if not w or not w["cases"]:
            box.addStretch(1)
            return
        names = self.answer.summary["names"]
        table = self.grid(box, [tr("Case"), "α", "γz", tr(
            "Pushed over by"), tr("Its second order"), tr(
                "What was done")], (0, 5))
        for case, r in w["cases"].items():
            how = calc_sway.words(r["how"])
            if r.get("more"):
                how += f" · × {number_text(r['more'], 2)}"
            self.line(table, names.get(case, case),
                      f"{number_text(r['alpha'], 2)} / "
                      f"{number_text(r['alpha_limit'], 2)}",
                      "∞" if r["gz"] is None else number_text(r["gz"], 3),
                      number_text(r["first"], 0) + " kNm",
                      number_text(r["second"], 0) + " kNm", how)
        if w["drift"]:
            whole, between = w["limits"]
            rows = self.grid(box, [tr("Storey"), tr("Along"), tr(
                "From the one below"), tr("Its limit"), tr("From the foot"),
                tr("Its limit"), tr("Column")], (0,))
            floors = {st.key: st.name for st in s.storeys}
            last = {r["axis"]: r["z"] for r in w["drift"]}
            for r in w["drift"]:
                top = r["z"] == last[r["axis"]]
                cells = [floors.get(r["storey"], "—"), "XY"[r["axis"]]]
                limit = 1000 * r["high"] / between if between else None
                cells += [self._held(1000 * r["between"], limit), "—"
                          if limit is None else f"{number_text(limit, 1)} mm"]
                limit = 1000 * w["high"] / whole if top else None
                cells += [self._held(1000 * r["whole"], limit), "—"
                          if limit is None else f"{number_text(limit, 1)} mm"]
                self.line(rows, *cells, r["column"])
        if w.get("quake") and w["quake"]["rows"]:
            self._quake(box, w["quake"]["rows"])
        floors = [c for c in w["centres"] if c["mass"] and c["stiff"]]
        if floors:
            rows = self.grid(box, [tr("Storey"), tr("Middle of the mass"), tr(
                "Middle of the stiffness"), tr("Apart, x and y")], (0,))
            names = {p.key: p.name for p in s.plates}
            for c in reversed(floors):
                m, k = c["mass"], c["stiff"]
                self.line(rows, names.get(c["storey"], "—"), *(
                    " ; ".join(number_text(v, 2) for v in p) + " m"
                    for p in (m, k, (abs(m[0] - k[0]), abs(m[1] - k[1])))))
        self.hint(box, tr(
            "γz under the heaviest combination that goes with each case, with "
            "what cracks as in NBR 6118, 15.7.3; good from four storeys up, "
            "and under that by α (15.5); of buildings side by side, the "
            "worst. The drift is of the whole section, in the first order, "
            "under {part} % of the wind alone. The farther the mass is from the "
            "stiffness, the more the building twists.",
            part=number_text(100 * w["part"], 0)))

    def _quake(self, box, rows) -> None:
        """How far each storey goes in the earthquake (NBR 15421:2023)."""
        table = self.grid(box, [tr("Earthquake"), tr("Along"), "Δx", tr(
            "Its limit"), "θ", "θmax", "δmax/δ", ""], (0, 7))
        for r in rows:
            self.line(table, r["name"], "XY"[r["axis"]], self._held(
                1000 * r["between"], 1000 * r["limit"]),
                f"{number_text(1000 * r['limit'], 1)} mm", number_text(
                    r["theta"], 3), number_text(r["unstable"], 3),
                number_text(r["uneven"], 2), "; ".join(
                    tr(calc_quake.WRONG[w]) for w in r["bad"]) or tr("good"))

    @staticmethod
    def _held(value: float, limit: float | None) -> QLabel:
        label = QLabel(f"{number_text(value, 1)} mm")
        if limit is not None:
            label.setStyleSheet(f"color: {RED if value > limit else GREEN}")
        return label

    @staticmethod
    def _where(s, st, at) -> str:
        from shapely.geometry import Point
        found = next((p.name for p in s.panels if p.storey == st.key
                      and p.area.buffer(.01).contains(Point(at))), "")
        return " · ".join(filter(None, (found, " ; ".join(
            number_text(float(v), 2) for v in at) + " m")))

