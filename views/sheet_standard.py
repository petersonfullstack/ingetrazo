# SPDX-License-Identifier: GPL-3.0-or-later
"""The standard of the sheets of the user: how the tables and the drawings
look, kept in a file for the next works."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFileDialog, QGridLayout, QLabel

from core import calc_sheets, sheet_tables
from core.i18n import tr
from views.load_dialogs import GREEN, RED

#: What of the document's sheets a standard says: how they are, and not of
#: which pieces.
STANDARD = ("look", "scales", "below", "coordinates", "pulled", "bends",
            "margins", "block", "pens", "layers", "no_lists", "maps",
            "details")
TINTS = {"head": "Heads", "words": "Words on the heads",
         "names": "Names of the pieces", "every": "Every other row",
         "grid": "Lines of the tables"}
SIZES = {"text": ("Height of the words", 1.2, 5.0, " mm"), "row": ("Height of the rows", 2.5, 12.0,
                                                     " mm"),
         "waste": ("More that is bought", 0.0, 50.0, " %"),
         "bar": ("Length a bar is sold in", 6.0, 18.0, " m")}


class SheetStandard:
    """The page of :class:`views.structure_sheets.SheetsDialog` where the user
    says how the sheets look."""

    # ---- the standard -------------------------------------------------------------------
    def standard(self, box) -> None:
        look = {**sheet_tables.LOOK, **(self._said().get("look") or {})}

        def say(**change) -> None:
            now = {**(self._said().get("look") or {}), **change}
            self._say(look={k: v for k, v in now.items()
                            if v != sheet_tables.LOOK.get(k)} or None)
            self.later()
        self.hint(box, tr(
            "How the tables and the sheets look from now on. Keep it in a "
            "file to use it in other works."))
        box.addWidget(self.row(tr("Colours"), *(
            w for k, words in TINTS.items() for w in (self._tint(
                look[k], lambda v, k=k: say(**{k: v}), tr(words)), tr(words))),
            None))
        cells = []
        for k, (words, low, high, unit) in SIZES.items():
            part = 100 if k == "waste" else 1
            cells += [tr(words), self.number(
                look[k] * part, lambda v, k=k, part=part: say(**{
                    k: round(v / part, 4)}), low, high, unit, 1, tr(words))]
        box.addWidget(self.row(*cells, None))
        box.addWidget(self.row(self.check(
            look["rules"], lambda on: say(rules=bool(on)), tr(
                "Dashed lines between the drawings")), None))
        grid = QGridLayout()
        for r, (what, have) in enumerate(sheet_tables.COLUMNS.items()):
            shown = sheet_tables.columns_of({"what": what}, look)
            words, _w = sheet_tables.heads(what, list(have), look)

            def tick(key, on, what=what, have=have, shown=shown) -> None:
                now = [k for k in have if (k in shown and k != key)
                       or (k == key and on)]
                if now:
                    say(columns={**(look.get("columns") or {}), what: now})
            grid.addWidget(QLabel(tr(sheet_tables.LIVE[what])), r, 0)
            for c, (k, w) in enumerate(zip(have, words)):
                grid.addWidget(self.check(k in shown, lambda on, k=k,
                                          tick=tick: tick(k, on), w), r, c + 1)
        grid.setColumnStretch(12, 1)
        box.addLayout(grid)
        there = calc_sheets.ours(self._scene)
        box.addWidget(self.row(
            self.button(tr("Save the standard…"), self._save_standard),
            self.button(tr("Use a standard…"), self._use_standard),
            self.button(tr("As the program has it"), lambda: (self._say(
                look=None), self.later())),
            self.button(tr("Put it on the {n} sheets there are", n=len(
                there)), lambda: self._dress(there), "", bool(there)), None))
        self.told(box, *self._told)
        box.addStretch(1)

    def _tint(self, value: str, send, name: str):
        from views.color_dialog import get_color

        def ask() -> None:
            got = get_color(QColor(value), self, name)
            if got.isValid():
                send(got.name())
        button = self.button("", ask, name)
        button.setAccessibleName(name)
        button.setFixedWidth(34)
        button.setStyleSheet(f"background: {value}; border: 1px solid #888")
        return button

    def _save_standard(self) -> None:
        path, _filter = QFileDialog.getSaveFileName(
            self, tr("Save the standard…"), "", "JSON (*.json)")
        if path:
            self.write_standard(Path(path).with_suffix(".json"))

    def write_standard(self, path: Path) -> None:
        said = {k: v for k, v in self._said().items() if k in STANDARD}
        try:
            path.write_text(json.dumps({"sheets": said, "paper": self._paper,
                                        "prefix": self._prefix},
                                       ensure_ascii=False, indent=1),
                            encoding="utf-8")
            self._told = tr("Saved in {name}.", name=path.name), GREEN
        except OSError as why:
            self._told = str(why), RED
        self.later()

    def _use_standard(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, tr("Use a standard…"), "", "JSON (*.json)")
        if path:
            self.read_standard(Path(path))

    def read_standard(self, path: Path) -> None:
        try:
            got = json.loads(path.read_text(encoding="utf-8"))
            said, paper = got["sheets"], str(got["paper"])
            calc_sheets.size_of(paper)
            if not isinstance(said, dict):
                raise TypeError
        except (OSError, ValueError, KeyError, TypeError):
            self._told = tr("{name} is not a standard of sheets.",
                            name=path.name), RED
            self.later()
            return
        self._say(**{k: said.get(k) for k in STANDARD})
        self._keep("prefix", str(got.get("prefix") or "EST"))
        self._keep("paper", paper)
        self._told = tr("The standard of {name} is in use.",
                        name=path.name), GREEN
        self.later()
