# SPDX-License-Identifier: GPL-3.0-or-later
"""The ribbon at the top of the window: a line of quick actions, a tab for
each kind of work and, under it, that tab's buttons in captioned groups with a
rule between each two. Its sizes, its colours and how it gets narrower are
those of ConstructCraft's ribbon.rs. What each tab holds is in
views/ribbon_tabs.py; every button does what an action of the menus or a tool
already does."""
from __future__ import annotations

from itertools import groupby

from PySide6.QtCore import (QPoint, QPointF, QRect, QRectF, QSettings, QSize,
                            Qt, Signal)
from PySide6.QtGui import (QAction, QColor, QFont, QFontMetricsF, QPainter,
                           QPen)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup,
                               QComboBox, QHBoxLayout, QLabel, QMenu,
                               QPushButton, QSizePolicy, QStackedWidget,
                               QVBoxLayout, QWidget)

from core.i18n import tr
from views import ribbon_icons, theme

#: A big button: how high, its icon, the least it is wide, the room at its
#: sides and how wide its words get before they take a second line.
HIGH, ICON, LEAST, ROOM, WRAP = 66, 22, 60, 8, 64
#: A slim one: how high and its icon; three stand in the height of a big one.
SLIM, SLIM_ICON = 20, 16
GAP, CORNER = 2, 5
#: The rule between two groups, with the room at its sides.
RULE = 13
#: How a group stands: as designed, its big buttons slim, or all of it in the
#: menu of one button.
DESIGNED, COMPACT, FOLDED = range(3)


def _font(pixels: int, bold: bool = False) -> QFont:
    font = QFont(QApplication.font())
    font.setPixelSize(pixels)
    font.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return font


def _wide(text: str, font: QFont) -> float:
    return QFontMetricsF(font).horizontalAdvance(text)


def _wrapped(text: str, font: QFont) -> list:
    """``text`` in one line, or in the two that come out narrowest."""
    if _wide(text, font) <= WRAP or " " not in text:
        return [text]
    words = text.split()
    return min(([" ".join(words[:k]), " ".join(words[k:])]
                for k in range(1, len(words))),
               key=lambda two: max(_wide(line, font) for line in two))


class _Button(QAbstractButton):
    """A button for an action: its own icon and words, the action's state.
    ``slim``: words beside a small icon; ``bare``: the icon alone."""

    def __init__(self, action: QAction | None, icon, text: str,
                 menu=None) -> None:
        super().__init__()
        self._action, self.icon_name, self.words = action, icon, text
        self._menu = menu or (action.menu() if action is not None else None)
        self.slim = self.bare = False
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName(text)
        self.clicked.connect(self._go)
        if action is not None:
            action.changed.connect(self._follow)
            self._follow()
        else:
            self.setToolTip(f"<b>{text}</b>")

    def _go(self) -> None:
        if self._menu is not None:
            self._menu.exec(self.mapToGlobal(QPoint(0, self.height())))
        else:
            self._action.trigger()

    def _follow(self) -> None:
        action = self._action
        self.setEnabled(action.isEnabled())
        keys = action.shortcut().toString()
        words = self.accessibleName() + (f"  ({keys})" if keys else "")
        about = action.statusTip()
        self.setToolTip(f"<b>{words}</b><br>{about}" if about else words)
        self.update()

    def on(self) -> bool:
        return (self._action is not None and self._action.isCheckable()
                and self._action.isChecked())

    # ---- how wide it is -----------------------------------------------------------
    def big_width(self) -> int:
        font = _font(12)
        text = max(_wide(line, font) for line in _wrapped(self.words, font))
        return round(max(LEAST, text + 2 * ROOM + (11 if self._menu else 0)))

    def slim_width(self) -> int:
        return round(4 + SLIM_ICON + 5 + _wide(self.words, _font(12)) + 6
                     + (11 if self._menu else 0))

    # ---- drawing -------------------------------------------------------------------
    def _icon(self, p: QPainter, rect: QRectF, ink: QColor) -> None:
        ratio, side = self.devicePixelRatioF(), round(rect.width())
        if callable(self.icon_name):       # a tool's own
            self.icon_name().paint(p, rect.toRect(), Qt.AlignCenter)
            return
        draw = (ribbon_icons.pixmap if self.isEnabled()
                else ribbon_icons.plain)
        p.drawPixmap(rect, draw(self.icon_name, side, ink, ratio),
                     QRectF(0, 0, side * ratio, side * ratio))

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing
                         | QPainter.SmoothPixmapTransform)
        all_of_it = QRectF(self.rect())
        live, on = self.isEnabled(), self.on()
        if on:
            edge = QColor(look["accent"])
            edge.setAlphaF(0.55)
            p.setPen(QPen(edge, 1))
            p.setBrush(QColor(look["accent_soft"]))
            p.drawRoundedRect(all_of_it.adjusted(.5, .5, -.5, -.5), CORNER,
                              CORNER)
        elif live and (self.isDown() or self.underMouse()):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(look["pressed" if self.isDown() else "hover"]))
            p.drawRoundedRect(all_of_it, CORNER, CORNER)
        ink = QColor(look["faint" if not live else "accent_ink" if on
                          else "muted" if self.bare else "text"])
        p.setPen(ink)
        font = _font(12)
        p.setFont(font)
        wide, high = self.width(), self.height()
        if self.bare:
            self._icon(p, QRectF((wide - 16) / 2, (high - 16) / 2, 16, 16),
                       ink)
        elif self.slim:
            self._icon(p, QRectF(4, (high - SLIM_ICON) / 2, SLIM_ICON,
                                 SLIM_ICON), ink)
            left = 4 + SLIM_ICON + 5
            p.drawText(QRectF(left, 0, wide - left, high),
                       Qt.AlignLeft | Qt.AlignVCenter, self.words)
            if self._menu:
                self._arrow(p, left + _wide(self.words, font) + 7, high / 2,
                            ink)
        else:
            self._icon(p, QRectF((wide - ICON) / 2, 6, ICON, ICON), ink)
            metrics = QFontMetricsF(font)
            y = 6 + ICON + 3
            lines = _wrapped(self.words, font)
            for k, line in enumerate(lines):
                last = self._menu is not None and k == len(lines) - 1
                text = _wide(line, font)
                x = (wide - text - (11 if last else 0)) / 2
                p.drawText(QPointF(x, y + metrics.ascent()), line)
                if last:
                    self._arrow(p, x + text + 7, y + metrics.height() / 2
                                + 0.5, ink)
                y += metrics.height() - 1
        p.end()

    @staticmethod
    def _arrow(p: QPainter, x: float, y: float, ink: QColor) -> None:
        p.setPen(QPen(ink, 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(x - 3, y - 1.5), QPointF(x, y + 1.5),
                        QPointF(x + 3, y - 1.5)])


class _Group(QWidget):
    """Buttons under one caption, and the rule that ends them."""

    def __init__(self, caption: str, buttons, parent=None) -> None:
        """``buttons``: ``(button, big)``."""
        super().__init__(parent)
        self.caption, self.buttons = caption, buttons
        self.state = None
        menu = QMenu(self)
        for button, _big in buttons:
            if button._action is not None:
                menu.addAction(button._action)
            else:
                menu.addMenu(button._menu)
        self.button = _Button(None, buttons[0][0].icon_name, caption, menu)
        for button in (*(b for b, _big in buttons), self.button):
            button.setParent(self)

    def _places(self, state: int):
        """``([(button, slim, its rectangle)], how wide)`` in ``state``."""
        if state == FOLDED:
            wide = self.button.big_width()
            return [(self.button, False, QRect(0, 0, wide, HIGH))], wide
        out, x = [], 0
        for big, run in groupby(self.buttons, key=lambda pair: pair[1]):
            run = [button for button, _big in run]
            lists = [b._action is None for b in run]
            if big and (state == DESIGNED or len(run) < 2 or any(lists)):
                for button in run:
                    wide = button.big_width()
                    out.append((button, False, QRect(x, 0, wide, HIGH)))
                    x += wide + GAP
                continue
            # Two rows for two or four: no column is left almost empty.
            rows = {1: 1, 2: 2, 4: 2}.get(len(run), 3)
            top = (HIGH - rows * SLIM - (rows - 1) * GAP) // 2
            for k in range(0, len(run), rows):
                column = run[k:k + rows]
                wide = max(b.slim_width() for b in column)
                out += [(b, True, QRect(x, top + n * (SLIM + GAP), wide,
                                        SLIM)) for n, b in enumerate(column)]
                x += wide + GAP
        return out, max(x - GAP, round(_wide(self.caption, _font(11))) + 8)

    def width_in(self, state: int) -> int:
        return self._places(state)[1] + RULE

    def stand(self, state: int, x: int, y: int) -> int:
        """Take that state at ``x``; where the next group starts."""
        self.state = state
        places, wide = self._places(state)
        used = max(r.right() + 1 for _b, _s, r in places)
        shown = set()
        for button, slim, rect in places:
            button.slim = slim
            button.setGeometry(rect.translated((wide - used) // 2, 0))
            shown.add(button)
        for button in (*(b for b, _big in self.buttons), self.button):
            button.setVisible(button in shown)
        self.setGeometry(x, y, wide + RULE, HIGH + 4 + 14)
        self.update()
        return x + wide + RULE

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        wide = self.width() - RULE
        if self.state != FOLDED:
            p.setFont(_font(11))
            p.setPen(QColor(look["muted"]))
            p.drawText(QRectF(-RULE / 2, HIGH + 4, wide + RULE, 14),
                       Qt.AlignCenter, self.caption)
        p.fillRect(wide + RULE // 2, 4, 1, self.height() - 8,
                   QColor(look["line"]))
        p.end()


class _Panel(QWidget):
    """One tab's groups in a row. Without room for them as designed the big
    buttons turn slim, and then the last groups fold into a menu each."""

    #: The room round the groups.
    LEFT, TOP, BOTTOM = 10, 8, 4

    def __init__(self) -> None:
        super().__init__()
        self._groups: list[_Group] = []

    def add_group(self, caption: str, buttons) -> None:
        self._groups.append(_Group(caption, buttons, self))

    def compact(self) -> None:
        room = self.width() - 2 * self.LEFT + RULE
        full, slim, folded = ([g.width_in(state) for g in self._groups]
                              for state in (DESIGNED, COMPACT, FOLDED))
        many = len(self._groups)
        states = [DESIGNED] * many
        if sum(full) > room:
            closed = next((k for k in range(many + 1) if sum(
                slim[:many - k]) + sum(folded[many - k:]) <= room), many)
            states = [COMPACT] * (many - closed) + [FOLDED] * closed
        x = self.LEFT
        for group, state in zip(self._groups, states):
            x = group.stand(state, x, self.TOP)

    def resizeEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().resizeEvent(event)
        self.compact()

    def showEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().showEvent(event)
        self.compact()


class _Tab(QAbstractButton):
    """A tab's title: as wide as its words in bold, chosen or not."""

    #: The room round the words, and the least of it in a narrow window.
    PAD, LEAST_PAD = 28, 8

    def __init__(self, text: str) -> None:
        super().__init__()
        self.setText(text)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.pad = self.PAD

    def words(self) -> float:
        return _wide(self.text(), _font(13, True))

    def sizeHint(self) -> QSize:  # noqa: N802 — Qt override
        return QSize(round(self.words() + self.pad),
                     round(QFontMetricsF(_font(13)).height()) + 12)

    minimumSizeHint = sizeHint

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look, on = theme.tokens(), self.isChecked()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.underMouse() and not on:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(look["hover"]))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 3, -2, -3),
                              CORNER, CORNER)
        p.setFont(_font(13, on))
        p.setPen(QColor(look["accent_ink" if on else "muted"]))
        p.drawText(self.rect(), Qt.AlignCenter, self.text())
        if on:
            half = self.words() / 2 + 4
            middle = self.width() / 2
            p.fillRect(QRectF(middle - half, self.height() - 2, 2 * half, 2),
                       QColor(look["accent"]))
        p.end()


class _Rule(QWidget):
    """A thin line: between two families of quick actions, or all along."""

    def __init__(self, upright: bool = True) -> None:
        super().__init__()
        if upright:
            self.setFixedSize(9, 18)
        else:
            self.setFixedHeight(1)

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        p = QPainter(self)
        line = QColor(theme.tokens()["line"])
        if self.height() == 1:
            p.fillRect(self.rect(), line)
        else:
            p.fillRect(4, 0, 1, self.height(), line)
        p.end()


class Ribbon(QWidget):
    """The quick actions, the tabs and their panels."""

    tabChanged = Signal(str)

    def __init__(self, window) -> None:
        super().__init__(window)
        self.setObjectName("ribbon")
        self._window = window
        self._keys: list[str] = []
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self._quick = QHBoxLayout()
        self._quick.setContentsMargins(8, 3, 8, 1)
        self._quick.setSpacing(0)
        self._quick.addStretch(1)
        box.addLayout(self._quick)
        head = self._head = QHBoxLayout()
        head.setContentsMargins(2, 0, 8, 0)
        head.setSpacing(0)
        self._tabs = QButtonGroup(self)
        head.addStretch(1)
        turn = QAction(self)
        turn.triggered.connect(lambda: self.fold(not self.folded()))
        self._fold = _Button(turn, "chevron-up", "")
        self._fold.bare = True
        self._fold.setFixedSize(26, 26)
        head.addWidget(self._fold)
        box.addLayout(head)
        box.addWidget(_Rule(upright=False))
        self._stack = QStackedWidget()
        self._stack.setFixedHeight(_Panel.TOP + HIGH + 18 + _Panel.BOTTOM)
        box.addWidget(self._stack)
        self._tabs.idClicked.connect(self._open)
        theme.style(self, """
QWidget#ribbon {{ background: {panel}; }}
QWidget#ribbon QStackedWidget {{ background: transparent; }}""")
        self.setAttribute(Qt.WA_StyledBackground)
        self.fold(QSettings().value("ui/ribbon_folded", "0") == "1")

    # ---- filling --------------------------------------------------------------
    def add_quick(self, action, icon, text: str) -> None:
        button = _Button(action, icon, text)
        button.bare = True
        button.setFixedSize(26, 26)
        self._quick.insertWidget(self._quick.count() - 1, button)

    def add_quick_space(self) -> None:
        self._quick.insertWidget(self._quick.count() - 1, _Rule())

    def add_tab(self, key: str, title: str, groups) -> None:
        """``groups``: ``[(caption, [(action, icon, text, big)])]``; a list
        of actions for the action is a button that opens them."""
        tab = _Tab(title)
        self._tabs.addButton(tab, len(self._keys))
        self._head.insertWidget(len(self._keys), tab)
        self._keys.append(key)
        panel = _Panel()
        for caption, specs in groups:
            made = []
            for action, icon, text, big in specs:
                menu = None
                if isinstance(action, list):
                    menu = QMenu(self)
                    menu.addActions(action)
                    action = None
                made.append((_Button(action, icon, text, menu), big))
            panel.add_group(caption, made)
        self._stack.addWidget(panel)
        if len(self._keys) == 1:
            tab.setChecked(True)

    # ---- showing --------------------------------------------------------------
    def tab(self) -> str:
        return self._keys[self._stack.currentIndex()]

    def fit(self) -> None:
        """The room round the titles shared out evenly, and the groups of the
        tab in sight laid out: the font or the width is another."""
        tabs = self._tabs.buttons()
        if not tabs:
            return
        room = self.width() - 40 - sum(tab.words() for tab in tabs)
        pad = max(_Tab.LEAST_PAD, min(_Tab.PAD, room / len(tabs)))
        for tab in tabs:
            tab.pad = pad
            tab.updateGeometry()
        self._stack.currentWidget().compact()

    def resizeEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().resizeEvent(event)
        self.fit()

    def show_tab(self, key: str) -> None:
        index = self._keys.index(key)
        self._tabs.button(index).setChecked(True)
        self._stack.setCurrentIndex(index)
        self.tabChanged.emit(key)

    def current(self) -> str:
        """The key of the tab in front."""
        return self._keys[self._stack.currentIndex()]

    def _open(self, index: int) -> None:
        self.show_tab(self._keys[index])
        if self.folded():
            self.fold(False)

    def folded(self) -> bool:
        return self._stack.isHidden()

    def fold(self, on: bool) -> None:
        self._stack.setVisible(not on)
        self._fold.icon_name = "chevron-down" if on else "chevron-up"
        self._fold.setToolTip(tr("Show the buttons") if on
                              else tr("Only the tabs"))
        self._fold.update()
        QSettings().setValue("ui/ribbon_folded", "1" if on else "0")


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
