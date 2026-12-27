# SPDX-License-Identifier: GPL-3.0-or-later
"""What the pages of the panel under the view (views/road_panel.py) are made
of: a frame to draw distances and heights in, and a table."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QTableWidget,
                               QTableWidgetItem, QWidget)

from core.units import localized
from views import theme
from views.profile_panel import _nice_ticks

LEFT, RIGHT, TOP, BOTTOM = 52, 18, 22, 26


class Plot(QWidget):
    """Distances across, heights up: what the profile and a cross section are
    drawn on."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(160)
        self.setMouseTracking(True)
        self._over = (0.0, 1.0, 0.0, 1.0)

    def frame(self) -> QRectF:
        return QRectF(LEFT, TOP, max(self.width() - LEFT - RIGHT, 10),
                      max(self.height() - TOP - BOTTOM, 10))

    def fit(self, across, heights) -> None:
        x0, x1 = min(across), max(across)
        z0, z1 = min(heights), max(heights)
        room = max((z1 - z0) * 0.12, 0.25)
        self._over = (x0, max(x1, x0 + 0.01), z0 - room, z1 + room)

    def spot(self, x, z) -> QPointF:
        f, (x0, x1, z0, z1) = self.frame(), self._over
        return QPointF(f.left() + (x - x0) / (x1 - x0) * f.width(),
                       f.bottom() - (z - z0) / (z1 - z0) * f.height())

    def read(self, at) -> tuple:
        f, (x0, x1, z0, z1) = self.frame(), self._over
        return (x0 + (at.x() - f.left()) / f.width() * (x1 - x0),
                z0 + (f.bottom() - at.y()) / f.height() * (z1 - z0))

    def taller(self) -> float:
        """How many times the heights are stretched against the distances."""
        f, (x0, x1, z0, z1) = self.frame(), self._over
        return (f.height() / (z1 - z0)) / (f.width() / (x1 - x0))

    def grid(self, p: QPainter, name) -> None:
        look = theme.tokens()
        f, (x0, x1, z0, z1) = self.frame(), self._over
        p.fillRect(self.rect(), QColor(look["canvas"]))
        faint, ink = QColor(look["line"]), QColor(look["muted"])
        for z in _nice_ticks(z0, z1, 5):
            y = self.spot(x0, z).y()
            p.setPen(QPen(faint, 1))
            p.drawLine(QPointF(f.left(), y), QPointF(f.right(), y))
            p.setPen(ink)
            p.drawText(QRectF(0, y - 9, LEFT - 6, 18),
                       Qt.AlignRight | Qt.AlignVCenter, localized(f"{z:g}"))
        for x in name["at"]:
            if not x0 - 1e-6 <= x <= x1 + 1e-6:
                continue
            at = self.spot(x, z0)
            p.setPen(QPen(faint, 1))
            p.drawLine(QPointF(at.x(), f.top()), QPointF(at.x(), f.bottom()))
            p.setPen(ink)
            p.drawText(QRectF(at.x() - 50, f.bottom() + 4, 100, 18),
                       Qt.AlignCenter, name["say"](x))
        p.setPen(QPen(QColor(look["line_strong"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(f)

    def line(self, p, points, pen) -> None:
        p.setPen(pen)
        run = []
        for x, z in [*points, (0, None)]:
            if z is None:
                if len(run) > 1:
                    p.drawPolyline(QPolygonF(run))
                run = []
            else:
                run.append(self.spot(x, z))


class Table(QTableWidget):
    def __init__(self, heads, edited=None) -> None:
        super().__init__(0, len(heads))
        self.setHorizontalHeaderLabels(heads)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(24)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setAlternatingRowColors(True)
        self._busy = False
        if edited is None:
            self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        else:
            self.itemChanged.connect(
                lambda item: self._busy or edited(item))

    def fill(self, rows, locked=()) -> None:
        self._busy = True
        self.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter if c
                                      else Qt.AlignLeft | Qt.AlignVCenter)
                if (r, c) in locked:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.setItem(r, c, item)
        self._busy = False


def typed_number(text: str):
    """A number as typed; a station may be ``5 + 12,50``."""
    text = text.replace("−", "-").replace("%", "").strip()
    try:
        if "+" in text[1:]:
            stake, over = text.split("+", 1)
            return float(stake) * 20 + float(over.replace(",", "."))
        return float(text.replace(",", "."))
    except ValueError:
        return None
