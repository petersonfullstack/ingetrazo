# SPDX-License-Identifier: GPL-3.0-or-later
"""The tool of core/bim_pair.py: one element picked, then another."""
from __future__ import annotations

import numpy as np
from PySide6.QtGui import QVector3D

from core import bim_link, bim_pair, bim_types
from core.i18n import tr
from tools.bim import _Maker, _ring


class PairTool(_Maker):
    #: It makes nothing of a category: Properties stays with what is picked.
    category = None

    def __init__(self, key: str) -> None:
        super().__init__()
        self.key, self.what = key, bim_pair.PAIRS[key]
        self.name, self.description = self.what.name, self.what.about
        self.options = self.what.options
        self.values = {o.key: o.default for o in self.options}
        self._first = None

    def on_activate(self, viewport) -> None:
        super().on_activate(viewport)
        self._first = None

    def on_cancel(self, viewport) -> None:
        self.on_activate(viewport)
        viewport.update()

    on_deactivate = on_cancel

    def on_undo(self, viewport) -> bool:
        if self._first is None:
            return False
        self.on_cancel(viewport)
        return True

    # ---- picking ------------------------------------------------------------------
    def _under(self, ctx):
        """The element under the cursor, of those that may be picked now; in
        a plan, the nearest line."""
        viewport = ctx.viewport
        link = viewport.scene.bim
        if link is None or not link.awake:
            return None
        wanted = self.what.second if self._first else self.what.first
        first = self._first[0] if self._first else None

        def fits(i) -> bool:
            category = link.row(i)["category"]
            return i != first and (category == "grid" or (
                i in link.shown and not link.shown[i].group.hidden)) and (
                not wanted or category in wanted)
        group = viewport.pick_group(ctx.screen.x(), ctx.screen.y())
        i = bim_link.element_id(group) if group is not None else None
        if i is not None and fits(i):
            return i
        at = np.array((ctx.world.x(), ctx.world.y()))
        best, found = 0.35, None
        # The grid lines are in the project and on no group.
        grid = [link.id_of(int(n)) for n, row
                in link.project["elements"].items()
                if row["category"] == "grid"]
        for j in filter(fits, [*link.shown, *grid]):
            params = link.params(j)["params"]
            if "start" not in params or "end" not in params:
                continue
            a = np.array(params["start"][:2])
            way = np.array(params["end"][:2]) - a
            t = np.clip((at - a) @ way / max(way @ way, 1e-9), 0.0, 1.0)
            off = float(np.hypot(*(a + way * t - at)))
            if off < best:
                best, found = off, j
        return found

    def on_click(self, ctx) -> None:
        viewport, i = ctx.viewport, self._under(ctx)
        if i is None:
            link = viewport.scene.bim
            wanted = self.what.second if self._first else self.what.first
            viewport.flash_status(
                tr("Select first: {what}", what=", ".join(
                    link.names_of(c) for c in wanted).lower())
                if link is not None and link.awake and wanted
                else tr("Click an element"))
            return
        at = (ctx.world.x(), ctx.world.y())
        if self.what.alone:
            groups = bim_types.selected(viewport.scene)
            if groups:
                viewport.window().run_bim(bim_pair.alone(
                    self.key, i, at, groups, self.values))
            else:
                viewport.flash_status(tr("Select first: {what}",
                                         what=tr("elements")))
        elif self._first is None:
            self._first = (i, at)
        else:
            first, there = self._first
            done = viewport.window().run_bim(bim_pair.join(
                self.key, first, there, i, at, self.values))
            if not (done and self.what.keeps):
                self._first = None
        self._lines = self._mark(viewport.scene.bim, None)
        viewport.update()

    # ---- what it shows ----------------------------------------------------------
    def on_hover(self, ctx) -> None:
        i = self._under(ctx)
        self._lines = self._mark(ctx.viewport.scene.bim, i)
        ctx.viewport.update()

    def _mark(self, link, hover) -> list:
        """The foot of the one picked and of the one under the cursor."""
        lines = []
        for i in {hover, self._first and self._first[0]} - {None}:
            if i in link.shown and len(link.shown[i].points):
                lines += self._foot(link, i)
            elif i not in link.shown:
                known = link.params(i)["params"]
                lines.append(tuple(QVector3D(*known[k][:2], 0.0)
                                   for k in ("start", "end")))
        return lines

    @staticmethod
    def _foot(link, i: str) -> list:
        points = link.shown[i].points
        z = float(points[:, 2].min())
        known = link.params(i)["params"]
        if "start" not in known or "end" not in known:
            (x0, y0), (x1, y1) = points[:, :2].min(0), points[:, :2].max(0)
            return _ring([QVector3D(x, y, z) for x, y in (
                (x0, y0), (x1, y0), (x1, y1), (x0, y1))])
        a, b = (np.array(known[k][:2]) for k in ("start", "end"))
        way = (b - a) / (np.linalg.norm(b - a) or 1.0)
        kind = bim_types.of(link, i)
        side = np.array((-way[1], way[0])) * (
            bim_types.thickness_of(kind) / 2 + 0.01)
        return _ring([QVector3D(*p, z) for p in (
            a - side, b - side, b + side, a + side)])
