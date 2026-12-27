# SPDX-License-Identifier: GPL-3.0-or-later
"""The phases of the work: their order, the filters that say what a view shows
of each status, and how each status is drawn."""
from __future__ import annotations

from core import bim_phases
from core.bim_phases import DISPLAYS, STATUSES
from core.i18n import tr
from views.engine_dialog import EngineDialog


def _free(names, make) -> str:
    """The first ``make(n)`` that none of ``names`` has."""
    taken = {n.casefold() for n in names}
    return next(name for n in range(1, 10_000)
                if (name := make(n)).casefold() not in taken)


class PhasesDialog(EngineDialog):
    def __init__(self, window) -> None:
        link = window.viewport.scene.bim
        self._picked = bim_phases.phases(link)[-1]["id"]
        self._into = None
        super().__init__(window, link.word("dlg-phases"), (980, 540), [
            (link.word("ph-tab-phases"), "phases"),
            (link.word("ph-tab-filters"), "filters"),
            (link.word("ph-tab-graphics"), "graphics")])

    def phases(self, box) -> None:
        link, rows = self.link, bim_phases.phases(self.link)
        if self._picked not in {p["id"] for p in rows}:
            self._picked = rows[-1]["id"]
        self.hint(box, self.word("ph-phases-hint"))

        def add(before=None) -> None:
            made = self.do("phase_create", before=before, name=_free(
                [p["name"] for p in rows],
                lambda n: self.word("ph-default-name", n=n)))
            if made:
                self._picked = made["id"]
                self.refresh()
        box.addWidget(self.row(
            None, self.button(self.word("ph-insert"), lambda: add(
                self._picked), self.word("ph-insert-tip")),
            self.button(self.word("ph-add"), add, self.word("ph-add-tip"))))
        table = self.grid(box, [
            "#", self.word("prop-name"), self.word("ph-description"),
            self.word("ph-built"), self.word("ph-demolished"), ""], (1, 2))
        for k, p in enumerate(rows):
            def put(p=p, **what):
                self._picked = p["id"]
                self.do("phase_set", phase=p["id"], **what)
            self.line(
                table, str(k + 1),
                self.edit(p["name"], lambda t, put=put: put(name=t),
                          self.word("prop-name")),
                self.edit(p["description"], lambda t, put=put: put(
                    description=t), self.word("ph-description")),
                str(p["created"]), str(p["demolished"]), self.row(
                    self.small("chevron-up", self.word("ph-earlier"),
                               lambda put=put, k=k: put(index=k - 1), k > 0),
                    self.small("chevron-down", self.word("ph-later"),
                               lambda put=put, k=k: put(index=k + 1),
                               k + 1 < len(rows))))
        at = next(k for k, p in enumerate(rows) if p["id"] == self._picked)
        table.selectRow(at)
        table.currentCellChanged.connect(
            lambda r, *_a: r >= 0 and self._pick(rows[r]["id"]))
        self._deleting(box, rows, at)
        phase, chosen = link.phase
        box.addWidget(self.row(
            tr("The model shows"), self.choice(phase, [
                (None, tr("The last phase")), *(
                    (p["id"], p["name"]) for p in rows)],
                lambda v: self.do(bim_phases.show(v, chosen)),
                tr("The model shows")),
            self.word("prop-phase-filter"), self.choice(chosen, [
                (None, tr("What stands at its end")), *(
                    (f["id"], f["name"])
                    for f in bim_phases.filters(link))],
                lambda v: self.do(bim_phases.show(phase, v)),
                self.word("prop-phase-filter")), None))

    def _pick(self, phase: int) -> None:
        # Not now: the table that says so would go away under its feet.
        if phase != self._picked:
            self._picked = phase
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self, self.refresh)

    def _deleting(self, box, rows, at: int) -> None:
        """A phase in use hands its elements and its views to another."""
        others = [(p["id"], p["name"]) for p in rows
                  if p["id"] != self._picked]
        if self._into not in dict(others):
            self._into = rows[at - 1 if at else 1]["id"] if others else None

        def into(v) -> None:
            self._into = v
            self.refresh()
        box.addWidget(self.row(
            self.word("ph-merge-into"), self.choice(
                self._into, others, into, self.word("ph-merge-into")), None,
            self.button(self.word("ph-delete", name=rows[at]["name"]),
                        lambda: self.do("phase_delete", phase=self._picked,
                                        merge_into=self._into),
                        on=bool(others))))

    def filters(self, box) -> None:
        rows = bim_phases.filters(self.link)
        self.hint(box, self.word("ph-filters-hint"))
        box.addWidget(self.row(None, self.button(
            self.word("ph-new-filter"), lambda: self.do(
                "phase_filter_create", name=_free(
                    [f["name"] for f in rows], lambda n: self.word(
                        "ph-default-filter-name", n=n))))))
        table = self.grid(box, [self.word("prop-name"), *(
            self.word("phase-status-" + s) for s in STATUSES), ""])
        shows = [(d, self.word("phase-display-" + d.replace("_", "-")))
                 for d in DISPLAYS]
        for f in rows:
            def put(f=f, **what):
                self.do("phase_filter_set", filter=f["id"], **what)
            self.line(
                table, self.edit(f["name"], lambda t, put=put: put(name=t),
                                 self.word("prop-name")),
                *(self.choice(f[s], shows, lambda v, s=s, put=put: put(
                    **{s: v}), f"{f['name']} · "
                    + self.word("phase-status-" + s)) for s in STATUSES),
                self.small("delete", self.word("ph-delete-filter"),
                           lambda f=f: self.do("phase_filter_delete",
                                               filter=f["id"])))

    def graphics(self, box) -> None:
        self.hint(box, self.word("ph-graphics-hint"))
        known = self.link.query("phase_graphics_get")
        table = self.grid(box, [self.word("ph-status"),
                                *self.override_heads(), ""], ())
        for s in STATUSES:
            self.line(table, self.word("phase-status-" + s),
                      *self.override_cells(known[s], lambda change, s=s:
                                           self.do("phase_graphics_set",
                                                   status=s,
                                                   overrides=change)),
                      self.button(self.word("vg-reset"), lambda s=s: self.do(
                          "phase_graphics_set", status=s, reset=True),
                          on=bool(known[s])))
