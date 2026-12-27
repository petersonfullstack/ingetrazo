# SPDX-License-Identifier: GPL-3.0-or-later
"""The section of a road by stretches: from a station on it is another —
wider, with a walk or without — and lanes that open and close beside it, such
as a bus stop. Two tables to type in, in the panel under the view."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QSplitter,
                               QVBoxLayout, QWidget)

from core import roads
from core.i18n import tr
from core.units import localized
from views.road_plot import Table, typed_number

SPANS = ("from", "width", "left", "right", "walk", "shoulder")
WIDTHS = ("side", "from", "to", "extra", "taper")


def _yes(text: str) -> bool:
    return text.strip().lower()[:1] in (tr("Yes").lower()[:1], "y", "1", "x")


class StretchPage(QWidget):
    def __init__(self, dock) -> None:
        super().__init__()
        self._dock = dock
        self.spans = Table([
            tr("From the station"), tr("Width of the paving"),
            tr("Walk at the left"), tr("Walk at the right"),
            tr("Width of the walk"), tr("Shoulder")], self._span)
        self.widths = Table([
            tr("Side"), tr("From the station"), tr("To the station"),
            tr("Wider by"), tr("Length it opens in")], self._width)
        split = QSplitter(Qt.Horizontal)
        for title, table, add, drop in (
                (tr("Another section from a station on"), self.spans,
                 self._add_span, lambda: self._drop("spans", self.spans)),
                (tr("Wider along a stretch"), self.widths,
                 self._add_width, lambda: self._drop("widths",
                                                     self.widths))):
            page = QWidget()
            col = QVBoxLayout(page)
            col.setContentsMargins(0, 0, 0, 0)
            bar = QHBoxLayout()
            bar.addWidget(QLabel(title), 1)
            for text, act in ((tr("Add"), add), (tr("Remove"), drop)):
                button = QPushButton(text)
                button.clicked.connect(lambda _on=False, act=act: act())
                bar.addWidget(button)
            col.addLayout(bar)
            col.addWidget(table, 1)
            split.addWidget(page)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(split, 1)

    def _data(self):
        return roads.data(self._dock.road) if self._dock.road else None

    def refresh(self) -> None:
        d = self._data()
        self.setEnabled(d is not None)

        def said(value):
            if isinstance(value, bool):
                return tr("Yes") if value else tr("No")
            return localized(f"{value:.2f}")
        rows = [] if d is None else [
            [said({**d, **s}[key]) for key in SPANS] for s in d["spans"]]
        self.spans.fill(rows)
        self.widths.fill([] if d is None else [[
            tr("Left") if w["side"] == "L" else tr("Right"),
            *(said(w[key]) for key in WIDTHS[1:])] for w in d["widths"]])

    def _send(self, key: str, rows) -> None:
        dock = self._dock
        dock._window.run_bim(roads.EditRoadCommand(
            dock.terrain, dock.road, **{key: rows}))
        dock.refresh(True)

    def _middle(self, d) -> float:
        return round(d["start"] + roads.length_of(d) / 2, 1)

    def _add_span(self) -> None:
        d = self._data()
        if d is not None:
            self._send("spans", sorted([*d["spans"], {
                key: d[key] if key != "from" else self._middle(d)
                for key in SPANS}], key=lambda s: s["from"]))

    def _add_width(self) -> None:
        d = self._data()
        if d is not None:
            a = self._middle(d)
            self._send("widths", [*d["widths"], {
                "side": "R", "from": a, "to": a + 15.0, "extra": 2.5,
                "taper": 10.0}])

    def _drop(self, key: str, table) -> None:
        d = self._data()
        gone = {i.row() for i in table.selectionModel().selectedRows()}
        if d is not None and gone:
            self._send(key, [s for k, s in enumerate(d[key])
                             if k not in gone])

    def _span(self, item) -> None:
        d = self._data()
        key = SPANS[item.column()]
        value = (_yes(item.text()) if key in ("left", "right")
                 else typed_number(item.text()))
        if value is None or (key == "width" and value < 0.5):
            self.refresh()
            return
        self._send("spans", sorted([
            {**s, key: value} if k == item.row() else s
            for k, s in enumerate(d["spans"])], key=lambda s: s["from"]))

    def _width(self, item) -> None:
        d = self._data()
        key = WIDTHS[item.column()]
        value = (("L" if item.text().strip().lower().startswith(
            (tr("Left").lower()[0], "l")) else "R") if key == "side"
            else typed_number(item.text()))
        rows = [{**w, key: value} if k == item.row() else w
                for k, w in enumerate(d["widths"])]
        w = rows[item.row()]
        if value is None or w["to"] <= w["from"] or w["taper"] < 0:
            self.refresh()
            return
        self._send("widths", rows)
