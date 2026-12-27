# SPDX-License-Identifier: GPL-3.0-or-later
"""Driving along a road: the view goes down its lane at the height of the eyes
of who drives, at its speed."""
from __future__ import annotations

import copy
import time

import numpy as np
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QVector3D

from core import civil, roads
from core.i18n import tr
from core.units import localized
from tools.road import world
from tools.walkthrough import _EyeTool

LOOKS = ("target", "distance", "yaw", "pitch", "up", "fov_deg",
         "perspective")


class DriveTool(_EyeTool):
    name = "Drive"
    description = ("Drives along the road: Space stops and goes on, up and "
                   "down change the speed, R turns round, Esc leaves.")
    vcb_label = "Speed (km/h)"
    EYE = 1.20

    def __init__(self) -> None:
        self._viewport = self.road = self.terrain = self._timer = None
        self.speed, self.way, self.going = 40.0, 1, True
        self.at, self._last, self._was = 0.0, None, None

    def on_activate(self, viewport) -> None:
        super().on_activate(viewport)
        d = roads.data(self.road)
        line = np.array(civil.call("alignment", road=roads.asked("r", d),
                                   seg=1)["line"], float)
        self.far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(
            line[:, :2], axis=0).T))])
        levels = np.array([p[:2] for p in roads.levels(d)], float)
        z = np.array([h if h is not None else 0.0 for h in _levels(
            self.terrain, line, levels)])
        self.line = np.column_stack([line[:, :2], z])
        self.lane = float(d["width"]) / 4
        self.at, self.way, self.going = 0.0, 1, True
        camera = viewport.camera
        self._was = {k: copy.copy(getattr(camera, k)) for k in LOOKS}
        camera.perspective = True
        self._last = time.perf_counter()
        if self._timer is None:
            self._timer = QTimer(viewport)
            self._timer.setInterval(33)
            self._timer.timeout.connect(self.tick)
        self._timer.start()
        self._look()

    def on_deactivate(self, viewport) -> None:
        if self._timer is not None:
            self._timer.stop()
        if self._was:
            for k, v in self._was.items():
                setattr(viewport.camera, k, v)
            self._was = None
        super().on_deactivate(viewport)
        viewport.update()

    def value_label(self):
        return (localized(f"{self.speed:.0f}"), None)

    def on_value(self, viewport, value) -> bool:
        if not isinstance(value, (int, float)) or not 1 <= value <= 200:
            return False
        self.speed = float(value)
        return True

    def on_key(self, viewport, key: int, modifiers) -> bool:
        if key == Qt.Key_Space:
            self.going = not self.going
        elif key in (Qt.Key_Up, Qt.Key_Down):
            self.speed = float(np.clip(self.speed + (
                10 if key == Qt.Key_Up else -10), 10, 200))
        elif key == Qt.Key_R:
            self.way = -self.way
            self._look()
        else:
            return False
        return True

    def on_cancel(self, viewport) -> None:
        window = viewport.window()
        if hasattr(window, "_activate_tool"):
            window._activate_tool("select")

    def on_click(self, ctx) -> None:
        self.going = not self.going

    def on_hover(self, ctx) -> None:
        pass

    def tick(self) -> None:
        now = time.perf_counter()
        passed, self._last = min(now - self._last, 0.2), now
        if not self.going or self._viewport is None:
            return
        self.at += self.way * self.speed / 3.6 * passed
        if not 0 <= self.at <= self.far[-1]:
            self.at = float(np.clip(self.at, 0, self.far[-1]))
            self.going = False
        self._look()

    def spot(self, far: float) -> np.ndarray:
        return np.array([np.interp(far, self.far, self.line[:, k])
                         for k in range(3)])

    def _look(self) -> None:
        """The eyes in the lane, on the road some way ahead."""
        ahead = max(self.speed / 3.6 * 1.5, 8.0)
        here = self.spot(self.at)
        near = self.spot(np.clip(self.at + self.way * 1.0, 0, self.far[-1]))
        if np.hypot(*(near - here)[:2]) < 1e-6:
            near, here = here, self.spot(np.clip(
                self.at - self.way * 1.0, 0, self.far[-1]))
        along = (near - here)[:2] / np.hypot(*(near - here)[:2])
        right = np.array((along[1], -along[0])) * self.lane
        to = self.at + self.way * ahead
        there = self.spot(np.clip(to, 0, self.far[-1]))
        past = abs(to - np.clip(to, 0, self.far[-1]))
        there[:2] += along * past
        eye = self.spot(self.at)
        eye[:2] += right
        there[:2] += right
        a = world(self.terrain, *eye) + QVector3D(0, 0, self.EYE)
        b = world(self.terrain, *there) + QVector3D(0, 0, self.EYE * 0.7)
        self._viewport.camera.look_from(a, b - a)
        self._viewport.update()


def _levels(terrain, line, levels) -> list:
    """The top of the road along its line, as it is built."""
    from core.site_studies import Ground
    known = civil.call("heights", key=Ground(terrain).key,
                       at=line[:, :2].tolist())
    given = np.interp(line[:, 2], levels[:, 0], levels[:, 1])
    return [z if z is not None else g for z, g in zip(known, given)]


def drive(window) -> bool:
    """Drive the road that is selected, or the only one."""
    from core.terrain_mesh import is_terrain
    viewport = window.viewport
    there = [(t, r) for t in viewport.scene.groups if is_terrain(t)
             for r in roads.roads_of(t)]
    chosen = [p for p in there if p[1] in viewport.scene.selection] or there
    if len(chosen) != 1:
        viewport.flash_status(tr("Select the road to drive") if there else
                              tr("There is no road yet"), 6000)
        return False
    tool = window._tools["drive"]
    tool.terrain, tool.road = chosen[0]
    viewport.scene.select([])
    window._activate_tool("drive")
    viewport.setFocus()
    return True
