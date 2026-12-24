# SPDX-License-Identifier: GPL-3.0-or-later
"""Topography's sculpting: the ground changes under the hand.

- **Raise / Lower / Flatten / Smooth Terrain** (:class:`TerrainBrushTool`):
  hold the button and drag. Ctrl turns Raise into Lower and back, Shift
  smooths for as long as it is held.
- **Deform Terrain** (:class:`LiveDeformTool`): tools.terrain's, with the
  ground itself following the drag.

The wheel sets the radius while the button is down — with Shift, at any
moment —, as in the modelling programs people come from; typing it works as
ever. The arithmetic is core.terrain_sculpt; here is what the screen shows
while it lasts: the terrain leaves the model's buffers and is drawn from the
arrays the brush moves (``Viewport.set_ground_preview``), also between one
stroke and the next, so the whole ground is baked again only once the tool is
put down or something else changes the model."""
from __future__ import annotations

import math
import time

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import QApplication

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
        self._rim = S._rim(g.tris)
        self.show()

    def show(self) -> None:
        if not self.shown:
            self.ground.write()
            self.vp.scene.version += 1        # no arrays of its own to draw
            self.version = self.vp.scene.version
            self.vp.update()
            return
        g = self.ground
        shade = (0.62 + 0.38 * np.abs(g.shade_of @ self._light()))
        out = np.empty((len(g.tris), 3, 6), dtype=np.float32)
        out[:, :, :3] = g.points[g.tris]
        out[:, :, 3:] = np.minimum(
            self._base[:, None, :] * shade[g.tris][:, :, None], 1.0)
        self.vp.set_ground_preview(
            out.tobytes(), g.points[self._rim].astype(np.float32).tobytes())
        self.vp.update()

    # ---- detail, and the end ------------------------------------------------
    def refine(self, centre, radius) -> bool:
        fine = S.refine(self.ground, self.xform, centre, radius * 1.15)
        if fine is self.ground:
            return False
        self.ground = fine
        if self.shown:
            self._laid()
        return True

    def commit(self, before) -> None:
        self.ground.write()
        self.vp.history.execute(S.SculptCommand.made(before, self.mesh))
        self.version = self.vp.scene.version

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


def _target(viewport, x, y):
    """``(mesh, group, xform)`` of the ground under the cursor, or None."""
    pick = getattr(viewport, "pick_face_placement", None)
    face, place = pick(x, y) if callable(pick) else (None, None)
    if face is None:
        return None
    if place is None:
        return viewport.scene.mesh, None, None
    return place.mesh, place, getattr(place, "xform", None)


class TerrainBrushTool(_Radius, Tool):
    """One brush: ``kind`` is what it does (core.terrain_sculpt)."""

    uses_snap = False
    allow_inferences = False
    vcb_label = "Radius"

    def __init__(self, kind, name, description) -> None:
        self.kind = kind
        self.name = name
        self.description = description
        #: The tool is busy while the button is down.
        self.start_point = None
        self._at = None                  # where the brush is, in the world
        self._before = None
        self._level = 0.0
        self._last = 0.0
        self._timer = None

    #: The terrain in hand, the same for the four: going from one brush to
    #: another prepares nothing again.
    _shared = None

    @property
    def _live(self):
        return TerrainBrushTool._shared

    @_live.setter
    def _live(self, live) -> None:
        TerrainBrushTool._shared = live

    # ---- in and out ----------------------------------------------------------
    def on_activate(self, viewport) -> None:
        if self._live is not None and self._live.vp is not viewport:
            self._drop()
        self._check()
        self._at = None

    def on_deactivate(self, viewport) -> None:
        self.on_release(viewport)
        self._at = None

        def left() -> None:
            if not isinstance(viewport.active_tool, TerrainBrushTool):
                self._drop()
        QTimer.singleShot(0, left)

    def _drop(self) -> None:
        live, self._live = self._live, None
        if live is not None:
            live.stop()

    def on_cancel(self, viewport) -> None:
        if self.start_point is not None:
            self._pause()
            self._live.restore(self._before)
        viewport.update()

    # ---- the cursor -----------------------------------------------------------
    def _touch(self, viewport, screen):
        """The point of the ground under the cursor, or None off it."""
        live = self._live
        if live is None or not live.shown:
            return None
        origin, way = viewport._pixel_to_ray(screen.x(), screen.y())
        if origin is None:
            return None
        return live.ground.hit(origin.toTuple(), way.toTuple())

    def on_hover(self, ctx: ToolContext) -> None:
        self._check()
        at = self._touch(ctx.viewport, ctx.screen)
        if at is None and self.start_point is None:
            at = ctx.world.toTuple()
        if at is not None:
            self._at = np.array(at, dtype=float)
        ctx.viewport.update()

    def _check(self) -> None:
        """Let go of a terrain something else changed."""
        if (self._live is not None and self.start_point is None
                and not self._live.current()):
            self._drop()

    def on_click(self, ctx: ToolContext) -> None:
        vp = ctx.viewport
        self._check()
        at = self._touch(vp, ctx.screen)
        if at is None:
            got = _target(vp, ctx.screen.x(), ctx.screen.y())
            if got is None:
                vp.flash_status(tr("Hold the button over a terrain."))
                return
            self._drop()
            self._live = Live(vp, *got)
            if not self._live.ground.ok:
                self._live = None
                vp.flash_status(tr("Only a ground of triangles is sculpted: "
                                   "make one in Topography first."))
                return
            self.fit_radius(self._live.ground)
            at = ctx.world.toTuple()
        self._at = np.array(at, dtype=float)
        self._level = float(at[2])
        self._before = self._live.mesh.capture_state()
        self.start_point = QVector3D(*at)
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
        kind = self.kind
        if keys & Qt.ShiftModifier:
            kind = S.SMOOTH
        elif keys & Qt.ControlModifier:
            kind = {S.RAISE: S.LOWER, S.LOWER: S.RAISE}.get(kind, kind)
        live = self._live
        live.refine(self._at, self.radius)
        live.ground.dab(kind, self._at, self.radius, seconds, self._level)
        live.show()

    def _pause(self) -> None:
        self.start_point = None
        if self._timer is not None:
            self._timer.stop()

    def on_release(self, viewport) -> None:
        if self.start_point is None:
            return
        self._pause()
        self._live.commit(self._before)
        self._before = None

    # ---- the radius -----------------------------------------------------------
    def on_wheel(self, viewport, steps, modifiers) -> bool:
        if self.start_point is None and not modifiers & Qt.ShiftModifier:
            return False
        self.turned(viewport, steps)
        return True

    def on_value(self, viewport, value) -> bool:
        if isinstance(value, tuple) or value <= 0.0:
            return False
        self.radius = value
        self.refresh_hint(viewport)
        viewport.update()
        return True

    def status_clause(self) -> str:
        return tr("Radius {size}", size=_fmt(self.radius))

    def rubber_band_lines(self):
        """The brush's rim, lying on the ground."""
        if self._at is None:
            return []
        if self._live is not None and not self._live.current():
            QTimer.singleShot(0, self._check)
        turn = np.linspace(0.0, 2.0 * math.pi, _RING, endpoint=False)
        ring = np.column_stack([
            self._at[0] + self.radius * np.cos(turn),
            self._at[1] + self.radius * np.sin(turn),
            np.full(_RING, self._at[2])])
        if self._live is not None:
            points = self._live.ground.points
            for p in ring:
                k = int(np.argmin((points[:, 0] - p[0]) ** 2
                                  + (points[:, 1] - p[1]) ** 2))
                p[2] = points[k, 2]
        ring = [QVector3D(*p) for p in ring.tolist()]
        return list(zip(ring, ring[1:] + ring[:1]))


class LiveDeformTool(_Radius, TerrainDeformTool):
    """Deform Terrain with the ground following the drag. With vertices
    selected, or a ground that is not all triangles, it is the one of old:
    lines show where it goes."""

    def __init__(self) -> None:
        super().__init__()
        self._live = None
        self._before = self._rest = None

    def _reset(self) -> None:
        super()._reset()
        live, self._live = getattr(self, "_live", None), None
        if live is not None:
            if self._before is not None:
                live.restore(self._before)
            live.stop()
        self._before = self._rest = None

    def on_click(self, ctx: ToolContext) -> None:
        first = self.start_point is None
        super().on_click(ctx)
        if not first or self.start_point is None or self._anchors:
            return
        got = _target(ctx.viewport, ctx.screen.x(), ctx.screen.y())
        if got is None or got[1] is None:
            return
        if getattr(ctx.viewport, "_preview_groups", None):
            return
        live = Live(ctx.viewport, *got)
        if not live.shown:
            live.stop()
            return
        self._live = live
        self.fit_radius(live.ground)
        self._before = live.mesh.capture_state()
        self._detail()

    def _detail(self) -> None:
        """Fine enough for the radius, from the ground at rest."""
        live = self._live
        if self._rest is not None:
            live.ground.points[:, 2] = self._rest
            live.ground.moved(np.arange(len(self._rest)))
        live.refine(self.start_point.toTuple(), self.radius)
        self._rest = live.ground.points[:, 2].copy()

    def _push(self, height) -> None:
        self._live.ground.push(self._rest, self.start_point.toTuple(),
                               self.radius, height)

    def on_hover(self, ctx: ToolContext) -> None:
        super().on_hover(ctx)
        if self._live is not None:
            self._push(self.height())
            self._live.show()

    def on_wheel(self, viewport, steps, modifiers) -> bool:
        if self.start_point is None and not modifiers & Qt.ShiftModifier:
            return False
        self.turned(viewport, steps)
        if self._live is not None:
            self._detail()
            self._push(self.height())
            self._live.show()
        return True

    def _commit(self, viewport, height: float) -> None:
        live, before = self._live, self._before
        if live is None or abs(height) < 1e-6:
            super()._commit(viewport, height)
            return
        self._push(height)
        live.commit(before)
        self._before = None                    # it is made: nothing to undo
        self._reset()
        viewport.update()

    def rubber_band_lines(self):
        if self._live is None:
            return super().rubber_band_lines()
        top = self.start_point + QVector3D(0.0, 0.0, self.height())
        return self._ring(self.start_point) + [
            (QVector3D(self.start_point), top)]


def brushes() -> dict:
    """The tools by key, in menu order."""
    return {
        "terrain_raise": TerrainBrushTool(S.RAISE, "Raise Terrain", (
            "Hold the button and drag: the ground rises under the brush. "
            "Ctrl lowers it, Shift smooths it; the wheel sets the radius.")),
        "terrain_lower": TerrainBrushTool(S.LOWER, "Lower Terrain", (
            "Hold the button and drag: the ground sinks under the brush. "
            "Ctrl raises it, Shift smooths it; the wheel sets the radius.")),
        "terrain_flatten": TerrainBrushTool(S.FLATTEN, "Flatten Terrain", (
            "Hold the button and drag: the ground goes to the height where "
            "you pressed. Shift smooths it; the wheel sets the radius.")),
        "terrain_smooth": TerrainBrushTool(S.SMOOTH, "Smooth Terrain", (
            "Hold the button and drag: peaks and steps ease off under the "
            "brush. The wheel sets the radius.")),
    }
