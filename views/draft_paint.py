# SPDX-License-Identifier: GPL-3.0-or-later
"""Paints the strokes of core/drafting.py, in millimetres of paper."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QPainterPath, QPen,
                           QPolygonF)

from core import drafting


def _pen(color: str, width: float, dash: str = "") -> QPen:
    pen = QPen(QColor(color), max(width, .05))
    pen.setJoinStyle(Qt.MiterJoin)
    pen.setCapStyle(Qt.FlatCap)
    if drafting.DASHES.get(dash):
        pen.setDashPattern([v / max(width, .05) for v in
                            drafting.DASHES[dash]])
    return pen


def _polygon(points) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in points])


@lru_cache(maxsize=1)
def _titles() -> str:
    """The family of the titles, read from the files of the program."""
    from core.paths import app_root
    path = app_root() / "resources" / "fonts" / "Montserrat-Regular.ttf"
    some = QFontDatabase.applicationFontFamilies(
        QFontDatabase.addApplicationFont(str(path)))
    return some[0] if some else "Arial"


def _text(painter, mark) -> None:
    _k, x, y, words, height, color, align, bold, angle, backed, *face = mark
    font = QFont(_titles() if face else "Arial")
    font.setPixelSize(100)
    if not face:
        font.setStretch(int(drafting.NARROW * 100))
    font.setBold(bold)
    # The capitals of Montserrat are .70 of its size.
    size = height / (.70 if face else drafting.CAPITAL) / 100
    wide = drafting.text_width(words, height, bold, *face)
    left = {"left": 0.0, "center": -wide / 2, "right": -wide}[align]
    painter.save()
    painter.translate(x, y)
    painter.rotate(angle)
    if backed:
        painter.fillRect(QRectF(left - .5, -height - .4, wide + 1,
                                height * 1.3 + .4), Qt.white)
    # As wide as it was counted, whatever the font of the machine is; that
    # of the titles comes with the program, and is no wider than counted.
    painter.setFont(font)
    got = painter.fontMetrics().horizontalAdvance(words) * size
    fit = wide / got if got > 0 else 1.0
    if face and fit > 1:
        left += {"left": 0.0, "center": .5, "right": 1.0}[align] * (
            wide - got)
        fit = 1.0
    painter.translate(left, 0)
    painter.scale(size * fit, size)
    painter.setPen(QColor(color))
    painter.drawText(QPointF(0, 0), words)
    painter.restore()


def paint(painter, marks) -> None:
    """The strokes, in their order."""
    for mark in marks:
        kind = mark[0]
        if kind == "text":
            _text(painter, mark)
            continue
        painter.setBrush(Qt.NoBrush)
        if kind == "line":
            _k, points, color, width, closed, fill, dash = mark
            painter.setPen(_pen(color, width, dash) if width > 0
                           else Qt.NoPen)
            if fill:
                painter.setBrush(QColor(fill))
            (painter.drawPolygon if closed else painter.drawPolyline)(
                _polygon(points))
        elif kind == "circle":
            _k, x, y, r, color, width, fill = mark
            painter.setPen(_pen(color, width))
            if fill:
                painter.setBrush(QColor(fill))
            painter.drawEllipse(QPointF(x, y), r, r)
        elif kind == "hatch":
            painter.setPen(_pen(mark[2], .1))
            for a, b in drafting.strokes(mark):
                painter.drawLine(QPointF(*a), QPointF(*b))
        elif kind == "cut":
            sand, stones = drafting.grains(mark)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(mark[2]))
            painter.drawPolygon(_polygon(mark[1]))
            painter.setBrush(QColor("#4a5056"))
            dots = QPainterPath()
            for x, y in sand:
                dots.addEllipse(QPointF(x, y), .09, .09)
            painter.drawPath(dots)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(_pen("#4a5056", .1))
            for points in stones:
                painter.drawPolygon(_polygon(points))
