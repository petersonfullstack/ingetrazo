# SPDX-License-Identifier: GPL-3.0-or-later
"""How the **Properties**, **Components** and **Materials** tabs look: the
Project tab's language (views.project_look) for panels with fields — cards on
the plain ground, flat controls, one accent and, at the top of a tab that
holds several lists, the choice of which to show."""
from __future__ import annotations

from PySide6.QtCore import QSettings, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QPushButton,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from views import project_look as look

SHEET = look.SHEET + """
QScrollArea, QWidget#cards {{ background: palette(window); border: none; }}
QWidget#card {{ background: palette(base); border: none;
    border-radius: 10px; }}
QWidget#card QLabel {{ background: transparent; }}
QToolButton#card_head {{ background: transparent; border: none;
    font-weight: 600; padding: 9px 10px 7px 8px; text-align: left; }}
QToolButton#card_head:hover {{ color: rgb({accent_rgb}); }}
QLineEdit, QComboBox, QAbstractSpinBox {{ background: palette(window);
    border: 1px solid transparent; border-radius: 6px; padding: 4px 8px;
    min-height: 18px; selection-background-color: rgb({accent_rgb}); }}
QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{
    border-color: palette(mid); }}
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus {{
    border-color: rgb({accent_rgb}); }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0;
    border: none; }}
QPushButton {{ background: palette(window); border: none;
    border-radius: 6px; padding: 6px 12px; }}
QPushButton:hover {{ background: rgba({accent_rgb}, 36); }}
QPushButton:pressed {{ background: rgba({accent_rgb}, 70); }}
QPushButton:disabled {{ color: {muted}; }}
QPushButton#swatch {{ padding: 3px; }}
QLabel#caption {{ color: {muted}; }}
QWidget#card QToolButton#flat {{ background: palette(window);
    padding: 6px 12px; }}
QWidget#card QToolButton#flat:hover {{ background: rgba({accent_rgb}, 36); }}
QWidget#card QToolButton#flat:checked {{ background: rgba({accent_rgb}, 46); }}
QWidget#card QToolButton#flat:disabled {{ color: {muted}; }}
QPushButton#main {{ background: rgb({accent_rgb}); color: {accent_text};
    font-weight: 600; }}
QPushButton#main:disabled {{ background: palette(window); color: {muted}; }}
QWidget#card QToolButton {{ background: transparent; border: none;
    border-radius: 6px; padding: 3px; }}
QWidget#card QToolButton:hover {{ background: rgba({accent_rgb}, 36); }}
QWidget#card QToolButton:checked {{ background: rgba({accent_rgb}, 46); }}
QWidget#card QToolButton#card_head, QWidget#card QToolButton#card_head:hover,
QWidget#card QToolButton#card_head:checked {{ background: transparent;
    padding: 9px 10px 7px 8px; }}
QListWidget, QTreeWidget {{ background: transparent; border: none; }}
QListWidget::item {{ border-radius: 6px; padding: 3px; }}
QTreeWidget::item {{ border-radius: 6px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{
    background: rgba({accent_rgb}, 22); }}
QListWidget::item:selected, QTreeWidget::item:selected {{
    background: rgba({accent_rgb}, 46); color: palette(window-text); }}
QLabel#hint {{ color: {muted}; padding: 14px 6px; }}
QLabel#small {{ color: {muted}; font-size: 11px; font-weight: 600;
    padding-top: 6px; }}
"""


def chevron(widget, opened: bool) -> QIcon:
    side, ratio = 14, widget.devicePixelRatioF()
    pm = QPixmap(round(side * ratio), round(side * ratio))
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    look.draw_icon(p, "open" if opened else "closed",
                   pm.rect().adjusted(0, 0, side - pm.width(),
                                      side - pm.height()),
                   look.ink(widget, 170), side, 1.5)
    p.end()
    return QIcon(pm)


class Pages(QWidget):
    """Several lists of which one shows, chosen in a row at the top; the
    choice is kept. ``pages``: ``[(key, title), ...]``; :meth:`box` is the
    layout each one is filled through."""

    changed = Signal(str)

    def __init__(self, setting: str, pages) -> None:
        super().__init__()
        self._setting = setting
        self._keys = [key for key, _title in pages]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        bar = QFrame()
        bar.setObjectName("kinds")
        row = QHBoxLayout(bar)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(3)
        self._group = QButtonGroup(self)
        self.stack = _Stack()
        self.buttons, self._boxes = {}, {}
        for k, (key, title) in enumerate(pages):
            b = QPushButton(title)
            b.setCheckable(True)
            b.setFixedHeight(26)
            b.setMinimumWidth(20)
            self._group.addButton(b, k)
            row.addWidget(b, 1)
            self.buttons[key] = b
            page = QWidget()
            box = self._boxes[key] = QVBoxLayout(page)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(6)
            self.stack.addWidget(page)
        lay.addWidget(bar)
        lay.addWidget(self.stack)
        self._group.idClicked.connect(lambda k: self.show_page(
            self._keys[k], keep=True))
        kept = str(QSettings().value(setting, "") or "")
        self.show_page(kept if kept in self._keys else self._keys[0])

    def box(self, key) -> QVBoxLayout:
        return self._boxes[key]

    def page(self) -> str:
        return self._keys[self.stack.currentIndex()]

    def show_page(self, key: str, keep: bool = False) -> None:
        self.buttons[key].setChecked(True)
        self.stack.setCurrentIndex(self._keys.index(key))
        for k in range(self.stack.count()):     # as tall as the one shown
            shown = self.stack.widget(k) is self.stack.currentWidget()
            self.stack.widget(k).setSizePolicy(
                QSizePolicy.Preferred,
                QSizePolicy.Preferred if shown else QSizePolicy.Ignored)
        self.stack.updateGeometry()
        if keep:
            QSettings().setValue(self._setting, key)
        self.changed.emit(key)


class _Stack(QStackedWidget):
    """As tall as the page it shows, not as its tallest."""

    def sizeHint(self) -> QSize:                # noqa: N802 — Qt override
        w = self.currentWidget()
        return w.sizeHint() if w is not None else super().sizeHint()

    def minimumSizeHint(self) -> QSize:         # noqa: N802 — Qt override
        w = self.currentWidget()
        return w.minimumSizeHint() if w is not None \
            else super().minimumSizeHint()

    def hasHeightForWidth(self) -> bool:        # noqa: N802 — Qt override
        w = self.currentWidget()
        return w is not None and w.hasHeightForWidth()

    def heightForWidth(self, width: int) -> int:  # noqa: N802 — Qt override
        w = self.currentWidget()
        return w.heightForWidth(width) if w is not None else -1
