# SPDX-License-Identifier: GPL-3.0-or-later
"""What the windows over the BIM project share: each change goes to the engine
at once, as a step to undo, the window reads the project again after it, and
the engine's reason is shown when it will not."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox,
                               QDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QSplitter,
                               QTableWidget, QTabWidget, QToolButton,
                               QVBoxLayout, QWidget)

from core import bim_types
from core.bim_engine import EngineError, EngineRefused
from core.bim_link import BimCommand
from core.bim_phases import named
from core.i18n import tr
from core.units import localized
from views import ribbon_icons, theme
from views.type_editor import swatch

SHEET = """
QDialog {{ background: {surface}; }}
QLabel, QCheckBox {{ color: {text}; font-size: 12px; }}
QLabel#hint {{ color: {muted}; }}
QTabWidget::pane {{ background: {panel}; border: 1px solid {line};
    border-radius: 8px; top: -1px; }}
QTabBar {{ font-size: 12px; }}
QTabBar::tab {{ background: transparent; color: {muted}; border: none;
    border-bottom: 2px solid transparent; padding: 7px 14px;
    margin: 0 2px 0 0; }}
QTabBar::tab:hover {{ color: {text}; }}
QTabBar::tab:selected {{ color: {accent}; font-weight: 600;
    border-bottom-color: {accent}; }}
QPushButton {{ background: {canvas}; color: {text}; font-size: 12px;
    border: 1px solid {line_strong}; border-radius: 6px;
    padding: 5px 12px; }}
QPushButton:hover {{ background: {hover}; }}
QPushButton:disabled {{ color: {faint}; border-color: {line}; }}
QPushButton#main {{ background: {accent}; color: #ffffff;
    border-color: {accent}; font-weight: 600; }}
QPushButton#main:disabled {{ background: {canvas}; color: {faint};
    border-color: {line}; }}
QLineEdit, QComboBox {{ background: {canvas};
    color: {text}; border: 1px solid {line_strong}; border-radius: 5px;
    padding: 2px 7px; min-height: 20px; font-size: 12px; }}
QLineEdit:hover, QComboBox:hover, QLineEdit:focus, QComboBox:focus {{
    border-color: {accent}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox::down-arrow {{ image: url({arrow}); width: 9px; height: 9px; }}
QToolButton {{ background: transparent; border: 1px solid transparent;
    border-radius: 5px; padding: 3px; color: {text}; }}
QToolButton:hover {{ background: {hover}; }}
QTableWidget, QListWidget, QTreeWidget {{ background: {panel}; color: {text};
    border: 1px solid {line}; border-radius: 6px; font-size: 12px;
    selection-background-color: rgba({accent_rgb}, 32);
    selection-color: {text}; outline: none; }}
QTableWidget::item {{ border-bottom: 1px solid {line}; padding: 0 6px; }}
QListWidget::item, QTreeWidget::item {{ padding: 5px 8px; }}
QListWidget::item:selected, QTreeWidget::item:selected {{
    background: rgba({accent_rgb}, 32); color: {text}; }}
QHeaderView {{ background: {surface}; border: none; }}
QHeaderView::section {{ background: {surface}; color: {muted};
    border: none; border-bottom: 1px solid {line}; padding: 7px 8px;
    font-size: 11px; font-weight: 600; }}
"""

LINES = ("Solid", "Dash", "ShortDash", "Dot", "DashDot", "DashDotDot")
FILLS = ("None", "Solid", "Diagonal", "DiagonalBack", "Crosshatch",
         "Horizontal", "Vertical", "Grid", "Brick", "Concrete", "Sand",
         "Insulation", "Earth")
#: The parts of an override: the engine's field, its word, line or fill.
OVERRIDES = (("projection_lines", "vg-projection-lines", LINES),
             ("surface_fill", "vg-surface-fill", FILLS),
             ("cut_lines", "vg-cut-lines", LINES),
             ("cut_fill", "vg-cut-fill", FILLS))


def dashed(name: str) -> str:
    """``ShortDash`` as the engine's words have it: ``short-dash``."""
    return "".join("-" + c.lower() if c.isupper() else c
                   for c in name).lstrip("-")


def free_name(names, make) -> str:
    """The first ``make(n)`` that none of ``names`` has."""
    taken = {n.casefold() for n in names}
    return next(name for n in range(1, 10_000)
                if (name := make(n)).casefold() not in taken)


class EngineDialog(QDialog):
    """``pages``: the words of its tabs, each filled by a method of that
    name; without any, :meth:`fill` fills the window."""

    #: Whether only the page looked at is filled, the others when they are
    #: gone to: for pages that take long.
    lazy = False
    sheet = SHEET

    def __init__(self, window, title: str, size=(860, 520),
                 pages=()) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self._window = window
        #: The document it is of: the windows of another one in front do not
        #: take what is done here.
        self._scene = window.viewport.scene
        self._state = None
        self.setWindowTitle(title)
        self.resize(*size)
        theme.style(self, self.sheet)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(10)
        self._pages = pages
        self.tabs = self.make_tabs()
        if pages:
            box.addWidget(self.tabs, 1)
            self._stale: set = set()
            self.tabs.currentChanged.connect(self._turned)
            for text, _fill in pages:
                self.tabs.addTab(QWidget(), text)
        else:
            self.body = QWidget()
            box.addWidget(self.body, 1)
        holder = QWidget()
        holder.setObjectName("foot")
        self.foot = QHBoxLayout(holder)
        self.foot.setContentsMargins(0, 0, 0, 0)
        self.wrong = QLabel()
        self.wrong.setWordWrap(True)
        self.foot.addWidget(self.wrong, 1)
        self.ok = QPushButton(tr("Close"))
        self.ok.setObjectName("main")
        self.ok.setAutoDefault(False)
        self.ok.clicked.connect(self.accept)
        self.foot.addWidget(self.ok)
        box.addWidget(holder)
        self.refresh()
        # What is undone, selected or changed outside is read again.
        self._watch = QTimer(self)
        self._watch.setInterval(300)
        self._watch.timeout.connect(self._look)
        self._watch.start()
        self.finished.connect(self._watch.stop)

    def make_tabs(self):
        return QTabWidget()

    # ---- the project ------------------------------------------------------------
    @property
    def link(self):
        return self._scene.bim

    def selected(self, *categories) -> list[int]:
        """The engine's numbers of the elements selected now."""
        return bim_types.selected_ids(self._scene, *categories)

    def word(self, key: str, **given) -> str:
        return named(self.link, key, **given)

    def do(self, command, **args):
        """The engine's ``command`` — or a :class:`BimCommand` — done; its
        answer, or None when it was refused."""
        if isinstance(command, str):
            name = command
            command = BimCommand(lambda link, _s: link.run(name, **args)
                                 or {})
        self.wrong.clear()
        if self._window.viewport.scene is not self._scene:
            self.wrong.setText(tr("This window is of another project: bring "
                                  "it to the front first"))
            return None
        done = self._window.run_bim(command)
        if not done:
            history = self._window.viewport.history
            self.wrong.setText(history.last_rejected or history.last_error)
        self.later()
        return (command.result or {}) if done else None

    def later(self) -> None:
        """Read the project again once the mouse is let go: a button pressed
        on leaving a text is still to be clicked."""
        QTimer.singleShot(0, self, self._later)

    def _later(self) -> None:
        if QApplication.mouseButtons() != Qt.NoButton:
            QTimer.singleShot(30, self, self._later)
        else:
            self.refresh()

    def _now(self) -> tuple | None:
        """What the pages were filled from, to know when it is another."""
        link = self._scene.bim
        if link is None or not link.awake:
            return None
        return (link.project["revision"], link.phase,
                tuple(sorted(self.selected())))

    def _look(self) -> None:
        if not self.isVisible() or QApplication.mouseButtons() != Qt.NoButton:
            return
        typing = self.focusWidget()
        if isinstance(typing, QLineEdit) and typing.isModified():
            return
        if self._now() != self._state:
            self.refresh()

    def refresh(self) -> None:
        """Every page again, as the project is now; closed when what it is
        about is gone."""
        try:
            self.read()
            if not self._pages:
                self._refill(self.body, self.fill)
            for k, (_text, fill) in enumerate(self._pages):
                if self.lazy and k != self.tabs.currentIndex():
                    self._stale.add(k)
                    continue
                self._stale.discard(k)
                self._refill(self.tabs.widget(k), getattr(self, fill))
            self._state = self._now()
        except (EngineError, EngineRefused) as exc:
            self._state = self._now()
            self._window.viewport.flash_status(str(exc), 8000)
            self.close()

    def _turned(self, k: int) -> None:
        """Another page to the front."""
        if k in self._stale:
            self._stale.discard(k)
            self._refill(self.tabs.widget(k), getattr(self,
                                                      self._pages[k][1]))
        self._measure(self.tabs.currentWidget())

    def read(self) -> None:
        """What every page needs, read before they are filled."""

    def _refill(self, page, fill) -> None:
        old = page.layout()
        if old is not None:
            # What it holds goes later: one of them may be who asked.
            gone = QWidget(self)
            gone.hide()
            gone.setLayout(old)
            gone.deleteLater()
        box = QVBoxLayout(page)
        box.setContentsMargins(12, 12, 12, 12)
        box.setSpacing(8)
        fill(box)
        self._measure(page)

    def showEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().showEvent(event)
        self._measure(self)

    def _measure(self, page) -> None:
        """The columns as wide as what they hold."""
        for table in page.findChildren(QTableWidget):
            # Measured with their style on, or their texts are cut.
            parts = table.findChildren(QWidget)
            for part in parts:
                part.ensurePolished()
                wide = part.fontMetrics().horizontalAdvance
                if isinstance(part, QLabel):
                    part.setMinimumWidth(wide(part.text()) + 8)
                elif isinstance(part, QComboBox):
                    part.setMinimumWidth(38 + max((wide(
                        part.itemText(k)) for k in range(part.count())),
                        default=0))
            for part in parts:
                if part.layout() is not None:
                    part.layout().invalidate()
                    part.layout().activate()
            head = table.horizontalHeader()
            for c in range(table.columnCount()):
                if head.sectionResizeMode(c) != QHeaderView.Stretch:
                    head.resizeSection(c, max(head.sectionSizeHint(c), *(
                        min(w.sizeHint().width(), w.maximumWidth()) + 14
                        for r in range(table.rowCount())
                        if (w := table.cellWidget(r, c)) is not None), 24))

    def fill(self, box) -> None:
        """The window without tabs."""

    # ---- pieces -------------------------------------------------------------------
    def hint(self, box, text: str) -> None:
        label = QLabel(text)
        label.setObjectName("hint")
        label.setWordWrap(True)
        box.addWidget(label)

    def button(self, text: str, act, tip: str = "", on: bool = True):
        button = QPushButton(text)
        button.setAutoDefault(False)
        button.setToolTip(tip)
        button.setEnabled(on)
        button.clicked.connect(lambda _on=False: act())
        return button

    def halves(self, box, left, right, sizes=(420, 640)) -> None:
        """Two parts side by side, parted where the user wants."""
        halves = QSplitter()
        halves.setChildrenCollapsible(False)
        for part in (left, right):
            halves.addWidget(part)
        halves.setStretchFactor(1, 1)
        halves.setSizes(list(sizes))
        box.addWidget(halves, 1)

    def small(self, icon: str, tip: str, act, on: bool = True):
        button = QToolButton()
        button.setIcon(ribbon_icons.icon(icon, 16))
        button.setIconSize(QSize(14, 14))
        button.setAutoRaise(True)
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setEnabled(on)
        button.clicked.connect(lambda _on=False: act())
        return button

    def row(self, *widgets) -> QWidget:
        """The widgets side by side; None takes the room there is."""
        holder = QWidget()
        lay = QHBoxLayout(holder)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(6)
        for widget in widgets:
            if widget is None:
                lay.addStretch(1)
            else:
                lay.addWidget(QLabel(widget) if isinstance(widget, str)
                              else widget)
        return holder

    def grid(self, box, heads, wide=(0,)) -> QTableWidget:
        """A table with those heads; the columns ``wide`` share the room."""
        table = QTableWidget(0, len(heads))
        table.setHorizontalHeaderLabels(heads)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(38)
        table.horizontalHeader().setDefaultAlignment(
            Qt.AlignLeft | Qt.AlignVCenter)
        table.horizontalHeader().setHighlightSections(False)
        table.setShowGrid(False)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        head = table.horizontalHeader()
        for c in range(len(heads)):
            head.setSectionResizeMode(c, QHeaderView.Stretch if c in wide
                                      else QHeaderView.Interactive)
        box.addWidget(table, 1)
        return table

    def line(self, table, *cells) -> int:
        """A row more: texts and widgets."""
        r = table.rowCount()
        table.insertRow(r)
        for c, cell in enumerate(cells):
            table.setCellWidget(r, c, self.row(cell, None) if isinstance(
                cell, str) else cell if cell.layout() else self.row(cell))
        return r

    def edit(self, value, send, name: str = "") -> QLineEdit:
        """A text, sent when it is left changed."""
        edit = QLineEdit(str(value))
        edit.setAccessibleName(name)
        edit.setMinimumWidth(110)

        def take() -> None:
            text = edit.text().strip()
            if text != str(value).strip():
                edit.blockSignals(True)   # leaving it says so twice
                send(text)
        edit.editingFinished.connect(take)
        return edit

    def choice(self, value, choices, send, name: str = "") -> QComboBox:
        """``choices``: ``[(key, text)]``."""
        combo = QComboBox()
        combo.setAccessibleName(name)
        keys = [k for k, _t in choices]
        combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        combo.addItems([t for _k, t in choices])
        combo.setCurrentIndex(keys.index(value) if value in keys else -1)
        combo.setFocusPolicy(Qt.StrongFocus)
        combo.wheelEvent = lambda event: event.ignore()
        combo.activated.connect(
            lambda k: keys[k] != value and send(keys[k]))
        return combo

    def check(self, value: bool, send, text: str = "",
              name: str = "") -> QCheckBox:
        box = QCheckBox(text)
        box.setAccessibleName(name or text)
        box.setChecked(bool(value))
        box.clicked.connect(send)
        return box

    def number(self, value: float, send, low: float, high: float,
               suffix: str = "", places: int = 1, name: str = "",
               none: str = "") -> QLineEdit:
        """A number, sent when it is left changed; ``none`` stands for a
        zero that says nothing."""
        def shown(v: float) -> str:
            text = f"{v:.{places}f}"
            if places:
                text = text.rstrip("0").rstrip(".")
            return "" if none and not v else localized(text) + suffix
        edit = QLineEdit(shown(value))
        edit.setAccessibleName(name)
        edit.setToolTip(name)
        edit.setPlaceholderText(none)
        edit.setFixedWidth(88)

        def take() -> None:
            text = edit.text().strip().removesuffix(suffix.strip()).strip()
            try:
                new = float(text.replace(",", ".")) if text else (
                    0.0 if none else value)
            except ValueError:
                new = value
            new = round(min(max(new, low), high), places)
            edit.setText(shown(new))
            if abs(new - value) > 1e-9:
                edit.blockSignals(True)
                send(new)
        edit.editingFinished.connect(take)
        return edit

    def color(self, value, send, name: str) -> QToolButton:
        """A colour or none; a right click takes it away."""
        button = QToolButton()
        button.setAutoRaise(True)
        button.setAccessibleName(name)
        button.setToolTip(name)
        button.setIcon(swatch(self, [c / 255 for c in value], 16) if value
                       else ribbon_icons.icon("paint", 16))

        def pick() -> None:
            from views.color_dialog import get_color
            picked = get_color(QColor(*(value or (0, 0, 0))), self, name)
            if picked.isValid():
                send(list(picked.getRgb()[:3]))
        button.clicked.connect(pick)
        button.setContextMenuPolicy(Qt.CustomContextMenu)
        button.customContextMenuRequested.connect(
            lambda _at: value and send(None))
        return button

    # ---- graphics that take the place of the usual ones -----------------------------
    def override_heads(self) -> list:
        return [*(self.word(w) for _k, w, _c in OVERRIDES),
                self.word("vg-halftone"), self.word("vg-transparency")]

    def override_cells(self, known: dict, send) -> list:
        """The widgets of an override as it is; ``send(change)`` with what
        is to be merged into it."""
        cells = []
        for key, word, kinds in OVERRIDES:
            now = known.get(key) or {}
            stem = "linepattern-" if kinds is LINES else "pattern-"
            pattern = now.get("pattern")
            choices = [(None, self.word("vg-by-default")), *(
                (k, self.word(stem + dashed(k))) for k in kinds)]
            parts = [self.choice(
                pattern, choices, lambda v, k=key: send({k: {"pattern": v}}),
                self.word(word)),
                self.color(now.get("color"), lambda v, k=key: send(
                    {k: {"color": v}}), self.word("vg-color"))]
            if kinds is LINES:
                parts.append(self.number(
                    now.get("weight") or 0.0, lambda v, k=key: send(
                        {k: {"weight": v or None}}), 0.0, 5.0, " mm", 2,
                    self.word("vg-weight"), self.word("vg-weight")))
            cells.append(self.row(*parts))
        half = known.get("halftone")
        cells.append(self.row(self.check(
            half, lambda on: send({"halftone": True if on else None}), "",
            self.word("vg-halftone")), None))
        spin = self.number((known.get("transparency") or 0.0) * 100,
                           lambda v: send({"transparency": v / 100 or None}),
                           0, 100, " %", 0, self.word("vg-transparency"))
        cells.append(self.row(spin))
        return cells
