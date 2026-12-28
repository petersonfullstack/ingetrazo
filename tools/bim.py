# SPDX-License-Identifier: GPL-3.0-or-later
"""The tools of the Architecture and Structure tabs that make the BIM
engine's elements (core/bim_make.py): by an outline, over the walls, at a
point, in a wall, or behind the faces of what was modelled."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QMatrix4x4, QVector3D
from PySide6.QtWidgets import QApplication

from core import bim_link, bim_make, bim_types, bim_walls, levels
from core.i18n import tr
from tools.base import Tool


def level_z(scene, z: float) -> float:
    """The height of the level worked on: the plan's, else the one under
    ``z``."""
    return (scene.plan_cut.level if scene.plan_cut is not None
            else levels.under(scene, z))


class _Maker(Tool):
    """What they share: the engine warm, a command run, what it made left
    selected."""

    category = "wall"
    shortcut = None

    def __init__(self) -> None:
        self._lines: list = []

    def on_activate(self, viewport) -> None:
        self._lines = []
        bim_link.of(viewport.scene).warm()

    def on_deactivate(self, viewport) -> None:
        self._lines = []

    on_cancel = on_deactivate

    def make(self, viewport, command) -> bool:
        done = viewport.window().run_bim(command)
        result = getattr(command, "commands", [command])[0].result
        if done and result:
            link = viewport.scene.bim
            made = result if isinstance(result, list) else [result]
            viewport.scene.selection.clear()
            viewport.scene.selection.update(
                link.shown[i].group for i in made if i in link.shown)
            viewport.notify_scene_changed()
        notes = getattr(command, "notes", ())
        if done and notes:
            viewport.flash_status("  ·  ".join(notes), 15000)
        return done

    def rubber_band_lines(self):
        return self._lines


def _apart(one, other) -> float:
    """How unlike two matrices are (None: the identity)."""
    a, b = (np.array((m or QMatrix4x4()).data()) for m in (one, other))
    return float(np.abs(a - b).max())


def _ring(points) -> list:
    return list(zip(points, points[1:] + points[:1]))


class OutlineTool(_Maker):
    """Corner by corner, closed on the first one or with Enter; a double
    click takes the whole loop of walls of the level."""

    def __init__(self) -> None:
        super().__init__()
        self.points: list = []

    def on_activate(self, viewport) -> None:
        super().on_activate(viewport)
        self.points = []
        self.work_plane = None

    def on_cancel(self, viewport) -> None:
        self.on_activate(viewport)
        viewport.update()

    on_deactivate = on_cancel

    def on_undo(self, viewport) -> bool:
        if not self.points:
            return False
        self.points.pop()
        self._show(None)
        viewport.update()
        return True

    def _at(self, ctx) -> QVector3D:
        z = (self.points[0].z() if self.points
             else level_z(ctx.viewport.scene, ctx.world.z()))
        return QVector3D(ctx.world.x(), ctx.world.y(), z)

    def on_click(self, ctx) -> None:
        at = self._at(ctx)
        if len(self.points) > 2 and _near(ctx.viewport, at, self.points[0]):
            self._finish(ctx.viewport)
            return
        self.points.append(at)
        self.work_plane = (at, QVector3D(0, 0, 1))
        self._show(None)

    def on_double_click(self, ctx) -> None:
        viewport = ctx.viewport
        z = level_z(viewport.scene, ctx.world.z())
        self.on_activate(viewport)
        self.make(viewport, self.over_walls(z))

    def on_hover(self, ctx) -> None:
        self._show(self._at(ctx) if self.points else None)
        ctx.viewport.update()

    def on_key(self, viewport, key: int, modifiers) -> bool:
        if key in (Qt.Key_Return, Qt.Key_Enter) and len(self.points) > 2:
            self._finish(viewport)
            return True
        return super().on_key(viewport, key, modifiers)

    def _show(self, hover) -> None:
        points = [*self.points, *([hover] if hover is not None else [])]
        self._lines = (_ring(points) if len(points) > 2
                       else list(zip(points, points[1:])))

    def _finish(self, viewport) -> None:
        points = [(p.x(), p.y()) for p in self.points]
        z = self.points[0].z()
        self.on_activate(viewport)
        self.make(viewport, self.command(points, z))

    def command(self, points, z: float):
        raise NotImplementedError

    def over_walls(self, z: float):
        raise NotImplementedError


def _near(viewport, a, b) -> bool:
    p, q = viewport._world_to_pixel(a), viewport._world_to_pixel(b)
    return p is not None and q is not None and (
        abs(p[0] - q[0]) + abs(p[1] - q[1]) < 12)


class FloorTool(OutlineTool):
    name = "Floor"
    category = "floor"
    description = ("Draw the outline of a floor corner by corner, or "
                   "double-click inside the walls.")

    def command(self, points, z):
        return bim_make.floor(points, z, self.category)

    def over_walls(self, z):
        return bim_make.floor_inside_walls(z, self.category)


class CeilingTool(FloorTool):
    name = "Ceiling"
    category = "ceiling"
    description = ("Draw the outline of a ceiling corner by corner, or "
                   "double-click inside the walls.")


class RoofTool(OutlineTool):
    name = "Roof"
    category = "roof"
    description = ("Draw the outline of a roof corner by corner, or "
                   "double-click to cover the walls.")

    def command(self, points, z):
        return bim_make.roof(points, z)

    def over_walls(self, z):
        return bim_make.roof_over_walls(z)


class _InWallTool(_Maker):
    """An opening put in the wall under the cursor."""

    def _under(self, ctx):
        viewport = ctx.viewport
        link = viewport.scene.bim
        if link is None or not link.awake:
            return None
        group = viewport.pick_group(ctx.screen.x(), ctx.screen.y())
        i = bim_link.element_id(group) if group is not None else None
        if i in link.shown and link.row(i)["category"] == "wall":
            return i
        # In a plan the click falls beside a thin wall as often as on it.
        at = np.array((ctx.world.x(), ctx.world.y()))
        z = level_z(viewport.scene, ctx.world.z())
        best, found = 0.35, None
        for j in link.shown:
            if link.row(j)["category"] != "wall":
                continue
            box = link.shown[j].points
            if not box[:, 2].min() - 0.1 <= z <= box[:, 2].max():
                continue
            from core.bim_walls import axis_of
            a, b = axis_of(link, j)
            t = np.clip((at - a) @ (b - a) / ((b - a) @ (b - a)), 0.0, 1.0)
            off = float(np.hypot(*(a + (b - a) * t - at)))
            if off < best:
                best, found = off, j
        return found

    def on_hover(self, ctx) -> None:
        self._lines = []
        link = ctx.viewport.scene.bim
        i = self._under(ctx)
        if i is not None:
            from core.bim_walls import axis_of
            a, b = axis_of(link, i)
            way = (b - a) / np.linalg.norm(b - a)
            half = bim_types.thickness_of(bim_types.of(link, i)) / 2 + 0.01
            side = np.array((-way[1], way[0])) * half
            wide = self._width(link) / 2
            at = a + way * ((np.array((ctx.world.x(), ctx.world.y())) - a)
                            @ way)
            z = float(link.shown[i].points[:, 2].min())
            self._lines = _ring([QVector3D(*p, z) for p in (
                at - way * wide - side, at + way * wide - side,
                at + way * wide + side, at - way * wide + side)])
        ctx.viewport.update()

    def _width(self, link) -> float:
        kind = bim_types.next_type(link, self.category)
        if kind is None:
            return 0.9
        params = bim_types.read(link, kind)["params"]
        if isinstance(params.get("width"), float):
            return params["width"]
        shape = params.get("def") or {}
        name = (shape.get("opening") or {}).get("width")
        return next((p["value"] for p in shape.get("params") or ()
                     if p["name"] == name), 0.9)

    def on_click(self, ctx) -> None:
        i = self._under(ctx)
        if i is None:
            ctx.viewport.flash_status(tr("Click a wall"))
            return
        self.make(ctx.viewport, bim_make.opening(
            self.category, bim_link.number(i),
            (ctx.world.x(), ctx.world.y())))


class DoorTool(_InWallTool):
    name = "Door"
    category = "door"
    description = "Click the point of a wall where the door goes."


class WindowTool(_InWallTool):
    name = "Window"
    category = "window"
    description = "Click the point of a wall where the window goes."


class WallOpeningTool(_InWallTool):
    name = "Wall Opening"
    category = "wallopening"
    description = "Click the point of a wall where the opening goes."


class RoomTool(_Maker):
    name = "Room"
    category = "room"
    description = "Click inside closed walls: the room takes its area."

    def on_click(self, ctx) -> None:
        self.make(ctx.viewport, bim_make.room(
            (ctx.world.x(), ctx.world.y()),
            level_z(ctx.viewport.scene, ctx.world.z())))


class ByFaceTool(_Maker):
    """A click on a modelled face makes the element behind it; a double
    click, one for each face of that kind of the same object."""

    uses_snap = False
    kinds = ("wall",)

    def __init__(self) -> None:
        super().__init__()
        self._last = None

    def _face(self, ctx):
        """``(face, its mesh, its blocks)`` under the cursor, when it will
        do: the one clicked first and then the other copies of its component;
        a loose face has none."""
        viewport = ctx.viewport
        spot = (ctx.screen.x(), ctx.screen.y())
        face, placed = viewport.pick_face_placement(*spot) or (None, None)
        if face is None:
            return None
        if placed is None:
            blocks, mesh = [], viewport.scene.mesh
        else:
            mesh = placed.mesh
            blocks = sorted(
                (b for b in bim_walls.pieces_in(viewport.scene.groups)
                 if b.group.mesh is mesh),
                key=lambda b: _apart(b.matrix, placed.xform))
            if not blocks:                # an element, already
                return None
        ring = self._ring(face, blocks)
        if self.category == "wall" and bim_make.leaning(ring):
            ring = bim_make.upright_ring(face, mesh, blocks)
        return ((face, mesh, blocks)
                if self.category in bim_make.kinds_for(ring) else None)

    @staticmethod
    def _ring(face, blocks):
        return bim_make.ring_of(face, blocks[0].matrix if blocks else None)

    def on_hover(self, ctx) -> None:
        found = self._face(ctx)
        self._lines = []
        if found:
            self._lines = _ring([QVector3D(*p) for p in self._ring(
                found[0], found[2]).tolist()])
        ctx.viewport.update()

    @staticmethod
    def _step_out(viewport) -> None:
        """Out of the component open for editing: its other copies are to
        get their elements too."""
        if any(level["share"] is not None
               for level in viewport.scene._edit_stack):
            viewport.end_group_edit()
            viewport.notify_scene_changed()

    def on_click(self, ctx) -> None:
        self._step_out(ctx.viewport)
        found = self._face(ctx)
        self._last = None
        if found is None:
            ctx.viewport.flash_status(self.refusal())
            return
        self._lines = []
        face, mesh, blocks = found
        ring = self._ring(face, blocks)
        command = bim_make.by_face(self.category, face, mesh, blocks)
        if self.make(ctx.viewport, command):
            self._last = command, ring, mesh, blocks
            if len(blocks) > 1:
                ctx.viewport.flash_status(tr(
                    "Made in the {n} copies of the component",
                    n=len(blocks)), 6000)

    def on_double_click(self, ctx) -> None:
        """The first click made one: that is taken back, and all those of the
        same object are made in one step."""
        history = ctx.viewport.history
        if self._last is None or history.undo_stack[-1:] != [self._last[0]]:
            return
        _command, ring, mesh, blocks = self._last
        self._last = None
        history.undo()
        face = next((f for f in mesh.faces if len(f.loop) == len(ring)
                     and np.allclose(self._ring(f, blocks), ring, atol=1e-4)),
                    None)
        if face is not None:
            self.make(ctx.viewport, bim_make.by_face(
                self.category, face, mesh, blocks, every=True))

    def refusal(self) -> str:
        return {"wall": tr("Click a vertical face of a mass"),
                "roof": tr("Click a sloped or level face of a mass")}.get(
                    self.category, tr("Click a level face of a mass"))


class WallByFaceTool(ByFaceTool):
    name = "Wall by Face"
    category = "wall"
    description = ("Click a vertical face of a mass: the wall takes its "
                   "place.")


class FloorByFaceTool(ByFaceTool):
    name = "Floor by Face"
    category = "floor"
    description = ("Click a level face of a mass: the floor takes its "
                   "place.")


class RoofByFaceTool(ByFaceTool):
    name = "Roof by Face"
    category = "roof"
    description = ("Click a sloped or level face of a mass: the roof lies "
                   "on it.")


class HoleTool(OutlineTool):
    """An opening in the floor, the ceiling or the roof selected."""

    name = "Opening in Floor or Roof"
    description = "Draw the opening corner by corner; Enter closes it."

    def __init__(self) -> None:
        super().__init__()
        self._host = None

    def on_activate(self, viewport) -> None:
        super().on_activate(viewport)
        link = viewport.scene.bim
        groups = [g for g in bim_types.selected(viewport.scene)
                  if link.awake and link.row(bim_link.element_id(g))[
                      "category"] in ("floor", "roof")]
        if groups:
            self._host = bim_link.element_id(groups[0])
            self.category = link.row(self._host)["category"]
        if self._host is None or self._host not in link.shown:
            self._host = None
            viewport.flash_status(tr("Select a floor or a roof first"))

    def command(self, points, _z):
        host, category = self._host, self.category

        def work(link, _scene):
            n = bim_link.number(host)
            outline = [[round(x, 5), round(y, 5)] for x, y in points]
            if category == "floor":
                link.run("floor_opening_add", id=n, outline=outline)
            else:
                holes = link.params(host)["params"].get("holes") or []
                link.run("element_set", id=n, params={
                    "holes": [*holes, outline]})
            return host
        return bim_link.BimCommand(work)

    def _finish(self, viewport) -> None:
        if self._host is not None:
            super()._finish(viewport)

    def on_double_click(self, ctx) -> None:
        self.on_click(ctx)


class SectionTool(_Maker):
    """The line of a section in plan: a view of its own, cut there."""

    name = "Section View"
    category = None
    description = ("Click the two ends of the section; it looks to the "
                   "right of the way you go.")

    def __init__(self) -> None:
        super().__init__()
        self._start = None

    def on_activate(self, viewport) -> None:
        super().on_activate(viewport)
        self._start = None

    on_cancel = on_deactivate = on_activate

    def on_hover(self, ctx) -> None:
        self._lines = ([(self._start, QVector3D(
            ctx.world.x(), ctx.world.y(), self._start.z()))]
            if self._start is not None else [])
        ctx.viewport.update()

    def on_click(self, ctx) -> None:
        if self._start is None:
            self._start = QVector3D(ctx.world)
            return
        a, b = self._start, ctx.world
        self._start, self._lines = None, []

        def work(link, _scene):
            link_view = link.run(
                "view_create", kind="section",
                start=[round(a.x(), 5), round(a.y(), 5)],
                end=[round(b.x(), 5), round(b.y(), 5)])
            return {"view": link_view["id"]}
        window = ctx.viewport.window()
        command = bim_link.BimCommand(work)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            done = window.run_bim(command)
        finally:
            QApplication.restoreOverrideCursor()
        if done:
            window._activate_tool("select")
            window.open_project_view(("view", command.result["view"]))
