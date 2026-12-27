# SPDX-License-Identifier: GPL-3.0-or-later
"""Push/Pull as the window has it: on what is modelled by faces, the tool of
tools/pushpull.py; on a BIM element, core/bim_push.py — the wall grows, the
slab reaches further — without opening it."""
from __future__ import annotations

import numpy as np
from PySide6.QtGui import QVector3D

from core import bim_link, bim_push
from core.i18n import tr
from core.units import fmt_len
from tools.pushpull import PushPullTool

#: How near a level's height the top of an element lies on it (metres).
NEAR = 0.06


class PushTool(PushPullTool):
    def __init__(self) -> None:
        super().__init__()
        self._forget()

    def _forget(self) -> None:
        #: ``(element, ring, normal, grabbed point)`` under the cursor, and
        #: whether it is being pulled.
        self._element = None
        self._pulling = False
        self._pulled = 0.0
        self._pressed = None
        self._inference_point = self._inference_kind = None

    # ---- which it is ------------------------------------------------------------
    def _element_at(self, ctx):
        viewport = ctx.viewport
        link = viewport.scene.bim
        if link is None or not link.awake or viewport.scene.edit_group:
            return None
        spot = ctx.screen.x(), ctx.screen.y()
        group = viewport.pick_group(*spot)
        i = bim_link.element_id(group) if group is not None else None
        if i not in link.shown:
            return None
        face, placed = viewport.pick_face_placement(*spot)
        if face is None:
            return None
        from core.bim_make import normal_of, ring_of
        ring = ring_of(face, placed.xform if placed is not None else None)
        n = normal_of(ring)
        points = link.shown[i].points
        middle = (points.min(0) + points.max(0)) / 2
        if (ring.mean(0) - middle) @ n < 0:
            n = -n
        grab = viewport._ray_plane(
            *viewport._pixel_to_ray(*spot), QVector3D(*ring.mean(0)),
            QVector3D(*n), allow_grazing=True)
        return (i, ring, n, grab) if grab is not None else None

    def on_hover(self, ctx) -> None:
        if self._pulling:
            _i, ring, n, grab = self._element
            way = QVector3D(*n)
            at = ctx.viewport._project_to_lock_line(
                grab, way, ctx.screen.x(), ctx.screen.y())
            self._pulled = QVector3D.dotProduct(at - grab, way)
            level_with = self._reference(ctx)
            if level_with is not None:
                self._pulled = level_with
            elif abs(n[2]) > 0.9:         # a top stops at the levels
                z = ring[:, 2].max()
                for level in ctx.viewport.scene.bim.levels():
                    if abs(z + self._pulled * n[2] - level["z"]) < NEAR:
                        self._pulled = (level["z"] - z) * float(n[2])
            self._last_screen = ctx.screen.x(), ctx.screen.y()
            ctx.viewport.update()
            return
        self._element = None if self.dragging else self._element_at(ctx)
        if self._element is None:
            super().on_hover(ctx)
        else:
            self.hovered_face = self._hover_group = None
            ctx.viewport.set_hover(None)
            ctx.viewport.update()

    def _reference(self, ctx) -> float | None:
        """How far to pull to be level with what is under the cursor: a
        guide of the Tape Measure, a corner, an edge or a face of anything
        else — as Push/Pull finds them."""
        i, ring, n, _grab = self._element
        link = ctx.viewport.scene.bim
        # Told from the plane of the face, wherever it was grabbed.
        self._anchor = QVector3D(*ring.mean(0))
        self._normal = QVector3D(*n)
        self._cap_positions = [QVector3D(*p) for p in
                               link.shown[i].points.tolist()]
        found = self._infer_reference_distance(ctx)
        if found is not None and self._inference_kind == "face":
            group = ctx.viewport.pick_group(ctx.screen.x(), ctx.screen.y())
            if group is None or bim_link.element_id(group) == i:
                found = None              # its own side, or the bare ground
        if found is None:
            self._inference_point = self._inference_kind = None
        return found

    # ---- the gesture --------------------------------------------------------------
    def on_click(self, ctx) -> None:
        if self._pulling:
            self._take(ctx.viewport, self._pulled)
            return
        if not self.dragging:
            self._element = self._element_at(ctx)
        if self._element is None:
            super().on_click(ctx)
            return
        self._pulling, self._pulled = True, 0.0
        self._infer_cache = None          # the model as it is now
        self._pressed = self._last_screen = ctx.screen.x(), ctx.screen.y()

    def _take(self, viewport, distance: float) -> None:
        i, _ring, n, grab = self._element
        if abs(distance) < 1e-4:
            return
        self._forget()
        link = viewport.scene.bim
        command = bim_push.push(link, i, n, grab.toTuple(), distance)
        if command is None:
            viewport.flash_status(tr(
                "This side is not pulled: change it in the properties"), 6000)
        elif viewport.window().run_bim(command) and i in link.shown:
            viewport.scene.selection.clear()
            viewport.scene.selection.add(link.shown[i].group)
            viewport.notify_scene_changed()
        viewport.update()

    def on_release(self, viewport) -> None:
        if not self._pulling:
            super().on_release(viewport)
        elif np.hypot(self._last_screen[0] - self._pressed[0],
                      self._last_screen[1] - self._pressed[1]) > 6:
            self._take(viewport, self._pulled)

    def on_value(self, viewport, value) -> bool:
        if not self._pulling:
            return super().on_value(viewport, value)
        if isinstance(value, tuple):
            return False
        self._take(viewport, -value if self._pulled < 0 else value)
        return True

    def on_undo(self, viewport) -> bool:
        if not self._pulling:
            return super().on_undo(viewport)
        self._forget()
        viewport.update()
        return True

    def on_cancel(self, viewport) -> None:
        self._forget()
        super().on_cancel(viewport)

    def on_deactivate(self, viewport) -> None:
        self._forget()
        super().on_deactivate(viewport)

    # ---- what it shows --------------------------------------------------------------
    def rubber_band_lines(self):
        if self._element is None:
            return super().rubber_band_lines()
        _i, ring, n, _grab = self._element
        moved = ring + n * self._pulled

        def closed(points):
            at = [QVector3D(*p) for p in points.tolist()]
            return list(zip(at, at[1:] + at[:1]))
        if not self._pulling:
            return closed(ring)
        return [*closed(ring), *closed(moved),
                *((QVector3D(*a), QVector3D(*b))
                  for a, b in zip(ring.tolist(), moved.tolist()))]

    def value_label(self):
        if not self._pulling:
            return super().value_label()
        _i, _ring, n, grab = self._element
        return (fmt_len(abs(self._pulled)),
                grab + QVector3D(*n) * (self._pulled / 2))
