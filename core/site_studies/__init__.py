# SPDX-License-Identifier: GPL-3.0-or-later
"""What is worked out on a terrain and drawn in it — a drainage, a parking
lot, the path of a truck, a mine: each kind is a :class:`Study` that says what
is drawn for it, what may be set and what comes out (:class:`Made`).

A study is a group nested in the terrain's group, with what the user gave it
in ``ext["study"]``; its geometry is made again whenever the ground, the road
it follows or its own values change. The kinds are in the modules of this
package, each registered by :func:`study`."""
from __future__ import annotations

import copy
import json
import logging
import math
from dataclasses import dataclass, field
from functools import cached_property

import numpy as np

from core import civil
from core.i18n import tr

KEY = "study"
#: How far over the ground what is drawn on it is, so that it is seen.
ABOVE = 0.05


@dataclass(frozen=True)
class Field:
    """Something of a study the user sets; ``when(d)`` says whether it counts
    with the others as they are."""

    key: str
    name: str
    default: object
    kind: str = "length"
    choices: tuple = ()
    least: float | None = 0.0
    most: float | None = None
    when: object = None


@dataclass
class Table:
    title: str
    heads: list
    rows: list


@dataclass
class Plot:
    """Lines over a frame: ``series`` is ``[(name, points, colour, kind)]``,
    the kind ``line``, ``dash``, ``bars``, ``area`` or ``dots``; ``same``
    draws both axes to one scale."""

    title: str
    across: str
    up: str
    series: list
    same: bool = False


@dataclass
class Made:
    """What comes out of a study."""

    #: ``[(triangles (N, 3, 3), paint)]``
    solids: list = field(default_factory=list)
    #: The same, of what is only a colour on the ground: no line round it.
    flat: list = field(default_factory=list)
    #: ``[[(x, y, z), ...]]``
    lines: list = field(default_factory=list)
    #: ``[(text, (x, y, z))]``
    labels: list = field(default_factory=list)
    #: ``[(name, value, kind)]`` as the rows of Properties.
    facts: list = field(default_factory=list)
    tables: list = field(default_factory=list)
    plots: list = field(default_factory=list)
    #: What is wrong or worth saying, in words.
    notes: list = field(default_factory=list)


class Ground:
    """The terrain a study is on, as the calculations take it."""

    def __init__(self, terrain, scene=None) -> None:
        from core import roads
        self.terrain, self.scene = terrain, scene
        self.key = roads.ground_key(terrain, works=True)
        self.bare = roads.ground_key(terrain)

    def heights(self, spots, bare: bool = False) -> list:
        """The height at each of ``spots``; where there is no ground, that of
        the nearest place that has it."""
        spots = [(float(p[0]), float(p[1])) for p in spots]
        if not spots:
            return []
        got = civil.call("heights", key=self.bare if bare else self.key,
                         at=spots)
        known = [k for k, z in enumerate(got) if z is not None]
        if not known:
            return [0.0] * len(got)
        if len(known) < len(got):
            at = np.array(spots)
            for k, z in enumerate(got):
                if z is None:
                    got[k] = got[known[int(np.hypot(
                        *(at[known] - at[k]).T).argmin())]]
        return got

    @cached_property
    def outline(self):
        """What the terrain covers, in plan."""
        import shapely

        from core import roads
        tris, _owner = roads.built(self.terrain)
        return shapely.union_all(shapely.polygons(
            tris[:, :, :2]), grid_size=1e-4).buffer(1e-3)

    def road(self, uid):
        """``(the road, as the calculation takes it)``, or None."""
        from core import roads
        for r in roads.roads_of(self.terrain):
            if r.uid == uid:
                return r, roads.asked(r.uid, roads.data(r))
        return None


class Study:
    """One kind of study."""

    key = name = about = ""
    icon = "topography"
    #: What is drawn for it: ``line``, ``area``, ``points``, ``two``,
    #: ``net``, ``road`` or ``none`` (the terrain as a whole).
    pick = "line"
    fields: tuple = ()

    def make(self, on: Ground, d: dict) -> Made:
        raise NotImplementedError

    def start(self, on: Ground, d: dict) -> dict:
        """What it is given besides its defaults when it is made."""
        return d

    def dig(self, key: str, d: dict):
        """How it changes the ground ``key``: ``None``, or ``[(region, points,
        lines, paint)]`` to lay in it."""
        return None

    #: Whether it goes over all the other works.
    last = False
    #: Whether ``dig`` wants the terrain too.
    whole = False

    @property
    def digs(self) -> bool:
        return type(self).dig is not Study.dig

    def digs_now(self, d: dict) -> bool:
        """Whether it changes the ground with those values."""
        return self.digs

    #: Whether it tells directions from the north.
    north = False
    #: Whether it takes a road it is given as a line of its own: ``"line"``,
    #: or ``"corners"`` for its bends alone.
    from_road = ""

    #: Whether it looks at the other studies of the terrain.
    sees = False

    #: ``((words, extension, method), ...)``: files it writes; the method
    #: takes ``(terrain, group)`` and gives the text.
    files: tuple = ()
    #: ``((words, method), ...)``: buttons in its Properties; the method takes
    #: ``(scene, terrain, group)`` and gives the command, or None.
    buttons: tuple = ()


KINDS: dict = {}
_read: set = set()


def study(kind):
    """Registers a kind of study."""
    KINDS[kind.key] = kind()
    return kind


def kinds() -> dict:
    """Every kind there is; their modules are read the first time."""
    if not _read:
        _read.add(True)
        from core.site_studies import (  # noqa: F401
            checks, climate, maps, mine, other, road, survey, urban, water)
    return KINDS


# ---- Those there are -----------------------------------------------------------

def is_study(group) -> bool:
    ext = getattr(group, "ext", None)
    return (isinstance(ext, dict) and isinstance(ext.get(KEY), dict)
            and ext[KEY].get("kind") in kinds())


def studies_of(terrain) -> list:
    return [c for c in getattr(terrain, "children", None) or ()
            if is_study(c)]


def kind_of(group) -> Study:
    return kinds()[group.ext[KEY]["kind"]]


def defaults(kind: Study) -> dict:
    return {f.key: copy.deepcopy(f.default) for f in kind.fields}


def data(group) -> dict:
    return {**defaults(kind_of(group)), **group.ext[KEY]}


def shown_fields(kind: Study, d: dict) -> list:
    return [f for f in kind.fields if f.when is None or f.when(d)]


def north_of(terrain) -> float:
    """Where true north lies for the terrain, in degrees clockwise from the
    second of its own axes: the scene's, less what the terrain is turned."""
    from core.scene import scene_of
    from core.sun import scene_north_deg
    scene = scene_of(terrain)
    north = scene_north_deg(scene) if scene is not None else 0.0
    if terrain.xform is not None:
        m = terrain.xform.data()                 # column by column
        north += math.degrees(math.atan2(m[1], m[0]))
    return (north + 180) % 360 - 180


_MADE: dict = {}


def made(terrain, group) -> Made:
    """What comes out of a study now; the last one is kept while nothing it
    depends on changed."""
    from core import lots, roads
    d, on = data(group), Ground(terrain)
    stamp = (json.dumps(group.ext[KEY], sort_keys=True),
             json.dumps(roads._KNOWN.get(on.key), default=str),
             json.dumps(roads._KNOWN.get(on.bare), default=str),
             [json.dumps(r.ext[roads.KEY], sort_keys=True, default=str)
              for r in roads.roads_of(terrain)],
             round(north_of(terrain), 6), group.name,
             kind_of(group).sees and [
                 json.dumps((terrain.ext or {}).get("weather"))] + [
                 (g.name, json.dumps(g.ext[KEY], sort_keys=True))
                 for g in studies_of(terrain)] + [
                 (b.name, json.dumps(b.ext, sort_keys=True, default=str))
                 for b in lots.blocks_of(terrain)])
    known = _MADE.get(group.uid)
    if known is None or known[0] != stamp:
        if len(_MADE) > 60:
            _MADE.clear()
        _MADE[group.uid] = known = stamp, calculated(kind_of(group), on, d)
    return known[1]


def calculated(kind: Study, on: Ground, d: dict) -> Made:
    try:
        return kind.make(on, d)
    except Exception as wrong:  # noqa: BLE001 — the terrain is made all the same
        if not isinstance(wrong, civil.CivilError):
            logging.getLogger(__name__).exception("study %s", kind.key)
        return Made(notes=[tr("It could not be worked out: {why}",
                              why=(str(wrong) or type(wrong).__name__)
                              .splitlines()[0])])


def mesh_of(out: Made):
    """The geometry of a study."""
    from PySide6.QtGui import QVector3D

    from core.mesh import Mesh
    mesh = Mesh()
    for parts, plain in ((out.flat, True), (out.solids, False)):
        sets = [(np.asarray(t, float).reshape(-1, 3, 3), paint)
                for t, paint in parts if len(t)]
        if not sets:
            continue
        before = set(mesh.edges)
        tris = np.concatenate([t for t, _p in sets])
        paints = [paint for t, paint in sets for _k in range(len(t))]
        side = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0],
                                       tris[:, 2] - tris[:, 0]), axis=1)
        good = np.flatnonzero(side > 1e-7)
        mesh.add_faces_bulk(tris[good].reshape(-1, 3),
                            np.full(len(good), 3), np.ones(len(good)),
                            [{k: dict(v) if isinstance(v, dict) else v
                              for k, v in paints[n].items()}
                             for n in good.tolist()])
        for e in mesh.edges:
            if e in before:
                continue
            if plain:
                e.soft = e.hidden = True
            elif len(e.faces) > 1:
                e.soft = float(np.dot(*(f.normal().toTuple()
                                        for f in e.faces[:2]))) > 0.8
    for line in out.lines:
        points = [QVector3D(*map(float, p)) for p in line]
        for a, b in zip(points, points[1:]):
            if (b - a).length() > 1e-4:
                mesh.add_edge(a, b)
    return mesh


def redraw(terrain, only=None) -> None:
    """Every study of the terrain (or ``only`` some) as it is on the ground
    now."""
    for group in studies_of(terrain) if only is None else only:
        group.mesh.restore_state(mesh_of(made(
            terrain, group)).capture_state())
