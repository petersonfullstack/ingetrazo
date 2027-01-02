# SPDX-License-Identifier: GPL-3.0-or-later
"""A window of settings as ConstructCraft's Preferences are: the subjects at
the left, the one looked at beside them, each setting in a line — its name and
whose it is at the left, its control at the right — and what is more
particular a click further in. A search finds any of them by its name."""
from __future__ import annotations

import unicodedata

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout,
                               QHeaderView, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QScrollArea, QStackedWidget,
                               QTableWidget, QVBoxLayout, QWidget)

from core.i18n import tr
from views import engine_dialog, ribbon_icons, theme

SIDE = 212
SHEET = """
QDialog {{ background: {canvas}; }}
QWidget#side {{ background: {surface}; border-right: 1px solid {line}; }}
QLabel#window {{ font-size: 16px; font-weight: 600; }}
QLabel#title {{ font-size: 19px; font-weight: 600; }}
QLabel#about, QLabel#hint {{ color: {muted}; font-size: 12px; }}
QLabel#group {{ color: {faint}; font-size: 11px; font-weight: 600; }}
QLabel#name {{ font-size: 13px; }}
QLabel#whose {{ color: {faint}; font-size: 11px; }}
QLabel#value {{ color: {muted}; font-size: 12px; }}
QListWidget#subjects {{ background: transparent; border: none; }}
QListWidget#subjects::item {{ padding: 7px 10px; border-radius: 6px;
    margin: 1px 0; color: {text}; }}
QListWidget#subjects::item:hover {{ background: {hover}; }}
QListWidget#subjects::item:selected {{ background: {accent_soft};
    color: {accent_ink}; }}
QFrame#row {{ border: none; border-bottom: 1px solid {line}; }}
QFrame#row[link="true"]:hover {{ background: {hover}; }}
QFrame#row[found="true"] {{ background: {accent_soft}; }}
QPushButton#back {{ border: none; background: transparent; color: {accent_ink};
    padding: 0; text-align: left; }}
QWidget#foot {{ background: {surface}; border-top: 1px solid {line}; }}
QLineEdit:hover, QComboBox:hover {{ border-color: {faint}; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {muted}; }}
QTableWidget {{ border: none; border-radius: 0; background: {canvas}; }}
QHeaderView, QHeaderView::section {{ background: {canvas}; }}
QWidget#side QScrollArea, QWidget#side QWidget#side {{
    background: {surface}; border: none; }}
QScrollArea, QWidget#page {{ background: {canvas}; border: none; }}
"""


def plain(text: str) -> str:
    """``text`` as it is looked for: small and with no accents."""
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


class Switch(QCheckBox):
    """What is on or off, as a switch."""

    def sizeHint(self) -> QSize:  # noqa: N802 — Qt override
        return QSize(36, 20)

    minimumSizeHint = sizeHint

    def hitButton(self, at) -> bool:  # noqa: N802 — Qt override
        return self.rect().contains(at)

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(look["accent" if on else "line_strong"]))
        if not self.isEnabled():
            p.setOpacity(.45)
        y = (self.height() - 20) / 2
        p.drawRoundedRect(QRectF(0, y, 36, 20), 10, 10)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(26 if on else 10, y + 10), 8, 8)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QColor(look["muted"]))
            p.drawRoundedRect(QRectF(.5, y + .5, 35, 19), 9.5, 9.5)


class Row(QFrame):
    """A setting: its name, whose it is, and its control; or the way to
    more of them (``act``)."""

    def __init__(self, name: str, control=None, whose: str = "",
                 act=None) -> None:
        super().__init__()
        self.setObjectName("row")
        self.name = name
        self._act = act
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 9, 0, 9)
        lay.setSpacing(20)
        words = QVBoxLayout()
        words.setSpacing(2)
        for text, kind in ((name, "name"), (whose, "whose")):
            if text:
                label = QLabel(text)
                label.setObjectName(kind)
                label.setWordWrap(True)
                words.addWidget(label)
        lay.addLayout(words, 1)
        if isinstance(control, str):
            label = QLabel(control)
            label.setObjectName("value")
            label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            control = label
        if control is not None:
            lay.addWidget(control, 0, Qt.AlignVCenter)
        if act is not None:
            self.setProperty("link", True)
            self.setCursor(Qt.PointingHandCursor)
            self.setFocusPolicy(Qt.StrongFocus)
            self.setAccessibleName(name)
            arrow = QLabel("›")
            arrow.setObjectName("value")
            lay.addWidget(arrow)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self._act is not None and event.button() == Qt.LeftButton:
            self._act()

    def keyPressEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self._act is not None and event.key() in (
                Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._act()
        else:
            super().keyPressEvent(event)


class Rows(QWidget):
    """Settings under a heading."""

    def __init__(self, heading: str = "") -> None:
        super().__init__()
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        if heading:
            label = QLabel(heading.upper())
            label.setObjectName("group")
            label.setContentsMargins(0, 10, 0, 4)
            self._lay.addWidget(label)

    def add(self, row: Row) -> None:
        self._lay.addWidget(row)

    def setMaximumHeight(self, _height: int) -> None:  # noqa: N802
        """As tall as what it holds, unlike a table."""


class Pages(QWidget):
    """The subjects at the left and the page of one of them. It answers as a
    ``QTabWidget`` does; a page with a ``parent`` is not among the subjects
    but a click inside another, with the way back over it."""

    currentChanged = Signal(int)

    def __init__(self, title: str, about: dict) -> None:
        """``about``: of each page by its place, ``(icon, what it has,
        the place of its parent or None)``."""
        super().__init__()
        self._about, self._texts, self._inner = about, [], []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        side = QWidget()
        side.setObjectName("side")
        side.setAttribute(Qt.WA_StyledBackground)
        side.setFixedWidth(SIDE)
        self._side = QVBoxLayout(side)
        self._side.setContentsMargins(12, 16, 12, 12)
        self._side.setSpacing(10)
        name = QLabel(title)
        name.setObjectName("window")
        name.setContentsMargins(8, 0, 0, 0)
        self._side.addWidget(name)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Find an option"))
        self.search.setAccessibleName(tr("Find an option"))
        self.search.setClearButtonEnabled(True)
        self._side.addWidget(self.search)
        self._list = QListWidget()
        self._list.setObjectName("subjects")
        self._list.setIconSize(QSize(18, 18))
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._list.currentRowChanged.connect(self._picked)
        self._side.addWidget(self._list, 1)
        lay.addWidget(side)
        right = QWidget()
        right.setObjectName("page")
        over = QVBoxLayout(right)
        over.setContentsMargins(28, 20, 0, 0)
        over.setSpacing(4)
        self._back = QPushButton()
        self._back.setObjectName("back")
        self._back.setAutoDefault(False)
        self._back.setCursor(Qt.PointingHandCursor)
        self._back.clicked.connect(lambda: self.setCurrentIndex(
            self._about[self.currentIndex()][2]))
        self._title, self._what = QLabel(), QLabel()
        self._title.setObjectName("title")
        self._what.setObjectName("about")
        self._what.setWordWrap(True)
        for part in (self._back, self._title, self._what):
            over.addWidget(part, 0, Qt.AlignLeft if part is self._back
                           else Qt.Alignment())
        self._stack = QStackedWidget()
        over.addWidget(self._stack, 1)
        lay.addWidget(right, 1)

    # ---- as a QTabWidget ------------------------------------------------------
    def addTab(self, page: QWidget, text: str) -> None:  # noqa: N802
        k = len(self._texts)
        self._texts.append(text)
        self._inner.append(page)
        page.setObjectName("page")
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        area.setWidget(page)
        icon, _what, parent = self._about[k]
        if parent is None:
            item = QListWidgetItem(ribbon_icons.icon(icon, 18), text)
            item.setData(Qt.UserRole, k)
            self._list.blockSignals(True)
            self._list.addItem(item)
            self._list.blockSignals(False)
        self._stack.addWidget(area)
        if k == 0:
            self._show(0)

    def count(self) -> int:
        return self._stack.count()

    def currentIndex(self) -> int:  # noqa: N802
        return self._stack.currentIndex()

    def widget(self, k: int) -> QWidget:
        return self._inner[k]

    def currentWidget(self) -> QWidget:  # noqa: N802
        return self._inner[self.currentIndex()]

    def area(self, k: int) -> QScrollArea:
        return self._stack.widget(k)

    def text(self, k: int) -> str:
        return self._texts[k]

    def parent_of(self, k: int) -> int | None:
        return self._about[k][2]

    def setCurrentIndex(self, k: int) -> None:  # noqa: N802
        if k != self.currentIndex():
            self._show(k)
            self.currentChanged.emit(k)

    def _show(self, k: int) -> None:
        _icon, what, parent = self._about[k]
        self._stack.setCurrentIndex(k)
        self._title.setText(self._texts[k])
        self._what.setText(what)
        self._what.setVisible(bool(what))
        self._back.setVisible(parent is not None)
        top = k
        if parent is not None:
            self._back.setText("‹ " + self._texts[parent])
            while self._about[top][2] is not None:
                top = self._about[top][2]
        self._list.blockSignals(True)
        self._list.setCurrentRow(next(
            (r for r in range(self._list.count())
             if self._list.item(r).data(Qt.UserRole) == top), -1))
        self._list.blockSignals(False)

    def _picked(self, row: int) -> None:
        item = self._list.item(row)
        if item is not None:
            self.setCurrentIndex(item.data(Qt.UserRole))

    def found(self, hits) -> None:
        """What was looked for in the place of the subjects; None puts them
        back. ``hits``: ``[(words, where, act)]``."""
        old = getattr(self, "_hits", None)
        if old is not None:
            self._side.removeWidget(old)
            old.hide()
            old.deleteLater()
            self._hits = None
        self._list.setVisible(hits is None)
        if hits is None:
            return
        out, rows = QScrollArea(), Rows()
        out.setWidgetResizable(True)
        out.setFrameShape(QFrame.NoFrame)
        out.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        out.setAccessibleName(tr("Options found"))
        rows.setObjectName("side")
        for words, where, act in hits:
            rows.add(Row(words, None, where, act))
        if not hits:
            rows.add(Row(tr("No option has this name")))
        rows.layout().addStretch(1)
        out.setWidget(rows)
        self._side.addWidget(out, 1)
        self._hits = out


class Settings:
    """What a window of the project's dialogs (:class:`EngineDialog`) takes
    to be one of settings: its grids of a name, a value and whose it is
    become :class:`Rows`."""

    #: Of each page, by the method that fills it: ``(icon, what it has, the
    #: page it is in or "")``.
    ABOUT: dict = {}
    sheet = engine_dialog.SHEET + SHEET
    #: Other names an option goes by, those of the programs people come from:
    #: ``{name: (page, option)}``, both as the code writes them.
    KNOWN_AS: dict = {}

    def settled(self, menu) -> None:
        """The foot of the window: what ``menu`` has at the left, OK and
        Cancel at the right."""
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.layout().setSpacing(0)
        self.foot.parentWidget().setAttribute(Qt.WA_StyledBackground)
        self.foot.setContentsMargins(24, 12, 24, 12)
        self.foot.setSpacing(8)
        more = QPushButton(tr("Standards"))
        more.setAutoDefault(False)
        more.clicked.connect(lambda: menu().exec(more.mapToGlobal(
            more.rect().topLeft())))
        self.foot.insertWidget(0, more)
        self.foot.addWidget(self.button(tr("Cancel"), self.reject))

    def make_tabs(self):
        fills = [fill for _text, fill in self._pages]
        made = Pages(self.windowTitle(), {
            k: (icon, what and tr(what), fills.index(into) if into else None)
            for k, fill in enumerate(fills)
            for icon, what, into in (self.ABOUT[fill],)})
        made.search.textChanged.connect(self._look_for)
        #: The options of each page, read when first looked for.
        self._options: list | None = None
        return made

    def grid(self, box, heads, wide=(0,)):
        if len(heads) in (2, 3) and heads[1] in (tr("Value"), tr("Price")):
            # The first ones of a page go under its name.
            first = not any(isinstance(box.itemAt(k).widget(), Rows)
                            for k in range(box.count()))
            return self.rows(box, "" if first else heads[0])
        table = super().grid(box, heads, wide)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        table.setFocusPolicy(Qt.NoFocus)
        table.setSelectionMode(QTableWidget.NoSelection)
        table.setFixedHeight(40)          # its heads, until it has lines
        return table

    def line(self, table, *cells) -> int:
        if isinstance(table, Rows):
            table.add(Row(*cells))
            return 0
        r = super().line(table, *cells)
        table.setFixedHeight(table.verticalHeader().defaultSectionSize()
                             * table.rowCount() + 40)
        return r

    def check(self, value: bool, send, text: str = "", name: str = ""):
        """A switch; with a ``text`` beside it, a box to tick."""
        if text:
            return self.tick(value, send, text, name)
        out = Switch()
        out.setAccessibleName(name)
        out.setChecked(bool(value))
        out.clicked.connect(send)
        return out

    def tick(self, value: bool, send, text: str = "", name: str = ""):
        """A box to tick, among others in a table."""
        return super().check(value, send, text, name)

    def halves(self, box, left, right, _sizes=()) -> None:
        """One over the other: a page is narrow."""
        box.addWidget(left)
        box.addWidget(right)

    def number(self, *args, **more) -> QLineEdit:
        out = super().number(*args, **more)
        out.setFixedWidth(112)
        return out

    def rows(self, box, heading: str = "") -> Rows:
        out = Rows(heading)
        box.addWidget(out)
        return out

    def way(self, rows: Rows, name: str, value: str, page: str,
            whose: str = "") -> None:
        """A line that goes into ``page``."""
        rows.add(Row(name, value, whose, lambda: self.go(page)))

    def go(self, page: str, option: str = "") -> None:
        k = [fill for _text, fill in self._pages].index(page)
        self.tabs.setCurrentIndex(k)
        for row in self.tabs.widget(k).findChildren(Row):
            if option and row.name == option:
                row.setProperty("found", True)
                row.style().unpolish(row)
                row.style().polish(row)
                QTimer.singleShot(0, row, lambda row=row: self.tabs.area(
                    k).ensureWidgetVisible(row, 0, 80))

    def _measure(self, page) -> None:
        """A table as wide as what it holds: the page goes sideways."""
        super()._measure(page)
        for table in page.findChildren(QTableWidget):
            head, n = table.horizontalHeader(), table.columnCount()
            wide = [head.sectionSize(c) for c in range(n)]
            for c in range(n):
                if head.sectionResizeMode(c) == QHeaderView.Stretch:
                    wide[c] = max([head.sectionSizeHint(c), *(
                        w.sizeHint().width() + 14 for r in range(
                            table.rowCount()) if (w := table.cellWidget(
                                r, c)) is not None)])
            table.setMinimumWidth(sum(wide) + 4)

    def _refill(self, page, fill) -> None:
        area = next((self.tabs.area(k) for k in range(self.tabs.count())
                     if self.tabs.widget(k) is page), None)
        at = area.verticalScrollBar().value() if area else 0
        super()._refill(page, fill)
        page.layout().setContentsMargins(0, 8, 28, 20)
        page.layout().addStretch(1)
        if at:
            QTimer.singleShot(0, area, lambda: area.verticalScrollBar(
                ).setValue(at))

    # ---- the search ------------------------------------------------------------
    def _read_options(self) -> list:
        """``[(page, option)]`` of every page."""
        out = []
        for _text, fill in self._pages:
            holder = QWidget(self)
            holder.hide()
            super()._refill(holder, getattr(self, fill))
            out += [(fill, row.name) for row in holder.findChildren(Row)]
            holder.deleteLater()
        return out

    def _look_for(self, text: str) -> None:
        want = plain(text).split()
        if not want:
            self.tabs.found(None)
            return
        if self._options is None:
            self._options = self._read_options()
        names = {fill: words for words, fill in self._pages}
        hits, seen = [], set()
        for words, page, option in (
                *((o, p, o) for p, o in self._options),
                *((tr(known), p, tr(o)) for known, (p, o) in
                  self.KNOWN_AS.items())):
            at = plain(f"{words} {names[page]}")
            if (page, option) not in seen and all(w in at for w in want):
                seen.add((page, option))
                hits.append((words, names[page], lambda p=page, o=option:
                             self.go(p, o)))
        self.tabs.found(hits[:40])
