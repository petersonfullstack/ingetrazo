# SPDX-License-Identifier: GPL-3.0-or-later
"""The panel under the view for what is built in a terrain: the **profile**
of a road — the ground along it and its own levels, to drag against it — or
of any line, its **cross sections** and the **earthwork** of all there is."""
from __future__ import annotations

import csv
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF, QVector3D
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDockWidget,
                               QDoubleSpinBox, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QMenu, QPushButton,
                               QSplitter, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QToolButton, QVBoxLayout,
                               QWidget)

from core import civil, roads
from core import terrain_platform as tp
from core.i18n import tr
from core.road_sheet import balance
from core.units import localized
from views import theme
from views.profile_panel import _nice_ticks

CUT, FILL = QColor(208, 84, 62), QColor(52, 118, 196)
GROUND, DESIGN = QColor(96, 104, 114), QColor(196, 30, 58)
LEFT, RIGHT, TOP, BOTTOM = 52, 18, 22, 26


def _level(z) -> str:
    return localized(f"{z:.2f}")


class _Plot(QWidget):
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


def _at(line, x):
    """The height of ``[(x, z)]`` at ``x``, None off it."""
    for (a, za), (b, zb) in zip(line, line[1:]):
        if a - 1e-9 <= x <= b + 1e-9:
            if za is None or zb is None:
                return None
            return za + (zb - za) * ((x - a) / (b - a) if b > a else 0.0)
    return None


def own(levels) -> list:
    """Of the levels a road is laid at, those that are its own to give: its
    ends always, the rest but where it meets another road."""
    return [list(p[:3]) for k, p in enumerate(levels)
            if p[3] is None or k in (0, len(levels) - 1)]


def _between(plot, p, ground, design) -> None:
    """The earth to take away and to bring between two lines."""
    marks = sorted({x for x, _z in ground} | {x for x, _z in design})
    rows = []
    for a, b in zip(marks, marks[1:]):
        n = max(1, int((b - a) / max((marks[-1] - marks[0]) / 300, 1e-6)))
        rows += [a + (b - a) * k / n for k in range(n)]
    rows.append(marks[-1])
    p.setPen(Qt.NoPen)
    for a, b in zip(rows, rows[1:]):
        g0, g1, d0, d1 = (_at(line, x) for line in (ground, design)
                          for x in (a, b))
        if None in (g0, g1, d0, d1) or abs(g0 - d0) + abs(g1 - d1) < 1e-6:
            continue
        tone = QColor(CUT if g0 + g1 > d0 + d1 else FILL)
        tone.setAlpha(70)
        p.setBrush(tone)
        p.drawPolygon(QPolygonF([plot.spot(a, g0), plot.spot(b, g1),
                                 plot.spot(b, d1), plot.spot(a, d0)]))
    p.setBrush(Qt.NoBrush)


class ProfilePlot(_Plot):
    """The ground along a line and, of a road, its levels: a point is dragged
    to another height or place, a double-click on the line adds one, and the
    right button takes it away."""

    edited = Signal(list)
    hovered = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.ground: list = []
        self.pvis: list = []
        self.made: dict = {}
        self.keys: list = []
        self._road = None
        self._drag = None
        self._cursor = None
        self.message = ""
        #: ``{road: its name}``, of those it may meet.
        self.names: dict = {}

    def show_line(self, runs, length) -> None:
        self._road, self.pvis, self.made, self.keys = None, [], {}, []
        self.ground = [q for run in runs for q in (*run, (run[-1][0], None))]
        self.message = "" if self.ground else tr(
            "The line is not over the terrain")
        self._fit((0.0, length))

    def show_road(self, road: dict, key: str) -> None:
        self._road = road
        self.pvis = [list(p) for p in roads.levels(road)]
        got = civil.call("profile", key=key, road=roads.asked("r", road))
        self.message = "" if got["ok"] else "\n".join(got["problems"])
        self.ground = got.get("ground", [])
        self.keys = got.get("keys", [])
        self.made = got
        if got["ok"]:
            self._fit((got["start"], got["end"]))
        self.update()

    def _fit(self, ends) -> None:
        heights = [z for _x, z in self.ground if z is not None]
        heights += [p[1] for p in self.pvis]
        self.fit(ends, heights or [0.0, 1.0])
        self.update()

    def _again(self) -> None:
        """The road's levels worked out once more, the ground as it is."""
        got = civil.call("profile", key="", road=roads.asked(
            "r", {**self._road, "laid": self.pvis}))
        self.made = {**self.made, **{k: got.get(k) for k in (
            "design", "grades", "curves", "problems")}}

    # ---- the mouse ------------------------------------------------------------
    def _point_at(self, at):
        for k, (s, z, _l, met) in enumerate(self.pvis):
            q = self.spot(s, z)
            if met is None and math.hypot(q.x() - at.x(), q.y() - at.y()) < 9:
                return k
        return None

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        k = self._point_at(event.position())
        if event.button() == Qt.LeftButton and k is not None:
            self._drag = k, [list(p) for p in self.pvis]
        elif event.button() == Qt.RightButton and k is not None:
            self._menu(k, event.globalPosition().toPoint())

    def _menu(self, k: int, where) -> None:
        if not 0 < k < len(self.pvis) - 1:
            return
        menu = QMenu(self)
        menu.addAction(tr("Take this point away")).triggered.connect(
            lambda: self._send(self.pvis[:k] + self.pvis[k + 1:]))
        room = 2 * min(self.pvis[k][0] - self.pvis[k - 1][0],
                       self.pvis[k + 1][0] - self.pvis[k][0])
        soft = menu.addAction(tr("Round it"))
        soft.setCheckable(True)
        soft.setChecked(self.pvis[k][2] > 0)

        def smooth(on) -> None:
            pvis = [list(p) for p in self.pvis]
            pvis[k][2] = round(min(40.0, room * 0.45), 1) if on else 0.0
            self._send(pvis)
        soft.triggered.connect(smooth)
        menu.exec(where)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        x, z = self.read(event.position())
        if self._drag is not None:
            k, was = self._drag
            pvis = [list(p) for p in was]
            pvis[k][1] = round(z, 2)
            if 0 < k < len(pvis) - 1 and not (
                    event.modifiers() & Qt.ShiftModifier):
                pvis[k][0] = round(min(max(x, pvis[k - 1][0] + 1.0),
                                       pvis[k + 1][0] - 1.0), 2)
            self.pvis = pvis
            self._again()
        self.setCursor(Qt.SizeAllCursor if self._point_at(event.position())
                       is not None else Qt.CrossCursor)
        x0, x1 = self._over[:2]
        self._cursor = min(max(x, x0), x1) if self.ground else None
        self.hovered.emit(self._cursor)
        self.update()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        if self._drag is not None:
            was, self._drag = self._drag[1], None
            if was != self.pvis:
                self._send(self.pvis)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if self._road is None or self._point_at(event.position()) is not None:
            return
        self._drag = None
        self.add_point(self.read(event.position())[0])

    def add_point(self, sta: float) -> None:
        z = _at(self.made.get("design") or [], sta)
        if z is None or any(abs(p[0] - sta) < 1.0 for p in self.pvis):
            return
        self._send(sorted([*self.pvis, [round(sta, 2), round(z, 2), 0.0,
                                        None]], key=lambda p: p[0]))

    def leaveEvent(self, _event) -> None:  # noqa: N802 — Qt override
        self._cursor = None
        self.hovered.emit(None)
        self.update()

    def _send(self, pvis) -> None:
        self.edited.emit(own(pvis))

    # ---- drawing --------------------------------------------------------------
    def said(self) -> str:
        """What the cursor is over, in words."""
        s = self._cursor
        if s is None:
            return ""
        ground = _at(self.ground, s)
        design = _at(self.made.get("design") or [], s)
        out = [(tr("Station {n}", n=roads.station_text(s)) if self._road
                else localized(f"{s:.2f} m"))]
        if ground is not None:
            out.append(tr("Ground {z}", z=_level(ground)))
        if design is not None:
            out.append(tr("Road {z}", z=_level(design)))
            if ground is not None:
                deep = design - ground
                out.append((tr("Fill {h}", h=_level(deep)) if deep >= 0
                            else tr("Cut {h}", h=_level(-deep))))
        return "   ·   ".join(out)

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        look = theme.tokens()
        if not self.ground and not self.pvis or self.message:
            p.fillRect(self.rect(), QColor(look["canvas"]))
            p.setPen(QColor(look["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap,
                       self.message or tr(
                           "Select a road, or a line over the terrain and "
                           "click Profile of the Selection"))
            return
        x0, x1 = self._over[:2]
        if self._road is not None:
            step = next((k * 20 for k in (1, 2, 5, 10, 20, 50, 100)
                         if self.frame().width() / max((x1 - x0) / (k * 20),
                                                       1) > 46), 2000)
            first = math.ceil(x0 / step) * step
            marks = [first + k * step
                     for k in range(int((x1 - first) / step) + 1)]
            self.grid(p, {"at": marks, "say": lambda s: str(round(s / 20))})
        else:
            self.grid(p, {"at": _nice_ticks(x0, x1, 8),
                          "say": lambda s: localized(f"{s:g} m")})
        design = self.made.get("design") or []
        if design:
            _between(self, p, self.ground, design)
        self.line(p, self.ground, QPen(GROUND, 1.6))
        self.line(p, design, QPen(DESIGN, 2.2))
        small = QFont(self.font())
        small.setPixelSize(11)
        p.setFont(small)
        p.setPen(QColor(look["muted"]))
        if round(self.taller()) > 1:
            p.drawText(QPointF(LEFT + 4, TOP - 7), tr(
                "Heights drawn {n} times taller",
                n=localized(f"{self.taller():.0f}")))
        p.setPen(DESIGN)
        for g in self.made.get("grades") or ():
            middle = (g["from"] + g["to"]) / 2
            z = _at(design, middle)
            if z is not None and self.spot(g["to"], z).x() - self.spot(
                    g["from"], z).x() > 60:
                q = self.spot(middle, z)
                p.drawText(QRectF(q.x() - 50, q.y() - 20, 100, 16),
                           Qt.AlignCenter, roads.grade_text(g["g"]))
        for k, (s, z, _l, met) in enumerate(self.pvis):
            q = self.spot(s, z)
            if met is not None:           # at the level of another road
                p.setPen(QPen(QColor(look["muted"]), 1, Qt.DashLine))
                p.drawLine(QPointF(q.x(), self.frame().top()),
                           QPointF(q.x(), self.frame().bottom()))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(look["muted"]))
                p.drawRect(QRectF(q.x() - 4, q.y() - 4, 8, 8))
                p.setPen(QColor(look["muted"]))
                p.drawText(QRectF(q.x() + 5, self.frame().top() + 1, 90, 15),
                           Qt.AlignLeft | Qt.AlignVCenter,
                           self.names.get(met, ""))
            else:
                p.setPen(QPen(DESIGN, 1.6))
                p.setBrush(QColor(255, 210, 120) if self._drag
                           and self._drag[0] == k
                           else QColor(look["canvas"]))
                p.drawEllipse(q, 5, 5)
            p.setPen(QColor(look["text"]))
            wide = 60
            x = min(max(q.x() - wide / 2, LEFT + 2),
                    self.width() - RIGHT - wide)
            p.drawText(QRectF(x, q.y() + 7, wide, 15), Qt.AlignCenter,
                       _level(z))
        p.setBrush(Qt.NoBrush)
        if self._cursor is not None:
            top = self.spot(self._cursor, self._over[3])
            p.setPen(QPen(QColor(look["accent"]), 1, Qt.DashLine))
            p.drawLine(top, self.spot(self._cursor, self._over[2]))


class SectionPlot(_Plot):
    """One cross section: the ground, what is built and the earth between."""

    def __init__(self) -> None:
        super().__init__()
        self.row = None

    def show_row(self, row) -> None:
        self.row = row
        points = [q for part in ("ground", "design") for run in
                  (row or {}).get(part, ()) for q in run]
        if points:
            self.fit([q[0] for q in points], [q[1] for q in points])
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        look = theme.tokens()
        if not self.row or not self.row["ground"]:
            p.fillRect(self.rect(), QColor(look["canvas"]))
            p.setPen(QColor(look["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter,
                       tr("Select a road to see its cross sections"))
            return
        x0, x1 = self._over[:2]
        self.grid(p, {"at": _nice_ticks(x0, x1, 8),
                      "say": lambda s: localized(f"{s:g} m")})
        ground = [q for run in self.row["ground"] for q in run]
        design = [q for run in self.row["design"] for q in run]
        _between(self, p, ground, design)
        for run in self.row["ground"]:
            self.line(p, run, QPen(GROUND, 1.5, Qt.DashLine))
        for run in self.row["design"]:
            self.line(p, run, QPen(DESIGN, 2.2))
        p.setPen(QColor(look["muted"]))
        p.drawText(QPointF(LEFT + 4, TOP - 7), "   ·   ".join((
            tr("Station {n}", n=roads.station_text(self.row["sta"])),
            tr("Cut {h}", h=localized(f"{self.row['cut']:.2f} m²")),
            tr("Fill {h}", h=localized(f"{self.row['fill']:.2f} m²")))))


class _Table(QTableWidget):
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


def _number(text: str):
    """A number as typed; a station may be ``5 + 12,50``."""
    text = text.replace("−", "-").replace("%", "").strip()
    try:
        if "+" in text[1:]:
            stake, over = text.split("+", 1)
            return float(stake) * 20 + float(over.replace(",", "."))
        return float(text.replace(",", "."))
    except ValueError:
        return None


class RoadDock(QDockWidget):
    def __init__(self, window) -> None:
        super().__init__(tr("Profile and Earthwork"), window)
        self.setObjectName("dock_road")
        self._window = window
        self.setAllowedAreas(Qt.BottomDockWidgetArea | Qt.TopDockWidgetArea)
        self.road = None
        self.terrain = None
        self._line = None                  # the points of a line, not a road
        self._seen = None
        self._rows: list = []
        self.block = None

        self.which = QComboBox()
        self.which.setMinimumWidth(130)
        self.which.setAccessibleName(tr("Road"))
        self.which.activated.connect(self._chosen)
        self._tabs = {}
        bar = QHBoxLayout()
        bar.setSpacing(6)
        bar.addWidget(self.which)
        for k, (key, text) in enumerate((
                ("profile", tr("Profile")), ("sections", tr("Sections")),
                ("earth", tr("Cut and Fill")), ("lots", tr("Lots")))):
            button = QToolButton()
            button.setText(text)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setChecked(not k)
            button.clicked.connect(lambda _on, n=k: self._page(n))
            self._tabs[key] = button
            bar.addWidget(button)
        self.said = QLabel()
        bar.addSpacing(10)
        bar.addWidget(self.said, 1)
        self.selection = QPushButton(tr("Profile of the Selection"))
        self.selection.clicked.connect(self.show_selection)
        self.colours = QPushButton(tr("Colours of Cut and Fill"))
        self.colours.setCheckable(True)
        self.colours.clicked.connect(
            lambda on: self._window.set_earth_colours(on))
        self.out = QPushButton(tr("Export CSV…"))
        self.out.clicked.connect(self._export)
        for button in (self.selection, self.colours, self.out):
            bar.addWidget(button)

        self.plot = ProfilePlot()
        self.plot.edited.connect(self._edit)
        self.plot.hovered.connect(self._hover)
        self.levels = _Table([tr("Station"), tr("Level"), tr("Slope to the next"),
                              tr("Curve")], self._typed)
        one = QSplitter(Qt.Horizontal)
        one.addWidget(self.plot)
        one.addWidget(self.levels)
        one.setStretchFactor(0, 5)
        one.setStretchFactor(1, 2)
        self.levels.setMinimumWidth(330)

        self.cross = SectionPlot()
        self.stations = _Table([tr("Station"), tr("Cut (m²)"),
                                tr("Fill (m²)"), tr("Cut (m³)"),
                                tr("Fill (m³)")])
        self.stations.currentCellChanged.connect(
            lambda r, *_a: self._cross_at(r))
        two = QSplitter(Qt.Horizontal)
        two.addWidget(self.cross)
        two.addWidget(self.stations)
        two.setStretchFactor(0, 5)
        two.setStretchFactor(1, 3)
        self.stations.setMinimumWidth(400)

        self.works = _Table([tr("Work"), tr("Cut (m³)"), tr("Fill (m³)"),
                             tr("Balance"), tr("Area moved (m²)")])
        self.loss = self._percent(tr(
            "How much of the earth cut is lost when it is packed as fill"))
        self.swell = self._percent(tr(
            "How much the earth cut grows in the truck"))
        self.total = QLabel()
        self.total.setWordWrap(True)
        foot = QHBoxLayout()
        foot.addWidget(QLabel(tr("Loss when packed")))
        foot.addWidget(self.loss)
        foot.addSpacing(12)
        foot.addWidget(QLabel(tr("Swell when dug")))
        foot.addWidget(self.swell)
        foot.addSpacing(16)
        foot.addWidget(self.total, 1)
        three = QWidget()
        col = QVBoxLayout(three)
        col.setContentsMargins(0, 0, 0, 0)
        col.addWidget(self.works, 1)
        col.addLayout(foot)

        self.lots = _Table([tr("Lot"), tr("Area (m²)"), tr("Perimeter (m)"),
                            tr("Sides (m)")], self._renamed)
        self.lots.setEditTriggers(QAbstractItemView.DoubleClicked
                                  | QAbstractItemView.EditKeyPressed)
        self.lots.itemSelectionChanged.connect(self._light)
        four = QWidget()
        col = QVBoxLayout(four)
        col.setContentsMargins(0, 0, 0, 0)
        col.addWidget(self.lots, 1)
        foot = QHBoxLayout()
        for text, act in ((tr("Join the lots"), self._join),
                          (tr("Split the lot"), self._split)):
            button = QPushButton(text)
            button.clicked.connect(act)
            foot.addWidget(button)
        self.sum = QLabel()
        foot.addSpacing(12)
        foot.addWidget(self.sum, 1)
        col.addLayout(foot)

        self.pages = QStackedWidget()
        for page in (one, two, three, four):
            self.pages.addWidget(page)
        inner = QWidget()
        box = QVBoxLayout(inner)
        box.setContentsMargins(8, 5, 8, 6)
        box.setSpacing(5)
        box.addLayout(bar)
        box.addWidget(self.pages, 1)
        self.setWidget(inner)
        self.visibilityChanged.connect(lambda on: on and self.refresh())

    def _percent(self, about: str) -> QDoubleSpinBox:
        box = QDoubleSpinBox()
        box.setRange(0.0, 90.0)
        box.setDecimals(0)
        box.setSuffix(" %")
        box.setToolTip(about)
        box.editingFinished.connect(self._factors)
        return box

    # ---- what it shows -----------------------------------------------------------
    def _scene(self):
        return self._window.viewport.scene

    def show_road(self, road=None, page: int | None = None) -> None:
        if road is not None:
            self.road, self._line = road, None
        if page is not None:
            self._page(page)
        self._open()
        self.refresh(True)

    def _open(self) -> None:
        first = not self.isVisible()
        self.show()
        self.raise_()
        if first:
            QTimer.singleShot(0, lambda: self.height() < 250 and
                              self._window.resizeDocks(
                                  [self], [270], Qt.Vertical))

    def show_selection(self) -> None:
        """The ground along the selected line."""
        from tools.road import selected_line, selected_road, the_terrain
        got = selected_road(self._window.viewport)
        if got is not None:
            self.show_road(got[0], 0)
            return
        points = selected_line(self._scene())
        terrain = the_terrain(self._scene())
        if len(points) < 2 or terrain is None:
            self._window.viewport.flash_status(
                tr("Select the terrain too: there are several")
                if len(points) > 1 else tr(
                    "Select a line over the terrain first: edges end to end"),
                6000)
            return
        self.road, self._line = None, (terrain, points)
        self._page(0)
        self._open()
        self.refresh(True)

    def _page(self, n: int) -> None:
        self.pages.setCurrentIndex(n)
        list(self._tabs.values())[n].setChecked(True)
        self.refresh(True)

    def _all(self) -> list:
        from core.lots import blocks_of
        from core.terrain_mesh import is_terrain
        of = blocks_of if self.pages.currentIndex() == 3 else roads.roads_of
        return [(r, g) for g in self._scene().groups if is_terrain(g)
                for r in of(g)]

    def _chosen(self, n: int) -> None:
        road = self.which.itemData(n)
        if road is not None:
            if self.pages.currentIndex() == 3:
                self.block = road
            else:
                self.road, self._line = road, None
            self._scene().select([road])
            self._window.viewport.notify_scene_changed()
            self.refresh(True)

    def on_scene_changed(self) -> None:
        self.refresh()

    def refresh(self, anew: bool = False) -> None:
        if not self.isVisible():
            return
        there = self._all()
        self._window.viewport._lots_lit = None
        if self.pages.currentIndex() == 3:
            self._show_lots(there)
            return
        chosen = [r for r, _g in there if r in self._scene().selection]
        if chosen:
            if chosen[0] is not self.road:
                anew = True
            self.road, self._line = chosen[0], None
        if self.road not in [r for r, _g in there]:
            self.road = there[0][0] if there and self._line is None else None
        self.terrain = next((g for r, g in there if r is self.road), None)
        seen = (self._scene().content_version, id(self.road),
                self.pages.currentIndex())
        if seen == self._seen and not anew:
            return
        self._seen = seen
        self.which.clear()
        for r, _g in there:
            self.which.addItem(r.name, r)
        self.which.setCurrentIndex(next(
            (k for k, (r, _g) in enumerate(there) if r is self.road), -1))
        self.colours.setChecked(self._window.earth_colours_on())
        (self._show_profile, self._show_sections,
         self._show_earth)[self.pages.currentIndex()]()

    def _show_profile(self) -> None:
        self.levels.setVisible(self.road is not None)
        if self.road is not None:
            d = roads.data(self.road)
            self.plot.names = {r.uid: r.name for r, _g in self._all()}
            self.plot.show_road(d, roads.ground_key(self.terrain))
            self._fill_levels(roads.levels(d))
        elif self._line is not None:
            from tools.road import local
            terrain, points = self._line
            got = civil.call("along", key=roads.ground_key(
                terrain, works=True), line=[local(terrain, p)
                                            for p in points])
            self.plot.show_line(got["runs"], got["length"])
        else:
            self.plot.ground, self.plot.pvis = [], []
            self.plot.made, self.plot.message = {}, ""
            self.plot.update()

    def _fill_levels(self, pvis) -> None:
        rows, last = [], len(pvis) - 1
        for k, (s, z, long, _met) in enumerate(pvis):
            rise = ("" if k == last else roads.grade_text(
                (pvis[k + 1][1] - z) / (pvis[k + 1][0] - s)))
            rows.append((roads.station_text(s), _level(z), rise,
                         localized(f"{long:.1f}") if 0 < k < last else ""))
        held = {(k, c) for k, p in enumerate(pvis) if p[3] is not None
                for c in (0, 1, 3)} | {
            (k - 1, 2) for k, p in enumerate(pvis) if p[3] is not None}
        self.levels.fill(rows, {(0, 0), (last, 0), (last, 2), (0, 3),
                                (last, 3), *held})

    def _show_sections(self) -> None:
        self._rows = []
        if self.road is not None:
            d = roads.data(self.road)
            half = roads.half_width(d) + 8.0
            got = civil.call(
                "sections", key=roads.ground_key(self.terrain),
                built=roads.ground_key(self.terrain, works=True),
                road=roads.asked("r", d), step=20, left=half, right=half)
            self._rows = got["rows"] if got["ok"] else []
        self.stations.fill([(
            roads.station_text(r["sta"]), *(localized(f"{r[k]:.2f}") for k in
                                            ("cut", "fill", "cutVol",
                                             "fillVol")))
            for r in self._rows])
        self.stations.setCurrentCell(0, 0)
        self._cross_at(0)

    def _cross_at(self, r: int) -> None:
        self.cross.show_row(self._rows[r] if 0 <= r < len(self._rows)
                            else None)

    def _terrains(self) -> list:
        from core.terrain_mesh import is_terrain
        return [g for g in self._scene().groups if is_terrain(g)
                and (roads.roads_of(g) or tp.platforms_of(g))]

    def _show_earth(self) -> None:
        rows, cut, fill = [], 0.0, 0.0
        for g in self._terrains():
            got = roads.volumes(g)
            for c in g.children:
                v = got.get(c.uid)
                if v is None:
                    continue
                cut += v["cut"]
                fill += v["fill"]
                rows.append((c.name, *(localized(f"{x:.1f}") for x in (
                    v["cut"], v["fill"])), balance(v["cut"] - v["fill"]),
                    localized(f"{v['area']:.0f}")))
            known = tp._entry(g).get("earth") or {}
            self.loss.setValue(known.get("loss", 0.0))
            self.swell.setValue(known.get("swell", 0.0))
        if len(rows) > 1:
            rows.append((tr("Total"), localized(f"{cut:.1f}"),
                         localized(f"{fill:.1f}"), balance(cut - fill), ""))
        self.works.fill(rows)
        good = cut * (1 - self.loss.value() / 100)
        spare = good - fill
        if not rows:
            text = tr("Nothing is built in the terrain yet")
        elif abs(spare) < 0.05:
            text = tr("The earth cut makes the fill")
        elif spare > 0:
            text = tr("{size} to take away, loose in the truck", size=localized(
                f"{(cut - fill / max(1 - self.loss.value() / 100, .01)) * (1 + self.swell.value() / 100):.1f} m³"))
        else:
            text = tr("{size} to bring in, packed",
                      size=localized(f"{-spare:.1f} m³"))
        self.total.setText(text)

    def _show_lots(self, there) -> None:
        from core import lots
        blocks = [b for b, _g in there]
        chosen = [b for b in blocks if b in self._scene().selection]
        if chosen:
            self.block = chosen[0]
        if self.block not in blocks:
            self.block = blocks[0] if blocks else None
        self.terrain = next((g for b, g in there if b is self.block), None)
        self._seen = None
        self.which.clear()
        for b in blocks:
            self.which.addItem(b.name, b)
        self.which.setCurrentIndex(blocks.index(self.block)
                                   if self.block is not None else -1)
        rows, total = [], 0.0
        for lot in lots.data(self.block)["lots"] if self.block else ():
            m = lots.measures(lot)
            total += m["area"]
            rows.append((lot["name"], localized(f"{m['area']:.2f}"),
                         localized(f"{m['perimeter']:.2f}"), "  ·  ".join(
                             localized(f"{s:.2f}") for s in m["sides"])))
        self.lots.fill(rows, {(r, c) for r in range(len(rows))
                              for c in (1, 2, 3)})
        self.sum.setText(tr("{n} lots, {size} in all", n=len(rows),
                            size=localized(f"{total:.2f} m²"))
                         if rows else tr(
                             "Click inside a block with the Lots tool"))

    def _picked_lots(self) -> list:
        return [self.lots.item(i.row(), 0).text() for i in
                self.lots.selectionModel().selectedRows()]

    def _light(self) -> None:
        """The lots selected in the table, lit on the ground."""
        self._window.viewport._lots_lit = (self.block, set(
            self._picked_lots())) if self.block is not None else None
        self._window.viewport.update()

    def _lots_now(self, new) -> None:
        from core import lots
        if new is None:
            self._window.viewport.flash_status(
                tr("Select in the table two lots or more that touch"), 6000)
            return
        self._window.run_bim(lots.EditBlockCommand(
            self.terrain, self.block, lots=new))
        self.refresh(True)

    def _join(self) -> None:
        from core import lots
        if self.block is not None:
            self._lots_now(lots.joined(lots.data(self.block),
                                       set(self._picked_lots())))

    def _split(self) -> None:
        from core import lots
        names = self._picked_lots()
        if self.block is None or len(names) != 1:
            self._window.viewport.flash_status(
                tr("Select one lot in the table"), 6000)
            return
        self._lots_now(lots.split(lots.data(self.block), names[0]))

    def _renamed(self, item) -> None:
        from core import lots
        d = lots.data(self.block)
        name = item.text().strip()
        if not name or name in {lot["name"] for lot in d["lots"]}:
            self.refresh(True)
            return
        self._lots_now([{**lot, "name": name} if k == item.row() else lot
                        for k, lot in enumerate(d["lots"])])

    # ---- changing it ---------------------------------------------------------------
    def _edit(self, pvis) -> None:
        if self.road is not None and not self._window.run_bim(
                roads.EditRoadCommand(self.terrain, self.road, pvis=pvis)):
            self.refresh(True)

    def _typed(self, item) -> None:
        value = _number(item.text())
        pvis = [list(p) for p in roads.levels(roads.data(self.road))]
        r, c = item.row(), item.column()
        if value is not None:
            if c == 0 and pvis[r - 1][0] < value < pvis[r + 1][0]:
                pvis[r][0] = value
            elif c == 1:
                pvis[r][1] = value
            elif c == 2:
                pvis[r + 1][1] = round(pvis[r][1] + value / 100 * (
                    pvis[r + 1][0] - pvis[r][0]), 3)
            elif c == 3 and value >= 0:
                pvis[r][2] = value
        self._edit(own(pvis))

    def _factors(self) -> None:
        from core.terrain_contours import SetContoursCommand
        value = {"loss": self.loss.value(), "swell": self.swell.value()}
        changed = [g for g in self._terrains()
                   if (tp._entry(g).get("earth") or
                       {"loss": 0.0, "swell": 0.0}) != value]
        if changed:
            self._window.run_bim(SetContoursCommand(changed, value, "earth"))
            self.refresh(True)

    def _hover(self, sta) -> None:
        self.said.setText(self.plot.said())
        vp = self._window.viewport
        vp._route_marker = None
        if sta is not None and self.road is not None:
            from tools.road import world
            got = civil.call("pointAt", road=roads.asked(
                "r", roads.data(self.road)), stas=[sta])
            z = _at(self.plot.made.get("design") or [], sta)
            if got and z is not None:
                vp._route_marker = world(self.terrain, *got[0][:2], z)
        elif sta is not None and self._line is not None:
            vp._route_marker = _along(self._line[1], sta)
        vp.update()

    def _export(self) -> None:
        table = (self.levels, self.stations, self.works, self.lots)[
            self.pages.currentIndex()]
        path, _kind = QFileDialog.getSaveFileName(
            self, tr("Export CSV…"), "", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as out:
            write = csv.writer(out, delimiter=";")
            write.writerow([table.horizontalHeaderItem(c).text()
                            for c in range(table.columnCount())])
            for r in range(table.rowCount()):
                write.writerow([table.item(r, c).text()
                                for c in range(table.columnCount())])


def _along(points, far) -> QVector3D:
    for a, b in zip(points, points[1:]):
        long = math.hypot(b.x() - a.x(), b.y() - a.y())
        if far <= long:
            return a + (b - a) * (far / long if long else 0.0)
        far -= long
    return QVector3D(points[-1])
