# SPDX-License-Identifier: GPL-3.0-or-later
"""How the **Project** tab looks: rows with air that round under the pointer,
thin line icons, a switch and one accent. Every colour comes from the palette
and the accent in force, so each theme has it."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFrame,
                               QStyledItemDelegate, QTableWidget, QTreeWidget)

from views.theme import accent_color

ROW, HEAD = 30, 34          # a view's or level's row, a discipline's
RADIUS = 7.0

SHEET = """
QWidget#project_page {{ background: palette(window); }}
QFrame#new_level {{ background: palette(base);
    border: 1px solid palette(light); border-radius: 9px; }}
QFrame#new_level[typing="true"] {{ border-color: rgb({accent_rgb}); }}
QFrame#new_level QLineEdit {{ background: transparent; border: none;
    padding: 0 4px; }}
QFrame#new_level QFrame {{ background: palette(light); border: none; }}
QPushButton#add_level {{ background: rgb({accent_rgb});
    color: {accent_text}; border: none; border-radius: 6px;
    padding: 0 14px; font-weight: 600; }}
QPushButton#add_level:hover {{ background: rgba({accent_rgb}, 215); }}
QPushButton#add_level:pressed {{ background: rgba({accent_rgb}, 170); }}
QFrame#kinds {{ background: palette(base); border-radius: 8px; }}
QFrame#kinds QPushButton {{ background: transparent; border: none;
    border-radius: 6px; color: {muted}; }}
QFrame#kinds QPushButton:hover {{ color: palette(window-text); }}
QFrame#kinds QPushButton:checked {{ background: rgba({accent_rgb}, 46);
    color: palette(window-text); font-weight: 600; }}
QFrame#kinds QPushButton:focus {{ border: 1px solid rgb({accent_rgb}); }}
QTableWidget, QTreeWidget {{ background: transparent; border: none; }}
QTableWidget QLineEdit {{ background: palette(base);
    border: 1px solid rgb({accent_rgb}); border-radius: 5px;
    padding: 0 4px; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: rgba(128, 138, 150, 90);
    border-radius: 3px; margin: 1px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: rgba(128, 138, 150, 160); }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
"""


def _with_alpha(color, alpha: int) -> QColor:
    out = QColor(color)
    out.setAlpha(alpha)
    return out


def ink(widget, strength: int = 255) -> QColor:
    """The text's colour, as strong as asked."""
    return _with_alpha(widget.palette().color(QPalette.WindowText), strength)


def heading_font(widget) -> QFont:
    font = QFont(widget.font())
    font.setPointSizeF(font.pointSizeF() + 1.5)
    font.setWeight(QFont.DemiBold)
    return font


# ---- icons: lines on a 16 x 16 square ---------------------------------------
def _lines(*runs):
    path = QPainterPath()
    for run in runs:
        path.moveTo(*run[0])
        for at in run[1:]:
            path.lineTo(*at)
    return path


def _ovals(*boxes):
    path = QPainterPath()
    for box in boxes:
        path.addEllipse(QRectF(*box))
    return path


def _drop():
    path = QPainterPath(QPointF(8, 1.8))
    path.cubicTo(8, 1.8, 3.2, 7, 3.2, 9.9)
    path.cubicTo(3.2, 12.6, 5.3, 14.4, 8, 14.4)
    path.cubicTo(10.7, 14.4, 12.8, 12.6, 12.8, 9.9)
    path.cubicTo(12.8, 7, 8, 1.8, 8, 1.8)
    return path


def _gear():
    from math import cos, pi, sin
    path = _ovals((4, 4, 8, 8), (6.6, 6.6, 2.8, 2.8))
    for k in range(8):
        x, y = cos(k * pi / 4), sin(k * pi / 4)
        path.moveTo(8 + 4 * x, 8 + 4 * y)
        path.lineTo(8 + 6.4 * x, 8 + 6.4 * y)
    return path


ICONS = {
    "Architecture": lambda: _lines(
        ((1.8, 7.8), (8, 2.2), (14.2, 7.8)),
        ((3.6, 6.4), (3.6, 13.8), (12.4, 13.8), (12.4, 6.4)),
        ((6.5, 13.8), (6.5, 9.6), (9.5, 9.6), (9.5, 13.8))),
    "Coordination": lambda: _lines(
        ((8, 1.8), (14.2, 5), (8, 8.2), (1.8, 5), (8, 1.8)),
        ((1.8, 8), (8, 11.2), (14.2, 8)), ((1.8, 11), (8, 14.2), (14.2, 11))),
    "Electrical": lambda: _lines(
        ((9, 1.6), (3.4, 9.2), (7.6, 9.2), (7, 14.4), (12.6, 6.8),
         (8.4, 6.8), (9, 1.6))),
    "Mechanical": _gear,
    "Plumbing": _drop,
    "Structure": lambda: _lines(
        ((3, 2.2), (13, 2.2), (13, 4.6), (9.4, 4.6), (9.4, 11.4),
         (13, 11.4), (13, 13.8), (3, 13.8), (3, 11.4), (6.6, 11.4),
         (6.6, 4.6), (3, 4.6), (3, 2.2))),
    "plan": lambda: _lines(
        ((2.4, 2.4), (13.6, 2.4), (13.6, 13.6), (9.6, 13.6)),
        ((6.4, 13.6), (2.4, 13.6), (2.4, 2.4)),
        ((8, 2.4), (8, 7.6), (10.4, 7.6))),
    "site": lambda: _lines(
        ((1.8, 4), (6, 2.4), (10, 4), (14.2, 2.4), (14.2, 12), (10, 13.6),
         (6, 12), (1.8, 13.6), (1.8, 4)),
        ((6, 2.4), (6, 12)), ((10, 4), (10, 13.6))),
    "section": lambda: _lines(
        ((8, 1.6), (8, 4)), ((8, 6.8), (8, 9.2)), ((8, 12), (8, 14.4)),
        ((5.4, 4.6), (2.4, 4.6), (2.4, 11.4), (5.4, 11.4)),
        ((10.6, 4.6), (13.6, 4.6), (13.6, 11.4), (10.6, 11.4))),
    "3d": lambda: _lines(
        ((8, 1.8), (13.6, 4.9), (13.6, 11.1), (8, 14.2), (2.4, 11.1),
         (2.4, 4.9), (8, 1.8)), ((2.4, 4.9), (8, 8), (13.6, 4.9)),
        ((8, 8), (8, 14.2))),
    "close": lambda: _lines(((4.4, 4.4), (11.6, 11.6)),
                            ((11.6, 4.4), (4.4, 11.6))),
    "open": lambda: _lines(((4.4, 6.2), (8, 9.8), (11.6, 6.2))),
    "closed": lambda: _lines(((6.2, 4.4), (9.8, 8), (6.2, 11.6))),
}


def draw_icon(p: QPainter, name: str, rect, color, size: float = 16.0,
              width: float = 1.25) -> None:
    at = QRectF(rect).center()
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(at.x() - size / 2, at.y() - size / 2)
    p.scale(size / 16, size / 16)
    p.setPen(QPen(color, width * 16 / size, Qt.SolidLine, Qt.RoundCap,
                  Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(ICONS[name]())
    p.restore()


def draw_plate(p: QPainter, rect, color) -> None:
    """The rounded ground of a row."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(rect).adjusted(0, 1, 0, -1), RADIUS, RADIUS)
    p.restore()


class Switch(QCheckBox):
    """A check box drawn as its words and a switch."""

    W, H = 30, 17

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self) -> QSize:  # noqa: N802 — Qt override
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self.text()) + 10 + self.W,
                     max(fm.height(), self.H) + 6)

    minimumSizeHint = sizeHint

    def hitButton(self, pos) -> bool:  # noqa: N802 — Qt override
        return self.rect().contains(pos)

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on, live = self.isChecked(), self.isEnabled()
        track = QRectF(self.width() - self.W, (self.height() - self.H) / 2,
                       self.W, self.H)
        p.setPen(ink(self, 190 if live else 90))
        p.drawText(self.rect().adjusted(0, 0, -self.W - 10, 0),
                   Qt.AlignRight | Qt.AlignVCenter, self.text())
        p.setPen(QPen(accent_color(), 1.4) if self.hasFocus() else Qt.NoPen)
        p.setBrush(_with_alpha(accent_color(), 255 if live else 110) if on
                   else ink(self, 70 if live else 35))
        p.drawRoundedRect(track.adjusted(1, 1, -1, -1), self.H / 2, self.H / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 255 if live else 130))
        d = self.H - 6
        x = track.right() - d - 3 if on else track.left() + 3
        p.drawEllipse(QRectF(x, track.top() + 3, d, d))


# ---- the levels -------------------------------------------------------------
class _LevelDelegate(QStyledItemDelegate):
    def paint(self, p, option, index) -> None:
        table = self.parent()
        row, column = index.row(), index.column()
        hover = row == table.hover_row
        chosen = table.selectionModel().isRowSelected(row)
        if hover or chosen:
            p.save()
            p.setClipRect(option.rect)
            draw_plate(p, QRect(0, option.rect.y(), table.viewport().width(),
                                option.rect.height()),
                       ink(table, 26 if chosen else 14))
            p.restore()
        has_plan = bool(table.item(row, table.PLAN).data(Qt.UserRole))
        over = hover and column == table.hover_column
        if column == table.PLAN:
            draw_icon(p, "plan", option.rect,
                      accent_color() if has_plan
                      else ink(table, 170 if over else 60), 15)
        elif column == table.DELETE:
            if hover or chosen:
                draw_icon(p, "close", option.rect,
                          ink(table, 230 if over else 110), 14)
        else:
            name = column == table.NAME
            p.setFont(table.font())
            p.setPen(ink(table, (235 if name else 160) if has_plan else 120))
            rect = option.rect.adjusted(10 if name else 0, 0, -6, 0)
            text = table.fontMetrics().elidedText(
                index.data() or "", Qt.ElideRight, rect.width())
            p.drawText(rect, Qt.AlignVCenter | (
                Qt.AlignLeft if name else Qt.AlignRight), text)


class LevelTable(QTableWidget):
    """Name and height, typed over; then whether the level has a floor plan
    and the cross that deletes it, both one click."""

    NAME, HEIGHT, PLAN, DELETE = range(4)

    def __init__(self, empty: str) -> None:
        super().__init__(0, 4)
        self._empty = empty
        self.hover_row = self.hover_column = -1
        self.setFrameShape(QFrame.NoFrame)
        self.setShowGrid(False)
        self.horizontalHeader().hide()
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(ROW)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setItemDelegate(_LevelDelegate(self))
        self.setMouseTracking(True)

    def _hover(self, row: int, column: int) -> None:
        if (row, column) != (self.hover_row, self.hover_column):
            self.hover_row, self.hover_column = row, column
            self.viewport().setCursor(
                Qt.PointingHandCursor if column in (self.PLAN, self.DELETE)
                else Qt.ArrowCursor)
            self.viewport().update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        at = self.indexAt(event.position().toPoint())
        self._hover(at.row(), at.column())
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 — Qt override
        self._hover(-1, -1)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().paintEvent(event)
        if not self.rowCount():
            p = QPainter(self.viewport())
            p.setPen(ink(self, 110))
            p.drawText(self.viewport().rect().adjusted(10, 0, -6, 0),
                       Qt.AlignLeft | Qt.AlignVCenter, self._empty)


# ---- the views --------------------------------------------------------------
class _RowHeight(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:  # noqa: N802 — Qt override
        return QSize(option.rect.width(),
                     ROW if index.parent().isValid() else HEAD)


class ViewTree(QTreeWidget):
    """Disciplines, their kinds of view and the views. An item says its icon
    (``ICON``), whether it is the view shown (``SHOWN``) and whether its
    cross takes it off (``REMOVABLE``)."""

    ICON, SHOWN, REMOVABLE = (Qt.UserRole + n for n in (1, 2, 3))
    removeAsked = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._over = None              # the item under the pointer
        self._on_cross = False
        self.setFrameShape(QFrame.NoFrame)
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setIndentation(0)
        self.setExpandsOnDoubleClick(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setItemDelegate(_RowHeight(self))
        self.setMouseTracking(True)

    def _cross(self, item) -> QRect:
        row = self.visualItemRect(item)
        return QRect(self.viewport().width() - 28, row.y(), 28, row.height())

    def _hover(self, pos) -> None:
        item = self.itemAt(pos) if pos is not None else None
        on_cross = (item is not None and bool(item.data(0, self.REMOVABLE))
                    and self._cross(item).contains(pos))
        if item is not self._over or on_cross != self._on_cross:
            self._over, self._on_cross = item, on_cross
            self.viewport().setCursor(Qt.PointingHandCursor if on_cross
                                      else Qt.ArrowCursor)
            self.viewport().update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        self._hover(event.position().toPoint())
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 — Qt override
        self._hover(None)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        self._hover(event.position().toPoint())
        item = self._over
        if event.button() == Qt.LeftButton and item is not None:
            if self._on_cross:
                self._over = None          # the row is about to go
                self.removeAsked.emit(item)
                return
            if item.childCount():
                item.setExpanded(not item.isExpanded())
        super().mousePressEvent(event)

    def drawRow(self, p, option, index) -> None:  # noqa: N802 — Qt override
        item = self.itemFromIndex(index)
        row = QRect(0, option.rect.y(), self.viewport().width(),
                    option.rect.height())
        depth = 0
        up = item.parent()
        while up is not None:
            depth, up = depth + 1, up.parent()
        shown = bool(item.data(0, self.SHOWN))
        hover = item is self._over
        accent = accent_color()
        if shown:
            draw_plate(p, row, _with_alpha(accent, 40))
        elif hover or (item is self.currentItem() and self.hasFocus()):
            draw_plate(p, row, ink(self, 14))
        x = 6 + 20 * depth
        empty = depth < 2 and not item.childCount()
        if item.childCount():
            draw_icon(p, "open" if item.isExpanded() else "closed",
                      QRect(x, row.y(), 14, row.height()), ink(self, 130), 13)
        x += 18
        strength = (235, 190, 215)[depth] if not empty else 95
        icon = item.data(0, self.ICON)
        if icon and icon.startswith("view_"):
            # The Views bar's own icon: the side the elevation looks at.
            from views.icons import tool_icon
            tool_icon(icon).paint(
                p, QRect(x - 1, row.y() + (row.height() - 20) // 2, 20, 20))
            x += 26
        elif icon:
            draw_icon(p, icon, QRect(x, row.y(), 18, row.height()),
                      accent if shown or (depth == 0 and not empty)
                      else ink(self, 130), 16 if depth == 0 else 14)
            x += 26
        font = QFont(self.font())
        if depth == 0 or shown:
            font.setWeight(QFont.DemiBold)
        p.setFont(font)
        right = row.right() - (28 if depth == 2 else 34)
        p.setPen(ink(self, strength))
        words = QRect(x, row.y(), max(right - x, 0), row.height())
        p.drawText(words, Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(item.text(0), Qt.ElideRight,
                                              words.width()))
        if depth == 1 and item.childCount():
            p.setFont(self.font())
            p.setPen(ink(self, 110))
            p.drawText(row.adjusted(0, 0, -10, 0),
                       Qt.AlignRight | Qt.AlignVCenter,
                       str(item.childCount()))
        elif hover and item.data(0, self.REMOVABLE):
            draw_icon(p, "close", self._cross(item),
                      ink(self, 230 if self._on_cross else 110), 14)
