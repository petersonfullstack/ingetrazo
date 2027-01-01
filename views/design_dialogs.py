# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows that give the pieces of the structure their bars: all of them,
one by one with how they stand; a line of beams with its bars, changed by hand
and held against the forces at once; the columns storey by storey; the bars the
whole work keeps to; and the report of a piece."""
from __future__ import annotations

import copy
import math
import queue
import threading
from dataclasses import replace

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QFileDialog, QHeaderView, QLabel, QMessageBox,
                               QProgressBar, QTableWidget, QTableWidgetItem,
                               QTextBrowser, QVBoxLayout, QWidget)

from core import (calc_adjust, calc_beam_bars, calc_beams, calc_criteria,
                  calc_design, calc_fire, calc_lifts, calc_memo, calc_report,
                  calc_run, calc_slab_bars, rebar_code)
from core import nbr6118 as code
from core.calc_beam_bars import Bars
from core.calc_checks import (FAIL, FORCE, PASS, RESULTS, UNVERIFIED,
                              code_of)
from core.calc_design import BARE, BY_HAND, Plan
from core.i18n import tr
from core.units import localized
from views.beam_view import (FORCES, HIGH, HOOPS, LOW, SIDES, BeamView,
                             InteractionView, SectionView)
from views.calc_dialogs import COLORS, bar_text, number_text, opened
from views.load_dialogs import AMBER, GREEN, RED, ModelDialog
from views.result_dialogs import CalculateDialog, swatch

#: The colour of a piece by how it stands, and whether it is hatched.
SPARE = "spare"
TONES = {PASS: (GREEN, False), FAIL: (RED, False), UNVERIFIED: (
    "#7d8794", False), FORCE: ("#c3c8cf", False), SPARE: ("#3d7fc4", False)}
CHOICES = {"best": "Recommended: steel and work", "plain": "Plainest: one size",
           "least": "The least kilograms"}


def percent(value: float) -> str:
    return f"{min(value, 9.99) * 100:.0f} %"


def fitted(table, wide=()) -> QTableWidget:
    """The columns as wide as their words, those ``wide`` sharing the
    rest."""
    head = table.horizontalHeader()
    for c in range(table.columnCount()):
        head.setSectionResizeMode(c, QHeaderView.Stretch if c in wide
                                  else QHeaderView.ResizeToContents)
    return table


def narrow(widget, wide: int = 62):
    widget.setFixedWidth(wide)
    return widget


def pick_bar(dialog, bars, now, send, name: str):
    """A choice among the bars of the work."""
    rows = [((s, d), bar_text(s, d)) for s, d in bars]
    if now not in [k for k, _t in rows]:
        rows.insert(0, (now, bar_text(*now)))
    return dialog.choice(now, rows, send, name)


def checks_table(dialog, box, checks) -> QTableWidget:
    """What was verified, the worst first."""
    order = list(RESULTS)
    rows = sorted(checks, key=lambda c: (order.index(c.result),
                                         -(c.used or 0)))
    table = dialog.grid(box, [tr("Result"), tr("Verified"), tr("Value"), tr(
        "Limit"), tr("Used"), code_of(checks), tr("Note")], (1, 6))
    table.verticalHeader().setDefaultSectionSize(25)
    table.setRowCount(len(rows))
    for k, c in enumerate(rows):
        clause = calc_memo.clause_text(c.clause) or tr(
            "of the program")
        for col, text in enumerate((
                tr(RESULTS[c.result]), c.title(), c.shown(c.value),
                c.limit_text(), "" if c.used is None else percent(c.used),
                clause, c.note or c.how)):
            item = QTableWidgetItem(text)
            item.setToolTip(text)
            if col == 0:
                item.setForeground(QColor(COLORS[c.result]))
            table.setItem(k, col, item)
    return fitted(table, (1, 6))


class Working(threading.Thread):
    """Something worked out beside the window, which hears of it."""

    def __init__(self, work, key=None) -> None:
        super().__init__(daemon=True)
        self.key, self._work, self.got = key, work, None
        #: What went wrong, when something did.
        self.wrong = ""

    def run(self) -> None:
        try:
            self.got = self._work()
        except Exception as why:          # noqa: BLE001 — told to the user
            import logging
            logging.getLogger(__name__).exception("the work stopped")
            self.wrong = f"{type(why).__name__}: {why}"

    def tell(self, window, then) -> None:
        """Start, and call ``then`` with what it found while the window is
        there."""
        self.start()

        def look() -> None:
            if self.is_alive():
                QTimer.singleShot(60, window, look)
            else:
                then(self.got)
        QTimer.singleShot(60, window, look)


class WholeDialog(ModelDialog):
    """A window over the beams and the columns with their forces: what there
    is to do first when they have none."""

    def read(self) -> None:
        super().read()
        self.whole = calc_design.read(self._scene) \
            if self.structure is not None else None

    def waiting(self) -> bool:
        """Whether the bars are still being held against the forces; the
        window is filled again when they are."""
        if self.whole is None or self.whole.looking() is None:
            return False
        QTimer.singleShot(200, self, self._known)
        return True

    def _known(self) -> None:
        if self.whole is not None and self.whole.looking() is None:
            self.later()
        elif self.whole is not None:
            QTimer.singleShot(200, self, self._known)

    def _now(self) -> tuple | None:
        now = super()._now()
        kept = self._scene.calc_results
        return now and (*now, kept and kept.mark)

    def there(self, box) -> bool:
        if not self.ready(box):
            return False
        if self.whole is None:
            self.hint(box, tr("Out of date: the structure changed since it "
                              "was calculated. Calculate again.")
                      if self._scene.calc_results is not None else tr(
                          "Nothing was calculated yet."))
            box.addWidget(self.row(self.button(tr("Calculate"), lambda: opened(
                self._window, CalculateDialog)), None))
            box.addStretch(1)
            return False
        return True

    def give(self, plan: Plan, by_hand: bool = False) -> bool:
        """The bars of ``plan`` in the model, as one step."""
        return self.apply(calc_design.put(self._scene, self.whole, plan,
                                          by_hand))

    def report(self, group) -> None:
        dialog = opened(self._window, MemoDialog)
        dialog.of(group.key)


# ---- all of them ---------------------------------------------------------------------------------

class DesignDialog(WholeDialog):
    """Every piece, with its bars and how it stands."""

    def __init__(self, window) -> None:
        self._work: calc_design.Arming | None = None
        self._done = self._of = 0
        self._said = ("", "")
        self._kinds = "all"
        self._table = self._head = self._bar = None
        self._rows: list = []
        self._busy = False
        super().__init__(window, tr("Design the Structure"), (1280, 800))
        self._poll = QTimer(self)
        self._poll.setInterval(80)
        self._poll.timeout.connect(self._hear)
        self.finished.connect(self._leave)

    def _leave(self) -> None:
        self._poll.stop()
        if self._work is not None:
            self._work.stop()
            self._work = None

    def read(self) -> None:
        super().read()
        self._tone = {}
        if self.whole is None:
            self._rows = []
            return
        self._busy = self.waiting()
        self._rows = [(g, found) for g in self.whole.groups
                      if (found := self.whole.known(g)) is not None]
        from views.adjust_dialog import goal
        aim = goal()
        for g, found in self._rows:
            more = calc_adjust.spare(found, aim) if g.kind in (
                "beams", "columns", "slabs", "steel") else ()
            for n in g.pieces:
                own = [c.result for c in found.checks.get(n, ())]
                bare = self.whole.made.get(n) == BARE
                key = FORCE if bare else FAIL if FAIL in own else PASS \
                    if _measured(found.checks.get(n, ())) else UNVERIFIED
                self._tone[n] = TONES[SPARE if key == PASS and n in more
                                      else key]

    def fill(self, box) -> None:
        self._table = self._head = self._bar = None
        if not self.there(box):
            return
        going = self._work is not None
        go = self.button(
            tr("Cancel") if going else tr("Design all"),
            self._cancel if going else lambda: self.begin(None),
            "" if going else tr("Gives every piece its bars, by the forces there "
                                "are; those made by hand stay"))
        go.setObjectName("" if going else "main")
        one = self._picked_group()
        box.addWidget(self.row(
            go, self.button(tr("Design this one"), lambda: self.begin(
                [one]), tr("Also when its bars were made by hand"),
                one is not None and one.of is not None and one.kind
                != "steel" and not going),
            self.button(tr("Design those shown"), lambda: self.begin([
                g for g, _f in self._shown() if g.kind != "steel"
                and g.of is not None], False), tr(
                    "Those of the list at the right; those made by hand "
                    "stay"), self._kinds not in ("all", "steel")
                and not going),
            self.button(tr("Its bars…"), lambda: self._open(one), tr(
                "The window of that kind of piece, with its bars"),
                one is not None and not going),
            self.button(tr("Report…"), lambda: self.report(one), "",
                        one is not None and not going),
            None, self.button(tr("Standard Bars…"), lambda: opened(
                self._window, StandardDialog), tr(
                    "The sizes the work keeps to"), not going),
            self.choice(self._kinds, [("all", tr("All the pieces")), (
                "beams", tr("Beams")), ("columns", tr("Structural columns")),
                ("slabs", tr("Slabs")), ("footings", tr("Foundations")), (
                    "walls", tr("Concrete walls")), ("stairs", tr("Stairs")),
                ("steel", tr("Steel structure")),
                (FAIL, tr("Those that do not pass")), ("moved", tr(
                    "Those whose forces changed"))], self._filter,
                tr("Show"))))
        self._head = QLabel()
        self._head.setWordWrap(True)
        box.addWidget(self._head)
        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(7)
        self._bar.setVisible(going)
        box.addWidget(self._bar)
        left = QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        self._list(side)
        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(6, 0, 0, 0)
        side.addWidget(self.row(tr("Storey"), self.storey_choice(), None, *(
            w for key, words in ((PASS, tr("It passes")), (SPARE, tr(
                "More than it needs")), (FAIL, tr("Does not pass")), (UNVERIFIED, tr("Not verified")), (
                    FORCE, tr("No bars"))) for w in self._key(key, words))))
        plan = self.plan()
        plan.tones = self._tone
        side.addWidget(plan, 1)
        self.halves(box, left, right, (760, 500))
        self._show_head()

    @staticmethod
    def _key(key, words) -> list:
        mark = QLabel()
        mark.setPixmap(swatch(*TONES[key]).pixmap(14, 14))
        return [mark, words]

    def _filter(self, kinds) -> None:
        self._kinds = kinds
        self.later()

    def _picked_group(self):
        return self.whole.of_piece(self.picked) if self.picked is not None \
            else None

    def _shown(self) -> list:
        return [(g, f) for g, f in self._rows if self._kinds in ("all", g.kind)
                or self._kinds == FAIL and f.result == FAIL
                or self._kinds == "moved" and self.whole.moved(g)]

    def _list(self, box) -> None:
        rows = self._shown()
        table = self._table = self.grid(box, [
            tr("Piece"), tr("Storey"), tr("Bars or profile"), tr("Used"), tr(
                "What rules"), tr("Result"), ""], (2, 4))
        table.verticalHeader().setDefaultSectionSize(25)
        table.setRowCount(len(rows))
        names = self.whole.storeys
        for k, (g, f) in enumerate(rows):
            worst = f.worst
            held = any(n in self.whole.locked for n in g.pieces)
            made = tr("locked") if held else tr("by hand") if any(
                self.whole.made.get(n) == BY_HAND for n in g.pieces) else ""
            if self._kinds == "moved" and self.whole.unknown(g):
                made = tr("its forces were not kept")
            result = f.result
            waits = sum(c.result == UNVERIFIED for c in f.all)
            text = tr(RESULTS[result])
            # Some piece of it was not held against the forces at all.
            whole = worst is not None and all(
                _measured(f.checks.get(n, ())) for n in g.pieces)
            if result == UNVERIFIED and whole:
                text = tr("It passes, {n} to verify", n=waits)
            ink = COLORS[PASS if result == UNVERIFIED and whole
                         else result]
            for c, words in enumerate((
                    g.name, names.get(g.storey, "") if g.kind in (
                        "beams", "steel") else "", self._words(g, f), percent(worst.used)
                    if worst else "", worst.title() if worst else g.why or (
                        f.all[0].note if f.all else ""), text, made)):
                item = QTableWidgetItem(words)
                item.setToolTip(words)
                if c in (3, 5):
                    item.setForeground(QColor(ink))
                table.setItem(k, c, item)
            if self.picked in g.pieces:
                table.selectRow(k)
        fitted(table, (2, 4))
        table.cellClicked.connect(lambda r, _c: self._clicked(rows[r][0]))
        table.cellDoubleClicked.connect(lambda r, _c: self._open(rows[r][0]))
        self.hint(box, tr("Two clicks on a piece open its bars."))

    def _words(self, g, f) -> str:
        if g.of is None:
            return ""
        if g.kind == "beams":
            if f.verdict is None:
                return tr("no bars yet")
            return calc_beam_bars.words(calc_beam_bars.read_back(
                g.of, self.whole.sets))
        if g.kind == "steel":
            return " → ".join(dict.fromkeys(
                p.profile.name if p.profile else "—" for p in g.of.parts))
        if g.kind == "slabs":
            own = {n: self.whole.sets.get(n, ()) for n in g.pieces}
            return calc_slab_bars.words(f.verdict, calc_slab_bars.read_back(
                g.of, own)[0])
        if g.kind != "columns":
            sizes = sorted({s.diameter for n in g.pieces
                            for s in self.whole.sets.get(n, ())})
            return "ø " + " · ".join(localized(f"{d * 1000:g}")
                                     for d in sizes) if sizes else tr(
                                         "no bars yet")
        parts = []
        for _lift, got, _c in f.lifts:
            text = tr("none") if got is None else \
                f"{len(got[0])} ø {localized(f'{_size(got[0]) * 1000:g}')}"
            if not parts or parts[-1] != text:
                parts.append(text)
        return " → ".join(parts)

    def _clicked(self, g) -> None:
        self.picked = g.pieces[0]
        if g.kind in ("beams", "slabs") or g.kind == "steel" \
                and g.storey in self.whole.storeys:
            self._storey = g.storey
        self.show_piece(self.picked)
        self.later()

    def _open(self, g) -> None:
        if g is None:
            return
        from views import slab_dialogs, steel_bar_dialogs
        if g.kind == "steel":
            opened(self._window, steel_bar_dialogs.SteelBarDialog).go(g.key)
        elif g.kind == "beams":
            opened(self._window, BeamDialog).go(g.key)
        elif g.kind == "columns":
            opened(self._window, ColumnsDialog).go(g.name)
        elif g.kind == "slabs" or getattr(g.of, "kind", "") == "raft" \
                and not g.why:
            opened(self._window, slab_dialogs.SlabsDialog).go(g.key)
        else:
            opened(self._window, slab_dialogs.PiecesDialog).go(g.key)

    # ---- how it goes ---------------------------------------------------------------------------
    def _show_head(self) -> None:
        text, ink = self._said
        if self._work is not None:
            text, ink = tr("{k} of {n}…", k=self._done, n=self._of), ""
        elif self._busy:
            text, ink = tr("Verifying the bars there are…"), ""
        elif not text:
            bad = sum(f.result == FAIL for _g, f in self._rows)
            bare = sum(any(self.whole.made.get(n) == BARE for n in g.pieces)
                       for g, _f in self._rows)
            loose = sum(not all(_measured(f.checks.get(n, ()))
                                for n in g.pieces) for g, f in self._rows)
            if bare:
                text, ink = tr("{n} of {m} have no bars yet.", n=bare,
                               m=len(self._rows)), AMBER
            elif bad:
                text, ink = tr("{n} of {m} do not pass.", n=bad,
                               m=len(self._rows)), RED
            elif loose:
                text, ink = tr("{n} of {m} are not verified.", n=loose,
                               m=len(self._rows)), AMBER
            else:
                text, ink = tr("All the {m} that are calculated pass.", m=len(
                    self._rows)), GREEN
                if not calc_fire.asked(self.whole.criteria):
                    text += " " + tr("Fire is not verified.")
                elif any(g.kind in ("steel", "footings")
                         for g, _f in self._rows):
                    text += " " + tr("Steel and foundations are not verified "
                                     "in a fire.")
        self._head.setText(f"<b>{text}</b>")
        self._head.setStyleSheet(f"color: {ink}" if ink else "")

    def begin(self, groups, again: bool = True) -> None:
        if self._work is not None:
            return
        self.read()
        if self.whole is None:
            self.later()
            return
        self._said = ("", "")
        self._work = calc_design.Arming(
            self.whole, self.whole.groups if groups is None else groups,
            groups is not None and again)
        self._done, self._of = 0, len(self._work.groups)
        self._work.start()
        self._poll.start()
        self.refresh()

    def _cancel(self) -> None:
        if self._work is not None:
            self._work.stop()

    def _hear(self) -> None:
        work = self._work
        if work is None:
            return
        while True:
            try:
                what, *more = work.events.get_nowait()
            except queue.Empty:
                break
            if what == "piece":
                self._done += 1
                if self._bar is not None:
                    self._bar.setRange(0, self._of)
                    self._bar.setValue(self._done)
                    self._show_head()
                continue
            self._work = None
            self._poll.stop()
            if what == "done":
                self._place(more[0])
            elif what == "wrong":
                self._said = (more[0], RED)
            else:
                self._said = (tr("Cancelled: the bars stay as they were."),
                              AMBER)
            self.later()
            return

    def _place(self, plan: Plan) -> None:
        if calc_design.read(self._scene) is not self.whole:
            self._said = (tr("The project changed while they were worked out: "
                             "design them again."), AMBER)
            return
        done = [*plan.beams, *plan.columns, *plan.slabs, *plan.footings,
                *plan.others]
        if done:
            if not self.give(plan):
                self._said = (self.wrong.text(), RED)
                return
        parts = [tr("{n} given their bars, {kg} kg", n=len(done), kg=number_text(plan.kg, 0))]
        if plan.kept:
            parts.append(tr("{n} made by hand or locked stay as they are",
                            n=len(plan.kept)))
        if plan.left:
            parts.append(tr("{n} without bars: {why}", n=len(plan.left),
                            why="; ".join(dict.fromkeys(
                                f"{g.name}: {why}" for g, why
                                in plan.left[:3]))))
        if plan.short:
            parts.append(tr("{names} still do not pass: they need another "
                            "section", names=", ".join(plan.short)))
        self._said = (". ".join(parts) + ".", RED if plan.short else AMBER
                      if plan.left else GREEN)


def _measured(checks) -> bool:
    """Whether the forces were held against the piece at all."""
    return any(c.used is not None for c in checks)


def _same(bars, others) -> bool:
    """Whether two arrangements stand in the same places."""
    return len(bars) == len(others) and bool((np.abs(np.sort(
        np.round(bars[:, :2], 2), 0) - np.sort(np.round(others[:, :2], 2), 0)
        ) < .015).all())


def _size(bars) -> float:
    return math.sqrt(4 * float(bars[:, 2].max()) / math.pi)


# ---- a line of beams -------------------------------------------------------------------------------

class BeamDialog(WholeDialog):
    """A line of beams with its bars pulled apart, what is asked for against
    what there is, and what was verified; changed here, it is held against the
    forces at once and goes to the model when it is told to."""

    def __init__(self, window) -> None:
        self._key: tuple | None = None
        self._design = self._verdict = None
        #: The bars of the model when they were read, to know what changed.
        self._from = None
        self._dirty = False
        #: The results the bars here were held against.
        self._seen = None
        self._past: list = []
        self._chosen = -1
        self._what, self._which = "moment", None
        self._three: dict = {}
        self._working: Working | None = None
        self._view = None
        self._cut = self._note = None
        self._table_box = None
        super().__init__(window, tr("Bars of the Beam"), (1380, 860))

    # ---- which one ----------------------------------------------------------------------------
    def read(self) -> None:
        super().read()
        if self.whole is None:            # what was changed waits
            if not self._dirty:
                self._design = None
            return
        groups = self._lines()
        if not groups:
            self._key = None
            return
        if self._key not in [g.key for g in groups]:
            here = self.whole.of_piece(self.selected("beam")[0]) \
                if len(self.selected("beam")) == 1 else None
            self._key = (here if here in groups else groups[0]).key
            self._dirty = False
        g = self._group()
        marks = tuple(self.whole.marks.get(n) for n in g.pieces)
        if self._from != (self._key, marks, self.whole.now[2]) \
                and not self._dirty:
            self._from = (self._key, marks, self.whole.now[2])
            self._past, self._three, self._chosen = [], {}, -1
            self._design = calc_beam_bars.read_back(g.of, self.whole.sets)
            self._look()
        elif self._dirty and self._seen != self.whole.now[2]:
            self._look()                  # changed here, other forces

    def _lines(self) -> list:
        return [g for g in self.whole.groups if g.kind == "beams"
                and g.of is not None]

    def _group(self):
        return next((g for g in self.whole.groups if g.key == self._key),
                    None)

    def go(self, key) -> None:
        if key == self._key or not self._leaving():
            return
        self._key, self._dirty = key, False
        g = self._group() if self.whole else None
        if g is not None:
            self.show_piece(g.pieces[0])
        self.refresh()

    def _leaving(self) -> bool:
        """Whether what was changed here and is not in the model may go."""
        if not self._dirty:
            return True
        asked = QMessageBox.question(
            self, tr("Bars of the Beam"), tr(
                "The bars of {name} were changed here and are not in the "
                "model yet. Put them there?", name=self._key[1]),
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
        if asked == QMessageBox.Yes:
            return self._put()
        if asked == QMessageBox.No:
            self._dirty = False
        return asked == QMessageBox.No

    def closeEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self._leaving():
            super().closeEvent(event)
        else:
            event.ignore()

    def accept(self) -> None:
        if self._leaving():
            super().accept()

    def _look(self) -> None:
        """What the bars in the window are worth."""
        self._seen = self.whole.now[2]
        self._verdict = calc_beam_bars.judge(self._group().of, self._design)

    # ---- the window -------------------------------------------------------------------------------
    def fill(self, box) -> None:
        self._view = None
        if not self.there(box):
            return
        g = self._group() if self._key else None
        if g is None or self._design is None:
            self.hint(box, tr("There are no beams of concrete calculated."))
            box.addStretch(1)
            return
        groups = self._lines()
        k = groups.index(g)
        names = self.whole.storeys

        def step(by) -> None:
            self.go(groups[(k + by) % len(groups)].key)
        forces = [(None, tr("Envelope"))] + [
            (i, n) for i, n in enumerate(g.of.names)]
        box.addWidget(self.row(
            self.small("arrow-left", tr("The beam before"), lambda: step(-1)),
            self.choice(g.key, [(q.key, f"{q.name} · {names.get(q.storey)}")
                                for q in groups], self.go, tr("Beam")),
            self.small("chevron-right", tr("The next beam"),
                       lambda: step(1)),
            self.choice(self._what, [(n, tr(v[0])) for n, v in FORCES.items()],
                        lambda v: self._draws("_what", v), tr(
                            "What is drawn")),
            self.choice(self._which, forces, lambda v: self._draws(
                "_which", v), tr("Under what")), None,
            self.button(tr("Undo here"), self._back, tr(
                "Takes back the last change made in this window"),
                bool(self._past)),
            self.button(tr("Report…"), lambda: self.report(g)),
            self._main(tr("Put in the model"), self._put, self._dirty)))
        left = QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        view = self._view = BeamView()
        view.what, view.which, view.chosen = (self._what, self._which,
                                              self._chosen)
        view.show_design(g.of, self._design, self._verdict)
        view.picked.connect(self._pick_bar)
        view.dragged.connect(self._dragged)
        side.addWidget(view, 3)
        self._note = QLabel()
        self._note.setWordWrap(True)
        side.addWidget(self._note)
        holder = QWidget()
        self._table_box = QVBoxLayout(holder)
        self._table_box.setContentsMargins(0, 0, 0, 0)
        side.addWidget(holder, 1)
        right = QWidget()
        self._panel(QVBoxLayout(right))
        right.layout().setContentsMargins(6, 0, 0, 0)
        self.halves(box, left, right, (960, 420))
        self._show_result()

    def _main(self, text, act, on) -> QWidget:
        button = self.button(text, act, "", on)
        button.setObjectName("main")
        return button

    def _draws(self, name, value) -> None:
        setattr(self, name, value)
        self.later()

    def _show_result(self) -> None:
        v = self._verdict
        bad = [c for c in v.fails]
        worst = v.worst
        if not self._design.bars:
            text, ink = tr("No bars yet: take one of the proposals."), AMBER
        elif bad:
            text, ink = tr("Does not pass: {what}", what=", ".join(
                dict.fromkeys(c.title().lower() for c in bad))), RED
        else:
            text, ink = tr("It passes: {used} used, {what}", used=percent(
                worst.used), what=worst.title().lower()) if worst else tr(
                    "It passes"), GREEN
        text += f" · {number_text(self._design.kg, 1)} kg"
        if self._dirty:
            text += " · " + tr("not in the model yet")
        self._note.setText(f"<b>{text}</b>")
        self._note.setStyleSheet(f"color: {ink}")
        while self._table_box.count():
            self._table_box.takeAt(0).widget().deleteLater()
        checks_table(self, self._table_box, v.checks)

    # ---- the panel at its side ------------------------------------------------------------------------
    def _panel(self, box) -> None:
        g, d = self._group(), self._design
        self._cut = SectionView()
        self._cut.setFixedHeight(190)
        box.addWidget(self._cut)
        self._section()
        held = any(n in self.whole.locked for n in g.pieces)
        box.addWidget(self.row(self.check(held, lambda on: self.apply(
            calc_design.lock(self._scene, g.pieces, on)), tr(
                "Keep these bars when all are designed")), None))
        row = self.row(tr("Proposals"), None, self.button(
            tr("Working them out…") if self._working else tr("Work them out")
            if not self._three else tr("Again"), self._propose, tr(
                "The least steel, the plainest and the best, each held "
                "against the forces"), self._working is None))
        box.addWidget(row)
        for key, words in CHOICES.items():
            found = self._three.get(key)
            if found is None:
                continue
            text = tr("{kg} kg, {marks} different, {hours} h",
                      kg=number_text(found.kg, 1), marks=found.marks,
                      hours=number_text(found.hours, 1))
            box.addWidget(self.row(f"<b>{tr(words)}</b>", None, text,
                                   self.button(tr("Take"), lambda f=found:
                                               self._take(f))))
        if self._three:
            a, b = self._three.get("plain"), self._three.get("least")
            if a and b and a.kg > b.kg + .05:
                self.hint(box, tr(
                    "One size all over costs {kg} kg more than the least.",
                    kg=number_text(a.kg - b.kg, 1)))
        self._bar_form(box, d)
        self._loop_form(box, d)
        like = self._alike()
        box.addWidget(self.row(self.button(
            tr("Give these bars to the {n} like it", n=len(like)),
            lambda: self._copy(like), tr(
                "Beams of the same spans, sections and supports; each is held "
                "against its own forces"), bool(like) and bool(d.bars)),
            None))
        box.addStretch(1)

    def _section(self) -> None:
        """The section at the middle of the bar picked, or of the first
        span."""
        run, d = self._group().of, self._design
        x = run.spans[0].middle
        if 0 <= self._chosen < len(d.bars):
            b = d.bars[self._chosen]
            x = (b.a + b.b) / 2
        k = run.at(x)
        w, h = float(run.width[k]), float(run.height[k])
        dots = [(r.v, r.z - h / 2, r.d, SIDES if r.side else HIGH if r.z
                 > h / 2 else LOW) for r in calc_beam_bars.rods_of(
                     run, d.bars, d.t) if r.a <= x <= r.b]
        if d.lattice:
            dots += [(r.v, r.z - h / 2, r.d, HOOPS) for r in
                     calc_beam_bars.lattice_rods(run, d.lattice)]
        self._cut.show_section((w, h), dots, run.cover, tr(
            "{w} × {h} cm at {x} m", w=number_text(w * 100, 0),
            h=number_text(h * 100, 0), x=number_text(x)))

    def _bar_form(self, box, d) -> None:
        c = self.criteria
        if not 0 <= self._chosen < len(d.bars):
            box.addWidget(self.row(f"<b>{tr('Bars')}</b>", None, self.button(
                tr("Add at the top"), lambda: self._add("high")), self.button(
                    tr("Add at the bottom"), lambda: self._add("low"))))
            box.addWidget(self.row(None, self.button(
                tr("Add skin bars"), lambda: self._add("sides")), self.button(
                    tr("Add at an end support"), lambda: self._add("clip"),
                    tr("Bars bent like a U, lying over the bottom ones, that "
                       "hold what is pulled into the support (NBR 6118, "
                       "18.3.2.4)"))))
            self.hint(box, tr("Click a bar to change it; drag its ends to "
                              "make it longer or shorter."))
            return
        i, b = self._chosen, d.bars[self._chosen]
        words = {"low": tr("Bottom bars"), "high": tr("Top bars"),
                 "sides": tr("Skin bars"), "clip": tr(
                     "Bars of an end support")}[b.face]
        box.addWidget(self.row(f"<b>{words}</b>", None, self.small(
            "copy", tr("Another one like it"), lambda: self._add(
                b.face, b)), self.small("delete", tr("Take it away"),
                                        self._remove)))
        use = {"low": "beam_main", "high": "beam_main",
               "sides": "beam_skin", "clip": "beam_main"}[b.face]
        sizes = sorted({*c.bars(use), *(c.bars("beam_hanger") if b.face
                                        == "high" else ())},
                       key=lambda s: s[1])
        box.addWidget(self.row(
            self.number(b.count, lambda v: self._set(i, count=max(int(v), 1)),
                        1, 40, "", 0, tr("How many")),
            pick_bar(self, sizes, (b.steel, b.d), lambda s: self._set(
                i, steel=s[0], d=s[1]), tr("Size")),
            self.choice(b.layer, [(n, tr("layer {n}", n=n + 1))
                                  for n in range(5)], lambda n: self._set(
                                      i, layer=n), tr("Layer"))
            if b.face in ("low", "high") else "", None))
        box.addWidget(self.row(
            tr("From"), self.number(b.a * 100, lambda v: self._ends(
                i, v / 100, b.b), -500, 9999, " cm", 0, tr("From")),
            tr("to"), self.number(b.b * 100, lambda v: self._ends(
                i, b.a, v / 100), -500, 9999, " cm", 0, tr("to")), None))
        if b.face == "clip":
            return
        box.addWidget(self.row(
            tr("Hooks"), self.number(b.legs[0] * 100, lambda v: self._set(
                i, legs=(v / 100, b.legs[1])), 0, 150, " cm", 0, tr(
                    "Hook at the start"), tr("none")),
            self.number(b.legs[1] * 100, lambda v: self._set(i, legs=(
                b.legs[0], v / 100)), 0, 150, " cm", 0, tr(
                    "Hook at the end"), tr("none")), None))
        near = self._next_to(i)
        # Where it is cut, and how the two stand there.
        if self._cut_at[0] != (i, b.a, b.b):
            self._cut_at = ((i, b.a, b.b), (b.a + b.b) / 2, self._lap(b),
                            "middle")
        _of, at, lap, how = self._cut_at

        def cut(**change) -> None:
            now = {"at": at, "lap": lap, "how": how, **change}
            self._cut_at = (self._cut_at[0], now["at"], now["lap"],
                            now["how"])
        box.addWidget(self.row(
            tr("Lap"), self.number(lap * 100, lambda v: cut(lap=v / 100), 10,
                                   500, " cm", 0, tr("Lap")), tr("at"),
            self.number((at - b.a) * 100, lambda v: cut(at=b.a + v / 100), 20,
                        3000, " cm", 0, tr("From its start")),
            self.choice(how, [("middle", tr("in its middle")), (
                "before", tr("before it")), ("after", tr("after it"))],
                lambda v: cut(how=v), tr("How the two stand")),
            self.button(tr("Split"), lambda: self._split(i), tr(
                "In two that lap there; the length is the one of the code "
                "till it is changed")), None))
        many = min(b.count, self._design.bars[near].count) if near \
            is not None else 0
        box.addWidget(self.row(
            self.button(tr("Join"), lambda: self._join(i, near, self._many),
                        tr("With the next one of the same size, in one bar"),
                        near is not None), *(() if many < 2 else (
                self.number(min(self._many or many, many), self._join_so_many,
                            1, many, "", 0, tr("How many")),)),
            self.button(tr("Same length"), lambda: self._level(i), tr(
                "Those of its face and size nearly as long, as long as it")),
            None))
        spans = self._group().of.spans
        if len(spans) > 1:
            box.addWidget(self.row(tr("The other spans as this one"), *(
                self.button(words, lambda what=what: self._as_this(i, what))
                for what, words in (("low", tr("bottom")), ("high", tr("top")),
                                    ("loops", tr("stirrups")))), None))

    def _loop_form(self, box, d) -> None:
        box.addWidget(self.row(
            f"<b>{tr('Stirrups')}</b>", self.choice(
                d.lattice.name if d.lattice else None, [
                    (None, tr("closed stirrups"))] + [
                        (n, tr("lattice girder {name}", name=n))
                        for n in calc_beam_bars.GIRDERS],
                lambda n: self._girders(n), tr("Stirrups")), None,
            self.number(d.lattice.count, lambda v: self._girders(
                d.lattice.name, max(int(v), 1)), 1, 8, "", 0, tr("How many"))
            if d.lattice else self.button(tr("Add a stretch"),
                                          self._add_loops)))
        if d.lattice:
            self.hint(box, tr(
                "The girders take the place of the stirrups, and their chords "
                "work with the bars. Torsion asks for closed stirrups."))
            return
        table = self.grid(box, [tr("From"), tr("to"), tr("Size"), tr(
            "Every"), tr("Legs"), tr("Beside"), ""], ())
        table.setRowCount(len(d.loops))
        for k, q in enumerate(d.loops):
            table.setCellWidget(k, 0, narrow(self.number(
                q.a * 100, lambda v, k=k: self._loop(k, a=v / 100), -100, 9999,
                "", 0, tr("From")), 50))
            table.setCellWidget(k, 1, narrow(self.number(
                q.b * 100, lambda v, k=k: self._loop(k, b=v / 100), -100, 9999,
                "", 0, tr("to")), 50))
            sizes = dict.fromkeys([(q.steel, q.d), *self.criteria.bars(
                "beam_stirrup")])
            table.setCellWidget(k, 2, self.choice((q.steel, q.d), [
                (b, f"ø {localized(f'{b[1] * 1000:g}')}") for b in sorted(
                    sizes, key=lambda b: b[1])], lambda s, k=k: self._loop(
                        k, steel=s[0], d=s[1]), tr("Size")))
            table.setCellWidget(k, 3, narrow(self.number(
                q.spacing * 100, lambda v, k=k: self._loop(
                    k, spacing=max(v / 100, .03)), 3, 60, "", 1,
                tr("Every")), 54))
            table.setCellWidget(k, 4, self.choice(q.legs, [
                (n, str(n)) for n in (2, 4, 6, 8)], lambda n, k=k: self._loop(
                    k, legs=n), tr("Legs")))
            table.setCellWidget(k, 5, self.choice(q.group, [
                (n, str(n)) for n in (1, 2, 3)], lambda n, k=k: self._loop(
                    k, group=n), tr("Side by side")))
            table.setCellWidget(k, 6, self.small("delete", tr(
                "Take it away"), lambda k=k: self._drop_loop(k)))
        table.setMinimumHeight(34 + 38 * min(len(d.loops), 4))
        name = tr("Ties that hold every bar")
        box.addWidget(self.row(self.check(bool(d.ties), self._tie_all, name),
                               None))

    # ---- changes ------------------------------------------------------------------------------------
    def _keep(self) -> None:
        self._past.append(self._copied(self._design))
        del self._past[:-60]

    @staticmethod
    def _copied(d):
        return calc_beam_bars.Design(copy.deepcopy(d.bars), copy.deepcopy(
            d.loops), copy.deepcopy(d.lattice), ties=list(d.ties), tie=d.tie)

    def _changed(self) -> None:
        self._dirty = True
        self._look()
        self.later()

    def _back(self) -> None:
        if self._past:
            self._design = self._past.pop()
            self._dirty = bool(self._past)
            self._chosen = min(self._chosen, len(self._design.bars) - 1)
            self._look()
            self.later()

    def _set(self, i: int, **change) -> None:
        self._keep()
        b = replace(self._design.bars[i], **change)
        if {"count", "d", "layer"} & set(change):
            b.across = self._spread(b)
        self._design.bars[i] = b
        self._changed()

    def _spread(self, b) -> tuple:
        """Where its bars stand across: between those at the corners when
        there are some already."""
        if b.face in ("sides", "clip"):
            return ()
        run, d = self._group().of, self._design
        k = run.at((b.a + b.b) / 2)
        inner = 0 if b.layer or b.base else max((
            o.count for o in d.bars if o is not b and o.face == b.face
            and not o.layer and o.count >= 2 and o.base and o.a < b.b
            and o.b > b.a), default=0)
        return calc_beam_bars.spots(run, float(run.width[k]), d.t, b.d,
                                    b.count, inner)

    def _ends(self, i, a: float, b: float) -> None:
        if b - a > .20:
            self._set(i, a=round(a, 3), b=round(b, 3))

    def _pick_bar(self, i: int) -> None:
        self._chosen = i
        self.later()

    def _dragged(self, i: int, a: float, b: float) -> None:
        if i < 0:                         # let go
            self._changed()
            return
        if not self._past or self._past[-1] is not self._held:
            self._keep()
            self._held = self._past[-1]
        bar = self._design.bars[i]
        if (bar.a, bar.b) != (a, b):
            self._design.bars[i] = replace(bar, a=round(a, 3), b=round(b, 3))
            self._look()
            self._view.show_design(self._group().of, self._design,
                                   self._verdict)

    _held = None

    def _add(self, face: str, like=None) -> None:
        run = self._group().of
        self._keep()
        steel, d = self.criteria.bars("beam_main")[0]
        s = run.spans[0]
        quarter = (s.high - s.low) / 4
        if not like and face == "sides":
            steel, d = self.criteria.bars("beam_skin")[0]
            like = Bars("sides", steel, d, 1, round(s.low - .05, 3), round(
                s.high + .05, 3))
        elif not like and face == "clip":
            lb = code.basic_anchorage(run.concrete, steel, d, True)
            edge = (s.left.low if s.left else s.low) + run.cover + d / 2
            like = Bars("clip", steel, d, 1, round(edge, 3), round(
                s.low + rebar_code.up(lb, .05), 3), (round(float(
                    run.width[0]) - 2 * run.cover, 3), 0.0))
        b = replace(like, base=False) if like else Bars(
            face, steel, d, 2, round(s.low + quarter, 2) if face == "low"
            else round(s.high - quarter, 2), round(s.high - quarter, 2)
            if face == "low" else round(s.high + quarter, 2), base=False)
        b.across = self._spread(b)
        self._design.bars.append(b)
        self._chosen = len(self._design.bars) - 1
        self._changed()

    def _remove(self) -> None:
        self._keep()
        del self._design.bars[self._chosen]
        self._chosen = -1
        self._changed()

    def _lap(self, b) -> float:
        run = self._group().of
        k = run.at((b.a + b.b) / 2)
        h = float(run.height[k])
        lb = code.basic_anchorage(run.concrete, b.steel, b.d, b.face == "low"
                                  or code.good_bond(h, h - .05))
        return rebar_code.up(code.tension_lap(lb, b.d, 1.0), .05)

    def _split(self, i: int) -> None:
        b = self._design.bars[i]
        _of, at, lap, how = self._cut_at if self._cut_at[0] == (
            i, b.a, b.b) else (None, (b.a + b.b) / 2, self._lap(b), "middle")
        two = calc_beam_bars.cut(b, at, lap, how)
        if two is None:
            self.wrong.setText(tr(
                "A bar of {long} cm does not take a lap of {lap} cm",
                long=f"{(b.b - b.a) * 100:.0f}", lap=f"{lap * 100:.0f}"))
            return
        self._keep()
        self._design.bars[i:i + 1] = two
        self._changed()

    #: Where a bar is going to be cut: of which, where, the lap and how; and
    #: how many of a set are to be joined, 0 for all.
    _cut_at: tuple = (None, 0.0, 0.0, "middle")
    _many = 0

    def _next_to(self, i: int) -> int | None:
        """The bar that goes on from this one: of its face, size and layer,
        that begins before this ends."""
        b = self._design.bars[i]
        found = [k for k, o in enumerate(self._design.bars) if k != i and (
            o.face, o.d, o.steel, o.layer) == (
                b.face, b.d, b.steel, b.layer) and o.a > b.a
            and o.b > b.b and o.b - b.a <= self.criteria["stock"]]
        return min(found, key=lambda k: self._design.bars[k].a, default=None)

    def _join_so_many(self, n: float) -> None:
        self._many = int(n)

    def _join(self, i: int, k: int, many: int = 0) -> None:
        """Two sets that go on from one another as one bar each: all of them,
        or so many, the others as they were."""
        self._keep()
        bars = self._design.bars
        a, b = bars[i], bars[k]
        many = min(many or a.count, a.count, b.count)
        whole = replace(a, b=b.b, legs=(a.legs[0], b.legs[1]), count=many)
        left = [replace(o, count=o.count - many, base=False)
                for o in (a, b) if o.count > many]
        self._design.bars = [o for n, o in enumerate(bars) if n not in (
            i, k)]
        self._design.bars.insert(min(i, len(self._design.bars)), whole)
        self._chosen = self._design.bars.index(whole)
        self._design.bars += left
        for o in (whole, *left):
            o.across = self._spread(o)
        self._many = 0
        self._changed()

    def _as_this(self, i: int, what: str) -> None:
        """The other spans with the bars of a face, or the stirrups, of the
        one this bar is in, each moved to where it is."""
        run, d = self._group().of, self._design
        b = d.bars[i]
        middle = (b.a + b.b) / 2
        span = min(run.spans, key=lambda s: abs(s.middle - middle))
        self._keep()
        if what != "loops":
            d.bars = calc_beam_bars.as_span(run, d.bars, span, what)
            for o in d.bars:
                if not o.base and o.face == what:
                    o.across = self._spread(o)
            self._chosen = -1
            self._changed()
            return
        mine = [o for o in d.loops if span.a <= (o.a + o.b) / 2 <= span.b]
        out = list(mine)
        for s in run.spans:
            if s is span:
                continue
            k = (s.high - s.low) / (span.high - span.low)
            out += [replace(o, a=round(s.low + (o.a - span.low) * k, 3),
                            b=round(s.low + (o.b - span.low) * k, 3))
                    for o in mine]
        d.loops = sorted(out, key=lambda q: q.a)
        self._changed()

    def _level(self, i: int) -> None:
        self._keep()
        b = self._design.bars[i]
        for k, o in enumerate(self._design.bars):
            if o is not b and (o.face, o.d) == (b.face, b.d) and 0 < abs(
                    o.length - b.length) <= .30 and o.b - o.a < b.b - b.a:
                more = (b.length - o.length) / 2
                a, c = (o.a, o.b + 2 * more) if o.legs[0] else (
                    o.a - 2 * more, o.b) if o.legs[1] else (
                        o.a - more, o.b + more)
                self._design.bars[k] = replace(o, a=round(a, 3),
                                               b=round(c, 3))
        self._changed()

    def _loop(self, k: int, **change) -> None:
        self._keep()
        q = replace(self._design.loops[k], **change)
        if q.b - q.a > .02:
            self._design.loops[k] = q
        if "d" in change and not self.criteria["beam"]["sizes"]:
            for n, o in enumerate(self._design.loops):
                self._design.loops[n] = replace(o, d=q.d, steel=q.steel)
        self._changed()

    def _tie_all(self, on: bool) -> None:
        self._keep()
        d = self._design
        d.tie = min((q.d for q in d.loops), default=.005)
        d.ties = calc_beam_bars.tied(self._group().of, d, d.tie) if on else []
        self._changed()

    def _girders(self, name, count: int = 1) -> None:
        """Lattice girders in place of the stirrups, or the stirrups
        back."""
        run, d = self._group().of, self._design
        self._keep()
        if name is None:
            d.lattice = None
            steel, t = self.criteria.bars("beam_stirrup")[0]
            want = calc_beams.asked(run, calc_beam_bars.rods_of(
                run, d.bars, t), (steel, t))
            d.loops = calc_beam_bars.stirrups(run, want, steel, t) or []
        else:
            d.loops = []
            d.lattice = calc_beam_bars.Lattice(
                name, count, *calc_beam_bars.reach_of(run))
            calc_beam_bars.clear_chords(run, d)
        self._changed()

    def _add_loops(self) -> None:
        run = self._group().of
        self._keep()
        steel, d = self.criteria.bars("beam_stirrup")[0]
        s = run.spans[0]
        self._design.loops.append(calc_beam_bars.Loops(
            steel, d, 2, .15, round(s.low + .05, 3), round(s.high - .05, 3),
            2 * float(run.width[0] + run.height[0])))
        self._changed()

    def _drop_loop(self, k: int) -> None:
        self._keep()
        del self._design.loops[k]
        self._changed()

    # ---- proposals, copies and the model -----------------------------------------------------------
    def _propose(self) -> None:
        g = self._group()
        self._working = Working(lambda: calc_beam_bars.three(
            g.of, self.criteria, self.whole.prices))
        self.later()

        def then(three) -> None:
            self._working = None
            if self._key != g.key:
                return
            self._three = three or {}
            if not three:
                self.wrong.setText(work.wrong or calc_beam_bars.refused(
                    g.of))
            self.later()
        work = self._working
        work.tell(self, then)

    def _take(self, found) -> None:
        self._keep()
        self._design = self._copied(found)
        self._chosen = -1
        self._changed()

    def _alike(self) -> list:
        g = self._group()
        return [o for o in self._lines() if o is not g
                and not self.whole.locked & set(o.pieces)
                and calc_design.like(g.of, o.of)]

    def _copy(self, like) -> None:
        rows, bad = [], []
        for g in [self._group(), *like]:
            d = self._copied(self._design)
            calc_beam_bars.judge(g.of, d)
            rows.append((g, d))
            if calc_beam_bars.short(d):
                bad.append(g.name)
        self._dirty = False
        if self.give(Plan(beams=rows), True):
            self.wrong.setText(tr("It does not pass in {names}",
                                  names=", ".join(bad)) if bad else tr(
                "It passes in all {n}", n=len(rows)))

    def _put(self) -> bool:
        if self.whole is None:
            self.wrong.setText(tr("Calculate again first: the structure "
                                  "changed"))
            return False
        if not self._design.loops and not self._design.lattice:
            self.wrong.setText(tr("It needs stirrups first"))
            return False
        self._dirty = False
        done = self.give(Plan(beams=[(self._group(), self._design)]), True)
        self._dirty = not done
        return done


# ---- the columns ------------------------------------------------------------------------------------

class ColumnsDialog(WholeDialog):
    """The columns storey by storey, those alike together, and every
    arrangement of bars that serves the one picked."""

    def __init__(self, window) -> None:
        self._stack, self._lift = "", 0
        self._arms: dict = {}
        self._working: Working | None = None
        #: The arrangement being chosen by hand, and the lift it is for.
        self._own: tuple = (None, None)
        super().__init__(window, tr("Column Schedule and Bars"), (1360, 820))

    def read(self) -> None:
        super().read()
        for g in self.whole.groups if self.whole else ():
            if g.kind == "columns":
                self.whole.look(g)

    def _groups(self) -> list:
        """The stacks alike: ``[(groups, found)]``."""
        out: dict = {}
        for g in self.whole.groups:
            if g.kind != "columns" or g.of is None:
                continue
            f = self.whole.look(g)
            key = tuple((k.storey, k.size, None if got is None else (
                len(got[0]), round(_size(got[0]), 4), got[2][:2], round(
                    got[2][2], 2))) for k, got, _c in f.lifts)
            out.setdefault(key, []).append((g, f))
        return list(out.values())

    def go(self, name: str) -> None:
        self._stack, self._lift = name, 0
        self.refresh()

    def fill(self, box) -> None:
        if not self.there(box):
            return
        groups = self._groups()
        if not groups:
            self.hint(box, tr("There are no columns of concrete "
                              "calculated."))
            box.addStretch(1)
            return
        some = next((rows for rows in groups if any(
            g.name == self._stack for g, _f in rows)), groups[0])
        g, found = next(((g, f) for g, f in some if g.name == self._stack),
                        some[0])
        self._stack = g.name
        self._lift = min(self._lift, len(found.lifts) - 1)
        held = any(n in self.whole.locked for n in g.pieces)
        box.addWidget(self.row(
            tr("Column"), self.choice(g.name, [
                (q.name, q.name) for rows in groups for q, _f in rows],
                self.go, tr("Column")), None,
            self.check(held, lambda on: self.apply(calc_design.lock(
                self._scene, [n for q, _f in some for n in q.pieces], on)),
                tr("Keep these bars when all are designed")),
            self.check(set(g.pieces) <= self.whole.looked, lambda on:
                       self.apply(calc_design.reviewed(self._scene, [
                           n for q, _f in some for n in q.pieces], on)),
                       tr("Reviewed")),
            self.button(tr("Report…"), lambda: self.report(g))))
        box.addWidget(self._beside(g))
        left = QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        self._schedule(side, groups, g)
        lift, got, checks = found.lifts[self._lift]
        side.addWidget(QLabel(f"<b>{g.name} · "
                              f"{self.whole.storeys.get(lift.storey, '')}"
                              "</b>"))
        checks_table(self, side, checks)
        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(6, 0, 0, 0)
        self._drawn(side, lift, got)
        self._by_hand(side, some, lift, got)
        self._choices(side, some, lift, got)
        self.halves(box, left, right, (820, 520))

    def _beside(self, g) -> QWidget:
        """The columns that are to have the same bars as this one."""
        mine = self.whole.beside(g)
        others = [q for q in self.whole.fellows(g) if q not in mine]

        def add(name) -> None:
            if name:
                self.apply(calc_design.group(self._scene, self.whole, [
                    *mine, next(q for q in others if q.name == name)]))
        parts = [tr("Designed with the same bars as"), QLabel("<b>" + (
            ", ".join(q.name for q in mine if q is not g) or "—") + "</b>")]
        if others:
            parts.append(self.choice("", [("", tr("Add…")), *(
                (q.name, q.name) for q in others)], add, tr(
                    "Designed with the same bars as")))
        if len(mine) > 1:
            parts.append(self.button(tr("Apart"), lambda: self.apply(
                calc_design.group(self._scene, self.whole, [g]))))
        return self.row(*parts, None)

    def _by_hand(self, box, some, lift, got) -> None:
        """The bars of the lift chosen one by one, held against its forces
        before they are taken."""
        key = (lift.piece, self.whole.marks.get(lift.piece))
        if self._own[0] != key:
            self._own = key, calc_lifts.as_arm(lift, got, self.whole.bars(
                lift.piece))
        arm = self._own[1]

        def put(**change) -> None:
            self._own = key, replace(arm, **change)
            self.later()

        def faces(way):
            def set_(v) -> None:
                count = list(arm.count)
                count[way] = int(v) + 2
                put(count=tuple(count))
            return set_
        mains = list(dict.fromkeys([(arm.steel, arm.d),
                                    *self.criteria.bars("column_main")]))
        hoops = list(dict.fromkeys([arm.hold, *self.criteria.bars(
            "column_stirrup")]))
        box.addWidget(QLabel("<b>" + tr("Bars by hand") + "</b>"))
        name = tr("Corners")
        parts = [name if not lift.member.round else tr("Bars"), self.choice(
            (arm.steel, arm.d), [(b, bar_text("", b[1])) for b in sorted(
                mains, key=lambda b: b[1])], lambda b: put(
                    steel=b[0], d=b[1]), name)]
        if lift.member.round:
            parts.append(self.number(arm.count[0], lambda v: put(
                count=(int(v),)), 6, 60, "", 0, tr("How many")))
        else:
            for way, text in ((0, tr("Faces X, each")), (1, tr(
                    "Faces Y, each"))):
                parts += [text, self.number(arm.count[way] - 2, faces(way),
                                            0, 40, "", 0, text)]
            parts.append(self.choice(arm.thin, [(0.0, tr(
                "as the corners"))] + [(d, bar_text("", d)) for d in
                                       dict.fromkeys(d for _s, d in mains)
                                       if abs(d - arm.d) > 1e-6], lambda d:
                put(thin=d), tr("Faces")))
        name = tr("Stirrups")
        parts += [name, self.choice(arm.hold, [(b, bar_text(*b)) for b in
                                               hoops], lambda b: put(hold=b),
                                    name), self.number(
            arm.spacing * 100, lambda v: put(spacing=v / 100), 5, 20, " cm",
            0, tr("Every"))]
        box.addWidget(self.row(*parts, None))
        if not lift.member.round:
            self._free(box, arm, put)
        why = calc_lifts.fits(lift, self.criteria, arm)
        text, tone, fine = why, RED, False
        if not why:
            lifts = [f.lifts[self._lift][0] for _g, f in some]
            rows = [calc_lifts.by_hand(k, self.criteria, arm) for k in lifts]
            bad = [c for _a, checks in rows for c in checks
                   if c.result == FAIL]
            used = max(a.used for a, _c in rows)
            fine, tone = not bad, RED if bad else GREEN
            text = f"{rows[0][0].text()} · {percent(used)} · " \
                f"{number_text(rows[0][0].kg, 1)} kg" + "".join(
                    f" · {c.title()}" for c in {c.name: c for c in bad
                                                }.values())
        said = QLabel(text)
        said.setWordWrap(True)
        said.setStyleSheet(f"color: {tone}")
        box.addWidget(said)
        box.addWidget(self.row(self.button(
            tr("Take these bars"), lambda: self._take(some, arm), tr(
                "They stay when all are designed again, also when they do "
                "not pass"), not why), None))

    def _free(self, box, arm, put) -> None:
        """Stirrups and ties round the bars picked in the section."""
        view, picked = self._section, self._section.picked

        def add() -> None:
            put(free=(*arm.free, tuple(sorted(picked))))
        self._add_free = self.button(tr("Stirrup or tie round the bars "
                                        "picked"), add, tr(
            "Click the bars in the section: two for a tie, more for a closed "
            "stirrup"), len(picked) > 1)
        view.changed.connect(lambda: self._add_free.setEnabled(
            len(view.picked) > 1))
        box.addWidget(self.row(self._add_free, self.button(tr(
            "Take away the last one"), lambda: put(free=arm.free[:-1]), "",
            bool(arm.free)), None))

    def _schedule(self, box, groups, chosen) -> None:
        table = self.grid(box, [
            tr("Structural columns"), tr("Storey"), tr("Cross section"), tr(
                "Corners"), tr(
                "Faces"), tr("Stirrups"), tr("Ratio"), tr("Most N"), tr(
                    "Used"), tr("Result")], (0,))
        table.verticalHeader().setDefaultSectionSize(25)
        rows = []
        for some in groups:
            name = ", ".join(g.name for g, _f in some) + (" ✓" if all(
                set(g.pieces) <= self.whole.looked for g, _f in some) else "")
            g, _f = next(((g, f) for g, f in some if g is chosen), some[0])
            most = {k: max((f.lifts[k] for _q, f in some), key=lambda r: max(
                (c.used or 0 for c in r[2]), default=0))
                for k in range(len(some[0][1].lifts))}
            for k in reversed(range(len(most))):
                rows.append((name if k == len(most) - 1 else "", g, k,
                             most[k]))
        table.setRowCount(len(rows))
        for r, (name, g, k, (lift, got, checks)) in enumerate(rows):
            w, h = (localized(f"{s * 100:g}") for s in lift.size)
            section = f"ø {w}" if lift.member.round else f"{w} × {h}"
            used = max((c.used or 0 for c in checks), default=0)
            results = {c.result for c in checks}
            result = next(q for q in RESULTS if q in results)
            corner = faces = held = ratio = "—"
            if got is not None:
                arm = calc_lifts.as_arm(lift, got)
                size, thin = (f"ø {localized(f'{d * 1000:g}')}" for d in (
                    arm.d, arm.thin or arm.d))
                corner = f"{len(got[0])} {size}" if lift.member.round \
                    else f"4 {size}"
                more = len(got[0]) - 4
                faces = f"{more} {thin}" if more > 0 and not \
                    lift.member.round else "—"
                held = f"ø {localized(f'{got[2][1] * 1000:g}')} " \
                    f"{tr('every')} {got[2][2] * 100:.0f}"
                ratio = f"{number_text(got[0][:, 2].sum() / lift.area * 100)} %"
            for c, text in enumerate((
                    name, self.whole.storeys.get(lift.storey, ""), section,
                    corner, faces, held, ratio, number_text(lift.most, 0)
                    + " kN", percent(used) if used else "", tr(
                        RESULTS[result]))):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if c == 9:
                    item.setForeground(QColor(COLORS[result]))
                table.setItem(r, c, item)
            if g is chosen and k == self._lift:
                table.selectRow(r)
        fitted(table, (0,))
        table.cellClicked.connect(lambda r, _c: self._to(rows[r][1],
                                                         rows[r][2]))

    def _to(self, g, k: int) -> None:
        self._stack, self._lift = g.name, k
        self.picked = g.of[k].piece
        self.show_piece(self.picked)
        self.later()

    def _drawn(self, box, lift, got) -> None:
        section, ring = SectionView(), InteractionView()
        self._section = section
        section.pickable = not lift.member.round
        key = (lift.piece, self.whole.marks.get(lift.piece))
        own = self._own[1] if self._own[0] == key else calc_lifts.as_arm(
            lift, got, self.whole.bars(lift.piece))
        if got is not None:
            bars, steel = calc_lifts.stands(lift, own), got[1]
            d = _size(bars)
            section.show_section(lift.size, [
                (x, y, math.sqrt(4 * a / math.pi), LOW) for x, y, a in bars
                ], lift.cover, tr(
                "{n} bars, {area} cm²", n=len(bars), area=number_text(
                    bars[:, 2].sum() * 1e4)), lift.member.round)
            section.shapes = [s.points + s.points[:1] * s.closed for s in
                              calc_lifts.shaped(lift, own, self.criteria[
                                  "column"])]
            bars = got[0]
            cut = calc_lifts.cut_of(lift, bars, steel)
            points, _t = calc_lifts.points(lift)
            n = lift.most
            edge = cut.contour(n)
            if cut.even and len(edge):
                edge = np.concatenate([edge, edge[::-1] * (-1, 1),
                                       edge * (-1, -1), edge[::-1] * (1, -1)])
            dots = []
            for p in points:
                used = cut.used_all(p.n, p.mx, p.my)
                size = np.hypot(p.mx, p.my)
                for q, x, y, s in zip(used, p.mx, p.my, size):
                    # At the same part of the ring of the most force.
                    if s > 1e-6 and len(edge):
                        far = cut.takes(n, (x, y))
                        dots.append((x / s * far * q, y / s * far * q,
                                     q <= 1.002))
            ring.show_ring(edge, dots, tr("N = {n} kN", n=number_text(n, 0)))
        box.addWidget(self.row(section, ring))
        for w in (section, ring):
            w.setMinimumHeight(210)

    def _choices(self, box, some, lift, got) -> None:
        """Every arrangement that serves, for the ones alike at once."""
        lifts = [f.lifts[self._lift][0] for _g, f in some]
        key = (self.whole.now[2], tuple(k.piece for k in lifts))
        arms = self._arms.get(key)
        if arms is None and (self._working is None
                             or self._working.key != key):
            self._working = Working(lambda: self._serving(lifts), key)
            self._working.tell(self, lambda got: self._served(key, got))
        box.addWidget(QLabel("<b>" + tr(
            "Arrangements that serve") + "</b> · " + (
                f"{len(some)} × " if len(some) > 1 else "") + ", ".join(
                    g.name for g, _f in some)))
        if arms is None:
            self.hint(box, tr("Working them out…"))
            return
        if not arms:
            self.hint(box, tr("None of the bars of the work serve it: it needs "
                              "a larger section or a stronger concrete."))
            return
        table = self.grid(box, [tr("Bars"), tr("On the faces"), tr(
            "Stirrups"), tr("Ratio"), tr("Used"), "kg", ""], (0,))
        table.verticalHeader().setDefaultSectionSize(29)
        table.setRowCount(len(arms))
        now = None if got is None else (len(got[0]), round(_size(got[0]), 4))
        for r, arm in enumerate(arms):
            faces = " × ".join(map(str, arm.count))
            for c, text in enumerate((
                    arm.text(), faces if len(arm.count) > 1 else "—",
                    f"ø {localized(f'{arm.hold[1] * 1000:g}')} {tr('every')} "
                    f"{arm.spacing * 100:.0f}", number_text(
                        arm.area / lift.area * 100) + " %", percent(arm.used),
                    number_text(arm.kg, 1))):
                table.setItem(r, c, QTableWidgetItem(text))
            here = now == (arm.many, round(arm.d, 4)) and not (
                len(arm.count) > 1 and got is not None and not _same(
                    got[0], calc_lifts.stands(lift, arm)))
            table.setCellWidget(r, 6, QLabel(tr("in the model")) if here
                                else self.button(tr("Take"), lambda a=arm:
                                                 self._take(some, a)))
        for c in range(6):
            table.horizontalHeader().setSectionResizeMode(
                c, QHeaderView.Stretch if not c
                else QHeaderView.ResizeToContents)

    def _served(self, key, arms) -> None:
        if self._working is not None and self._working.key == key:
            if self._working.wrong:
                self.wrong.setText(self._working.wrong)
            self._working = None
            self._arms = {key: arms or []}
            self.later()

    def _serving(self, lifts) -> list:
        """What serves the most used of them and passes in the others."""
        hard = max(lifts, key=lambda k: float(np.abs(k.ends).max())
                   + k.most / 10)
        out = []
        for arm in calc_lifts.options(hard, self.criteria,
                                      self.whole.prices):
            hoop = (*arm.hold, arm.spacing, calc_lifts.legs_of(arm.shapes))
            bad = False
            for k in lifts:
                if k is not hard:
                    checks = calc_lifts.verify(
                        k, calc_lifts.stands(k, arm), arm.steel, hoop)
                    bad |= any(c.result == FAIL for c in checks)
                    arm.used = max(arm.used, *(c.used or 0 for c in checks))
            if not bad:
                out.append(arm)
        return out

    def _take(self, some, arm) -> None:
        rows = [(g, [(f.lifts[self._lift][0], arm)]) for g, f in some]
        self.give(Plan(columns=rows), True)


# ---- the bars of the work -------------------------------------------------------------------------------

class StandardDialog(WholeDialog):
    """The sizes the work keeps to: the ones the user wants, or those the
    program proposes, with what each set costs in the whole building."""

    def __init__(self, window) -> None:
        self._work: calc_design.Arming | None = None
        #: ``(the bars, what they come to)`` of each set tried.
        self._tried: list = []
        self._left: list = []
        super().__init__(window, tr("Standard Bars"), (980, 680))
        self._poll = QTimer(self)
        self._poll.setInterval(120)
        self._poll.timeout.connect(self._hear)
        self.finished.connect(self._leave)

    def _leave(self) -> None:
        self._poll.stop()
        if self._work is not None:
            self._work.stop()
            self._work = None

    def fill(self, box) -> None:
        if not self.there(box):
            return
        kept = self.criteria["standard"]
        for kind, use, words in (("beam", "beam_main", tr("Beams")), (
                "column", "column_main", tr("Structural columns"))):
            own = kept.get(kind) or {}
            first = tuple(own["first"]) if own.get("first") else None
            parts = [f"<b>{words}</b>", tr("main size"), self.choice(
                first, [(None, tr("any of the work"))] + [
                    ((s, d), bar_text(s, d)) for s, d in
                    self.criteria.bars(use)], lambda v, k=kind: self._keep(
                        k, first=list(v) if v else None), tr("main size")),
                tr("sizes at most"), self.choice(
                    own.get("sizes", 2), [(n, str(n)) for n in (1, 2, 3)],
                    lambda n, k=kind: self._keep(k, sizes=n), tr(
                        "sizes at most"))]
            if kind == "beam":
                parts += [self.choice(own.get("choose", "best"), [
                    (k, tr(v)) for k, v in CHOICES.items()], lambda v:
                    self._keep("beam", choose=v), tr("Proposals")),
                    self.check(own.get("alike", True), lambda on: self._keep(
                        "beam", alike=on), tr("beams alike with the same "
                                              "bars"))]
            box.addWidget(self.row(*parts, None))
        going = self._work is not None or bool(self._left)
        box.addWidget(self.row(self._go(going), None))
        self.hint(box, tr(
            "Each set is worked out for the whole building with the forces "
            "there are. Without prices an hour of work counts as {n} kg of "
            "steel.", n=localized(f"{calc_beam_bars.HOUR_KG:g}")))
        table = self.grid(box, [
            tr("Main sizes"), "kg", tr("Hours"), tr("Different bars"),
            tr("Cost"), tr("Without bars"), ""], (0,))
        table.verticalHeader().setDefaultSectionSize(30)
        table.setRowCount(len(self._tried))
        money = bool(self.whole.prices.get("steel"))
        # Without prices there is no telling which one is the cheapest.
        best = min((r["cost"] for _b, r in self._tried if not r["left"]),
                   default=None) if money else None
        for k, (bars, r) in enumerate(self._tried):
            name = " + ".join(localized(f"{d * 1000:g}") for _s, d in bars)
            for c, text in enumerate((
                    f"ø {name}", number_text(r["kg"], 0), number_text(
                        r["hours"], 0), str(r["marks"]), number_text(
                            r["cost"], 0) if money else "—", str(
                                r["left"]) if r["left"] else "")):
                item = QTableWidgetItem(text)
                if best is not None and r["cost"] == best and not r["left"]:
                    item.setForeground(QColor(GREEN))
                table.setItem(k, c, item)
            table.setCellWidget(k, 6, self.button(tr("Take"), lambda b=bars:
                                                  self._take(b), "",
                                                  not going))
        for c in range(1, 6):
            table.horizontalHeader().setSectionResizeMode(
                c, QHeaderView.ResizeToContents)

    def _go(self, going) -> QWidget:
        button = self.button(tr("Cancel") if going else tr(
            "Compare the sizes"), self._cancel if going else self._begin)
        button.setObjectName("" if going else "main")
        return button

    def _keep(self, kind: str, **change) -> None:
        def make():
            kept = copy.deepcopy(self.criteria["standard"])
            own = {**(kept.get(kind) or {}), **change}
            kept[kind] = {k: v for k, v in own.items() if v is not None}
            return calc_criteria.keep(self._scene, calc_criteria.changed(
                self.criteria, standard=kept)[0])
        self.try_to(make)

    def _take(self, bars) -> None:
        self._keep("beam", first=list(bars[-1]), sizes=len(bars))

    # ---- trying them ---------------------------------------------------------------------------------
    def _begin(self) -> None:
        mains = self.criteria.bars("beam_main")
        self._left = [(b,) for b in mains] + list(zip(mains, mains[1:]))
        self._tried = []
        self._next()
        self._poll.start()
        self.refresh()

    def _cancel(self) -> None:
        self._left = []
        if self._work is not None:
            self._work.stop()

    def _next(self) -> None:
        self._work = None
        if not self._left or self.whole is None:
            self._left = []
            self._poll.stop()
            return
        self._sizes = self._left.pop(0)
        data = copy.deepcopy(self.criteria.data)
        data["bars"]["beam_main"] = [list(b) for b in self._sizes]
        data["standard"] = {"beam": {"choose": "best"}}
        whole = replace(self.whole, criteria=calc_criteria.Criteria(data))
        self._work = calc_design.Arming(whole, [
            g for g in whole.groups if g.kind == "beams"], True)
        self._work.start()

    def _hear(self) -> None:
        if self._work is None:
            return
        while True:
            try:
                what, *more = self._work.events.get_nowait()
            except queue.Empty:
                return
            if what == "piece":
                continue
            if what == "done":
                plan = more[0]
                rows = [d for _g, d in plan.beams]
                prices = self.whole.prices if self.whole else {}
                self._tried.append((self._sizes, {
                    "kg": sum(d.kg for d in rows), "hours": sum(
                        d.hours for d in rows), "marks": len({
                            (b.steel, b.d, round(b.length, 2)) for d in rows
                            for b in d.bars}), "cost": sum(
                                d.cost(prices) for d in rows),
                    "left": len([g for g, _w in plan.left if g.of])}))
                self._tried.sort(key=lambda r: (r[1]["left"], r[1]["cost"]))
            elif what == "wrong":
                self.wrong.setText(more[0])
            self._next()
            self.later()
            return


# ---- the report --------------------------------------------------------------------------------------------

def FILES() -> str:  # noqa: N802 — what a report may be kept as
    return f"PDF (*.pdf);;HTML (*.html);;{tr('Spreadsheet')} (*.csv)"


class MemoDialog(WholeDialog):
    """The report of a beam or of a column, read here or kept as a PDF."""

    def __init__(self, window) -> None:
        self._key: tuple | None = None
        self._html = ""
        #: Of the report of the whole, the parts in it.
        self._parts = set(calc_report.PARTS) - {"pieces"}
        #: The storeys it is of, None for all, and whether the openings of
        #: the slabs are taken off their formwork.
        self._from: tuple | None = None
        self._deduct = True
        super().__init__(window, tr("Calculation Report"), (980, 820))

    def of(self, key) -> None:
        self._key = key
        self.refresh()

    def read(self) -> None:
        super().read()
        self._html = ""
        if self.whole is None or not self.whole.groups:
            return
        g = next((g for g in self.whole.groups if g.key == self._key), None)
        if g is not None:
            self._html = calc_memo.of(self.whole, g)
            return
        self._key = None                  # the whole structure
        s, answer, _late = calc_run.answer_of(self._scene)
        self._html = calc_report.report(
            self.whole, s, answer, self._parts, storeys=self._between(),
            deduct=self._deduct)

    def _floors(self) -> list:
        """The foundation and the storeys, from the lowest up."""
        return [("", tr("Foundation")), *self.whole.storeys.items()]

    def _between(self) -> list | None:
        if self._from is None:
            return None
        keys = [k for k, _n in self._floors()]
        a, b = (keys.index(k) if k in keys else n * (len(keys) - 1)
                for n, k in enumerate(self._from))
        return keys[min(a, b):max(a, b) + 1]

    def _end(self, which: int, key: str) -> None:
        keys = [k for k, _n in self._floors()]
        ends = list(self._from or (keys[0], keys[-1]))
        ends[which] = key
        self._from = None if ends == [keys[0], keys[-1]] else tuple(ends)
        self.later()

    def _take_off(self, on) -> None:
        self._deduct = bool(on)
        self.later()

    def _part(self, key: str, on) -> None:
        (self._parts.add if on else self._parts.discard)(key)
        self.later()

    def fill(self, box) -> None:
        if not self.there(box):
            return
        names = self.whole.storeys
        those = [(None, tr("The whole structure"))] + [
            (g.key, g.name + (f" · {names.get(g.storey)}"
                              if g.kind == "beams" else ""))
            for g in self.whole.groups]
        box.addWidget(self.row(tr("Report of"), self.choice(
            self._key, those, self.of, tr("Report of")), None, self.button(
                tr("Save…"), self._save, tr("As a PDF, a page for the browser "
                                            "or a table for a spreadsheet"))))
        if self._key is None:
            box.addWidget(self.row(*(self.check(
                k in self._parts, lambda on, k=k: self._part(k, on), tr(
                    words)) for k, words in list(calc_report.PARTS.items())[
                        :4]), None))
            box.addWidget(self.row(*(self.check(
                k in self._parts, lambda on, k=k: self._part(k, on), tr(
                    words)) for k, words in list(calc_report.PARTS.items())[
                        4:]), None))
            floors = self._floors()
            ends = self._from or (floors[0][0], floors[-1][0])
            box.addWidget(self.row(
                tr("What goes by storey, from"), self.choice(
                    ends[0], floors, lambda k: self._end(0, k), tr("From")),
                tr("to"), self.choice(ends[1], floors, lambda k: self._end(
                    1, k), tr("to")), self.check(
                        self._deduct, self._take_off, tr(
                            "Openings taken off the formwork")), None))
        text = QTextBrowser()
        text.setHtml(self._html)
        text.setAccessibleName(tr("Calculation Report"))
        box.addWidget(text, 1)

    def _save(self) -> None:
        path, _kind = QFileDialog.getSaveFileName(
            self, tr("Save…"), (self._key[1] if self._key else tr(
                "Report of the Structure")) + ".pdf", FILES())
        if path:
            calc_report.saved(self._html, path)
