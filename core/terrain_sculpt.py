# SPDX-License-Identifier: GPL-3.0-or-later
"""Sculpting a terrain, the arithmetic: the ground as arrays, what a brush
does to it, the triangles it adds where it works and the ones a finished
terrain can do without.

A stroke moves arrays, never the mesh, which takes the result once at the
end: moving the mesh meant baking the whole ground again on every pointer
move (0.7 s for 20 000 triangles). And a terrain need not be fine all over to
be sculpted: the brush splits the triangles under it as it needs them."""
from __future__ import annotations

import math

import numpy as np

from core.history import SnapshotMutation

FLATTEN, SMOOTH = "flatten", "smooth"
#: How fast a held brush closes what is left to do, a second.
SETTLE = 6.0
#: A brush wants the triangles under it this small, in radii, and a push —
#: whose slope carries a contour line every few of them — smaller, …
DETAIL, FINE = 0.24, 0.16
#: … but no push cuts its slope in many more than so many.
SLOPE_TRIANGLES = 5000
#: … as long as the terrain has fewer than so many.
MAX_TRIANGLES = 60_000


class Ground:
    """``mesh``'s triangles as arrays, in the world: ``points`` (n, 3) and
    ``tris`` (m, 3) into them. ``ok`` is False when a face is no triangle."""

    def __init__(self, mesh, xform=None) -> None:
        self.mesh = mesh
        self.xform = xform
        #: Which of ``faces`` each triangle is a piece of, once there are
        #: more of them than the mesh has (:func:`refine`); None before.
        self.come = None
        self.verts = list(mesh.vertices)
        self.ok = bool(self.verts) and all(
            len(f.loop) == 3 and not f.hole_loops for f in mesh.faces)
        if not self.ok:
            return
        at = {id(v): k for k, v in enumerate(self.verts)}
        self.faces = list(mesh.faces)
        self.tris = np.fromiter(
            (at[id(v)] for f in self.faces for v in f.loop),
            dtype=np.int64, count=3 * len(self.faces)).reshape(-1, 3)
        local = np.array([v.position.toTuple() for v in self.verts],
                         dtype=np.float64)
        self.local = local
        self._turn, self._shift = np.eye(3), np.zeros(3)
        if xform is not None:
            m = np.array(xform.data(), dtype=np.float64).reshape(4, 4).T
            self._turn, self._shift = m[:3, :3], m[:3, 3]
        self.points = local @ self._turn.T + self._shift
        self._synced = self.points.copy()
        pairs = np.sort(self.tris[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), 1)
        self.edges = np.unique(pairs, axis=0)
        self.normals = self._normals(slice(None))
        self.shade_of = self._smooth(np.arange(len(self.points)))

    # ---- shading ----------------------------------------------------------
    def _normals(self, which):
        a, b, c = (self.points[self.tris[which, k]] for k in range(3))
        return np.cross(b - a, c - a)

    def _smooth(self, points):
        """The normal at each of ``points``: its triangles', by area."""
        wanted = np.zeros(len(self.points), dtype=bool)
        wanted[points] = True
        rows = np.flatnonzero(wanted[self.tris].any(1))
        total = np.zeros((len(self.points), 3))
        for k in range(3):
            for axis in range(3):
                total[:, axis] += np.bincount(
                    self.tris[rows, k], self.normals[rows, axis],
                    len(self.points))
        out = total[points]
        size = np.linalg.norm(out, axis=1)
        return out / np.maximum(size, 1e-12)[:, None]

    def moved(self, points) -> None:
        """Shade again round ``points``, which changed place."""
        if not len(points):
            return
        touched = np.zeros(len(self.points), dtype=bool)
        touched[points] = True
        rows = np.flatnonzero(touched[self.tris].any(1))
        self.normals[rows] = self._normals(rows)
        around = np.unique(self.tris[rows])
        self.shade_of[around] = self._smooth(around)

    # ---- the cursor --------------------------------------------------------
    def hit(self, origin, direction):
        """Where a ray meets the ground first, or None."""
        o, d = np.asarray(origin, float), np.asarray(direction, float)
        a, b, c = (self.points[self.tris[:, k]] for k in range(3))
        e1, e2 = b - a, c - a
        p = np.cross(d, e2)
        det = np.einsum("ij,ij->i", e1, p)
        with np.errstate(divide="ignore", invalid="ignore"):
            inv = 1.0 / det
            s = o - a
            u = np.einsum("ij,ij->i", s, p) * inv
            q = np.cross(s, e1)
            v = (q @ d) * inv
            t = np.einsum("ij,ij->i", e2, q) * inv
        good = ((np.abs(det) > 1e-14) & (u >= -1e-9) & (v >= -1e-9)
                & (u + v <= 1.0 + 1e-9) & (t > 1e-9))
        return o + d * t[good].min() if good.any() else None

    # ---- the brush ----------------------------------------------------------
    def shares(self, centre, radius):
        """``(points, share)``: the ground within ``radius`` of ``centre``
        on the plan, and how much of the brush each takes."""
        far = np.hypot(self.points[:, 0] - centre[0],
                       self.points[:, 1] - centre[1])
        near = np.flatnonzero(far < radius)
        return near, 0.5 * (1.0 + np.cos(math.pi * far[near] / radius))

    def dab(self, kind, centre, radius, seconds, level=0.0):
        """The brush held at ``centre`` for ``seconds``; ``level`` is the
        height Flatten goes to. Returns the points it moved."""
        near, share = self.shares(centre, radius)
        if not len(near):
            return near
        z = self.points[:, 2]
        if kind == FLATTEN:
            goal = np.full(len(near), float(level))
        else:
            near_mask = np.zeros(len(z), dtype=bool)
            near_mask[near] = True
            e = self.edges[near_mask[self.edges].any(1)]
            n = len(z)
            total = (np.bincount(e[:, 0], z[e[:, 1]], n)
                     + np.bincount(e[:, 1], z[e[:, 0]], n))
            count = (np.bincount(e[:, 0], minlength=n)
                     + np.bincount(e[:, 1], minlength=n))
            goal = (total / np.maximum(count, 1))[near]
        z[near] += (goal - z[near]) * np.minimum(share * SETTLE * seconds, 1.0)
        self.moved(near)
        return near

    def shares_round(self, shape, radius):
        """As :meth:`shares` for a shape drawn on the plan (shapely): all of
        the push inside it, less and less out to ``radius`` from its edge."""
        import shapely
        shapely.prepare(shape)
        far = shapely.distance(shape, shapely.points(self.points[:, :2]))
        near = np.flatnonzero(far < max(radius, 1e-9))
        return near, 0.5 * (1.0 + np.cos(
            math.pi * far[near] / max(radius, 1e-9)))

    def push(self, rest, shares, height):
        """The ground of ``rest`` (heights) pushed by ``height``, each point
        by its share: what Deform Terrain shows while it is dragged."""
        was = self.points[:, 2].copy()
        near, share = shares
        self.points[:, 2] = rest
        self.points[near, 2] += share * height
        self.moved(np.flatnonzero(self.points[:, 2] != was))

    # ---- pulled along ----------------------------------------------------------
    def tree(self):
        """The triangles on the plan, to look heights up in."""
        import shapely
        corner = self.points[self.tris][:, [0, 1, 2, 0], :2]
        return shapely.STRtree(shapely.polygons(corner))

    def heights_at(self, tree, xy, rest):
        """The height of the ground of ``rest`` at ``xy``; NaN off it."""
        import shapely
        out = np.full(len(xy), np.nan)
        at, tri = tree.query(shapely.points(xy), predicate="intersects")
        a, b, c = (self.points[self.tris[tri, k], :2] for k in range(3))
        e, f, p = b - a, c - a, xy[at] - a
        det = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
        good = np.abs(det) > 1e-14
        at, tri, e, f, p, det = (k[good] for k in (at, tri, e, f, p, det))
        u = (p[:, 0] * f[:, 1] - p[:, 1] * f[:, 0]) / det
        v = (e[:, 0] * p[:, 1] - e[:, 1] * p[:, 0]) / det
        z = rest[self.tris[tri]]
        out[at] = z[:, 0] * (1 - u - v) + z[:, 1] * u + z[:, 2] * v
        return out

    def drag(self, tree, rest, start, end, radius):
        """The ground of ``rest`` pulled along the plan: what was at
        ``start`` is at ``end``, and what is round it follows less and less
        out to ``radius`` — so a contour line goes with the hand. A drag as
        long as the brush reaches further: no fold, no wall."""
        way = np.asarray(end, float)[:2] - np.asarray(start, float)[:2]
        reach = max(radius, 1.8 * float(np.hypot(*way)))
        near, share = self.shares(end, reach)
        was = self.points[:, 2].copy()
        self.points[:, 2] = rest
        if len(near):
            z = self.heights_at(
                tree, self.points[near, :2] - share[:, None] * way, rest)
            inside = np.isfinite(z)
            self.points[near[inside], 2] = z[inside]
        self.moved(np.flatnonzero(self.points[:, 2] != was))

    # ---- detail -------------------------------------------------------------
    def coarse(self, centre, radius, detail=DETAIL):
        """The edges under the brush too long for it: ``(k, 2)`` points."""
        if len(self.tris) >= MAX_TRIANGLES:
            return np.empty((0, 2), dtype=np.int64)
        xy = self.points[:, :2] - np.asarray(centre)[:2]
        a, b = xy[self.edges[:, 0]], xy[self.edges[:, 1]]
        d = b - a
        size = np.einsum("ij,ij->i", d, d)
        t = np.clip(-np.einsum("ij,ij->i", a, d) / np.maximum(size, 1e-18),
                    0.0, 1.0)
        far = np.hypot(*(a + d * t[:, None]).T)
        long = size > (detail * radius) ** 2
        # A triangle larger than the brush holds it with no edge in reach.
        near = far < radius
        near |= self._around(centre)
        return self.edges[long & near]

    def coarse_round(self, shape, radius, detail=FINE):
        """:meth:`coarse` for a push by ``shape``: the long edges of the
        triangles its slope runs over."""
        import shapely
        if len(self.tris) >= MAX_TRIANGLES:
            return np.empty((0, 2), dtype=np.int64)
        corner = shapely.polygons(
            self.points[self.tris][:, [0, 1, 2, 0], :2])
        slope = shape.buffer(radius)
        least = math.sqrt(4.0 * (slope.area - shape.area) / SLOPE_TRIANGLES)
        shapely.prepare(slope)
        shapely.prepare(shape)
        on = shapely.intersects(slope, corner) \
            & ~shapely.contains_properly(shape, corner)
        pairs = np.unique(np.sort(
            self.tris[on][:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), 1), axis=0)
        size = np.hypot(*(self.points[pairs[:, 0], :2]
                          - self.points[pairs[:, 1], :2]).T)
        return pairs[size > max(detail * radius, least)]

    def _around(self, centre):
        """The edges of the triangle ``centre`` stands in, as a mask."""
        p = np.asarray(centre)[:2]
        q = self.points[self.tris][:, :, :2] - p
        s = [q[:, k, 0] * q[:, (k + 1) % 3, 1]
             - q[:, k, 1] * q[:, (k + 1) % 3, 0] for k in range(3)]
        s = np.stack(s, 1)
        inside = np.flatnonzero((s >= 0).all(1) | (s <= 0).all(1))
        out = np.zeros(len(self.edges), dtype=bool)
        for t in self.tris[inside[:4]]:
            for k in range(3):
                pair = sorted((t[k], t[(k + 1) % 3]))
                out |= (self.edges == pair).all(1)
        return out

    def write(self) -> None:
        """Put the mesh where the arrays are, new triangles and all."""
        from PySide6.QtGui import QVector3D
        changed = np.flatnonzero((self.points != self._synced).any(1))
        self.local[changed] = ((self.points[changed] - self._shift)
                               @ np.linalg.inv(self._turn).T)
        self._synced = self.points.copy()
        if self.come is None:
            for k in changed.tolist():
                self.mesh.place_vertex(self.verts[k],
                                       QVector3D(*self.local[k].tolist()))
            return
        from core.terrain_mesh import terrain_mesh
        made = terrain_mesh([QVector3D(*p) for p in self.local.tolist()],
                            [tuple(t) for t in self.tris.tolist()])
        if any(f.attrs for f in self.faces):
            for f, k in zip(made.faces, self.come.tolist()):
                f.attrs = dict(self.faces[k].attrs)
        self.mesh.restore_state(made.capture_state())
        self.__init__(self.mesh, self.xform)


def relief(normals, right=(1.0, 0.0), ahead=(0.0, 1.0), above=1.0):
    """How light each point is as relief maps draw it: a sun low at the left
    of the picture and slopes taken steeper than they are, so that a bump
    just felt is a bump seen. A level ground is at 1. ``right`` and
    ``ahead`` are the picture's ways on the plan; ``above`` is 1 looking
    straight down, where the sun stands beyond, and 0 looking level, where
    it stands this side of what is seen."""
    n = normals * np.where(normals[:, 2:] < 0, -1.0, 1.0) * (1.7, 1.7, 1.0)
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    far = 0.75 * above - 0.35
    sun = np.array([-0.5 * r + far * a for r, a in zip(right, ahead)] + [0.8])
    sun /= np.linalg.norm(sun)
    return np.clip(1.0 + 0.62 * (n @ sun - sun[2]), 0.55, 1.25)


def _split(tris, edges, cut, first):
    """``tris`` with the ``edges`` of the rows ``cut`` halved: a triangle in
    two, three or four, the new points numbered from ``first``. Also which
    triangle each came from."""
    count = int(edges.max()) + 1
    key = edges[:, 0] * count + edges[:, 1]
    middle = np.full(len(edges), -1, dtype=np.int64)
    middle[cut] = first + np.arange(len(cut))
    pair = np.sort(np.stack([tris, np.roll(tris, -1, axis=1)], 2), 2)
    m = middle[np.searchsorted(key, pair[..., 0] * count + pair[..., 1])]
    have = (m >= 0).sum(1)
    out, come = [tris[have == 0]], [np.flatnonzero(have == 0)]

    def turned(rows, to):
        """The triangles of ``rows`` begun at the side ``to``."""
        at = (to[:, None] + np.arange(3)) % 3
        return (np.take_along_axis(tris[rows], at, 1).T,
                np.take_along_axis(m[rows], at, 1).T)

    def add(rows, *corners):
        for c in corners:
            out.append(np.column_stack(c))
            come.append(rows)
    rows = np.flatnonzero(have == 1)
    (a, b, c), (ab, _bc, _ca) = turned(rows, (m[rows] >= 0).argmax(1))
    add(rows, (a, ab, c), (ab, b, c))
    rows = np.flatnonzero(have == 2)
    (a, b, c), (_ab, bc, ca) = turned(rows, (m[rows] < 0).argmax(1))
    add(rows, (bc, c, ca), (a, b, bc), (a, bc, ca))
    rows = np.flatnonzero(have == 3)
    (a, b, c), (ab, bc, ca) = tris[rows].T, m[rows].T
    add(rows, (a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))
    return np.concatenate(out), np.concatenate(come)


def refine(ground: Ground, xform, centre, radius, passes: int = 8,
           shape=None, detail=DETAIL) -> Ground:
    """The ground with the triangles under the brush — or on the slope round
    ``shape`` — small enough for it: their long edges cut in the middle, and
    again. The ground stays as it is."""
    import copy
    from core.terrain_mesh import split_edges
    mesh, now = ground.mesh, ground
    drawn = ground.come is None and any(
        len(e.faces) > 1 and not e.soft for e in mesh.edges)
    for _ in range(passes):
        pairs = (now.coarse(centre, radius, detail) if shape is None
                 else now.coarse_round(shape, radius, detail))
        if not len(pairs) or len(now.tris) + 2 * len(pairs) > MAX_TRIANGLES:
            break
        if drawn:
            # A line cut into the ground is an edge to keep: one by one.
            now.write()
            edges = [mesh.find_edge(now.verts[a], now.verts[b])
                     for a, b in pairs.tolist()]
            split_edges(mesh, [e for e in edges if e is not None])
            now = Ground(mesh, xform)
            continue
        if now is ground:
            now = copy.copy(ground)
        count = len(now.points)
        cut = np.searchsorted(
            now.edges[:, 0] * count + now.edges[:, 1],
            pairs[:, 0] * count + pairs[:, 1])
        now.tris, at = _split(now.tris, now.edges, cut, count)
        now.come = at if now.come is None else now.come[at]
        for name in ("points", "local", "_synced"):
            old = getattr(now, name)
            setattr(now, name, np.vstack(
                [old, (old[pairs[:, 0]] + old[pairs[:, 1]]) / 2]))
        both = np.sort(now.tris[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), 1)
        now.edges = np.unique(both, axis=0)
    if now is not ground and not drawn:
        # The mesh takes them at the end of the stroke, with the rest.
        now.normals = now._normals(slice(None))
        now.shade_of = now._smooth(np.arange(len(now.points)))
    return now


class SculptCommand(SnapshotMutation):
    """A stroke already on the mesh: one undo step."""

    keeps_paint = True

    @classmethod
    def made(cls, before, mesh):
        cmd = cls.from_states(before, mesh.capture_state(), mesh=mesh)
        cmd._fresh = True
        return cmd

    def do(self, scene, **kw) -> None:
        if getattr(self, "_fresh", False):
            self._fresh = False
            scene.version += 1
            return
        super().do(scene, **kw)


# ---- fewer triangles ----------------------------------------------------------

def rim_of(tris):
    """The points on the edges of one triangle alone."""
    pairs = np.sort(tris[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), 1)
    edges, count = np.unique(pairs, axis=0, return_counts=True)
    return edges[count == 1]


def simplified(points, tris, tolerance: float):
    """``(points, tris)`` of the same ground with only the triangles it
    needs: no point of the first is further than ``tolerance`` above or below
    the second. The outline stays. None when it is not a plain ground — a
    hole in it, an overhang — or nothing is gained."""
    import shapely
    rim = rim_of(tris)
    links: dict = {}
    for a, b in rim.tolist():
        links.setdefault(a, []).append(b)
        links.setdefault(b, []).append(a)
    if not links or any(len(v) != 2 for v in links.values()):
        return None
    loop, prev = [rim[0][0]], None
    while True:
        a, b = links[loop[-1]]
        nxt = b if a == prev else a
        prev = loop[-1]
        if nxt == loop[0]:
            break
        loop.append(nxt)
    if len(loop) != len(links):
        return None
    loop = _straight(points, [int(k) for k in loop], tolerance * 0.5)
    outline = shapely.Polygon(points[loop, :2])
    if not outline.is_valid:
        return None
    shapely.prepare(outline)
    xy = shapely.points(points[:, :2])
    keep = np.zeros(len(points), dtype=bool)
    keep[loop] = True
    index = {tuple(p): k for k, p in enumerate(points[:, :2].tolist())}
    if len(index) != len(points):
        return None                       # one point over another
    out = None
    for _ in range(60):
        made = shapely.get_parts(shapely.delaunay_triangles(
            shapely.MultiPoint(points[keep, :2])))
        made = made[shapely.contains_properly(
            outline, shapely.centroid(made))]
        corners = shapely.get_coordinates(made).reshape(-1, 4, 2)[:, :3]
        out = np.array([[index[tuple(p)] for p in t]
                        for t in corners.tolist()], dtype=np.int64)
        if len(out) >= len(tris):
            return None
        at, tri = shapely.STRtree(made).query(xy, predicate="intersects")
        a, b, c = (points[out[tri, k]] for k in range(3))
        p = points[at]
        det = ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
               - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
        u = ((p[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
             - (p[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / det
        v = ((b[:, 0] - a[:, 0]) * (p[:, 1] - a[:, 1])
             - (b[:, 1] - a[:, 1]) * (p[:, 0] - a[:, 0])) / det
        off = np.abs(a[:, 2] + u * (b[:, 2] - a[:, 2])
                     + v * (c[:, 2] - a[:, 2]) - p[:, 2])
        off[keep[at]] = 0.0
        bad = np.flatnonzero(off > tolerance)
        if not len(bad):
            break
        # The worst point of each triangle comes back.
        order = bad[np.lexsort((-off[bad], tri[bad]))]
        first = np.r_[True, tri[order][1:] != tri[order][:-1]]
        keep[at[order[first]]] = True
    area = shapely.area(made).sum()
    if abs(area - outline.area) > 1e-6 * outline.area:
        return None                       # the outline is crossed
    e1 = points[out[:, 1], :2] - points[out[:, 0], :2]
    e2 = points[out[:, 2], :2] - points[out[:, 0], :2]
    turn = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    out[turn < 0] = out[turn < 0][:, [0, 2, 1]]
    used = np.unique(out)
    place = np.zeros(len(points), dtype=np.int64)
    place[used] = np.arange(len(used))
    return points[used], place[out]


def _straight(points, loop, tolerance):
    """``loop`` without the points on its straight runs."""
    kept, start = [loop[0]], 0
    n = len(loop)
    for i in range(1, n):
        a, b = points[kept[-1]], points[loop[(i + 1) % n]]
        run = b - a
        size = float(run @ run)
        between = points[loop[start + 1:i + 1]]
        if size > 1e-18:
            t = np.clip((between - a) @ run / size, 0.0, 1.0)
            gap = between - a - t[:, None] * run
            if (np.hypot(gap[:, 0], gap[:, 1]).max() < 1e-4
                    and np.abs(gap[:, 2]).max() <= tolerance):
                continue
        kept.append(loop[i])
        start = i
    return kept


#: How far a simplified ground may be from the first, in heights of relief.
LOOSE = 0.002


def simplify_command(group):
    """``(command, gap)`` that leaves ``group``'s terrain with fewer
    triangles, ``gap`` how far it may move, written — or ``(None, why)``."""
    from PySide6.QtGui import QVector3D
    from core import terrain_platform as tp
    from core.i18n import tr
    from core.terrain_mesh import terrain_mesh
    from core.units import fmt_len
    if tp.has_base(group) or tp.platforms_of(group):
        return None, tr("A terrain with platforms is not simplified.")
    ground = Ground(group.mesh)
    if not ground.ok:
        return None, tr("Only a ground of triangles is sculpted: "
                        "make one in Topography first.")
    paint = ground.faces[0].attrs
    if any(f.attrs != paint for f in ground.faces):
        return None, tr("A terrain painted in parts is not simplified: "
                        "the paint would run.")
    gap = max(LOOSE * float(np.ptp(ground.points[:, 2])), 1e-3)
    got = simplified(ground.points, ground.tris, gap)
    if got is None:
        return None, tr("This terrain has no triangles to spare.")
    points, tris = got
    made = terrain_mesh([QVector3D(*p) for p in points.tolist()],
                        [tuple(t) for t in tris.tolist()])
    for f in made.faces:
        f.attrs = dict(paint)

    def mutate(_scene):
        group.mesh.restore_state(made.capture_state())
    return SnapshotMutation(mutate, mesh=group.mesh), fmt_len(gap)
