# SPDX-License-Identifier: GPL-3.0-or-later
"""What is painted on the paving of a road: the line down its middle, those
along its edges and the crosswalks, where it meets another road and wherever
one was put. A group of its own inside the road's, a hair above the paving,
made again with the road."""
from __future__ import annotations

import numpy as np
import shapely

from core import civil

KEY = "road_marks"
#: How far above the paving the paint is, so that it is seen.
ABOVE = 0.012
WHITE, YELLOW = (0.96, 0.96, 0.94), (0.96, 0.76, 0.13)
#: Across a crosswalk: a bar and the room to the next.
BAR, ROOM = 0.40, 0.40
#: From the end of a rounded corner to the crosswalk.
BACK = 0.6


def is_marks(group) -> bool:
    ext = getattr(group, "ext", None)
    return isinstance(ext, dict) and bool(ext.get(KEY))


def corner_places(items) -> dict:
    """``{road: [(from, to)]}``: the stretches, by the ends of the rounded
    corners (places in plan), where each road is open to another."""
    out: dict = {}
    for item in items:
        for piece in item.get("more") or ():
            out.setdefault((item["id"], piece["major"]), []).append(
                piece["arc"][0][:2])
            out.setdefault((piece["major"], item["id"]), []).append(
                piece["arc"][-1][:2])
    return out


def _stations(asked, places) -> list:
    got = civil.call("stationOf", road=asked, at=places) or []
    return [q["sta"] for q in got if q]


def layout(asked, d: dict, length: float, places: dict, uid: str) -> list:
    """``[(from, to, left, right, tone, square)]`` of every mark, by stations
    and distances from the middle (+ to the right). ``square``: the station
    of a crosswalk, whose bars all stand at right angles to the road there,
    in a bend too; None for what follows the road."""
    from core.roads import at_station
    first, last = d["start"], d["start"] + length
    walks, open_ = [], []
    for (mine, _other), spots in places.items():
        if mine != uid:
            continue
        stas = _stations(asked, spots)
        if not stas:
            continue
        low, high = min(stas), max(stas)
        # A side road is open from the corners to its end.
        if low - first < last - high and high - low < 0.5 * d["width"]:
            low = first
        elif high - low < 0.5 * d["width"]:
            high = last
        open_.append((low, high))
        if d["corner_walks"]:
            if low > first:
                walks.append(low - BACK - d["walk_long"] / 2)
            if high < last:
                walks.append(high + BACK + d["walk_long"] / 2)
    walks += list(d["walks"])
    long = d["walk_long"] / 2
    walks = [s for s in walks if first + long < s < last - long]
    marks = []
    for s in walks:
        count = int((at_station(d, s)["width"] - 0.3 + ROOM) / (BAR + ROOM))
        start = -(count * (BAR + ROOM) - ROOM) / 2
        marks += [(s - long, s + long, start + k * (BAR + ROOM),
                   start + k * (BAR + ROOM) + BAR, "white", s)
                  for k in range(count)]
    shut = open_ + [(s - long - 0.5, s + long + 0.5) for s in walks]

    def free(a, b):
        """What is left of a stretch between the openings."""
        left = [(a, b)]
        for low, high in shut:
            left = [q for p, r in left for q in (
                (p, min(r, low)), (max(p, high), r)) if q[1] - q[0] > 0.3]
        return left
    wide, tone = d["line_wide"], d["line_tone"]
    if d["line"] == "dashed":
        step = d["dash"] + d["dash_room"]
        for k in range(int(length / step) + 1):
            a = first + d["dash_room"] / 2 + k * step
            if a + d["dash"] <= last and any(
                    p <= a and a + d["dash"] <= r
                    for p, r in free(first, last)):
                marks.append((a, a + d["dash"], -wide / 2, wide / 2, tone,
                              None))
    elif d["line"] in ("solid", "double"):
        sides = ([(-wide / 2, wide / 2)] if d["line"] == "solid" else
                 [(-1.5 * wide, -wide / 2), (wide / 2, 1.5 * wide)])
        marks += [(a, b, *side, tone, None) for a, b in free(first, last)
                  for side in sides]
    if d["edges"]:
        cuts = [first, *sorted(s["from"] for s in d["spans"]
                               if first < s["from"] < last), last]
        for p, q in zip(cuts, cuts[1:]):
            half = at_station(d, p)["width"] / 2 - 0.15
            marks += [(a, b, *side, "white", None) for a, b in free(p, q)
                      for side in ((-half, -half + wide),
                                   (half - wide, half))]
    return marks


def tris_of(asked, marks, paving) -> tuple:
    """``(triangles, tones)`` of the ``marks`` on the ``paving``
    (:class:`core.roads._Paving`)."""
    quads, tones = [], []
    for a, b, left, right, tone, square in marks:
        n = max(1, int(np.ceil((b - a) / 1.0)))
        cuts = np.linspace(a, b, n + 1)
        quads += [(p, q, left, right, square)
                  for p, q in zip(cuts, cuts[1:])]
        tones += [tone] * n
    if not quads:
        return np.empty((0, 3, 3)), []
    stas = np.unique([s for q in quads for s in (
        q[:2] if q[4] is None else q[4:])])
    at = civil.call("pointAt", road=asked, stas=stas.tolist())
    known = dict(zip(stas.tolist(), at))
    corners = []
    for p, q, left, right, square in quads:
        for s, off in ((p, left), (p, right), (q, right), (q, left)):
            x, y, way = known[s if square is None else square]
            on = 0.0 if square is None else s - square
            corners.append((x + np.sin(way) * off + np.cos(way) * on,
                            y - np.cos(way) * off + np.sin(way) * on))
    corners = np.array(corners)
    far, high = paving.reach(corners)
    # (nothing is painted where the paving was taken away)
    there = np.asarray(far).reshape(-1, 4).min(1) < 0.05
    space = np.column_stack([corners, high + ABOVE]).reshape(-1, 4, 3)[there]
    tones = [tone for tone, on in zip(tones, there) if on]
    return (np.concatenate([space[:, [0, 1, 2]], space[:, [0, 2, 3]]]),
            [*tones, *tones])


def mesh_of(tris, tones):
    from core.i18n import tr
    from core.mesh import Mesh
    mesh = Mesh()
    if not len(tris):
        return mesh
    paint = {"white": {"color": WHITE, "mat": tr("Road paint, white")},
             "yellow": {"color": YELLOW, "mat": tr("Road paint, yellow")}}
    mesh.add_faces_bulk(tris.reshape(-1, 3), np.full(len(tris), 3),
                        np.ones(len(tris)),
                        [dict(paint[tone]) for tone in tones])
    for e in mesh.edges:              # a stain of paint has no outline
        e.soft = e.hidden = True
    return mesh


def group_in(road):
    """The marks' group of a ``road``, made when it has none."""
    from PySide6.QtGui import QMatrix4x4

    from core.group import Group
    from core.i18n import tr
    found = next((c for c in road.children or () if is_marks(c)), None)
    if found is None:
        found = Group(name=tr("Markings"))
        found.ext = {KEY: True}
        found.xform = QMatrix4x4()
        found.component = False
        road.children.append(found)
    return found


def on_paving(lanes, fall: float):
    """The paving to lay marks on, None without any."""
    from core.roads import _Paving
    good = lanes[shapely.area(shapely.polygons(lanes[:, :, :2])) > 1e-6]
    return _Paving(good, fall) if len(good) else None
