# SPDX-License-Identifier: GPL-3.0-or-later
"""The ribbon at the top of the window: a line of quick actions, a tab for
each kind of work and, under it, that tab's buttons in captioned groups, as
ConstructCraft lays them out. What each tab holds is in views/ribbon_tabs.py;
every button does what an action of the menus or a tool already does."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QMenu, QPushButton,
                               QScrollArea, QSizePolicy, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)

from core.i18n import tr
from views import ribbon_icons, theme

SHEET = """
QWidget#ribbon {{ background: {panel}; }}
QWidget#ribbon QWidget {{ background: transparent; }}
QPushButton#ribbon_tab {{ background: transparent; border: none;
    border-bottom: 2px solid transparent; border-radius: 0;
    font-size: 13px; padding: 5px 0 5px 0; margin: 0 10px;
    color: {muted}; }}
QPushButton#ribbon_tab:hover {{ color: {text}; }}
QPushButton#ribbon_tab:checked {{ font-weight: 600; color: {accent_ink};
    border-bottom: 2px solid {accent}; background: transparent; }}
QToolButton {{ background: transparent; border: none; border-radius: 5px;
    padding: 3px; color: {text}; font-size: 12px; }}
QToolButton:hover {{ background: {hover}; border: none; }}
QToolButton:pressed {{ background: {pressed}; border: none; }}
QToolButton:checked {{ background: {accent_soft}; color: {accent_ink};
    border: none; }}
QToolButton:disabled {{ color: {faint}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}
QLabel#ribbon_caption {{ color: {muted}; font-size: 11px; }}
QFrame#ribbon_line {{ background: {line}; border: none; }}
"""

#: Heights of the big buttons and of the panel under the tabs.
BIG, PANEL = 66, 92


class _Button(QToolButton):
    """A button for an action: its own icon and words, the action's state."""

    def __init__(self, action: QAction, icon, text: str, big: bool,
                 tip: str = "") -> None:
        super().__init__()
        self._action = action
        self._tip = tip
        self.icon_name = icon
        self.setText(_wrapped(text) if big else text)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(text)
        if big:
            self.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            self.setIconSize(QSize(24, 24))
            self.setFixedHeight(BIG)
        else:
            self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            self.setIconSize(QSize(16, 16))
            self.setFixedHeight(20)
        if action.menu() is not None:
            self.setMenu(action.menu())
            self.setPopupMode(QToolButton.InstantPopup)
        else:
            self.clicked.connect(lambda: action.trigger())
        action.changed.connect(self._follow)
        self._painted = False
        self._follow()

    def showEvent(self, event) -> None:  # noqa: N802 — Qt override
        # The buttons of the tabs nobody opens cost nothing.
        if not self._painted:
            self.paint_icon()
        super().showEvent(event)

    def fit(self) -> None:
        """As wide as its words, now that the look has given them a font."""
        if self.toolButtonStyle() == Qt.ToolButtonTextUnderIcon:
            metrics = self.fontMetrics()
            self.setMinimumWidth(max(56, 14 + max(
                metrics.horizontalAdvance(line)
                for line in self.text().split("\n"))))

    def paint_icon(self) -> None:
        self._painted = True
        name, size = self.icon_name, self.iconSize().width()
        self.setIcon(name() if callable(name)
                     else ribbon_icons.icon(name, size))

    def _follow(self) -> None:
        action = self._action
        self.setCheckable(action.isCheckable())
        self.setChecked(action.isChecked())
        self.setEnabled(action.isEnabled())
        keys = action.shortcut().toString()
        words = self.accessibleName() + (f"  ({keys})" if keys else "")
        about = self._tip or action.statusTip()
        self.setToolTip(f"<b>{words}</b><br>{about}" if about else words)

    def nextCheckState(self) -> None:  # noqa: N802 — Qt override
        """The action says whether it is on."""


def _wrapped(text: str) -> str:
    """``text`` in the two lines a big button has room for."""
    words = text.split()
    if len(text) <= 11 or len(words) < 2:
        return text
    best = min(range(1, len(words)), key=lambda k: abs(
        len(" ".join(words[:k])) - len(" ".join(words[k:]))))
    return " ".join(words[:best]) + "\n" + " ".join(words[best:])


class _Panel(QScrollArea):
    """One tab's groups in a row; the wheel moves it when it is wider than
    the window."""

    def __init__(self) -> None:
        super().__init__()
        self.setFrameShape(QFrame.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._groups: list = []
        self._row = QWidget()
        self.row = QHBoxLayout(self._row)
        self.row.setContentsMargins(6, 2, 6, 2)
        self.row.setSpacing(0)
        self.row.addStretch(1)
        self.setWidget(self._row)

    def wheelEvent(self, event) -> None:  # noqa: N802 — Qt override
        bar = self.horizontalScrollBar()
        bar.setValue(bar.value() - (event.angleDelta().y()
                                    or event.angleDelta().x()))
        event.accept()

    def add_group(self, caption: str, buttons) -> None:
        """``buttons``: ``(button, big)``; the small ones stand in columns
        of three."""
        box = QWidget()
        box.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(7, 0, 7, 0)
        lay.setSpacing(1)
        grid = QGridLayout()
        grid.setSpacing(1)
        column = row = 0
        for button, big in buttons:
            if big:
                if row:
                    column, row = column + 1, 0
                grid.addWidget(button, 0, column, 3, 1, Qt.AlignTop)
                column += 1
            else:
                grid.addWidget(button, row, column, Qt.AlignLeft)
                row += 1
                if row == 3:
                    column, row = column + 1, 0
        lay.addLayout(grid)
        lay.addStretch(1)
        name = QLabel(caption)
        name.setObjectName("ribbon_caption")
        name.setAlignment(Qt.AlignCenter)
        lay.addWidget(name)
        line = QFrame()
        line.setObjectName("ribbon_line")
        line.setFixedWidth(1)
        at = self.row.count() - 1
        folded = QToolButton()
        folded.setObjectName("ribbon_group")
        folded.setText(_wrapped(caption))
        folded.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        folded.setIconSize(QSize(24, 24))
        folded.setPopupMode(QToolButton.InstantPopup)
        folded.setFocusPolicy(Qt.NoFocus)
        folded.setCursor(Qt.PointingHandCursor)
        menu = QMenu(folded)
        for button, _big in buttons:
            menu.addAction(button._action)
        folded.setMenu(menu)
        folded.hide()
        for k, widget in enumerate((box, folded, line)):
            self.row.insertWidget(at + k, widget, 0, Qt.AlignTop
                                  if widget is folded else Qt.Alignment())
        self._groups.append((box, folded, buttons[0][0]))

    def resizeEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().resizeEvent(event)
        self.fold()

    def showEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().showEvent(event)
        # Once the look has given the buttons their font.
        QTimer.singleShot(0, self, self.fold)

    def paint_icons(self) -> None:
        for _box, folded, first in self._groups:
            name = first.icon_name
            folded.setIcon(name() if callable(name)
                           else ribbon_icons.icon(name, 24))

    def fold(self) -> None:
        """The groups there is no room for, from the last one back, as one
        button with a menu each."""
        wide = [box.sizeHint().width() for box, _f, _b in self._groups]
        room = self.viewport().width() - 14 - len(wide)
        for k in range(len(wide) - 1, -1, -1):
            box, folded, _first = self._groups[k]
            small = folded.sizeHint().width()
            close = sum(wide) > room and wide[k] > small and len(
                folded.menu().actions()) > 1
            if close:
                wide[k] = small
            box.setVisible(not close)
            folded.setVisible(close)


class Ribbon(QWidget):
    """The quick actions, the tabs and their panels."""

    tabChanged = Signal(str)

    def __init__(self, window) -> None:
        super().__init__(window)
        self.setObjectName("ribbon")
        self._window = window
        self._buttons: list[_Button] = []
        self._keys: list[str] = []
        #: The ink and the accent the icons are painted in.
        self._look = (self.palette().windowText().color().name(),
                      theme.accent_color().name())
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self._quick = QHBoxLayout()
        self._quick.setContentsMargins(8, 3, 8, 0)
        self._quick.setSpacing(1)
        self._quick.addStretch(1)
        box.addLayout(self._quick)
        head = QHBoxLayout()
        head.setContentsMargins(8, 0, 8, 0)
        head.setSpacing(0)
        self._tabs = QButtonGroup(self)
        self._head = head
        head.addStretch(1)
        self._fold = QToolButton()
        self._fold.setFocusPolicy(Qt.NoFocus)
        self._fold.setIconSize(QSize(16, 16))
        self._fold.clicked.connect(lambda: self.fold(not self.folded()))
        head.addWidget(self._fold)
        box.addLayout(head)
        line = QFrame()
        line.setObjectName("ribbon_line")
        line.setFixedHeight(1)
        box.addWidget(line)
        self._stack = QStackedWidget()
        self._stack.setFixedHeight(PANEL)
        box.addWidget(self._stack)
        self._tabs.idClicked.connect(self._open)
        theme.style(self, SHEET)
        self.fold(QSettings().value("ui/ribbon_folded", "0") == "1")

    # ---- filling --------------------------------------------------------------
    def add_quick(self, action, icon, text: str) -> None:
        button = _Button(action, icon, "", False)
        button.setAccessibleName(text)
        button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        button.setFixedSize(26, 24)
        button._follow()
        self._buttons.append(button)
        self._quick.insertWidget(self._quick.count() - 1, button)

    def add_quick_space(self) -> None:
        self._quick.insertSpacing(self._quick.count() - 1, 12)

    def add_tab(self, key: str, title: str, groups) -> None:
        """``groups``: ``[(caption, [(action, icon, text, big, tip)])]``."""
        tab = QPushButton(title)
        tab.setObjectName("ribbon_tab")
        tab.setCheckable(True)
        tab.setFocusPolicy(Qt.NoFocus)
        tab.setCursor(Qt.PointingHandCursor)
        self._tabs.addButton(tab, len(self._keys))
        self._head.insertWidget(len(self._keys), tab)
        self._keys.append(key)
        panel = _Panel()
        for caption, specs in groups:
            made = []
            for action, icon, text, big, tip in specs:
                button = _Button(action, icon, text, big, tip)
                self._buttons.append(button)
                made.append((button, big))
            panel.add_group(caption, made)
        self._stack.addWidget(panel)
        if len(self._keys) == 1:
            tab.setChecked(True)

    # ---- showing --------------------------------------------------------------
    def tab(self) -> str:
        return self._keys[self._stack.currentIndex()]

    def fit(self) -> None:
        for button in self._buttons:
            button.fit()
        for k in range(self._stack.count()):
            self._stack.widget(k).paint_icons()
            self._stack.widget(k).fold()

    def show_tab(self, key: str) -> None:
        index = self._keys.index(key)
        self._tabs.button(index).setChecked(True)
        self._stack.setCurrentIndex(index)
        self.tabChanged.emit(key)

    def _open(self, index: int) -> None:
        self.show_tab(self._keys[index])
        if self.folded():
            self.fold(False)

    def folded(self) -> bool:
        return self._stack.isHidden()

    def fold(self, on: bool) -> None:
        self._stack.setVisible(not on)
        self._fold.setToolTip(tr("Show the buttons") if on
                              else tr("Only the tabs"))
        self._paint_fold()
        QSettings().setValue("ui/ribbon_folded", "1" if on else "0")

    def _paint_fold(self) -> None:
        self._fold.setIcon(ribbon_icons.icon(
            "chevron-down" if self._stack.isHidden() else "chevron-up", 16))

    def changeEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().changeEvent(event)
        if event.type() != QEvent.PaletteChange or not self._buttons:
            return
        look = (self.palette().windowText().color().name(),
                theme.accent_color().name())
        if look != self._look:
            self._look = look
            for button in self._buttons:
                button._painted = False
                if button.isVisible():
                    button.paint_icon()
            for k in range(self._stack.count()):
                self._stack.widget(k).paint_icons()
            self._paint_fold()


class ToolBarLine(QWidget):
    """Under the ribbon: the tool in hand and what to do with it."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("tool_line")
        self.setFixedHeight(32)
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 2, 10, 2)
        row.setSpacing(10)
        self.name = QLabel()
        self.name.setObjectName("tool_name")
        self.hint = QLabel()
        self.hint.setObjectName("tool_hint")
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        #: The type of the next element, for a tool that makes one.
        self.kind = QComboBox()
        self.kind.setMinimumWidth(200)
        self.edit = QPushButton(tr("Edit type…"))
        self.edit.setCursor(Qt.PointingHandCursor)
        for part in (self.kind, self.edit):
            part.hide()
        row.addWidget(self.name)
        row.addWidget(self.kind)
        row.addWidget(self.edit)
        #: The fields of the tool in hand (views/tool_options.py).
        self.options = None
        row.addWidget(self.hint, 1)
        self.setAttribute(Qt.WA_StyledBackground)
        theme.style(self, """
QWidget#tool_line {{ background: {panel}; border-top: 1px solid {line};
    border-bottom: 1px solid {line}; }}
QLabel#tool_name {{ background: {accent_soft}; border-radius: 5px;
    padding: 3px 10px; font-weight: 600; color: {accent_ink}; }}
QLabel#tool_hint {{ color: {muted}; }}
QLabel#option {{ color: {muted}; }}
QComboBox, QPushButton, QLineEdit {{ background: {canvas}; color: {text};
    border: 1px solid {line_strong}; border-radius: 5px;
    padding: 1px 8px; min-height: 18px; }}
QComboBox:hover, QPushButton:hover, QLineEdit:focus {{ border-color: {accent}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox::down-arrow {{ image: url({arrow}); width: 9px;
    height: 9px; }}""")

    def show_tool(self, name: str, hint: str) -> None:
        self.name.setText(name)
        self.hint.setText(hint)
        self.hint.setToolTip(hint)

    def show_options(self, viewport, changed) -> None:
        """The fields of the tool in hand, if it has any; ``changed()`` when
        one did."""
        tool = viewport.active_tool
        if self.options is not None:
            if self.options.tool is tool:
                return
            self.layout().removeWidget(self.options)
            self.options.hide()
            self.options.deleteLater()
            self.options = None
        if getattr(tool, "options", ()):
            from views.tool_options import ToolOptions
            self.options = ToolOptions(tool, viewport, changed)
            self.layout().insertWidget(3, self.options)


def menu_action(window, path: str):
    """The action of the window's menus at ``path``, in English: ``"File>
    Export>IFC (BIM)…"``; a menu's own action for the path of a menu."""
    holder = window.menuBar()
    *way, last = path.split(">")
    for name in way:
        holder = next(a.menu() for a in holder.actions()
                      if a.menu() is not None and _says(a, name))
    return next(a for a in holder.actions() if _says(a, last))


def _says(action, name: str) -> bool:
    return action.text().replace("&", "") == tr(name).replace("&", "")


def all_menus(window) -> QMenu:
    """Every menu of the menu bar, in one."""
    menu = QMenu(window)
    for action in window.menuBar().actions():
        menu.addAction(action)
    return menu
