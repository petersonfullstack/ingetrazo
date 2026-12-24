# SPDX-License-Identifier: GPL-3.0-or-later
"""Topography's sculpting: the ground changes under the hand.

- **Flatten / Smooth Terrain** (:class:`TerrainBrushTool`): hold the button
  and drag; Shift smooths for as long as it is held.
- **Deform Terrain** (:class:`LiveDeformTool`): tools.terrain's, with the
  ground itself following the drag.
- **Drag Contour** (:class:`ContourDragTool`): press on a contour line and
  take it elsewhere; the slope comes along.

While any of them is active the terrain shows its contour lines and is
coloured by height (core.terrain_contours); put down, it looks as it did —
the same, when it wears the topographic look.

The wheel sets the radius with Shift at any moment — before the ground is
touched — and by itself while the button is down, as in the modelling
programs people come from; typed with Enter it is exact, and the rim says it.

The arithmetic is core.terrain_sculpt; here is what the screen shows while it
lasts: the terrain leaves the model's buffers and is drawn from the arrays the
brush moves (``Viewport.set_ground_preview``), also between one stroke and the
next, so the whole ground is baked again only once the tool is put down or
something else changes the model."""
from __future__ import annotations

import math
import time

import numpy as np
from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import QApplication

from core import terrain_contours as C
from core import terrain_sculpt as S
from core.i18n import tr
from tools.base import Tool, ToolContext
from tools.terrain import TerrainDeformTool, _fmt

#: The radius of a brush nobody set yet, in sizes of the terrain.
FIRST_RADIUS = 0.08
WHEEL_STEP = 1.12
_RING = 64


class Live:
    """A terrain being worked: its arrays, and the picture made of them."""

    def __init__(self, vp, mesh, group, xform) -> None:
        self.vp, self.mesh, self.group, self.xform = vp, mesh, group, xform
        self.ground = S.Ground(mesh, xform)
        self.shown = False
        self.ends, self.level, self.step = np.empty((0, 2, 3)), (), 0.0
        self._tops, self._topped = [], 0.0
        self.version = vp.scene.version
        if self.ground.ok and group is not None and any(
                g is group for g in vp.scene.groups):
            begin = getattr(vp, "begin_groups_preview", None)
            if begin is not None and getattr(vp, "_program", None):
                self._paint = self._paints()
                begin([group])
                self.shown = True
                self._laid()

    def current(self) -> bool:
        """Nothing but the brush changed the model since."""
        return self.version == self.vp.scene.version

    # ---- what it looks like -------------------------------------------------
    def _paints(self) -> dict:
        """The colour of each kind of face, read off the picture it has."""
        g = self.ground
        chunk = self.vp._preview_chunk(self.group)
        raw = np.frombuffer(bytes(chunk["vcol"] or b""), dtype=np.float32)
        raw = raw.reshape(-1, 3, 6)
        out: dict = {}
        plain = (0.93, 0.92, 0.89)
        if chunk["by_texture"]:
            from PySide6.QtGui import QImage
            key = next(iter(chunk["by_texture"]))
            image = QImage(str(key[0] if isinstance(key, tuple) else key))
            if not image.isNull():
                dot = image.scaled(1, 1, Qt.IgnoreAspectRatio,
                                   Qt.SmoothTransformation).pixelColor(0, 0)
                plain = (dot.redF(), dot.greenF(), dot.blueF())
        middle = raw[:, :, :3].mean(1) if len(raw) else np.empty((0, 3))
        for k, face in enumerate(g.faces):
            kind = self._kind(face)
            if kind in out:
                continue
            out[kind] = plain
            if len(middle):
                at = g.points[g.tris[k]].mean(0)
                far = np.abs(middle - at).max(1)
                near = int(far.argmin())
                if far[near] < 1e-2:
                    n = g.normals[k] / max(np.linalg.norm(g.normals[k]), 1e-12)
                    shade = 0.62 + 0.38 * abs(float(n @ self._light()))
                    out[kind] = tuple(
                        (raw[near, 0, 3:6] / shade).clip(0.0, 1.0).tolist())
        return out

    @staticmethod
    def _kind(face) -> str:
        return repr(sorted(face.attrs.items(), key=str)) if face.attrs else ""

    def _light(self):
        return np.array(self.vp._LIGHT.toTuple())

    def _laid(self) -> None:
        """The triangles are new: their colours and the outline."""
        g = self.ground
        other = next(iter(self._paint.values()))
        self._base = np.array([self._paint.get(self._kind(f), other)
                               for f in g.faces], dtype=np.float32)
        own = np.array([C.painted(f) for f in g.faces], dtype=bool)
        if g.come is not None:
            self._base, own = self._base[g.come], own[g.come]
        self._own = np.flatnonzero(own)
        self._names = self.vp._paint_tones(g.faces)
        # Its outline, and what is drawn on it: streets, lots.
        self._rim = self._lines = S.rim_of(g.tris)
        drawn = [e for e in self.mesh.edges
                 if not e.soft and not e.hidden and len(e.faces) > 1]
        if drawn and g.come is None:
            at = {id(v): k for k, v in enumerate(g.verts)}
            self._lines = np.vstack([self._rim, [
                (at[id(e.v0)], at[id(e.v1)]) for e in drawn]])
        self.show()

    def show(self) -> None:
        if not self.shown:
            self.ground.write()
            self.vp.scene.version += 1        # no arrays of its own to draw
            self.version = self.vp.scene.version
            self.vp.update()
            return
        g = self.ground
        whole = self.group is not None and C.dressed(self.group)
        tint = whole or by_height()
        if tint:
            cam = self.vp.camera
            right, look = cam.right_vector(), cam.forward()
            shade = S.relief(g.shade_of, (right.x(), right.y()),
                             (-right.y(), right.x()), abs(look.z()))
        else:
            shade = 0.62 + 0.38 * np.abs(g.shade_of @ self._light())
        out = np.empty((len(g.tris), 3, 6), dtype=np.float32)
        out[:, :, :3] = g.points[g.tris]
        height = g.points[:, 2]
        self.step = C.interval(height, C.setting(self.group))
        self.ends, self.level = C.lines(g.points, g.tris, self.step)
        water = C.watered(self.group)
        legend = C.bands(height, self.step, water) if tint else []
        if tint and not whole:
            colour = C.tinted(
                self._base.mean(0), height,
                float(np.ptp(g.points[:, :2], axis=0).max()), legend, water)
            colour = colour[g.tris]
        else:
            colour = self._base[:, None, :]
        out[:, :, 3:] = np.minimum(colour * shade[g.tris][:, :, None], 1.0)
        if whole:
            out[:, :, 3:] = C.look(g, self.step,
                                   (self._own, self._base[self._own]), water)
        strong = self.level % C.MAJOR == 0
        self.vp.set_ground_preview(
            out.tobytes(), g.points[self._lines].astype(np.float32).tobytes(),
            (self.ends[~strong].astype(np.float32).tobytes(),
             self.ends[strong].astype(np.float32).tobytes(),
             C.tags(self.ends, self.level, self.step) + self._heights(),
             (legend, self._names if whole else [], self.step)))
        self.vp.update()

    def _heights(self) -> list:
        """The hills' tops, looked for a few times a second."""
        now = time.monotonic()
        if now - self._topped > 0.15:
            self._topped = now
            self._tops = C.tops(self.ground.points, self.ground.edges,
                                np.unique(self._rim), self.step)
        return self._tops

    # ---- detail, and the end ------------------------------------------------
    def refine(self, centre, radius, shape=None, detail=S.DETAIL) -> bool:
        fine = S.refine(self.ground, self.xform, centre,
                        radius if shape is not None else radius * 1.15,
                        shape=shape, detail=detail)
        if fine is self.ground:
            return False
        self.ground = fine
        if self.shown:
            self._laid()
        return True

    def commit(self, before) -> None:
        more = self.ground.come is not None
        self.ground.write()
        self.vp.history.execute(S.SculptCommand.made(before, self.mesh))
        self.version = self.vp.scene.version
        if self.shown and more:
            self._topped = 0.0
            self._laid()
        elif self.shown:
            self._topped = 0.0
            self.show()

    def restore(self, before) -> None:
        self.mesh.restore_state(before)
        self.ground = S.Ground(self.mesh, self.xform)
        if self.shown:
            self._laid()
        else:
            self.show()

    def stop(self) -> None:
        if self.shown:
            self.shown = False
            self.vp.end_groups_preview()
            self.vp.update()


class _Radius:
    """The radius all the sculpting tools share, and the wheel that sets it."""

    _value, _chosen = 3.0, False

    @property
    def radius(self) -> float:
        return _Radius._value

    @radius.setter
    def radius(self, value) -> None:
        _Radius._value, _Radius._chosen = float(value), True

    def fit_radius(self, ground) -> None:
        """Until one is chosen, a radius that suits the terrain."""
        if not _Radius._chosen and ground.ok:
            size = np.ptp(ground.points[:, :2], axis=0).max()
            if size > 0:
                _Radius._value = float(f"{size * FIRST_RADIUS:.2g}")

    def turned(self, viewport, steps) -> None:
        self.radius = float(f"{self.radius * WHEEL_STEP ** steps:.3g}") or 1e-3
        viewport.flash_status(tr("Radius: {size}", size=_fmt(self.radius)))
        self.refresh_hint(viewport)


#: Preferences: the terrain coloured by height while it is sculpted.
TINT_KEY = "topography/colours_by_height"


def by_height() -> bool:
    return str(QSettings().value(TINT_KEY, "1")) != "0"


def _ray(viewport, screen):
    """The line of sight through the cursor, ``(origin, way)`` — begun far
    behind the ground in a parallel view, whose eye may stand inside it."""
    origin, way = viewport._pixel_to_ray(screen.x(), screen.y())
    if origin is None:
        return None
    origin, way = np.array(origin.toTuple()), np.array(way.toTuple())
    if not viewport.camera.perspective:
        origin = origin - way * 1e5
    return origin, way


def _target(viewport, x, y):
    """``(mesh, group, xform)`` of the ground under the cursor, or None."""
    pick = getattr(viewport, "pick_face_placement", None)
    face, place = pick(x, y) if callable(pick) else (None, None)
    if face is None:
        return None
    if place is None:
        return viewport.scene.mesh, None, None
    return place.mesh, place, getattr(place, "xform", None)


class _GroundTool(_Radius):
    """What the sculpting tools share: the terrain in hand — the same for all
    of them, so going from one to another prepares nothing again —, the
    cursor on it, and one stroke at a time."""

    uses_snap = False
    allow_inferences = False
    _shared = None

    #: The tool is busy while there is a stroke.
    start_point = None
    #: Where the cursor is on the ground, in the world.
    _at = None
    _before = None
    @property
    def _live(self):
        return _GroundTool._shared

    @_live.setter
    def _live(self, live) -> None:
        _GroundTool._shared = live

    # ---- in and out ----------------------------------------------------------
    def on_activate(self, viewport) -> None:
        super().on_activate(viewport)
        if self._live is not None and self._live.vp is not viewport:
            self._drop()
        self._check()
        self._at = None
        if self._live is None:
            self._offer(viewport)

    def _offer(self, viewport) -> None:
        """Take the selected terrain, or the only one, in hand at once."""
        from core.terrain_mesh import is_terrain
        scene = viewport.scene
        if not getattr(viewport, "_program", None) \
                or getattr(scene, "edit_group", None) is not None:
            return
        all_ = [g for g in scene.groups
                if is_terrain(g) and scene.entity_visible(g)]
        found = [g for g in all_ if g in scene.selection] or all_
        if len(found) == 1:
            self._take(viewport, found[0].mesh, found[0], found[0].xform)

    def _take(self, viewport, mesh, group, xform) -> bool:
        self._drop()
        live = Live(viewport, mesh, group, xform)
        if not live.ground.ok:
            return False
        self._live = live
        self.fit_radius(live.ground)
        return True

    def on_deactivate(self, viewport) -> None:
        self.on_cancel(viewport)
        super().on_deactivate(viewport)
        self._at = None

        def left() -> None:
            if not isinstance(viewport.active_tool, _GroundTool):
                self._drop()
        QTimer.singleShot(0, left)

    def _drop(self) -> None:
        live, self._live = self._live, None
        if live is not None:
            live.stop()

    def _check(self) -> None:
        """Let go of a terrain something else changed — and take it again."""
        live = self._live
        if live is None or self.start_point is not None or live.current():
            return
        self._drop()
        if live.vp.active_tool is self:
            self._offer(live.vp)

    # ---- the cursor -----------------------------------------------------------
    def _touch(self, viewport, screen):
        """The point of the ground under the cursor, or None off it."""
        live = self._live
        if live is None or not live.shown:
            return None
        ray = _ray(viewport, screen)
        return None if ray is None else live.ground.hit(*ray)

    def _press(self, ctx: ToolContext) -> bool:
        """A stroke begins at the cursor; False, and why, off a terrain."""
        vp = ctx.viewport
        self._check()
        at = self._touch(vp, ctx.screen)
        if at is None:
            got = _target(vp, ctx.screen.x(), ctx.screen.y())
            if got is None:
                vp.flash_status(tr("Hold the button over a terrain."))
                return False
            if not self._take(vp, *got):
                vp.flash_status(tr("Only a ground of triangles is sculpted: "
                                   "make one in Topography first."))
                return False
            at = ctx.world.toTuple()
        self._at = np.array(at, dtype=float)
        self._before = self._live.mesh.capture_state()
        self.start_point = QVector3D(*at)
        return True

    def _finish(self, viewport, keep: bool) -> None:
        """The stroke ends: one undo step, or as if it never was."""
        if self.start_point is None:
            return
        self.start_point = None
        before, self._before = self._before, None
        if keep:
            self._live.commit(before)
        else:
            self._live.restore(before)
        viewport.update()

    def on_cancel(self, viewport) -> None:
        self._finish(viewport, False)

    # ---- the radius -----------------------------------------------------------
    def on_wheel(self, viewport, steps, modifiers) -> bool:
        if self.start_point is None and not modifiers & Qt.ShiftModifier:
            return False
        self.turned(viewport, steps)
        self._resized()
        return True

    def _resized(self) -> None:
        """The radius changed in the middle of a stroke, or not."""

    def on_value(self, viewport, value) -> bool:
        if isinstance(value, tuple) or value <= 0.0:
            return False
        self.radius = value
        self.refresh_hint(viewport)
        viewport.update()
        return True

    def status_clause(self) -> str:
        return tr("Shift + wheel or type: radius {size}.",
                  size=_fmt(self.radius))

    def value_label(self):
        """The radius, by the rim — what is typed shows in its place."""
        if self._at is None:
            return None
        side = QVector3D(*self._at) + QVector3D(self.radius, 0.0, 0.0)
        return tr("Radius {size}", size=_fmt(self.radius)), side

    def _brush_rim(self):
        """The brush's rim, lying on the ground."""
        if self._at is None:
            return []
        live = self._live
        turn = np.linspace(0.0, 2.0 * math.pi, _RING, endpoint=False)
        ring = np.column_stack([
            self._at[0] + self.radius * np.cos(turn),
            self._at[1] + self.radius * np.sin(turn),
            np.full(_RING, self._at[2])])
        if live is not None:
            points = live.ground.points
            for p in ring:
                k = int(np.argmin((points[:, 0] - p[0]) ** 2
                                  + (points[:, 1] - p[1]) ** 2))
                p[2] = points[k, 2]
        ring = [QVector3D(*p) for p in ring.tolist()]
        return list(zip(ring, ring[1:] + ring[:1]))

    def rubber_band_lines(self):
        if self._live is not None and not self._live.current():
            QTimer.singleShot(0, self._check)
        return self._brush_rim()


class TerrainBrushTool(_GroundTool, Tool):
    """One brush: ``kind`` is what it does (core.terrain_sculpt)."""

    vcb_label = "Radius"

    def __init__(self, kind, name, description) -> None:
        self.kind = kind
        self.name = name
        self.description = description
        self._level = 0.0
        self._last = 0.0
        self._timer = None

    def on_hover(self, ctx: ToolContext) -> None:
        self._check()
        at = self._touch(ctx.viewport, ctx.screen)
        if at is None and self.start_point is None:
            at = ctx.world.toTuple()
        if at is not None:
            self._at = np.array(at, dtype=float)
        ctx.viewport.update()

    def on_click(self, ctx: ToolContext) -> None:
        if not self._press(ctx):
            return
        self._level = float(self._at[2])
        self._last = time.monotonic()
        if self._timer is None:
            self._timer = QTimer()
            self._timer.setInterval(16)
            self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        now = time.monotonic()
        self.brush(min(now - self._last, 0.06))
        self._last = now

    def brush(self, seconds: float, modifiers=None) -> None:
        """The brush where it is, for ``seconds``."""
        if self.start_point is None:
            return
        keys = (QApplication.keyboardModifiers() if modifiers is None
                else modifiers)
        kind = S.SMOOTH if keys & Qt.ShiftModifier else self.kind
        live = self._live
        live.refine(self._at, self.radius)
        live.ground.dab(kind, self._at, self.radius, seconds, self._level)
        live.show()

    def _finish(self, viewport, keep: bool) -> None:
        if self._timer is not None:
            self._timer.stop()
        super()._finish(viewport, keep)

    def on_release(self, viewport) -> None:
        self._finish(viewport, True)


class ContourDragTool(_GroundTool, Tool):
    """Press on a contour line and drag it over the plan. The line under the
    cursor lights up first."""

    name = "Drag Contour"
    description = ("Press on a contour line and drag it: the slope comes "
                   "along, less and less out to the radius. The wheel sets "
                   "the radius.")
    vcb_label = "Radius"
    #: The line answers this near (pixels).
    REACH_PX = 14.0

    def __init__(self) -> None:
        self._line = None                # the number of the line lit
        self._rest = self._tree = self._to = None

    def _nearest(self, viewport, screen):
        """``(line, point)`` of the contour under the cursor, or None."""
        live = self._live
        if live is None or not len(live.ends):
            return None
        x, y, front = viewport._project_px(live.ends.reshape(-1, 3))
        px = np.column_stack([x, y])
        a, b = px[::2], px[1::2]
        p = np.array([screen.x(), screen.y()])
        d = b - a
        size = np.maximum(np.einsum("ij,ij->i", d, d), 1e-12)
        t = np.clip(np.einsum("ij,ij->i", p - a, d) / size, 0.0, 1.0)
        far = np.hypot(*(a + d * t[:, None] - p).T)
        far[~(front[::2] & front[1::2])] = np.inf
        k = int(far.argmin())
        if far[k] > self.REACH_PX:
            return None
        point = live.ends[k, 0] + (live.ends[k, 1] - live.ends[k, 0]) * t[k]
        return int(live.level[k]), point

    def _flat(self, viewport, screen):
        """The cursor on the level of the line being dragged."""
        ray = _ray(viewport, screen)
        if ray is None or abs(ray[1][2]) < 1e-6:
            return None
        origin, way = ray
        t = (self.start_point.z() - origin[2]) / way[2]
        return None if t <= 0 else origin + way * t

    def on_hover(self, ctx: ToolContext) -> None:
        if self.start_point is not None:
            to = self._flat(ctx.viewport, ctx.screen)
            if to is not None:
                self._to = to
                self._pull()
            return
        self._check()
        got = self._nearest(ctx.viewport, ctx.screen)
        self._line, self._at = (None, None) if got is None else got
        ctx.viewport.update()

    def on_click(self, ctx: ToolContext) -> None:
        self._check()
        if self._live is None:
            if self._press(ctx):              # another terrain: its lines
                self._finish(ctx.viewport, False)
        got = self._nearest(ctx.viewport, ctx.screen)
        if got is None:
            ctx.viewport.flash_status(tr(
                "Press on a contour line: they show where the terrain has "
                "relief."))
            return
        self._line, self._at = got
        live = self._live
        self._before = live.mesh.capture_state()
        self.start_point = QVector3D(*self._at)
        live.refine(self._at, self.radius, detail=S.FINE)
        self._rest = live.ground.points[:, 2].copy()
        self._tree = live.ground.tree()
        self._to = self._at

    def _pull(self) -> None:
        live = self._live
        live.ground.drag(self._tree, self._rest, self.start_point.toTuple(),
                         self._to, self.radius)
        live.show()

    def _resized(self) -> None:
        if self.start_point is not None:
            self._pull()

    def on_release(self, viewport) -> None:
        if self.start_point is not None:
            still = np.hypot(*(self._to - self._at)[:2]) < 1e-6
            self._finish(viewport, not still)

    def rubber_band_lines(self):
        if self._live is not None and not self._live.current():
            QTimer.singleShot(0, self._check)
        live = self._live
        if live is None or self._line is None or self._at is None:
            return []
        centre = self._at if self.start_point is None else self._to
        of = live.ends[np.asarray(live.level) == self._line]
        near = np.hypot(*(of.mean(1)[:, :2] - centre[:2]).T) < self.radius
        return [(QVector3D(*a), QVector3D(*b)) for a, b in of[near].tolist()]


class LiveDeformTool(_GroundTool, TerrainDeformTool):
    """Deform Terrain with the ground following the drag: round the click,
    or — with a closed shape selected, a face or its outline — the ground
    under the whole shape, its slope running out to the radius. With
    vertices of the open ground selected, or a ground that is not all
    triangles, it is the one of old: lines show where it goes."""

    uses_snap = TerrainDeformTool.uses_snap

    def __init__(self) -> None:
        super().__init__()
        self._rest = self._shares = None
        #: The selected shape on the plan (shapely), and its slope's foot.
        self._shape = self._foot = None

    @staticmethod
    def _selected_shape(viewport):
        """The closed shape selected, drawn apart from the terrain."""
        from shapely import Polygon
        from core.terrain_mesh import is_terrain
        from core.terrain_outline import selected_shape
        scene = viewport.scene
        if getattr(scene, "edit_group", None) is not None \
                or not any(is_terrain(g) for g in scene.groups):
            return None
        got = selected_shape(scene)
        if got is None:
            return None
        shape = Polygon([(p.x(), p.y()) for p in got[0]]).buffer(0)
        return shape if shape.area > 1e-6 else None

    def on_activate(self, viewport) -> None:
        self._shape = self._foot = None
        shape = self._selected_shape(viewport)
        super().on_activate(viewport)
        self._shape = shape
        if shape is not None:
            if self._live is None:
                self._offer(viewport)
            viewport.flash_status(tr(
                "The whole shape goes up or down: click, move and click "
                "again, or type its height"), 8000)

    def _by_vertices(self, viewport) -> bool:
        return self._shape is None and bool(self.selected_count(viewport))

    def _offer(self, viewport) -> None:
        if not self._by_vertices(viewport):
            super()._offer(viewport)

    def on_click(self, ctx: ToolContext) -> None:
        vp = ctx.viewport
        if self.start_point is not None or self._by_vertices(vp):
            TerrainDeformTool.on_click(self, ctx)
            return
        self._check()
        if self._live is None:
            got = _target(vp, ctx.screen.x(), ctx.screen.y())
            if got is None or got[1] is None or not self._take(vp, *got) \
                    or not self._live.shown:
                self._drop()
                TerrainDeformTool.on_click(self, ctx)
                return
        if not self._press(ctx):
            return
        self.hover_point = QVector3D(self.start_point)
        self._start_screen = ctx.screen
        self._target = (self._live.mesh, self._live.xform)
        self._rest = None
        self._detail()

    def _detail(self) -> None:
        """Fine enough for the radius, from the ground at rest."""
        live = self._live
        if self._rest is not None:
            live.ground.points[:, 2] = self._rest
            live.ground.moved(np.arange(len(self._rest)))
        centre = self.start_point.toTuple()
        live.refine(centre, self.radius, self._shape, S.FINE)
        self._rest = live.ground.points[:, 2].copy()
        self._shares = (
            live.ground.shares(centre, self.radius) if self._shape is None
            else live.ground.shares_round(self._shape, self.radius))

    def _push(self, height) -> None:
        self._live.ground.push(self._rest, self._shares, height)

    def on_hover(self, ctx: ToolContext) -> None:
        if self.start_point is None:
            self._check()
        TerrainDeformTool.on_hover(self, ctx)
        at = (self._touch(ctx.viewport, ctx.screen)
              if self.start_point is None else None)
        if at is not None:
            self.hover_point = QVector3D(*at)
        self._at = (None if self.hover_point is None or self.start_point
                    is not None else np.array(self.hover_point.toTuple()))
        if self._before is not None:
            self._push(self.height())
            self._live.show()

    def _resized(self) -> None:
        if self._before is not None:
            self._detail()
            self._push(self.height())
            self._live.show()

    def on_value(self, viewport, value) -> bool:
        return TerrainDeformTool.on_value(self, viewport, value)

    def value_label(self):
        return (super().value_label() if self.start_point is None
                else TerrainDeformTool.value_label(self))

    def status_clause(self) -> str:
        if self._anchors or (self._viewport is not None
                             and self._by_vertices(self._viewport)):
            return TerrainDeformTool.status_clause(self)
        return super().status_clause()

    def _commit(self, viewport, height: float) -> None:
        if self._before is None:
            TerrainDeformTool._commit(self, viewport, height)
            return
        self._push(height)
        self._finish(viewport, abs(height) >= 1e-6)
        TerrainDeformTool._reset(self)

    def on_cancel(self, viewport) -> None:
        if self._before is not None:
            self._finish(viewport, False)
        TerrainDeformTool.on_cancel(self, viewport)

    def rubber_band_lines(self):
        if self._before is None:
            if self.start_point is None and self._live is not None:
                return super().rubber_band_lines()
            return TerrainDeformTool.rubber_band_lines(self)
        top = self.start_point + QVector3D(0.0, 0.0, self.height())
        return self._brush_rim() + [(QVector3D(self.start_point), top)]

    def _brush_rim(self):
        """Round the click its circle; of a shape, the shape and the foot of
        its slope."""
        live = self._live
        if self._shape is None or live is None:
            if self.start_point is not None:
                return self._ring(self.start_point)
            return super()._brush_rim()
        kept = self._foot
        if kept is None or kept[0] != self.radius:
            foot = self._shape.buffer(self.radius)
            kept = self._foot = (self.radius, [
                np.array(ring.coords) for area in (self._shape, foot)
                for part in getattr(area, "geoms", [area])
                for ring in [part.simplify(self.radius * 0.02).exterior]])
        points = (live.ground.points if self._before is None
                  else np.column_stack([live.ground.points[:, :2],
                                        self._rest]))
        out = []
        for ring in kept[1]:
            at = [int(np.argmin(np.hypot(*(points[:, :2] - p).T)))
                  for p in ring]
            line = [QVector3D(x, y, points[k, 2])
                    for (x, y), k in zip(ring.tolist(), at)]
            out += zip(line, line[1:])
        return out


def brushes() -> dict:
    """The tools by key, in menu order."""
    return {
        "terrain_flatten": TerrainBrushTool(S.FLATTEN, "Flatten Terrain", (
            "Hold the button and drag: the ground goes to the height where "
            "you pressed. Shift smooths it; the wheel sets the radius.")),
        "terrain_smooth": TerrainBrushTool(S.SMOOTH, "Smooth Terrain", (
            "Hold the button and drag: peaks and steps ease off under the "
            "brush. The wheel sets the radius.")),
        "terrain_contour_drag": ContourDragTool(),
    }
