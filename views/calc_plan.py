# SPDX-License-Identifier: GPL-3.0-or-later
"""A storey as the analysis has it, drawn in plan inside a window: columns,
beams and panels with their names, which way the joists run, what is loaded
and what is wrong. A click picks a piece or, while a load is being placed,
gives a point."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QPainter, QPainterPath,
                           QPen, QPolygonF)
from PySide6.QtWidgets import QSizePolicy, QWidget
from shapely.geometry import Point

from core.i18n import tr
from views import theme

#: The colours of the uses, by how they combine.
TINTS = {"home": "#4f8fd6", "public": "#d6924f", "store": "#8f6fc4",
         None: "#8a94a0"}
WRONG = "#d64545"


class PlanView(QWidget):
    #: The engine's number of the piece clicked.
    picked = Signal(int)
    #: A point given, in metres.
    placed = Signal(float, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(320, 260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setAccessibleName(tr("Plan of the storey"))
        self.structure = None
        self.storey = ""
        #: ``{panel: (how it combines or None, words under its name)}``.
        self.says: dict = {}
        self.chosen: set = set()
        #: ``{piece: (colour, whether it is hatched)}``: how each stands.
        self.tones: dict = {}
        #: The loads put by hand on it: ``(kind, points, words)``.
        self.items: list = []
        #: While a load is placed: its points so far.
        self.placing: list | None = None
        self._over: tuple | None = None
        self._zoom, self._pan, self._held = 1.0, QPointF(), None

    def show_storey(self, structure, storey: str) -> None:
        if (structure, storey) != (self.structure, self.storey):
            self.structure, self.storey = structure, storey
            self._zoom, self._pan = 1.0, QPointF()
        self.update()

    # ---- metres and pixels -----------------------------------------------------------
    def _box(self) -> tuple:
        s = self.structure
        pts = [p for b in s.bars.values() if b.storey == self.storey
               and b.kind != "rib" for p in (b.a, b.b)]
        pts += [c for p in s.panels if p.storey == self.storey
                for c in p.area.exterior.coords]
        if not pts:
            pts = [(0, 0), (1, 1)]
        return (min(p[0] for p in pts), min(p[1] for p in pts),
                max(p[0] for p in pts), max(p[1] for p in pts))

    def _scale(self) -> tuple:
        x0, y0, x1, y1 = self._box()
        wide, high = max(x1 - x0, .5), max(y1 - y0, .5)
        k = min((self.width() - 60) / wide, (self.height() - 60) / high)
        return (max(k, 1.0) * self._zoom, (x0 + x1) / 2, (y0 + y1) / 2)

    def to(self, x: float, y: float) -> QPointF:
        k, cx, cy = self._scale()
        return QPointF(self.width() / 2 + (x - cx) * k + self._pan.x(),
                       self.height() / 2 - (y - cy) * k + self._pan.y())

    def back(self, at: QPointF) -> tuple[float, float]:
        k, cx, cy = self._scale()
        return ((at.x() - self._pan.x() - self.width() / 2) / k + cx,
                (self.height() / 2 + self._pan.y() - at.y()) / k + cy)

    def snapped(self, at: QPointF) -> tuple[float, float]:
        """The point meant: a node or a corner near the mouse, the axis of a
        beam, else where it is, to 5 cm."""
        x, y = self.back(at)
        reach = 9 / self._scale()[0]
        s = self.structure
        near = [p for b in s.bars.values() if b.storey == self.storey
                and b.kind != "rib" for p in (b.a, b.b)]
        near += [c[:2] for p in s.panels if p.storey == self.storey
                 for c in p.area.exterior.coords]
        best = min(near, key=lambda p: math.dist(p, (x, y)), default=None)
        if best and math.dist(best, (x, y)) < reach:
            return round(best[0], 4), round(best[1], 4)
        x, y = round(x / .05) * .05, round(y / .05) * .05
        for b in s.bars.values():
            if b.storey != self.storey or b.kind != "beam":
                continue
            way = (complex(*b.b) - complex(*b.a)) / b.length
            k = way.conjugate() * (complex(x, y) - complex(*b.a))
            if abs(k.imag) < reach and 0 <= k.real <= b.length:
                p = complex(*b.a) + way * k.real
                return round(p.real, 4), round(p.imag, 4)
        return round(x, 4), round(y, 4)

    # ---- drawing -----------------------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(look["canvas"]))
        s = self.structure
        if s is None:
            return
        text, muted = QColor(look["text"]), QColor(look["muted"])
        small, name = QFont(self.font()), QFont(self.font())
        small.setPointSizeF(7.5)
        name.setPointSizeF(9)
        name.setBold(True)
        wrong = {n for q in s.problems if q.weight == "stops"
                 and q.storey == self.storey for n in q.pieces}
        for panel in s.panels:
            if panel.storey == self.storey:
                self._panel(p, panel, wrong, look)
        k = self._scale()[0]
        for bar in s.bars.values():
            if bar.storey != self.storey or bar.kind != "beam":
                continue
            tone, late = self.tones.get(bar.piece, (look["line_strong"],
                                                    False))
            ink = QColor(WRONG if bar.piece in wrong else look["accent"]
                         if bar.piece in self.chosen else tone)
            pen = QPen(QBrush(ink, Qt.BDiagPattern if late and ink == QColor(
                tone) else Qt.SolidPattern), max(bar.width * k, 3))
            pen.setCapStyle(Qt.FlatCap)
            p.setPen(pen)
            p.drawLine(self.to(*bar.a), self.to(*bar.b))
        self._restraints(p, look)
        columns = self.columns_here()
        for bar in columns:
            self._column(p, bar, wrong, look)
        p.setFont(name)
        for line in s.lines:
            if line.storey != self.storey:
                continue
            bars = [s.bars[b] for b in line.bars]
            long = max(bars, key=lambda b: b.length)
            a, b = self.to(*long.a), self.to(*long.b)
            angle = math.degrees(math.atan2(b.y() - a.y(), b.x() - a.x()))
            if angle > 90.5 or angle <= -89.5:
                angle += 180
            self._write(p, (a + b) / 2, line.name, angle, look, text,
                        -max(long.width * k / 2, 2) - 8)
        for stack in s.stacks:
            bar = next((b for b in columns if b.piece in stack.pieces), None)
            if bar is not None:
                at = self.to(*bar.a)
                p.setPen(text)
                p.drawText(at + QPointF(8, -8), stack.name)
        for panel in s.panels:
            if panel.storey == self.storey:
                c = panel.area.representative_point()
                at = self.to(c.x, c.y)
                p.setFont(name)
                self._write(p, at, panel.name, 0, look, text, 0)
                words = self.says.get(panel.id, (None, ""))[1]
                p.setFont(small)
                for n, line in enumerate(words.split("\n") if words else ()):
                    self._write(p, at, line, 0, look, muted, 13 + 11 * n)
        p.setFont(small)
        for kind, points, words in self.items:
            self._item(p, kind, points, words, QColor("#c98a1b"), look)
        for q in s.problems:
            if q.weight == "stops" and q.storey == self.storey and q.at:
                at = self.to(*q.at)
                p.setPen(QPen(QColor(WRONG), 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(at, 9, 9)
        if self.placing is not None and self._over:
            self._item(p, "", [*self.placing, self._over], "",
                       QColor(look["accent"]), look)

    def _restraints(self, p, look) -> None:
        """A ring at each end of a beam free to turn, half of one filled when
        it is half held; dashes along the edges of a slab that only rest."""
        s = self.structure
        p.setPen(QPen(QColor(look["accent"]), 1.5))
        for m in s.model["members"]:
            bar = s.bars.get(m["id"])
            if bar is None or bar.kind != "beam" or bar.storey != \
                    self.storey or "release" not in m:
                continue
            way = (complex(*bar.b) - complex(*bar.a)) / bar.length
            for end, at in ((0, bar.a), (1, bar.b)):
                k = m["release"][end][4]
                if k is None:
                    continue
                c = complex(*at) + way * (1 - 2 * end) * min(
                    .35, bar.length / 4)
                p.setBrush(QColor(look["accent"] if k else look["canvas"]))
                p.drawEllipse(self.to(c.real, c.imag), 4, 4)
        resting = {r["id"] for r in s.model["slabs"] if r.get("hinged")}
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(look["accent"]), 1.5, Qt.DashLine))
        for panel in s.panels:
            if panel.id in resting and panel.storey == self.storey:
                inner = panel.area.buffer(-.20)
                for ring in getattr(inner, "geoms", (inner,)):
                    if not ring.is_empty:
                        p.drawPolygon(QPolygonF([
                            self.to(*c[:2]) for c in
                            ring.exterior.coords]))

    def _panel(self, p, panel, wrong, look) -> None:
        path = QPainterPath()
        for ring in (panel.area.exterior, *panel.area.interiors):
            path.addPolygon(QPolygonF([self.to(*c[:2]) for c in
                                       ring.coords]))
        sort = self.says.get(panel.id, (None, ""))[0]
        tone, late = self.tones.get(panel.piece, (TINTS[sort], False))
        tint = QColor(WRONG if panel.piece in wrong else tone)
        tint.setAlpha(210 if late else 95 if panel.piece in self.chosen
                      else 48)
        p.setPen(QPen(QColor(look["line"]), 1))
        p.setBrush(QBrush(tint, Qt.BDiagPattern if late else
                          Qt.SolidPattern))
        p.drawPath(path)
        # Which way it runs, or both.
        c = panel.area.representative_point()
        at, k = self.to(c.x, c.y), 22
        turns = [0.0, 90.0] if panel.angle is None else [panel.angle]
        own = (self.structure.held.get("slabs") or {}).get(str(
            panel.piece)) or {}
        base = 0.0 if panel.angle is not None else (own.get(
            "turn") or panel.slab.span or 0.0)
        p.setPen(QPen(QColor(look["muted"]), 1))
        for turn in turns:
            way = math.radians(base + turn if panel.angle is None else turn)
            d = QPointF(math.cos(way), -math.sin(way))
            middle = at + QPointF(0, -18)
            size = k if panel.angle is not None else k * .55
            a, b = middle - d * size, middle + d * size
            p.drawLine(a, b)
            for end, sign in ((a, 1), (b, -1)):
                for lean in (.45, -.45):
                    e = QPointF(math.cos(way + lean), -math.sin(way + lean))
                    p.drawLine(end, end + e * 5 * sign)

    def _column(self, p, bar, wrong, look) -> None:
        w, d = bar.section.size
        member = next(m for m in self.structure.model["members"]
                      if m["id"] == bar.id)
        up = member["up"]
        turn = math.atan2(-up[0], up[1])
        c, s = math.cos(turn), math.sin(turn)
        ring = [self.to(bar.a[0] + x * c - y * s, bar.a[1] + x * s + y * c)
                for x, y in ((-w / 2, -d / 2), (w / 2, -d / 2),
                             (w / 2, d / 2), (-w / 2, d / 2))]
        p.setPen(QPen(QColor(look["text"]), 1))
        tone, late = self.tones.get(bar.piece, (look["text"], False))
        ink = QColor(WRONG if bar.piece in wrong else look["accent"]
                     if bar.piece in self.chosen else tone)
        p.setBrush(QBrush(ink, Qt.BDiagPattern if late and ink == QColor(
            tone) else Qt.SolidPattern))
        p.drawPolygon(QPolygonF(ring))

    def _write(self, p, at, words, angle, look, ink, off) -> None:
        p.save()
        p.translate(at)
        p.rotate(angle)
        box = p.fontMetrics().boundingRect(words)
        room = QRectF(-box.width() / 2 - 2, off - box.height() / 2,
                      box.width() + 4, box.height())
        halo = QColor(look["canvas"])
        halo.setAlpha(190)
        p.fillRect(room, halo)
        p.setPen(ink)
        p.drawText(room, Qt.AlignCenter, words)
        p.restore()

    def _item(self, p, kind, points, words, ink, look) -> None:
        at = [self.to(*q) for q in points]
        p.setPen(QPen(ink, 2))
        fill = QColor(ink)
        fill.setAlpha(60)
        p.setBrush(fill)
        if len(at) > 2:
            p.drawPolygon(QPolygonF(at))
        elif len(at) == 2:
            p.drawLine(at[0], at[1])
        for q in at if len(at) < 2 or not kind else ():
            p.drawEllipse(q, 4, 4)
        if words:
            middle = sum(at, QPointF()) / len(at)
            self._write(p, middle, words, 0, look, ink, 14)

    def columns_here(self) -> list:
        """The columns up to the storey, and those that begin on it."""
        s = self.structure
        own = [b for b in s.bars.values() if b.kind == "column"
               and b.storey == self.storey]
        st = next((t for t in s.storeys if t.key == self.storey), None)
        return own if st is None else own + [
            b for b in s.bars.values() if b.kind == "column"
            and abs(s.nodes[b.i][2] - st.height(*b.a)) < .02
            and not any(math.dist(b.a, o.a) < .6 for o in own)]

    # ---- the mouse ----------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self.structure is None:
            return
        if event.button() == Qt.MiddleButton:
            self._held = (event.position(), QPointF(self._pan))
            return
        if event.button() != Qt.LeftButton:
            return
        if self.placing is not None:
            self.placed.emit(*self.snapped(event.position()))
            return
        n = self.piece_at(event.position())
        if n is not None:
            self.picked.emit(n)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self._held is not None:
            start, pan = self._held
            self._pan = pan + event.position() - start
            self.update()
        elif self.placing is not None and self.structure is not None:
            self._over = self.snapped(event.position())
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 — Qt override
        if event.button() == Qt.MiddleButton:
            self._held = None

    def wheelEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self.structure is None:
            return
        at = event.position()
        x, y = self.back(at)
        self._zoom = min(max(self._zoom * 1.0015 ** event.angleDelta().y(),
                             .5), 30.0)
        self._pan += at - self.to(x, y)
        self.update()
        event.accept()

    def piece_at(self, at: QPointF) -> int | None:
        """The column, the beam or the slab there."""
        x, y = self.back(at)
        k = 4 / self._scale()[0]
        s = self.structure
        for b in self.columns_here():
            if math.dist(b.a, (x, y)) < max(*b.section.size) / 2 + k:
                return b.piece
        for b in s.bars.values():
            if b.kind == "beam" and b.storey == self.storey:
                way = (complex(*b.b) - complex(*b.a)) / b.length
                c = way.conjugate() * (complex(x, y) - complex(*b.a))
                if abs(c.imag) < b.width / 2 + k and 0 <= c.real <= b.length:
                    return b.piece
        for q in s.panels:
            if q.storey == self.storey and q.area.contains(Point(x, y)):
                return q.piece
        return None
