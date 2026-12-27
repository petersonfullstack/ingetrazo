# SPDX-License-Identifier: GPL-3.0-or-later
"""Topography ▸ Road: click the ground where the road goes, bend by bend, and
press Enter (or double-click) at its end. A number typed before a bend is the
length of the stretch. Selected, a road is changed by its handles:

- a white **point** — drag it to move that bend or that end; Delete takes a
  bend away;
- a green square in the middle of a stretch — drag it out for a new **bend**;
- an orange diamond on each bend — drag it for a wider or a tighter
  **radius**, or type it."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D

from core import civil, roads
from core.i18n import tr
from tools.base import Tool, ToolContext

#: The radius a new bend is given, when it fits.
BEND = 15.0


def _bent(pis) -> list:
    """``pis`` with the radius of each bend no larger than its stretches
    allow."""
    out = [list(p) for p in pis]
    for k in range(1, len(out) - 1):
        a, b, c = out[k - 1], out[k], out[k + 1]
        one, two = math.dist(a[:2], b[:2]), math.dist(b[:2], c[:2])
        turn = abs(math.remainder(
            math.atan2(c[1] - b[1], c[0] - b[0])
            - math.atan2(b[1] - a[1], b[0] - a[0]), math.tau))
        if turn < 1e-6 or math.pi - turn < 1e-6:
            b[2] = 0.0
            continue
        most = 0.49 * min(one, two) / math.tan(turn / 2)
        b[2] = min(b[2], math.floor(most * 10) / 10)
    return out


def ground_under(viewport, screen):
    """The terrain's group under the cursor, or — the only one of the
    document."""
    from core.terrain_mesh import _vertical, is_terrain
    from tools.terrain import TerrainDeformTool, TerrainStampTool
    target = TerrainDeformTool.pick_target(viewport, screen)
    if target is not None:
        group = TerrainStampTool._terrain_group(viewport, target[0])
        if group is None:
            group = next((g for g in viewport.scene.groups if any(
                c.mesh is target[0] for c in g.children or ())), None)
        if group is not None and is_terrain(group) and _vertical(
                group.xform):
            return group
    return None


def the_terrain(scene):
    """The terrain a work goes in when nothing says which: the one selected,
    or the only one."""
    from core.terrain_mesh import is_terrain
    found = [g for g in scene.groups if is_terrain(g)]
    chosen = [g for g in found if g in scene.selection
              or any(c in scene.selection for c in g.children or ())]
    return (chosen or found or [None])[0] if len(found) == 1 or chosen \
        else None


def local(terrain, p: QVector3D) -> tuple:
    if terrain.xform is not None:
        p = terrain.xform.inverted()[0].map(p)
    return p.x(), p.y()


def world(terrain, x, y, z) -> QVector3D:
    p = QVector3D(x, y, z)
    return terrain.xform.map(p) if terrain.xform is not None else p


def drawn(terrain, d: dict) -> list:
    """The lines a road is shown by while it is drawn or dragged: its middle
    and the edges of its paving, on the ground, in the world."""
    d = {**roads.NEW, **d, "pvis": []}
    d["pis"] = _bent(d["pis"])
    made = civil.call("alignment", road=roads.asked("r", d), seg=3)
    if not made["ok"]:
        pts = [p[:2] for p in d["pis"]]
        rows = [pts]
    else:
        line = made["line"]
        rows = [[p[:2] for p in line]]
        half = d["width"] / 2
        for way in (-half, half):
            edge = []
            for k, (x, y, _s) in enumerate(line):
                a, b = line[max(k - 1, 0)], line[min(k + 1, len(line) - 1)]
                size = math.dist(a[:2], b[:2]) or 1.0
                edge.append((x - (b[1] - a[1]) / size * way,
                             y + (b[0] - a[0]) / size * way))
            rows.append(edge)
    key = roads.ground_key(terrain, works=True)
    out = []
    for row in rows:
        high = civil.call("heights", key=key, at=row)
        last = next((z for z in high if z is not None), 0.0)
        pts = []
        for (x, y), z in zip(row, high):
            last = z if z is not None else last
            pts.append(world(terrain, x, y, last + 0.05))
        out += list(zip(pts, pts[1:]))
    return out


class RoadTool(Tool):
    name = "Road"
    description = ("Click where the road goes, bend by bend, and press Enter "
                   "at its end: it is laid in the terrain, with its slopes.")
    vcb_label = "Length"
    allow_inferences = False
    wireframe_color = (0.09, 0.36, 0.72, 1.0)

    def __init__(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self.terrain = None
        self.points: list = []            # in the terrain's plan
        self._hover = None
        self._lines: list = []
        self.start_point = None

    def on_activate(self, viewport) -> None:
        self._reset()

    def on_deactivate(self, viewport) -> None:
        self._reset()

    def on_cancel(self, viewport) -> None:
        self._reset()
        viewport.update()

    def rubber_band_lines(self):
        return self._lines

    def _at(self, ctx: ToolContext):
        if self.terrain is None:
            return None
        return local(self.terrain, ctx.world)

    def on_hover(self, ctx: ToolContext) -> None:
        if self.points:
            self._hover = self._at(ctx)
            self._show()
        ctx.viewport.update()

    def on_click(self, ctx: ToolContext) -> None:
        if self.terrain is None:
            self.terrain = ground_under(ctx.viewport, ctx.screen)
            if self.terrain is None:
                ctx.viewport.flash_status(tr("Click on a terrain"))
                return
        self._add(self._at(ctx), ctx.world)

    def _add(self, at, there) -> None:
        if self.points and math.dist(at, self.points[-1]) < 0.05:
            return
        self.points.append(at)
        self.start_point = QVector3D(there)
        self._show()

    def on_double_click(self, ctx: ToolContext) -> None:
        self.finish(ctx.viewport)

    def on_value(self, viewport, value) -> bool:
        if isinstance(value, tuple) or not self.points or self._hover is None:
            return False
        a, b = self.points[-1], self._hover
        long = math.dist(a, b)
        if value <= 0 or long < 1e-6:
            return False
        at = tuple(p + (q - p) / long * value for p, q in zip(a, b))
        self._add(at, world(self.terrain, *at, 0.0))
        viewport.update()
        return True

    def on_key(self, viewport, key: int, modifiers) -> bool:
        if key in (Qt.Key_Return, Qt.Key_Enter) and self.points:
            self.finish(viewport)
            return True
        if key == Qt.Key_Backspace and self.points:
            self.points.pop()
            self._show()
            viewport.update()
            return True
        return super().on_key(viewport, key, modifiers)

    def value_label(self):
        if not self.points or self._hover is None or self.start_point is None:
            return None
        from core.units import fmt_len
        return (fmt_len(math.dist(self.points[-1], self._hover)),
                self.start_point)

    def _pis(self, points) -> list:
        return _bent([[x, y, BEND if 0 < k < len(points) - 1 else 0.0]
                      for k, (x, y) in enumerate(points)])

    def _show(self) -> None:
        points = [*self.points, *([self._hover] if self._hover else [])]
        points = [p for k, p in enumerate(points)
                  if not k or math.dist(p, points[k - 1]) > 0.05]
        self._lines = (drawn(self.terrain, {"pis": self._pis(points)})
                       if len(points) > 1 else [])

    def finish(self, viewport) -> None:
        terrain, points = self.terrain, self.points
        if len(points) < 2:
            viewport.flash_status(tr("A road needs two points at least"))
            return
        pis = self._pis(points)
        self._reset()
        lay(viewport, terrain, pis)


class CrosswalkTool(Tool):
    name = "Crosswalk"
    description = ("Click on a road where people cross: a crosswalk is "
                   "painted there, square to the road. A click on one takes "
                   "it away.")
    allow_inferences = False
    uses_snap = False
    wireframe_color = (0.09, 0.36, 0.72, 1.0)

    def __init__(self) -> None:
        self._lines: list = []

    def on_activate(self, viewport) -> None:
        self._lines = []

    def on_deactivate(self, viewport) -> None:
        self._lines = []

    def rubber_band_lines(self):
        return self._lines

    @staticmethod
    def _at(ctx: ToolContext):
        """``(road, terrain, station)`` under the cursor."""
        viewport, spot = ctx.viewport, (ctx.screen.x(), ctx.screen.y())
        group = viewport.pick_group(*spot)
        road = group and work_under(viewport, *spot, group)
        if not road or not roads.is_road(road):
            return None
        terrain = roads.terrain_of(viewport.scene, road)
        got = civil.call("stationOf", road=roads.asked("r", roads.data(road)),
                         at=[local(terrain, ctx.world)])
        return (road, terrain, got[0]["sta"]) if got and got[0] else None

    def on_hover(self, ctx: ToolContext) -> None:
        self._lines, found = [], self._at(ctx)
        if found:
            road, terrain, sta = found
            d = roads.data(road)
            (x, y, way), = civil.call(
                "pointAt", road=roads.asked("r", d), stas=[sta])
            on, side = (math.cos(way), math.sin(way)), (math.sin(way),
                                                        -math.cos(way))
            long, half = d["walk_long"] / 2, d["width"] / 2 - 0.15
            spots = [(x + on[0] * a * long + side[0] * b * half,
                      y + on[1] * a * long + side[1] * b * half)
                     for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
            ring = [world(terrain, px, py, z + 0.03) for (px, py), z in
                    zip(spots, _high(terrain, spots))]
            self._lines = list(zip(ring, ring[1:] + ring[:1]))
        ctx.viewport.update()

    def on_click(self, ctx: ToolContext) -> None:
        found = self._at(ctx)
        if not found:
            ctx.viewport.flash_status(tr("Click on a road"))
            return
        road, terrain, sta = found
        d = roads.data(road)
        there = [s for s in d["walks"] if abs(s - sta) < d["walk_long"] / 2]
        walks = ([s for s in d["walks"] if s not in there] if there
                 else sorted([*d["walks"], round(sta, 2)]))
        ctx.viewport.history.execute(roads.EditRoadCommand(
            terrain, road, walks=walks))
        ctx.viewport.update()


def lay(viewport, terrain, pis) -> bool:
    """A road along ``pis``, selected, its profile on show."""
    command = roads.AddRoadCommand(terrain, pis)
    if not viewport.history.execute(command):
        viewport.flash_status(viewport.history.last_rejected
                              or viewport.history.last_error or "", 6000)
        return False
    viewport.scene.select([command.group])
    window = viewport.window()
    if hasattr(window, "show_road"):
        window.show_road(command.group)
    viewport.update()
    return True


def from_selection(viewport) -> bool:
    """A road along the selected line — edges, or a path on the map."""
    scene = viewport.scene
    terrain = the_terrain(scene)
    if terrain is None:
        viewport.flash_status(tr("Select the terrain too: there are several"))
        return False
    points = selected_line(scene)
    if len(points) < 2:
        viewport.flash_status(tr(
            "Select the line of the road first: edges end to end"))
        return False
    line = [local(terrain, p) for p in points]
    made = civil.call("fromLine", pts=line)
    pis = ([[p["x"], p["y"], p["r"]] for p in made["pis"]] if made["ok"]
           else [[x, y, 0.0] for x, y in line])
    return lay(viewport, terrain, pis)


def selected_line(scene) -> list:
    """The selected edges as one line, end to end, in the world."""
    from core.mesh import Edge
    from georef.profile import selected_geopath
    edges = [e for e in scene.selection if isinstance(e, Edge)]
    if not edges:
        path = selected_geopath(scene)
        return list(path.points) if path is not None else []
    near: dict = {}
    for e in edges:
        for v, w in ((e.v0, e.v1), (e.v1, e.v0)):
            near.setdefault(id(v), (v, []))[1].append(w)
    ends = [v for v, others in near.values() if len(others) == 1]
    now = ends[0] if ends else edges[0].v0
    out, seen = [now], {id(now)}
    while True:
        onward = [w for w in near[id(now)][1] if id(w) not in seen]
        if not onward:
            break
        now = onward[0]
        seen.add(id(now))
        out.append(now)
    place = getattr(scene.edit_group, "xform", None)
    return [place.map(v.position) if place is not None
            else QVector3D(v.position) for v in out]


# ---- The handles of a road ---------------------------------------------------

POINT, ADD, RADIUS = "corner", "add", "radius"
HANDLE_PX = 11.0


def selected_road(viewport):
    """``(road, terrain)`` when the selection is one road."""
    sel = list(viewport.scene.selection)
    if len(sel) != 1 or not roads.is_road(sel[0]):
        return None
    terrain = roads.terrain_of(viewport.scene, sel[0])
    return (sel[0], terrain) if terrain is not None else None


def work_under(viewport, screen_x: float, screen_y: float, group):
    """The road or the platform of the terrain ``group`` under the cursor:
    each is picked by itself, without opening the terrain."""
    from core.terrain_mesh import is_terrain
    from core.site_studies import is_study
    from core.terrain_platform import is_platform
    if not is_terrain(group) or not group.children:
        return None
    block = _block_line_under(viewport, screen_x, screen_y, group)
    if block is not None:
        return block
    face, placed = viewport.pick_face_placement(screen_x, screen_y)
    if face is None or placed is None:
        return None
    return next((c for c in group.children
                 if (roads.is_road(c) or is_platform(c) or is_study(c))
                 and (c.mesh is placed.mesh or any(
                     k.mesh is placed.mesh for k in c.children or ()))),
                None)


def _block_line_under(viewport, sx: float, sy: float, terrain):
    """The block or the study one of whose lines passes under the cursor."""
    from core.lots import blocks_of
    from core.site_studies import studies_of
    for block in (*blocks_of(terrain), *studies_of(terrain)):
        for e in block.mesh.edges:
            p, q = (viewport._world_to_pixel(world(terrain, *v.toTuple()))
                    for v in (e.a, e.b))
            if p is None or q is None:
                continue
            dx, dy = q[0] - p[0], q[1] - p[1]
            t = max(0.0, min(1.0, ((sx - p[0]) * dx + (sy - p[1]) * dy)
                             / (dx * dx + dy * dy or 1.0)))
            if math.hypot(p[0] + t * dx - sx, p[1] + t * dy - sy) < 6:
                return block
    return None


def _high(terrain, spots) -> list:
    key = roads.ground_key(terrain, works=True)
    return [z if z is not None else 0.0
            for z in civil.call("heights", key=key, at=spots)]


def _on_bend(pis, k):
    """The middle of the bend ``k``, and the way out of it."""
    a, b, c = (pis[j] for j in (k - 1, k, k + 1))
    one, two = (math.dist(p[:2], b[:2]) or 1.0 for p in (a, c))
    way = [(p - q) / one + (r - q) / two
           for p, q, r in zip(a[:2], b[:2], c[:2])]
    size = math.hypot(*way)
    if size < 1e-6:
        return None
    way = [w / size for w in way]
    half = math.acos(max(-1.0, min(1.0, sum(
        (p - q) / one * w for p, q, w in zip(a[:2], b[:2], way)))))
    # From the bend's point to the arc: R (1 / sin half - 1).
    reach = 1 / max(math.sin(half), 1e-6) - 1
    return way, reach


def selected_shape(viewport):
    """``(work, terrain)`` of the one road, or study with what was drawn for
    it, that is selected."""
    from core import site_studies as studies
    sel = list(viewport.scene.selection)
    if (len(sel) == 1 and studies.is_study(sel[0])
            and sel[0].ext[studies.KEY].get("pts")):
        terrain = roads.terrain_of(viewport.scene, sel[0])
        return (sel[0], terrain) if terrain is not None else None
    return selected_road(viewport)


def pis_of(work) -> list:
    """The points its handles are at."""
    return (roads.data(work)["pis"] if roads.is_road(work) else
            [[*p[:2], 0.0] for p in work.ext["study"]["pts"]])


def reshaped(terrain, work, pis):
    """The command that gives a work other points."""
    if roads.is_road(work):
        return roads.EditRoadCommand(terrain, work, pis=pis)
    return _study_with(terrain, work, [p[:2] for p in pis])


def _study_with(terrain, work, pts):
    """The command that gives a study other points, its own way."""
    from core import site_studies as studies
    from core.site_studies.commands import EditStudyCommand
    own = getattr(studies.kind_of(work), "reshaped", None)
    return EditStudyCommand(terrain, work, **(
        own(studies.Ground(terrain), studies.data(work), pts) if own
        else {"pts": pts}))


def without(terrain, work, k: int):
    """The command that takes the point ``k`` out of a work."""
    pis = pis_of(work)
    pis = pis[:k] + pis[k + 1:]
    if roads.is_road(work):
        pis = _bent(pis)
        pis[0][2] = pis[-1][2] = 0.0
        return reshaped(terrain, work, pis)
    from core.site_studies import data
    from core.site_studies.commands import EditStudyCommand
    links = data(work).get("links")
    if links is None:
        return _study_with(terrain, work, [p[:2] for p in pis])
    # What came to it goes on to where it went.
    through = [[i, j] for i, m in links if m == k for n, j in links if n == k]
    return EditStudyCommand(terrain, work, pts=[p[:2] for p in pis], links=[
        [i - (i > k), j - (j > k)] for i, j in (*links, *through)
        if k not in (i, j)])


def _way(work) -> str:
    """How the points of a work are joined: as a road, or as its kind of
    study is drawn."""
    from core import site_studies as studies
    return "road" if roads.is_road(work) else studies.kind_of(work).pick


def handles(viewport, terrain, pis, way: str = "road") -> list:
    """``[(kind, index, (sx, sy), label), ...]`` on screen."""
    spots, what = [], []
    for k, (x, y, _r) in enumerate(pis):
        spots.append((x, y))
        what.append((POINT, k, None))
    for k in range(len(pis) - 1 if way in ("road", "line", "area") else 0):
        spots.append(((pis[k][0] + pis[k + 1][0]) / 2,
                      (pis[k][1] + pis[k + 1][1]) / 2))
        what.append((ADD, k, None))
    from core.units import fmt_len
    for k in range(1, len(pis) - 1 if way == "road" else 0):
        got = _on_bend(pis, k)
        if got is None:
            continue
        way, reach = got
        far = max(reach * pis[k][2], 0.0)
        spots.append((pis[k][0] + way[0] * far, pis[k][1] + way[1] * far))
        what.append((RADIUS, k, "R " + fmt_len(pis[k][2])))
    out = []
    for (x, y), z, (kind, k, label) in zip(spots, _high(terrain, spots),
                                          what):
        p = viewport._world_to_pixel(world(terrain, x, y, z))
        if p is None:
            continue
        if kind == RADIUS:                # clear of the point it is of
            p = p[0] + 16, p[1] - 16
        out.append((kind, k, p, label))
    return out


def pick(viewport, terrain, work, sx: float, sy: float):
    rank = {POINT: 0, RADIUS: 1, ADD: 2}
    near = [(math.hypot(p[0] - sx, p[1] - sy) + 2 * rank[kind], kind, k)
            for kind, k, p, _l in handles(viewport, terrain, pis_of(work),
                                          _way(work))
            if math.hypot(p[0] - sx, p[1] - sy) <= HANDLE_PX]
    return min(near)[1:] if near else None


class Drag:
    """A handle of a road being dragged."""

    def __init__(self, viewport, road, terrain, kind, index, sx, sy) -> None:
        self.road, self.terrain = road, terrain
        self.way = _way(road)
        self.data = roads.data(road) if self.way == "road" else {}
        self.pis = [list(p) for p in pis_of(road)]
        self.press, self.moved = (sx, sy), False
        self.kind, self.index = kind, index
        if kind == ADD:
            a, b = self.pis[index], self.pis[index + 1]
            self.pis.insert(index + 1, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2,
                                        BEND])
            self.kind, self.index = POINT, index + 1
        self.start = [list(p) for p in self.pis]
        k = self.index
        self._z = _high(terrain, [self.start[k][:2]])[0]
        self._grab = self._hit(viewport, sx, sy)
        self._now(self.pis)

    def _hit(self, viewport, sx, sy):
        o, d = viewport._pixel_to_ray(sx, sy)
        if o is None:
            return None
        inv = (self.terrain.xform.inverted()[0]
               if self.terrain.xform is not None else None)
        a = inv.map(o) if inv is not None else o
        b = (inv.map(o + d) if inv is not None else o + d) - a
        if abs(b.z()) < 1e-9 or (self._z - a.z()) / b.z() <= 0:
            return None
        p = a + b * ((self._z - a.z()) / b.z())
        return p.x(), p.y()

    def hover(self, viewport, sx, sy) -> None:
        if math.hypot(sx - self.press[0], sy - self.press[1]) >= 3:
            self.moved = True
        hit = self._hit(viewport, sx, sy)
        if hit is None or self._grab is None:
            return
        dx, dy = hit[0] - self._grab[0], hit[1] - self._grab[1]
        pis, k = [list(p) for p in self.start], self.index
        if self.kind == POINT:
            pis[k][0] += dx
            pis[k][1] += dy
        else:
            got = _on_bend(self.start, k)
            if got is None or got[1] < 1e-6:
                return
            way, reach = got
            pis[k][2] = round(max(self.start[k][2] + (
                dx * way[0] + dy * way[1]) / reach, 0.0), 1)
        self._now(pis)

    def _now(self, pis) -> None:
        if self.way != "road":
            self.pis, self.lines = pis, []
            return
        self.pis = _bent(pis)
        self.lines = drawn(self.terrain, {**self.data, "pis": self.pis})

    def type_value(self, value: float) -> bool:
        if self.kind != RADIUS or value < 0:
            return False
        pis = [list(p) for p in self.start]
        pis[self.index][2] = value
        self._now(pis)
        self.moved = True
        return True

    def command(self):
        return (reshaped(self.terrain, self.road, self.pis)
                if self.moved else None)


def draw(viewport, painter, terrain, work, drag=None, hover=None) -> None:
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QColor, QPen, QPolygonF

    from tools.terrain_platform import _tag
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing, True)
    px = viewport._world_to_pixel
    if drag is not None:
        painter.setPen(QPen(QColor(24, 95, 165), 2.0))
        for a, b in drag.lines:
            p, q = px(a), px(b)
            if p is not None and q is not None:
                painter.drawLine(QPointF(*p), QPointF(*q))
    pis, way = drag.pis if drag is not None else pis_of(work), _way(work)
    items = handles(viewport, terrain, pis, way)
    points = [p for kind, _k, p, _l in items if kind == POINT]
    painter.setPen(QPen(QColor(24, 95, 165), 1.0, Qt.DashLine))
    if len(points) == len(pis) and way in ("road", "line", "area", "two"):
        if way == "area":
            points.append(points[0])
        painter.drawPolyline(QPolygonF([QPointF(*p) for p in points]))
    for kind, k, (x, y), label in items:
        lit = hover == (kind, k) or (drag is not None and (
            drag.kind, drag.index) == (kind, k))
        if kind == POINT:
            painter.setPen(QPen(QColor(60, 60, 60), 1.5))
            painter.setBrush(QColor(255, 210, 120) if lit else Qt.white)
            painter.drawEllipse(QPointF(x, y), 6.0, 6.0)
        elif kind == ADD:
            painter.setPen(QPen(QColor(59, 109, 17), 1.0))
            painter.setBrush(QColor(190, 226, 140) if lit
                             else QColor(151, 196, 89))
            painter.drawRect(QRectF(x - 4.5, y - 4.5, 9.0, 9.0))
        else:
            painter.setPen(QPen(QColor(133, 79, 11), 1.0))
            painter.setBrush(QColor(255, 190, 90) if lit
                             else QColor(239, 159, 39))
            painter.drawPolygon(QPolygonF([
                QPointF(x, y - 7), QPointF(x + 7, y), QPointF(x, y + 7),
                QPointF(x - 7, y)]))
            _tag(painter, x + 10, y - 6, label)
    painter.restore()


def hint(kind) -> str:
    return {
        POINT: tr("Drag to move this point of the road; Delete takes it away"),
        ADD: tr("Drag to bend the road here"),
        RADIUS: tr("Drag to change the radius of the bend, or type it"),
    }[kind]
