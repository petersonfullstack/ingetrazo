# SPDX-License-Identifier: GPL-3.0-or-later
"""The window that looks for sections neither short nor more than is needed
(core/calc_adjust.py): how it goes, what it proposes with what it saves, and
what the user takes of it."""
from __future__ import annotations

import queue

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QLabel, QProgressBar

from core import calc_adjust, calc_criteria, presize
from core.i18n import tr
from views.calc_dialogs import number_text
from views.design_dialogs import percent
from views.load_dialogs import AMBER, GREEN, RED, ModelDialog

KINDS = {"beam": "Beams", "column": "Structural columns", "slab": "Slabs",
         "footing": "Foundations", "steel": "Steel structure"}


GOAL_KEY = "calc/goal"


def goal() -> float:
    """How much of a section the user wants used at the least."""
    return float(QSettings().value(GOAL_KEY, calc_adjust.GOAL))


class AdjustDialog(ModelDialog):
    def __init__(self, window) -> None:
        self._work: calc_adjust.Adjusting | None = None
        self._found: calc_adjust.Outcome | None = None
        self._goal = goal()
        #: The document the search was made of.
        self._of = None
        self._sorts = set(KINDS)
        self._off: set = set()
        self._told: tuple = ("", "")
        self._bar = None
        self._turn = 0
        super().__init__(window, tr("Adjust the Sections"), (1180, 760))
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
        self._bar = None
        if not self.ready(box):
            return
        going = self._work is not None
        self.hint(box, tr(
            "Each size is tried on a copy of the project, calculated and "
            "designed again, till nothing changes. Under the goal a smaller "
            "one is tried; nothing changes here until you take it."))
        start = self.button(tr("Cancel") if going else tr("Look for them"),
                            self._stop if going else self._begin)
        start.setObjectName("" if going else "main")
        box.addWidget(self.row(
            start, tr("Use at least"), self.number(
                self._goal * 100, self._aim, 30, 99, " %", 0, tr(
                    "Use at least")), tr("of"), *(self.check(
                        k in self._sorts, lambda on, k=k: self._sort(k, on),
                        tr(words)) for k, words in KINDS.items()), None))
        if going:
            self._bar = QProgressBar()
            self._bar.setRange(0, calc_adjust.ROUNDS)
            self._bar.setValue(self._turn)
            self._bar.setTextVisible(False)
            self._bar.setFixedHeight(7)
            box.addWidget(self._bar)
        text, ink = self._told
        label = QLabel(f"<b>{text}</b>")
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {ink}" if ink else "")
        box.addWidget(label)
        if self._found is None:
            box.addStretch(1)
            return
        self._table(box, self._found)

    def _table(self, box, found) -> None:
        table = self.grid(box, ["", tr("Pieces"), tr("Now"), tr("Might be"),
                                tr("Used"), tr("Then"), tr(
                                    "What keeps it from being smaller")],
                          (1, 6))
        for c in found.cases:
            size = presize.Size(c.kind, c.name, c.pieces, c.now, c.size, "",
                                c.round)
            now, then = size.text
            used = "—" if c.first is None else percent(c.first)
            last = QLabel("—" if c.used is None else percent(c.used))
            if c.used is not None:
                last.setStyleSheet("color: " + (RED if c.used > 1 else GREEN
                                                if c.used >= self._goal
                                                else AMBER))
            self.line(table, self.check(
                c.key not in self._off, lambda on, k=c.key: self._tick(k, on),
                "", c.name) if size.changes else "✓",
                f"{tr(KINDS[c.kind])}: {c.name}", now,
                then if size.changes else tr("as it is"), used, last,
                " · ".join(dict.fromkeys(t for t in (c.stops, c.rules)
                                         if t)))
        if any(z.kind == "steel" for z in found.sizes):
            self.hint(box, tr("With other profiles, make the joints anew: "
                              "their plates are not of the search."))
        chosen = self._chosen()
        prices = calc_criteria.prices(self._scene)
        parts = []
        for key, name, unit, places in (
                ("concrete", tr("concrete"), "m³", 2),
                ("formwork", tr("formwork"), "m²", 1),
                ("steel", tr("steel"), "kg", 0),
                ("profile", tr("profiles"), "kg", 0)):
            if key == "profile" and not found.before[key]:
                continue
            a, b = found.before[key], found.after[key]
            parts.append(f"{name}: {number_text(a, places)} → "
                         f"<b>{number_text(b, places)}</b> {unit}")
        waste = calc_criteria.shown(self._scene)["waste"]
        a, b = (calc_adjust.money(x, prices, waste) for x in (
            found.before, found.after))
        if a is not None and b is not None:
            parts.append(f"{tr('cost')}: {number_text(a, 0)} → "
                         f"<b>{number_text(b, 0)}</b>")
        box.addWidget(QLabel(" · ".join(parts)))
        use = self.button(tr("Use the {n} ticked", n=len(chosen)),
                          lambda: self._use(chosen), tr(
                              "Their types change in the project, in one "
                              "step; calculate and design again after"),
                          bool(chosen))
        use.setObjectName("main")
        box.addWidget(self.row(None, use))

    def _chosen(self) -> list:
        return [z for z in self._found.sizes
                if (z.kind, z.pieces) not in self._off]

    # ---- said by the user ---------------------------------------------------------------------
    def _aim(self, value: float) -> None:
        self._goal = value / 100
        QSettings().setValue(GOAL_KEY, self._goal)
        self.later()

    def _sort(self, key: str, on) -> None:
        (self._sorts.add if on else self._sorts.discard)(key)
        self.later()

    def _tick(self, key, on) -> None:
        (self._off.discard if on else self._off.add)(key)
        self.later()

    def _this(self) -> tuple:
        return id(self._scene), self.link.project["revision"]

    def read(self) -> None:
        super().read()
        if self._found is not None and self._of != self._this():
            self._found = None
            self._told = tr("The project changed since they were looked for: "
                            "look for them again."), AMBER

    def _use(self, chosen) -> None:
        if self._of != self._this():
            self.later()
            return
        if self.apply(presize.apply(chosen)):
            self._found = None
            self._told = tr("{n} sizes changed: calculate and design again.",
                            n=len(chosen)), GREEN
            self.later()

    # ---- the search -----------------------------------------------------------------------------
    def _begin(self) -> None:
        if not self.structure.ready:
            self._told = tr("The structure cannot be calculated yet: see "
                            "Check the Structure."), RED
            self.later()
            return
        self._of = self._this()
        twin, history = calc_adjust.copied(self._scene)
        self._work = calc_adjust.Adjusting(twin, history, self._goal, tuple(
            self._sorts))
        self._found, self._off, self._turn = None, set(), 0
        self._told = tr("Calculating it as it is…"), ""
        self._work.start()
        self._poll.start()
        self.refresh()

    def _stop(self) -> None:
        if self._work is not None:
            self._work.stop()

    def _hear(self) -> None:
        if self._work is None:
            return
        while True:
            try:
                what, *more = self._work.events.get_nowait()
            except queue.Empty:
                return
            if what == "round":
                self._turn, steps = more
                self._told = tr("Round {k}: {n} sizes to try", k=self._turn,
                                n=len(steps)), ""
                self.later()
                continue
            self._work = None
            self._poll.stop()
            if what == "done":
                self._found = more[0]
                n = len(self._found.sizes)
                if self._of != self._this():
                    self._found = None
                    self._told = tr("The project changed since they were "
                                    "looked for: look for them again."), AMBER
                elif self._found.short:
                    self._told = tr("{names} do not pass at any size tried",
                                    names=", ".join(self._found.short)), RED
                elif self._found.cut:
                    self._told = tr("{n} sizes to change, and all of it "
                                    "passes with them; it stopped at the "
                                    "most rounds: look again after using "
                                    "them.", n=n), AMBER
                elif n:
                    self._told = tr("{n} sizes to change; all of it passes "
                                    "with them.", n=n), GREEN
                else:
                    self._told = tr("The sections are as they should be."), \
                        GREEN
            elif what == "wrong":
                self._told = more[0], RED
            else:
                self._told = tr("Cancelled: nothing changed."), AMBER
            self.later()
            return
