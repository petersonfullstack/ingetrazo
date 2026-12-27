# SPDX-License-Identifier: GPL-3.0-or-later
"""Topography ▸ Rest on the Terrain: objects brought down, or up, until the
first of their points touches the ground."""
from __future__ import annotations

import numpy as np


def settling(scene):
    """The command that rests the selected objects on the terrain under them;
    None with nothing over one."""
    from core import civil, roads
    from core.group import Group, world_mesh
    from core.history import CompoundCommand, MoveGroupCommand
    from core.terrain_mesh import is_terrain
    from PySide6.QtGui import QVector3D
    grounds = [g for g in scene.groups if is_terrain(g)]
    moves = []
    for group in scene.selection:
        if not isinstance(group, Group) or is_terrain(group) \
                or group not in scene.groups:
            continue
        points = np.array([v.position.toTuple()
                           for v in world_mesh(group).vertices])
        if not len(points):
            continue
        # (of those over one place, only the lowest may touch)
        points = points[np.lexsort((points[:, 2], *(np.round(
            points[:, k], 2) for k in (1, 0))))]
        points = points[np.concatenate([[True], np.any(np.diff(np.round(
            points[:, :2], 2), axis=0) != 0, axis=1)])]
        for terrain in grounds:
            here = points
            if terrain.xform is not None:
                m = np.array(terrain.xform.inverted()[0].data()).reshape(
                    4, 4).T
                here = points @ m[:3, :3].T + m[:3, 3]
            ground = civil.call("heights", key=roads.ground_key(
                terrain, works=True), at=here[:, :2].tolist())
            gaps = [p[2] - z for p, z in zip(here, ground) if z is not None]
            if gaps:
                if abs(min(gaps)) > 1e-5:
                    moves.append(MoveGroupCommand(group, QVector3D(
                        0, 0, -float(min(gaps)))))
                break
    if not moves:
        return None
    return moves[0] if len(moves) == 1 else CompoundCommand(moves)
