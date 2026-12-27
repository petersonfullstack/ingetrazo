# SPDX-License-Identifier: GPL-3.0-or-later
"""The studies of the terrain (core/site_studies) in the panel under the
view: what each worked out, as graphs and tables, to print or to export."""
from __future__ import annotations

import html

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QSplitter,
                               QStackedWidget, QVBoxLayout, QWidget)

from core import site_studies as studies
from core.i18n import tr
from core.units import fmt_len, localized
from views import theme
from views.profile_panel import _nice_ticks
from views.road_plot import LEFT, TOP, Plot, Table


class Graph(Plot):
    """A :class:`core.site_studies.Plot` drawn."""

    def __init__(self) -> None:
        super().__init__()
        self.what = None

    def show_plot(self, what) -> None:
        self.what = what
        points = [q for s in what.series for q in s[1] if q[1] is not None]
        if points:
            ups = [q[1] for q in points]
            if any(s[3] in ("bars", "area") for s in what.series):
                ups.append(0.0)
            self.fit([q[0] for q in points], ups)
        self.update()

    def fit(self, across, heights) -> None:
        super().fit(across, heights)
        if self.what.same:
            f, (x0, x1, z0, z1) = self.frame(), self._over
            scale = max((x1 - x0) / f.width(), (z1 - z0) / f.height())
            mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
            w, h = scale * f.width() / 2, scale * f.height() / 2
            self._over = (mx - w, mx + w, mz - h, mz + h)

    def resizeEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self.what is not None:
            self.show_plot(self.what)
        super().resizeEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        look = theme.tokens()
        if self.what is None or not any(s[1] for s in self.what.series):
            p.fillRect(self.rect(), QColor(look["canvas"]))
            return
        x0, x1 = self._over[:2]
        self.grid(p, {"at": _nice_ticks(x0, x1, 8),
                      "say": lambda s: localized(f"{s:g}")})
        p.save()
        p.setClipRect(self.frame())
        for _name, points, colour, how in self.what.series:
            self._series(p, points, QColor(colour), how)
        p.restore()
        self._legend(p, look)

    def _series(self, p, points, tone, how) -> None:
        soft = QColor(tone)
        soft.setAlpha(60)
        if how == "area" and len(points) > 1:
            p.setPen(Qt.NoPen)
            p.setBrush(soft)
            p.drawPolygon(QPolygonF([self.spot(points[0][0], 0.0), *(
                self.spot(*q[:2]) for q in points),
                self.spot(points[-1][0], 0.0)]))
            p.setBrush(Qt.NoBrush)
        if how == "bars":
            wide = (points[1][0] - points[0][0]) if len(points) > 1 else 1.0
            p.setPen(Qt.NoPen)
            p.setBrush(tone)
            for x, y in points:
                a, b = self.spot(x, y), self.spot(x + wide * 0.9, 0.0)
                p.drawRect(QRectF(a, b).normalized())
            p.setBrush(Qt.NoBrush)
        elif how == "dots":
            p.setPen(QPen(tone, 1.5))
            p.setBrush(QColor("white"))
            for q in points:
                p.drawEllipse(self.spot(*q[:2]), 3.5, 3.5)
            p.setBrush(Qt.NoBrush)
        else:
            self.line(p, points, QPen(
                tone, 2.0, Qt.DashLine if how == "dash" else Qt.SolidLine))

    def _legend(self, p, look) -> None:
        x = LEFT + 4.0
        for name, _points, colour, _how in self.what.series:
            p.setPen(QPen(QColor(colour), 3))
            p.drawLine(QPointF(x, TOP - 11), QPointF(x + 14, TOP - 11))
            p.setPen(QColor(look["muted"]))
            p.drawText(QPointF(x + 18, TOP - 7), name)
            x += 34 + p.fontMetrics().horizontalAdvance(name)
        p.drawText(QRectF(0, TOP - 20, self.width() - 18, 16),
                   Qt.AlignRight, f"{self.what.up}  ×  {self.what.across}")


class StudyPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.group = self.terrain = None
        self.made = None
        self.parts = QListWidget()
        self.parts.setMaximumWidth(230)
        self.parts.currentRowChanged.connect(self._part)
        self.graph = Graph()
        self.table = Table([""])
        self.nothing = QLabel()
        self.nothing.setWordWrap(True)
        self.nothing.setAlignment(Qt.AlignCenter)
        self.stack = QStackedWidget()
        for page in (self.graph, self.table, self.nothing):
            self.stack.addWidget(page)
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.parts)
        split.addWidget(self.stack)
        split.setStretchFactor(1, 1)
        self.notes = QLabel()
        self.notes.setWordWrap(True)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(split, 1)
        foot = QHBoxLayout()
        foot.addWidget(self.notes, 1)
        box.addLayout(foot)

    def show_study(self, terrain, group) -> None:
        same = group is self.group
        row = self.parts.currentRow() if same else 0
        self.group, self.terrain = group, terrain
        self.made = studies.made(terrain, group) if group else None
        self.parts.blockSignals(True)
        self.parts.clear()
        if self.made is not None:
            for what in (*self.made.plots, *self.made.tables):
                self.parts.addItem(what.title)
        self.parts.blockSignals(False)
        self.parts.setVisible(self.parts.count() > 1)
        self.notes.setText("  ·  ".join(self.made.notes)
                           if self.made else "")
        self.notes.setVisible(bool(self.notes.text()))
        self.parts.setCurrentRow(max(0, min(row, self.parts.count() - 1)))
        self._part(self.parts.currentRow())

    def _part(self, n: int) -> None:
        if self.made is None or n < 0:
            self.nothing.setText(tr(
                "What this one works out is in Properties") if self.made
                else tr("Make a study in the Topography tab"))
            self.stack.setCurrentWidget(self.nothing)
            return
        if n < len(self.made.plots):
            self.graph.show_plot(self.made.plots[n])
            self.stack.setCurrentWidget(self.graph)
            return
        what = self.made.tables[n - len(self.made.plots)]
        self.table.setColumnCount(len(what.heads))
        self.table.setHorizontalHeaderLabels(what.heads)
        self.table.fill(what.rows)
        self.stack.setCurrentWidget(self.table)

    def exported(self) -> list:
        """The rows of the table on show, else those of the graph."""
        n = self.parts.currentRow()
        if self.made is None or n < 0:
            return []
        if n >= len(self.made.plots):
            what = self.made.tables[n - len(self.made.plots)]
            return [what.heads, *what.rows]
        what = self.made.plots[n]
        return [["", what.across, what.up], *(
            [name, localized(f"{q[0]:.3f}"), "" if q[1] is None else
             localized(f"{q[1]:.4f}")]
            for name, points, _c, _h in what.series for q in points)]

    # ---- the report ----------------------------------------------------------------
    def report(self, path: str) -> None:
        """All of the study as a PDF: what it was given, what came out, its
        graphs and its tables."""
        from PySide6.QtCore import QMarginsF, QUrl
        from PySide6.QtGui import (QImage, QPageLayout, QPageSize,
                                   QPdfWriter, QTextDocument)
        document = QTextDocument()
        kind, d = studies.kind_of(self.group), studies.data(self.group)
        rows = [(tr(f.name), said(f, d[f.key]))
                for f in studies.shown_fields(kind, d)]
        rows += [(name, said_value(value, how))
                 for name, value, how in self.made.facts]
        text = [f"<h2>{html.escape(self.group.name)}</h2>",
                _rows([tr("Value"), ""], rows)]
        text += [f"<p>{html.escape(n)}</p>" for n in self.made.notes]
        for k, plot in enumerate(self.made.plots):
            graph = Graph()
            graph.resize(900, 360)
            graph.show_plot(plot)
            image = QImage(1800, 720, QImage.Format_RGB32)
            image.setDevicePixelRatio(2)
            image.fill(Qt.white)
            graph.render(image)
            document.addResource(QTextDocument.ImageResource,
                                 QUrl(f"graph{k}"), image)
            text.append(f"<h3>{html.escape(plot.title)}</h3>"
                        f"<img src='graph{k}' width='620'>")
        for table in self.made.tables:
            text += [f"<h3>{html.escape(table.title)}</h3>",
                     _rows(table.heads, table.rows)]
        document.setHtml("<style>td,th{padding:2px 6px} body{"
                         "font-family:Segoe UI;font-size:9pt}</style>"
                         + "".join(text))
        writer = QPdfWriter(path)
        writer.setPageLayout(QPageLayout(
            QPageSize(QPageSize.A4), QPageLayout.Portrait,
            QMarginsF(15, 15, 15, 15), QPageLayout.Millimeter))
        document.print_(writer)


def _rows(heads, rows) -> str:
    def line(cells, tag):
        return "<tr>" + "".join(f"<{tag}>{html.escape(str(c))}</{tag}>"
                                for c in cells) + "</tr>"
    return ("<table border='1' cellspacing='0' width='100%'>"
            + line(heads, "th") + "".join(line(r, "td") for r in rows)
            + "</table>")


def said_value(value, how: str) -> str:
    if value is None:
        return ""
    if how == "length":
        return fmt_len(value)
    if how == "percent":
        return localized(f"{value * 100:.2f} %")
    if how == "angle":
        return localized(f"{value:.1f}°")
    if how == "check":
        return tr("Yes") if value else tr("No")
    return localized(f"{value:g}") if isinstance(value, float) else str(value)


def said(field, value) -> str:
    if field.kind == "choice":
        return next((tr(words) for key, words in (
            field.choices.now() if hasattr(field.choices, "now")
            else field.choices) if key == value), str(value))
    return said_value(value, field.kind)


def write_file(window, group, method: str) -> None:
    """One of the files a study writes, where the user says."""
    from core import roads
    from views.filedialogs import file_dialogs
    kind = studies.kind_of(group)
    words, ext, _m = next(f for f in kind.files if f[2] == method)
    path, _kind = file_dialogs.getSaveFileName(
        window, tr(words), f"{group.name}.{ext}", f"{ext.upper()} (*.{ext})")
    if path:
        text = getattr(kind, method)(roads.terrain_of(
            window.viewport.scene, group), group)
        with open(path, "w", encoding="utf-8", newline="") as out:
            out.write(text)
