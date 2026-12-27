# SPDX-License-Identifier: GPL-3.0-or-later
"""The drawings of a road for whoever builds it: sheets with its plan over
its profile, stretch by stretch, and its cross sections, laid out by
CivilCraft's own code (core/civil.py) and written as a PDF of lines."""
from __future__ import annotations

import math
import re

import numpy as np

from core import civil, roads
from core.i18n import tr

PAPERS = ("a1", "a3", "a4")
SCALES = (100, 200, 250, 500, 1000, 2000)
RISES = (1, 2, 4, 5, 10)
MINOR, MAJOR, EDGE, LOT = "#b9a58f", "#8a6b4d", "#303030", "#1e48c8"


def _plan(terrain) -> list:
    """What the plan shows: the contours of the ground as built, every road
    with its markings and the lots."""
    from core import lots, road_marks
    from core import terrain_contours as tc
    from core.site_lay import Soup
    items = []
    tris, _owner = roads.built(terrain)
    points, index = Soup(tris, np.zeros(len(tris))).indexed()
    step = tc.interval(points[:, 2], tc.setting(terrain) or tc.AUTO)
    ends, level = tc.lines(points, index, step)
    strong = level % tc.MAJOR == 0
    for rows, color, wide in ((ends[~strong], MINOR, 0.13),
                              (ends[strong], MAJOR, 0.25)):
        if len(rows):
            items.append({"layer": "", "kind": "segs", "color": color,
                          "width": wide,
                          "segs": rows[:, :, :2].reshape(-1, 4).tolist()})
    for z, (x, y, _z) in tc.tags(ends, level, step):
        items.append(_text(x, y, f"{z:g}", 1.6, MAJOR))
    for road in roads.roads_of(terrain):
        for f in road_marks.group_in(road).mesh.faces:
            items.append({"layer": "", "kind": "fill", "color": "#9a9a9a",
                          "strength": 100, "pts": [
                              {"x": p.x(), "y": p.y()} for p in f.vertices]})
        segs = [[*e.a.toTuple()[:2], *e.b.toTuple()[:2]]
                for e in road.mesh.edges if not e.soft and not e.hidden]
        items.append({"layer": "", "kind": "segs", "color": EDGE,
                      "width": 0.18, "segs": segs})
        d = roads.data(road)
        line = roads.asked("r", d)
        made = civil.call("alignment", road=line, step=20)
        items.append({"layer": "", "kind": "poly", "color": "#c00000",
                      "width": 0.3, "pts": [
                          {"x": x, "y": y} for x, y, _s in made["line"]]})
        for t in made["ticks"]:
            nx, ny = math.sin(t["dir"]), -math.cos(t["dir"])
            items.append({"layer": "", "kind": "segs", "color": "#c00000",
                          "width": 0.25, "segs": [[
                              t["x"] - nx, t["y"] - ny, t["x"] + nx,
                              t["y"] + ny]]})
            items.append(_text(t["x"] + nx * 1.6, t["y"] + ny * 1.6,
                               str(round(t["sta"] / 20)), 1.8, "#c00000",
                               t["dir"]))
    for block in lots.blocks_of(terrain):
        for lot in lots.data(block)["lots"]:
            m = lots.measures(lot)
            items.append({"layer": "", "kind": "poly", "color": LOT,
                          "width": 0.2, "closed": True, "pts": [
                              {"x": x, "y": y} for x, y in lot["pts"]]})
            items.append(_text(*m["middle"], lot["name"], 2.6, LOT))
    return items


def _text(x, y, text, size, color, turn=0.0) -> dict:
    return {"layer": "", "kind": "text", "x": float(x), "y": float(y),
            "mm": size, "rot": turn, "text": text, "align": "center",
            "middle": True, "color": color}


def sheets(terrain, road, paper="a3", scale=500, rise=10, title="",
           sections=True) -> dict:
    d = roads.data(road)
    return civil.call(
        "sheets", key=roads.ground_key(terrain),
        built=roads.ground_key(terrain, works=True),
        road=roads.asked(road.name, d), items=_plan(terrain), paper=paper,
        scale=scale, vex=rise, title=title or road.name, name=road.name,
        half=roads.half_width(d) + 6.0, sections=sections)


def said(text: str) -> str:
    """Stations as the program says them: by stakes of twenty metres."""
    from core.units import localized

    def stake(found):
        sta = int(found[1]) * 1000 + float(found[2])
        n = math.floor(sta / 20 + 1e-6)
        over = sta - n * 20
        return f"{n}" if over < 0.005 else f"{n} + {over:.2f}"
    return localized(re.sub(r"(\d+)\+(\d{3}(?:\.\d+)?)", stake, text)
                     .replace("sq m", "m²"))


def write(path, made: dict) -> int:
    """The sheets as the pages of a PDF; how many."""
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter
    pages = made["sheets"]
    if not pages:
        return 0
    out = QPdfWriter(str(path))
    out.setCreator("IngeTrazo")
    out.setTitle(tr("Road sheets"))
    out.setResolution(1200)

    def size(page) -> QPageLayout:
        return QPageLayout(QPageSize(QSizeF(page["w"], page["h"]),
                                     QPageSize.Millimeter),
                           QPageLayout.Portrait, QMarginsF(0, 0, 0, 0))
    out.setPageLayout(size(pages[0]))
    p = QPainter(out)
    for k, page in enumerate(pages):
        if k:
            out.setPageLayout(size(page))
            out.newPage()
        p.save()
        dots = 1200 / 25.4
        p.scale(dots, dots)
        draw(p, page)
        p.restore()
    p.end()
    return len(pages)


def draw(p, page: dict) -> None:
    """One sheet with ``p``, whose unit is a millimetre of paper."""
    from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
    from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QPainter,
                               QPainterPath, QPen, QPolygonF)
    p.setRenderHint(QPainter.Antialiasing)
    high = page["h"]

    def at(q):
        return QPointF(q["x"], high - q["y"])

    def stroke(s) -> None:
        pen = QPen(QColor(s["color"]), s["width"])
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        if s.get("dash"):
            pen.setDashPattern([max(d / s["width"], 0.01)
                                for d in s["dash"]])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        if s.get("segs"):
            p.drawLines([QLineF(at(a), at(b)) for a, b in s["segs"]])
        elif s.get("pts"):
            line = QPolygonF([at(q) for q in s["pts"]])
            (p.drawPolygon if s.get("closed") else p.drawPolyline)(line)

    def write_text(t) -> None:
        # The height is that of the capitals; drawn as outlines, it keeps
        # its size on any printer.
        font = QFont("Arial")
        font.setPixelSize(100)
        path, words = QPainterPath(), said(t["text"])
        path.addText(0, 0, font, words)
        wide = QFontMetricsF(font).horizontalAdvance(words)
        k = t["h"] / 72
        p.save()
        p.translate(at(t))
        p.rotate(-math.degrees(t.get("rot") or 0))
        p.scale(k, k)
        p.translate({"center": -wide / 2, "right": -wide}.get(
            t.get("align"), 0), 36 if t.get("middle") else 0)
        p.fillPath(path, QColor(t["color"]))
        p.restore()
    for view in page["views"]:
        c = view["clip"]
        p.save()
        p.setClipRect(QRectF(c["x0"], high - c["y1"], c["x1"] - c["x0"],
                             c["y1"] - c["y0"]))
        for f in view.get("fills") or ():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(f["color"]))
            p.drawPolygon(QPolygonF([at(q) for q in f["pts"]]))
        for s in view["strokes"]:
            stroke(s)
        for t in view.get("texts") or ():
            write_text(t)
        p.restore()
    for s in page["chrome"]:
        stroke(s)
    for t in page["chromeTexts"]:
        write_text(t)
