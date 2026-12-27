# SPDX-License-Identifier: GPL-3.0-or-later
"""The BIM engine's walls laid in blocks (:mod:`core.masonry`): which block
and joints each wall has, its courses tied to those of the walls it meets, the
model showing it bare or finished, and what it all takes.

A wall's masonry is in its group, ``ext["masonry"]``: ``block`` (``[name,
width, height, length]``), ``head``, ``bed``, ``bearing``, ``shown`` — whether
the model shows the blocks instead of the finished wall — with the ``paint``
its finished faces had and the ``mark`` of what the blocks shown were laid
for. The engine's own wall is not touched: its plans, its layers and its
quantities are those of the finished one."""
from __future__ import annotations

import json
import weakref
from dataclasses import astuple, dataclass

import numpy as np
from PySide6.QtCore import QSettings
from PySide6.QtGui import QVector3D
from shapely import union_all
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from core import bim_link, bim_types, masonry
from core.bim_link import BimCommand, BimLink, element_id, number
from core.i18n import tr
from core.masonry import Block
from core.units import localized

KEY = "masonry"
#: The blocks offered until the user edits the list: name, width, height,
#: length.
BLOCKS = tuple(Block(f"{a:g} x {b:g} x {c:g}", a / 100, b / 100, c / 100)
               for a, b, c in ((14, 19, 39), (9, 19, 39), (11.5, 19, 39),
                               (19, 19, 39), (14, 19, 29), (9, 19, 29),
                               (9, 19, 19)))
JOINTS = {"head": 0.01, "bed": 0.01, "bearing": 0.20}
#: What each piece is called and its colour.
LOOKS = {"whole": ("Block", (0.74, 0.72, 0.68)),
         "half": ("Half block", (0.60, 0.59, 0.56)),
         "cut": ("Cut block", (0.86, 0.55, 0.38)),
         "channel": ("Channel block", (0.50, 0.62, 0.72)),
         "mortar": ("Mortar", (0.86, 0.85, 0.82)),
         "concrete": ("Concrete", (0.52, 0.52, 0.52))}
#: The blocks as they are built: the name, and the mortar round them. Each has
#: one of five tones of resources/textures/masonry, a whole brick to a face.
SKINS = {"clay": ("Clay brick", (0.80, 0.77, 0.72)),
         "red": ("Red brick", (0.77, 0.74, 0.70)),
         "gray": ("Concrete block", (0.75, 0.74, 0.72))}
#: By kind of piece, to tell the cut ones and the channels: :data:`LOOKS`.
COUNT = "count"
TONES = 5
#: A core this much off the block's width is another wall.
FITS = 0.003
_LIST = "bim/blocks"


# ---- the user's blocks ---------------------------------------------------------

def blocks() -> list[Block]:
    """The list to choose from: the user's, else :data:`BLOCKS`."""
    try:
        rows = json.loads(QSettings().value(_LIST, "") or "[]")
        return [Block(str(n), *map(float, size)) for n, *size in rows] or list(
            BLOCKS)
    except (ValueError, TypeError):
        return list(BLOCKS)


def keep_blocks(rows) -> None:
    """The list from now on, on this computer; a wall keeps the block it has
    with it."""
    QSettings().setValue(_LIST, json.dumps([astuple(b) for b in rows]))


# ---- the masonry of a wall -------------------------------------------------------

def of(group) -> dict | None:
    return (getattr(group, "ext", None) or {}).get(KEY)


def block_of(known: dict) -> Block:
    return Block(*known["block"])


def bare(group) -> bool:
    """Whether the model shows its blocks."""
    known = of(group)
    return bool(known and known.get("shown"))


def _walls(link: BimLink) -> dict:
    """``{id: group}`` of the walls that have blocks."""
    rows = link.project["elements"]
    return {i: s.group for i, s in link.shown.items() if of(s.group)
            and rows.get(str(number(i)), {}).get("category") == "wall"}


@dataclass
class _Frame:
    """A wall in its own axes: ``a`` its start in plan, ``d`` along it, ``n``
    to its outer side; ``foot`` and ``top`` its heights, ``sides`` how far its
    faces are along ``n``, ``core`` the middle of its core and ``thick`` that
    core's thickness; ``region`` its elevation over ``foot``."""

    a: np.ndarray
    d: np.ndarray
    n: np.ndarray
    length: float
    foot: float
    top: float
    sides: tuple
    core: float
    thick: float
    region: object
    #: Its box in plan, to know at once what is nowhere near.
    box: tuple = ()

    def apart(self, other: "_Frame") -> bool:
        a, b, c, d = self.box
        x0, y0, x1, y1 = other.box
        return a > x1 + 0.1 or x0 > c + 0.1 or b > y1 + 0.1 or y0 > d + 0.1

    def world(self, s, t, z) -> np.ndarray:
        s, t, z = np.asarray(s), np.asarray(t), np.asarray(z)
        xy = self.a + np.multiply.outer(s, self.d) + np.multiply.outer(
            t, self.n)
        return np.concatenate([xy, (z + self.foot)[..., None]], -1)

    def axis(self) -> list:
        """Where it is, to be kept in a file."""
        return [self.a.tolist(), self.d.tolist(), self.foot,
                list(self.sides), self.length]

    def local(self, points) -> np.ndarray:
        """``(s, t, z)`` of points of the world."""
        flat = points[:, :2] - self.a
        return np.stack([flat @ self.d, flat @ self.n,
                         points[:, 2] - self.foot], 1)


class _Kept:
    """What was worked out of a project, while it stays as it is."""

    def __init__(self) -> None:
        self.revision, self.frames, self.laid = None, {}, {}
        #: The layers each wall had then.
        self.layers: dict = {}


_kept: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _memory(link: BimLink) -> _Kept:
    kept = _kept.setdefault(link, _Kept())
    if kept.revision != link.project["revision"]:
        kept.revision, kept.frames = link.project["revision"], {}
    return kept


def _layers(link: BimLink, i: str) -> str:
    return repr(bim_types.of(link, i)["layers"])


def _still(link: BimLink, drawn) -> None:
    """After a change that drew only ``drawn`` again: what is known of the
    others holds, unless their types have other layers."""
    kept = _kept.setdefault(link, _Kept())
    if kept.revision == link.project["revision"]:
        return
    rows = link.project["elements"]
    kept.frames = {i: f for i, f in kept.frames.items()
                   if i not in drawn and str(number(i)) in rows
                   and _layers(link, i) == kept.layers.get(i)}
    kept.revision = link.project["revision"]


def frame(link: BimLink, i: str) -> _Frame | None:
    """None for a wall that is not laid in blocks: a curved one, a curtain."""
    kept = _memory(link)
    if i not in kept.frames:
        kept.frames[i] = _frame(link, i)
        kept.layers[i] = _layers(link, i)
    return kept.frames[i]


def _frame(link: BimLink, i: str) -> _Frame | None:
    known = link.params(i)
    params, layers = known["params"], known["derived"].get("layers")
    if params.get("bulge") or not layers:
        return None
    parts = link.ask("shape", id=number(i))
    triangles = [p["positions"].reshape(-1, 3)[p["indices"].reshape(-1, 3)]
                 for p in parts if len(p["indices"])]
    if not triangles:
        return None
    points = np.concatenate(triangles).astype(float)
    a, b = np.array(params["start"]), np.array(params["end"])
    length = float(np.linalg.norm(b - a))
    d = (b - a) / length
    n = np.array((-d[1], d[0]))
    foot = float(points[..., 2].min().round(5))
    out = _Frame(a, d, n, length, foot, float(points[..., 2].max().round(5)),
                 (0.0, 0.0), 0.0, 0.0, None)
    local = out.local(points.reshape(-1, 3)).reshape(-1, 3, 3)
    t = local[..., 1]
    low, high = float(t.min()), float(t.max())
    faces = []
    for side in (low, high):
        on = local[np.abs(t - side).max(1) < 1e-3][:, :, (0, 2)].round(5)
        shapes = [s for s in map(Polygon, on) if s.area > 1e-9]
        if not shapes:
            return None
        faces.append(union_all(shapes, grid_size=1e-5))
    # What goes in from one side only leaves no room for a block either.
    region = faces[0].intersection(faces[1], grid_size=1e-5).simplify(1e-5)
    if region.is_empty:
        return None
    # The layers are from the outer side in.
    thick = [lay["thickness"] for lay in layers]
    k = max(range(len(thick)), key=thick.__getitem__)
    out.sides = (low, high)
    out.core = high - sum(thick[:k]) - thick[k] / 2
    out.thick, out.region = thick[k], region
    flat = points.reshape(-1, 3)
    out.box = (*flat[:, :2].min(0).tolist(), *flat[:, :2].max(0).tolist())
    return out


@dataclass
class _Met:
    """Another wall at one end of a wall: between which heights, its near and
    far faces along the wall, and how the two take turns."""

    low: float
    high: float
    near: float
    far: float
    number: int
    way: np.ndarray
    #: One after the other, on one line.
    along: bool
    #: Both end there; else this one ends against the other's side.
    corner: bool
    masonry: bool
    #: Whether its courses are at the heights of this one's.
    level: bool


def _coexist(link: BimLink, i: str, j: str) -> bool:
    """Whether the model shows them together: a wall demolished, or of
    another design option, leaves its place."""
    return (j not in link.put_away) or i in link.put_away


def _reach(link: BimLink, i: str, known: dict) -> tuple:
    """``(start, end, blocked, notes)`` for :func:`core.masonry.lay`. At a
    corner of two walls in blocks the odd courses of one and the even ones of
    the other go through; where their courses are not at one height the first
    of them goes through and the other stops. Against any other wall it
    stops. All of it only as high as the other wall goes."""
    mine, joint = frame(link, i), known["head"]
    others = _walls(link)
    met: tuple = ([], [])
    blocked, notes, gone = [], [], set()
    for n, row in link.project["elements"].items():
        j = link.id_of(int(n))
        if row["category"] != "wall" or j == i:
            continue
        other = frame(link, j)
        if other is None or mine.apart(other):
            continue
        low = max(mine.foot, other.foot) - mine.foot
        high = min(mine.top, other.top) - mine.foot
        if high - low < 0.1:
            continue
        theirs = of(others[j]) if j in others else None
        half = (theirs["block"][1] if theirs else other.thick) / 2
        cross = float(mine.d @ other.n)
        slack = (mine.sides[1] - mine.sides[0]) / 2 + 0.03
        ends = [_touch(mine, other, e * mine.length, slack) for e in (0, 1)]
        if not _coexist(link, i, j):
            gone |= {e for e, u in enumerate(ends) if u is not None}
            continue
        level = bool(theirs and theirs["bed"] == known["bed"]
                     and theirs["block"][2] == known["block"][2]
                     and abs(mine.foot - other.foot) < 0.01)
        along = abs(cross) < 0.17
        beside = mine.a + mine.n * mine.core - other.a
        s = [0.0, 0.0] if along else sorted(
            (other.core + k * half - float(beside @ other.n)) / cross
            for k in (-1, 1))
        for e, u in enumerate(ends):
            if u is not None:
                met[e].append(_Met(
                    low, high, s[1 - e], s[e], number(j), other.d, along,
                    u < slack or u > other.length - slack, bool(theirs),
                    level))
        if not along and ends == [None, None] and (
                s[0] > 0 and s[1] < mine.length):
            at = float((mine.a + mine.d * (s[0] + s[1]) / 2 - other.a)
                       @ other.d)
            if slack < at < other.length - slack and not (
                    theirs and number(i) < number(j)):
                blocked.append((s[0] - joint, s[1] + joint, low, high))
    bounds = mine.region.bounds
    limits = []
    for e, there in enumerate(met):
        bound, tip = bounds[2 * e], e * mine.length
        column = _in_column(link, i, mine.a + mine.d * tip)
        if column or not there:
            # The engine still cuts it for a wall that is not there now.
            limits.append(masonry.End(
                tip if e in gone and not column else bound))
            continue
        heights = sorted({h for m in there for h in (m.low, m.high)})
        meets = []
        for low, high in zip(heights, heights[1:]):
            now = [m for m in there if m.low <= low and m.high >= high]
            if now:
                meets.append((low, high, *_turns(
                    number(i), now, tip, joint if e == 0 else -joint,
                    notes)))
        limits.append(masonry.End(tip, tuple(meets)))
    return limits[0], limits[1], tuple(blocked), tuple(dict.fromkeys(notes))


def _turns(me: int, met: list, tip: float, back: float, notes: list) -> tuple:
    """Where the odd and the even courses of the wall ``me`` end among the
    walls ``met`` at its ``tip``; ``back`` is the joint, into the wall."""
    line = [m for m in met if m.along]
    across = [m for m in met if not m.along]
    if not across:
        return (tip + back / 2,) * 2
    stop = (max if back > 0 else min)(m.near for m in across) + back
    if not all(m.corner for m in across):
        if any(m.masonry for m in across):
            notes.append("tee")
        return stop, stop
    if not all(m.masonry for m in across):
        return stop, stop
    # A straight line of two walls goes through before one that ends there.
    theirs = any(abs(float(a.way[0] * b.way[1] - a.way[1] * b.way[0])) < 0.17
                 for k, a in enumerate(across) for b in across[k + 1:])
    first = min([me, *(m.number for m in line)]) < min(
        m.number for m in across)
    if len(met) == 1 and across[0].level:
        turns = (across[0].far, stop)
        return turns if first else turns[::-1]
    notes.append("corner")
    if bool(line) != theirs:
        first = bool(line)
    if not first:
        return stop, stop
    if line:
        return (tip + back / 2,) * 2
    far = (min if back > 0 else max)(m.far for m in across)
    return far, far


def _in_column(link: BimLink, i: str, at) -> bool:
    """Whether a column stands where the wall ends: the wall stops there."""
    rows = link.project["elements"]
    for j, shown in link.shown.items():
        row = rows.get(str(number(j)))
        if row and row["category"] == "column" and _coexist(
                link, i, j) and len(shown.points):
            low, high = shown.points.min(0), shown.points.max(0)
            if (low[:2] - 0.02 <= at).all() and (at <= high[:2] + 0.02).all():
                return True
    return False


def _touch(mine: _Frame, other: _Frame, s: float, slack: float):
    """How far along ``other`` the end of ``mine`` at ``s`` meets it; None
    when it does not."""
    at = mine.a + mine.d * s - other.a
    u, v = float(at @ other.d), float(at @ other.n)
    if (other.sides[0] - 0.03 <= v <= other.sides[1] + 0.03
            and -slack <= u <= other.length + slack):
        return u
    return None


def laid(link: BimLink, i: str):
    """The :class:`core.masonry.Laid` of the wall ``i``; None for one that
    takes no blocks."""
    mine = frame(link, i)
    known = of(link.shown[i].group)
    if mine is None or not known:
        return None
    start, end, blocked, notes = _reach(link, i, known)
    block = block_of(known)
    asked = (mine.region.wkb, start, end, blocked, notes, block,
             known["head"], known["bed"], known["bearing"])
    kept = _memory(link)
    if i not in kept.laid or kept.laid[i][0] != asked:
        kept.laid[i] = asked, masonry.lay(
            mine.region, block, known["head"], known["bed"],
            known["bearing"], start, end, blocked)
    return kept.laid[i][1]


def _mark(link: BimLink, i: str) -> str:
    """What the blocks of ``i`` depend on, as a short text."""
    from hashlib import sha1
    mine = frame(link, i)
    laid(link, i)
    asked = _memory(link).laid[i][0]
    look = json.dumps(of(link.shown[i].group).get("look", "clay"),
                      sort_keys=True, default=str)
    return sha1(repr((asked, look, mine.a.round(4).tolist(),
                      mine.d.round(6).tolist(), round(mine.foot, 4),
                      round(mine.core, 4))).encode()).hexdigest()[:16]


# ---- shown in the model ----------------------------------------------------------

def _mesh(link: BimLink, scene, i: str):
    """``(mesh in the world, names of its materials)`` of the blocks."""
    from core.mesh import Mesh
    mine, work = frame(link, i), laid(link, i)
    half = work.block.width / 2
    low, high = mine.core - half, mine.core + half
    of_piece, mortar, concrete = _dress(scene, of(link.shown[i].group))
    solids = [(p.outline(), low, high, of_piece(p)) for p in work.pieces]
    # Flush with the blocks, as it is struck off on site.
    solids += [(g, low, high, mortar) for g, _bed in work.joints]
    solids += [(g, low, high, concrete)
               for f in work.fills for g in masonry.polygons(f)]
    points, rings, counts, attrs = [], [], [], []

    def face(loops, look) -> None:
        points.extend(p for loop in loops for p in loop)
        rings.extend(map(len, loops))
        counts.append(len(loops))
        attrs.append(look)
    for shape, near, far, look in solids:
        shape = orient(shape)
        loops = [list(r.coords)[:-1] for r in (shape.exterior,
                                               *shape.interiors)]
        face([[(s, near, z) for s, z in loop] for loop in loops], look)
        face([[(s, far, z) for s, z in loop[::-1]] for loop in loops], look)
        for loop in loops:
            for p, q in zip(loop, loop[1:] + loop[:1]):
                face([[(p[0], near, p[1]), (p[0], far, p[1]),
                       (q[0], far, q[1]), (q[0], near, q[1])]], look)
    mesh = Mesh()
    if points:
        s, t, z = np.array(points).T
        mesh.add_faces_bulk(mine.world(s, t, z), rings, counts, attrs)
    return mesh, sorted({look["mat"] for *_s, look in solids
                         if "mat" in look})


def skin_of(attrs: dict) -> object:
    """The look of the blocks for a paint: the brick of the library that is
    in it, brick by brick, or that paint on every one of them."""
    path = str((attrs.get("texture") or {}).get("path", ""))
    for key in SKINS:
        if f"brick_{key}." in path or f"masonry/{key}_" in path.replace(
                "\\", "/"):
            return key
    kept = {k: attrs[k] for k in _PAINT if attrs.get(k) is not None}
    if "color" in kept:
        kept["color"] = list(kept["color"])
    return kept or "clay"


def brick(key: str, seed: int = 0) -> dict:
    """The paint of one block of that skin."""
    from core.paths import app_root
    return {"color": (1.0, 1.0, 1.0), "mat": tr(SKINS[key][0]), "texture": {
        "path": str(app_root() / "resources" / "textures" / "masonry"
                    / f"{key}_{seed % TONES + 1}.png"),
        "sw": 0.39, "sh": 0.19}}


def _dress(scene, known: dict):
    """``(attrs of a piece, of the mortar, of the concrete)`` as the wall is
    to look."""
    look = known.get("look", "clay")
    mine = {}
    for key, (name, color) in LOOKS.items():
        material = scene.materials.get(tr(name))
        mine[key] = (material.face_attrs() if material is not None
                     else {"color": color, "mat": tr(name)})
    if look == COUNT:
        return (lambda p: mine["channel" if p.channel else p.kind],
                mine["mortar"], mine["concrete"])
    if isinstance(look, dict):
        material = scene.materials.get(look.get("mat"))
        worn = (material.face_attrs() if material is not None else {
            k: tuple(v) if k == "color" else v for k, v in look.items()})
        worn.setdefault("mat", tr(LOOKS["whole"][0]))
        return lambda _p: worn, mine["mortar"], mine["concrete"]
    tones = [brick(look, k) for k in range(TONES)]
    mortar = {**mine["mortar"], "color": SKINS[look][1]}

    def of_piece(p) -> dict:
        # Always the same for the same place: a wall laid again is as it was.
        mixed = (round(p.s0 * 100) * 73856093) ^ (round(p.z0 * 100)
                                                  * 19349663)
        return tones[(mixed >> 7) % TONES]
    return of_piece, mortar, mine["concrete"]


def _lay(link: BimLink, scene, step: BimCommand, i: str) -> None:
    """The group of ``i`` with its blocks, and what was painted on them."""
    from core.group import transformed_mesh
    group = link.shown[i].group
    before = bim_link._state(scene, group)
    if before is None:
        return
    known, mine = of(group), frame(link, i)
    painted = _on_blocks(link, scene, step, i)
    mesh, given = _mesh(link, scene, i)
    if painted:
        _repaint(mine, mesh, painted)
    inside = bim_link._parent_matrix(scene, group)
    if inside is not None:
        mesh = transformed_mesh(mesh, inside.inverted()[0])
    group.xform, group.mesh = None, mesh
    group.ext = {**group.ext, KEY: {
        **known, "mark": _mark(link, i), "axis": mine.axis(),
        "given": given}}
    link.shown[i] = bim_link._Shown(link.shown[i].mark, group, inside,
                                       given, link.shown[i].called)
    step._changes.append((group, before, bim_link._state(scene, group)))


def _turned(step: BimCommand, link: BimLink) -> set:
    """The walls whose sides changed places in this step: their start is now
    their end."""
    out = set()
    for request, given in link._journal[step._told:]:
        if request == "run" and given["command"] in ("wall_flip",
                                                     "elements_turn"):
            out ^= {link.id_of(n) for n in given["args"].get(
                "walls", given["args"].get("ids", ()))}
    return out


def follow(link: BimLink, scene, step: BimCommand, drawn=()) -> None:
    """After a change of the engine's: the blocks shown of the walls ``drawn``
    again (their ids), and of those that meet them, laid again."""
    _still(link, drawn)
    if step._beside is not None and of(step._beside):
        # The two halves of a wall divided have the same blocks.
        for i in drawn:
            shown = link.shown.get(i)
            if (shown is not None and not of(shown.group)
                    and link.row(i)["category"] == "wall"):
                give(link, scene, step, i, of(step._beside))
    turned = _turned(step, link)
    for i, group in _walls(link).items():
        known = of(group)
        if i in turned:
            _keep(scene, step, group, {**known, "paint": [
                [attrs, [[known["axis"][4] - s, -t, z] for s, t, z in loop]]
                for attrs, loop in known.get("paint") or ()]}
                if known.get("axis") else known)
        if i in link.put_away and frame(link, i) is None:
            continue                      # of an option that is not drawn
        if laid(link, i) is None:
            # Curved since, or a curtain: it takes no blocks any more.
            _put(link, scene, step, i, None)
        elif bare(group) and (i in drawn or of(group).get("mark") != _mark(
                link, i)):
            _lay(link, scene, step, i)


def _keep(scene, step: BimCommand, group, known: dict | None) -> None:
    """``known`` as the masonry of ``group``, None for none."""
    before = bim_link._state(scene, group)
    group.ext = {**{k: v for k, v in group.ext.items() if k != KEY},
                 **({KEY: known} if known else {})}
    step._changes.append((group, before, bim_link._state(scene, group)))


def give(link: BimLink, scene, step: BimCommand, i: str,
         known: dict) -> None:
    """The wall ``i`` just made in the blocks of another one."""
    _keep(scene, step, link.shown[i].group, {
        **known, "mark": None, "paint": [], "axis": None})


# ---- paint -------------------------------------------------------------------------

_PAINT = ("color", "texture", "opacity", "mat")


def _painted(faces, given) -> list:
    """``(attrs, face)`` of what the user painted."""
    out = []
    for f in faces:
        attrs = {k: f.attrs[k] for k in _PAINT if k in f.attrs}
        if attrs and attrs.get("mat") not in given:
            out.append((attrs, f))
    return out


def _axes(axis) -> _Frame:
    """The frame of the wall when its blocks were laid."""
    a, d, foot = np.array(axis[0]), np.array(axis[1]), axis[2]
    return _Frame(a, d, np.array((-d[1], d[0])), axis[4], foot, foot,
                  tuple(axis[3]), 0.0, 0.0, None)


def _on_blocks(link: BimLink, scene, step: BimCommand, i: str) -> list:
    """What was painted on the blocks the model showed before this step:
    ``(attrs, side, box in the wall's elevation)`` of each face."""
    group, known = link.shown[i].group, of(link.shown[i].group)
    was = next((b for g, b, _after in step._changes if g is group and b),
               None)
    mesh, xform = (was[2], was[3]) if was else (group.mesh, group.xform)
    if not known.get("axis") or not known.get("mark"):
        return []
    faces = _painted(mesh.faces, known.get("given") or {
        tr(n) for n, _c in LOOKS.values()})
    if not faces:
        return []
    inside = bim_link._parent_matrix(scene, group)
    matrix = (xform if inside is None else
              inside if xform is None else inside * xform)
    old, out = _axes(known["axis"]), []
    for attrs, f in faces:
        points = old.local(np.array([
            (p if matrix is None else matrix.map(p)).toTuple()
            for p in f.vertices]))
        if np.ptp(points[:, 1]) < 1e-3:   # a side of the wall
            middle = sum(old.sides) / 2
            out.append((attrs, 1 if points[0, 1] > middle else -1, (
                *points[:, (0, 2)].min(0), *points[:, (0, 2)].max(0))))
    if i in _turned(step, link):
        out = [(attrs, -side, (old.length - b[2], b[1], old.length - b[0],
                               b[3])) for attrs, side, b in out]
    return out


def _repaint(mine: _Frame, mesh, painted) -> None:
    """The new blocks painted as those that were in their place."""
    boxes = np.array([b for _a, _s, b in painted])
    sides = np.array([s for _a, s, _b in painted])
    for f in mesh.faces:
        points = mine.local(np.array([v.position.toTuple() for v in f.loop]))
        if np.ptp(points[:, 1]) > 1e-3 or f.attrs.get("mat") == tr(
                LOOKS["mortar"][0]):
            continue
        s, t, z = points.mean(0)
        there = np.flatnonzero(
            (sides == (1 if t > mine.core else -1)) & (boxes[:, 0] <= s)
            & (s <= boxes[:, 2]) & (boxes[:, 1] <= z) & (z <= boxes[:, 3]))
        if len(there):
            for k in _PAINT:
                f.attrs.pop(k, None)
            f.attrs.update(painted[there[0]][0])


def _paint_of(link: BimLink, scene, i: str) -> list:
    """What was painted by hand on the finished wall: ``[attrs, loop]`` of
    each face, in the wall's own axes."""
    shown, mine = link.shown[i], frame(link, i)
    matrix = bim_link.matrix_of(scene, shown.group)
    return [[attrs, mine.local(np.array(
        [(p if matrix is None else matrix.map(p)).toTuple()
         for p in f.vertices])).round(5).tolist()]
        for attrs, f in _painted(shown.group.mesh.faces, shown.given)]


def _whole_sides(mine: _Frame, painted) -> list:
    """A side with most of its blocks painted alike is a side painted:
    ``[attrs, loop]`` of the finished wall."""
    s0, z0, s1, z1 = mine.region.bounds
    out = []
    for side in (-1, 1):
        areas: dict = {}
        for attrs, at, (a, b, c, d) in painted:
            if at == side:
                key = json.dumps(attrs, sort_keys=True, default=str)
                areas.setdefault(key, [attrs, 0.0])[1] += (c - a) * (d - b)
        attrs, area = max(areas.values(), key=lambda x: x[1],
                          default=(None, 0.0))
        if area > 0.5 * mine.region.area:
            t = mine.sides[(side + 1) // 2]
            out.append([attrs, [[s0 - 1, t, z0], [s1 + 1, t, z0],
                                [s1 + 1, t, z1], [s0 - 1, t, z1]]])
    return out


def _paint_back(link: BimLink, scene, i: str, mine: _Frame, paint) -> None:
    from core.mesh import Mesh
    shown = link.shown[i]
    old = Mesh()
    for attrs, loop in paint:
        s, t, z = np.array(loop).T
        attrs = {k: tuple(v) if k == "color" else v
                 for k, v in attrs.items()}
        old.add_face([QVector3D(*p) for p in mine.world(s, t, z).tolist()]
                     ).attrs.update(attrs)
    bim_link.carry_paint(old, shown.group.mesh, None, (),
                         at=bim_link.matrix_of(scene, shown.group))
    shown.seen(bim_link._parent_matrix(scene, shown.group))


def _put(link, scene, step, i: str, known: dict | None) -> None:
    """The masonry of the wall ``i`` as ``known`` says, None for none."""
    group = link.shown[i].group
    was, mine = of(group), frame(link, i)
    if known is not None and known["shown"] and not (was and was["shown"]):
        known = {**known, "paint": _paint_of(link, scene, i), "mark": None}
    finishing = was and was["shown"] and not (known and known["shown"])
    paint = list(was.get("paint") or ()) if finishing else []
    if finishing and mine is not None:
        late = _whole_sides(mine, _on_blocks(link, scene, step, i))
        sides = {loop[0][1] for _a, loop in late}
        paint = late + [p for p in paint if not any(
            abs(q[1] - side) < 1e-3 for side in sides for q in p[1][:1])]
    _keep(scene, step, group, known)
    if finishing:
        if mine is not None:
            link._show(scene, step, i, link.ask("shape", id=number(i)))
        if paint and (mine is not None or was.get("axis")):
            _paint_back(link, scene, i, mine or _axes(was["axis"]), paint)


def set_blocks(groups, **what) -> BimCommand:
    """The walls ``groups`` in blocks: ``block`` (a :class:`Block`), ``head``,
    ``bed``, ``bearing`` and ``shown``, those not said as they are or as
    usual."""
    if "block" in what:
        what["block"] = list(astuple(what["block"]))
    first = blocks()[0]

    def then(link, scene, step):
        _still(link, ())
        for group in groups:
            i = element_id(group)
            if frame(link, i) is None:
                continue
            _put(link, scene, step, i, {
                "block": list(astuple(first)), **JOINTS, "shown": True,
                **(of(group) or {}), **what})
        follow(link, scene, step)
    return BimCommand(lambda link, _scene: None, then)


def take_off(groups) -> BimCommand:
    """The walls ``groups`` without blocks, finished as they were."""
    def then(link, scene, step):
        for group in groups:
            if of(group):
                _put(link, scene, step, element_id(group), None)
        follow(link, scene, step)
    return BimCommand(lambda link, _scene: None, then)


def fit_core(groups) -> BimCommand:
    """The walls ``groups`` with a core as thick as their block: the type of
    those layers, made when there is none."""
    def work(link, scene):
        kinds: dict = {}
        for group in groups:
            known = of(group)
            if not known:
                continue
            like = bim_types.of(link, element_id(group))
            width = known["block"][1]
            if (like["id"], width) not in kinds:
                kinds[like["id"], width] = _type_with(
                    link, scene, like, width)
            link.run("elements_set_type", type=kinds[like["id"], width],
                     ids=[number(element_id(group))])
    return BimCommand(work)


def _type_with(link, scene, like: dict, width: float) -> int:
    layers = [dict(lay) for lay in like["layers"]]
    core = max(layers, key=lambda lay: lay["thickness"])
    core["thickness"] = width

    def look(kind):
        return [(lay["material"], round(lay["thickness"], 4))
                for lay in kind]
    for t in link.types("wall"):
        if look(bim_types.read(link, t["id"])["layers"]) == look(layers):
            return t["id"]
    return bim_types.make(link, scene, like["id"], tr(
        "{material} {n} cm", material=core["material"],
        n=bim_types.centimetres(sum(lay["thickness"] for lay in layers))),
        layers)


# ---- what it takes -----------------------------------------------------------------

def _named(link: BimLink, i: str) -> str:
    return link.row(i)["mark"] or f"E{number(i)}"


def notices(link: BimLink, i: str) -> list[str]:
    """What to know of the wall before it is built."""
    work, mine = laid(link, i), frame(link, i)
    out = []
    if work.gap > 4e-3:
        out.append(tr("{n} cm are left over the last course: for the wedging, "
                      "or change the height of the wall",
                      n=bim_types.centimetres(work.gap)))
    if abs(mine.thick - work.block.width) > FITS:
        out.append(tr("The core of the wall is {a} cm and the block {b} cm",
                      a=bim_types.centimetres(mine.thick),
                      b=bim_types.centimetres(work.block.width)))
    notes = _reach(link, i, of(link.shown[i].group))[3]
    if "tee" in notes:
        out.append(tr("Its courses stop against another wall: tie them with "
                      "mesh or anchors"))
    if "corner" in notes:
        out.append(tr("The courses of a corner are not at one height: they "
                      "do not bond there"))
    if work.stacked:
        out.append(tr("Some joints stand one over the other: a length that "
                      "is a multiple of half a block avoids it"))
    if work.unlinteled:
        out.append(tr("No course over an opening for its lintel"))
    if work.fills:
        out.append(tr("The openings do not end at a course: concrete fills "
                      "what is left"))
    return out


def takes(link: BimLink, walls) -> dict | None:
    """:func:`core.masonry.count` of the walls (their ids), with ``courses``
    and ``gap``; None when they have different blocks, or none."""
    works = [laid(link, i) for i in walls]
    if not works or None in works or len({w.block for w in works}) > 1:
        return None
    return {**masonry.count(works), "courses": [w.courses for w in works],
            "gap": [round(w.gap, 4) for w in works]}


def table(link: BimLink, walls) -> dict:
    """The answer :mod:`views.engine_report` shows: what each block, and each
    wall, takes."""
    def line(n: dict) -> dict:
        return {"whole": n["whole"], "half": n["half"], "cut": n["cut"],
                "channel": n["channel_whole"],
                "channel_half": n["channel_half"],
                "channel_cut": n["channel_cut"]}

    def loads(n: dict) -> dict:
        return {"mortar": round(n["mortar"], 3),
                "concrete": round(n["concrete"], 3),
                "loss": localized(f"{n['loss'] * 100:.1f} %")}
    walls = [i for i in walls if laid(link, i) is not None]
    by_block: dict = {}
    for i in walls:
        by_block.setdefault(laid(link, i).block, []).append(i)
    out: dict = {"blocks": [], "walls": [], "notices": []}
    for block, mine in by_block.items():
        n = takes(link, mine)
        out["blocks"].append({
            "block": block.name, "walls": len(mine), **line(n),
            "buy": n["buy"], "buy_half": n["half"] + n["channel_half"],
            "buy_channel": n["buy_channel"], **loads(n)})
        for i in mine:
            n = takes(link, [i])
            out["walls"].append({
                "wall": _named(link, i), "block": block.name,
                "length": round(frame(link, i).length, 2),
                "courses": n["courses"][0], **line(n), **loads(n)})
    out["notices"] = [{"wall": _named(link, i), "notice": text}
                      for i in walls for text in notices(link, i)]
    return out
