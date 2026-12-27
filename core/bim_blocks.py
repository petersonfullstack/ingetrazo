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
from shapely.affinity import translate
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
#: How far the mortar is behind the face of the blocks (metres).
RAKED = 0.004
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

    def world(self, s, t, z) -> np.ndarray:
        s, t, z = np.asarray(s), np.asarray(t), np.asarray(z)
        xy = self.a + np.multiply.outer(s, self.d) + np.multiply.outer(
            t, self.n)
        return np.concatenate([xy, (z + self.foot)[..., None]], -1)

    def local(self, points) -> np.ndarray:
        """``(s, t, z)`` of points of the world."""
        flat = points[:, :2] - self.a
        return np.stack([flat @ self.d, flat @ self.n,
                         points[:, 2] - self.foot], 1)


class _Kept:
    """What was worked out of a project, while it stays as it is."""

    def __init__(self) -> None:
        self.revision, self.frames, self.laid = None, {}, {}


_kept: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _memory(link: BimLink) -> _Kept:
    kept = _kept.setdefault(link, _Kept())
    if kept.revision != link.project["revision"]:
        kept.revision, kept.frames = link.project["revision"], {}
    return kept


def frame(link: BimLink, i: str) -> _Frame | None:
    """None for a wall that is not laid in blocks: a curved one, a curtain."""
    kept = _memory(link)
    if i not in kept.frames:
        kept.frames[i] = _frame(link, i)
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
    return out


def _reach(link: BimLink, i: str, known: dict) -> tuple:
    """``(start, end, blocked)`` of :func:`core.masonry.lay` for the wall
    ``i``: at a corner with another wall in blocks the odd courses of one and
    the even ones of the other go through; against any other it stops."""
    mine, joint = frame(link, i), known["head"]
    others = _walls(link)
    near: tuple = ([], [])
    blocked = []
    for n, row in link.project["elements"].items():
        j = link.id_of(int(n))
        if row["category"] != "wall" or j == i:
            continue
        other = frame(link, j)
        if other is None or min(mine.top, other.top) - max(
                mine.foot, other.foot) < 0.1:
            continue
        theirs = of(others[j]) if j in others else None
        half = (theirs["block"][1] if theirs else other.thick) / 2
        cross = float(mine.d @ other.n)
        beside = (mine.a + mine.n * mine.core - other.a)
        slack = (mine.sides[1] - mine.sides[0]) / 2 + 0.03
        ends = [_touch(mine, other, e * mine.length, slack) for e in (0, 1)]
        if abs(cross) < 0.17:             # one after the other
            for e, u in enumerate(ends):
                if u is not None:
                    near[e].append((None, e * mine.length, None, 0))
            continue
        s = sorted((other.core + k * half - float(beside @ other.n)) / cross
                   for k in (-1, 1))
        for e, u in enumerate(ends):
            if u is None:
                continue
            corner = u < slack or u > other.length - slack
            # From the inside of the wall: the near face, then the far one.
            one, two = (s[1], s[0]) if e == 0 else (s[0], s[1])
            tied = (corner and theirs and theirs["bed"] == known["bed"]
                    and theirs["block"][2] == known["block"][2]
                    and abs(mine.foot - other.foot) < 0.01)
            near[e].append((tied, one, two, number(j)))
        if ends == [None, None] and s[0] > 0 and s[1] < mine.length:
            at = float((mine.a + mine.d * (s[0] + s[1]) / 2 - other.a)
                       @ other.d)
            if slack < at < other.length - slack and not (
                    theirs and number(i) < number(j)):
                blocked.append((s[0] - joint, s[1] + joint))
    limits = []
    for e, met in enumerate(near):
        back = joint if e == 0 else -joint      # into the wall
        along = [m for m in met if m[0] is None]
        if not met:
            limits.append(None)
        elif along:
            limits.append((along[0][1] + back / 2,) * 2)
        elif len(met) == 1 and met[0][0]:
            _tied, one, two, j = met[0]
            turns = (two, one + back)
            limits.append(turns if number(i) < j else turns[::-1])
        else:
            pick = max if e == 0 else min
            limits.append((pick(m[1] for m in met) + back,) * 2)
    return limits[0], limits[1], blocked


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
    start, end, blocked = _reach(link, i, known)
    block = block_of(known)
    asked = (mine.region.wkb, start, end, tuple(blocked), block,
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
    return sha1(repr((asked, mine.a.round(4).tolist(),
                      mine.d.round(6).tolist(), round(mine.foot, 4),
                      round(mine.core, 4))).encode()).hexdigest()[:16]


# ---- shown in the model ----------------------------------------------------------

def _mesh(link: BimLink, scene, i: str):
    """``(mesh in the world, names of its materials)`` of the blocks."""
    from core.mesh import Mesh
    mine, work = frame(link, i), laid(link, i)
    half = work.block.width / 2
    low, high = mine.core - half, mine.core + half
    looks = {}
    for key, (name, color) in LOOKS.items():
        material = scene.materials.get(tr(name))
        looks[key] = (material.face_attrs() if material is not None
                      else {"color": color, "mat": tr(name)})
    solids = [(p.outline(), low, high, looks[
        "channel" if p.channel else p.kind]) for p in work.pieces]
    solids += [(g, low + RAKED, high - RAKED, looks["mortar"])
               for g in masonry.polygons(_raked(work.body))]
    solids += [(g, low, high, looks["concrete"])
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


def _raked(body):
    """The mortar behind the blocks at every side but its foot."""
    if body.is_empty:
        return body
    shrunk = body.buffer(-RAKED, join_style="mitre")
    return union_all([shrunk, translate(shrunk, 0, -RAKED)]).simplify(1e-6)


def _lay(link: BimLink, scene, step: BimCommand, i: str) -> None:
    """The group of ``i`` with its blocks."""
    from core.group import transformed_mesh
    group = link.shown[i].group
    before = bim_link._state(scene, group)
    if before is None:
        return
    mesh, given = _mesh(link, scene, i)
    inside = bim_link._parent_matrix(scene, group)
    if inside is not None:
        mesh = transformed_mesh(mesh, inside.inverted()[0])
    group.xform, group.mesh = None, mesh
    group.ext = {**group.ext, KEY: {**of(group), "mark": _mark(link, i)}}
    link.shown[i] = bim_link._Shown(link.shown[i].mark, group, inside, given)
    step._changes.append((group, before, bim_link._state(scene, group)))


def follow(link: BimLink, scene, step: BimCommand, drawn=()) -> None:
    """After a change of the engine's: the blocks shown of the walls ``drawn``
    again (their ids), and of those that meet them, laid again."""
    if step._beside is not None and of(step._beside):
        # The two halves of a wall divided have the same blocks.
        for i in drawn:
            shown = link.shown.get(i)
            if (shown is not None and not of(shown.group)
                    and link.row(i)["category"] == "wall"):
                before = bim_link._state(scene, shown.group)
                shown.group.ext = {**shown.group.ext, KEY: {
                    **of(step._beside), "mark": None}}
                step._changes.append((shown.group, before, bim_link._state(
                    scene, shown.group)))
    for i, group in _walls(link).items():
        if not bare(group):
            continue
        if laid(link, i) is None:         # curved since: it takes none
            continue
        if i in drawn or of(group).get("mark") != _mark(link, i):
            _lay(link, scene, step, i)


def _paint_of(link: BimLink, scene, i: str) -> list:
    """What was painted by hand on the finished wall: ``[attrs, loop]`` of
    each face, in the wall's own axes."""
    shown, mine = link.shown[i], frame(link, i)
    matrix = bim_link.matrix_of(scene, shown.group)
    out = []
    for f in shown.group.mesh.faces:
        attrs = {k: f.attrs[k] for k in ("color", "texture", "opacity", "mat")
                 if k in f.attrs}
        if not attrs or attrs.get("mat") in shown.given:
            continue
        points = [p if matrix is None else matrix.map(p) for p in f.vertices]
        out.append([attrs, mine.local(np.array(
            [p.toTuple() for p in points])).round(5).tolist()])
    return out


def _paint_back(link: BimLink, scene, i: str, paint) -> None:
    from core.mesh import Mesh
    mine, shown = frame(link, i), link.shown[i]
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
    was = of(group)
    if known is not None and known["shown"] and not (was and was["shown"]):
        known["paint"] = _paint_of(link, scene, i)
    before = bim_link._state(scene, group)
    group.ext = {**{k: v for k, v in group.ext.items() if k != KEY},
                 **({KEY: known} if known else {})}
    step._changes.append((group, before, bim_link._state(scene, group)))
    if was and was["shown"] and not (known and known["shown"]):
        link._show(scene, step, i, link.ask("shape", id=number(i)))
        _paint_back(link, scene, i, was.get("paint") or ())


def set_blocks(groups, **what) -> BimCommand:
    """The walls ``groups`` in blocks: ``block`` (a :class:`Block`), ``head``,
    ``bed``, ``bearing`` and ``shown``, those not said as they are or as
    usual."""
    if "block" in what:
        what["block"] = list(astuple(what["block"]))
    first = blocks()[0]

    def then(link, scene, step):
        for group in groups:
            i = element_id(group)
            if frame(link, i) is None:
                continue
            _put(link, scene, step, i, {
                "block": list(astuple(first)), **JOINTS, "shown": True,
                **(of(group) or {}), **what, "mark": None})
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
