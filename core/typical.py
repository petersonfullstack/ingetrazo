# SPDX-License-Identifier: GPL-3.0-or-later
"""The storeys tied to a typical one (:mod:`core.storeys`) in the design and in
the sheets: a beam, a floor or a stair of them has the bars that serve the same
one in all of them, worked out once with the forces of them all, and is drawn
once."""
from __future__ import annotations

import copy
from dataclasses import replace

import numpy as np

from core import calc_beam_bars, calc_slab_bars, storeys
from core.calc_design import Group

#: The kinds of group that are the same in the tied storeys.
KINDS = ("beams", "slabs", "stairs")


def found(groups, scene) -> dict:
    """``{first piece of a group: the groups that are one with it}``, that of
    the storey the others copy first."""
    if scene is None:
        return {}
    of = {int(n): g for g in groups if g.kind in KINDS for n in g.pieces}
    out: dict = {}
    for t in storeys.ties(scene):
        for n in {int(n) for made in (t.get("made") or {}).values()
                  for n in made}:
            first = of.get(n)
            if first is None or first.pieces[0] in out:
                continue
            rows = [first]
            for level in t["to"]:
                twin = (t["made"].get(level) or {}).get(str(n))
                g = of.get(int(twin[0])) if twin else None
                if g is not None and alike(first, g) and g not in rows:
                    rows.append(g)
            if len(rows) > 1:
                for g in rows:
                    out[g.pieces[0]] = rows
    return out


def alike(a: Group, b: Group) -> bool:
    """Whether two groups have the same shape, so that the forces of both may
    be looked at together."""
    if a.kind != b.kind or a.of is None or b.of is None or len(
            a.pieces) != len(b.pieces):
        return False
    if a.kind == "beams":
        p, q = a.of, b.of
        return len(p.x) == len(q.x) and np.allclose(p.x, q.x, atol=.01) \
            and np.allclose(p.width, q.width) and np.allclose(
                p.height, q.height) and len(p.holds) == len(q.holds) \
            and len(p.spans) == len(q.spans) and not p.wall and not q.wall \
            and p.ledge is None and q.ledge is None
    if a.kind == "slabs":
        p, q = a.of, b.of
        return len(p.fields) == len(q.fields) and len(p.posts) == len(
            q.posts) and all(
                f.area.symmetric_difference(g.area).area < .02 and f.h == g.h
                and (f.at is None) == (g.at is None) and (
                    f.at is None or len(f.at) == len(g.at) and np.allclose(
                        f.at, g.at, atol=.02))
                and len(f.joists) == len(g.joists) and f.deck is None
                for f, g in zip(p.fields, _matched(p, q)))
    return True


def _matched(first, floor) -> list:
    """The panels of a floor in the order of the same ones of ``first``, by
    where they are: each storey has names of its own."""
    return [min(floor.fields, key=lambda g: f.area.centroid.distance(
        g.area.centroid)) for f in first.fields]


def _named(rows, names) -> list:
    return [f"{r.storey}: {n}" for r, some in zip(rows, names) for n in some]


def runs(rows: list):
    """One beam of many storeys as a single one with the forces of them
    all."""
    first = rows[0]

    def all_(key):
        some = [getattr(r, key) for r in rows]
        return None if any(s is None for s in some) else np.concatenate(some)

    def most(key):
        return np.stack([getattr(r, key) for r in rows])[np.stack([
            np.abs(getattr(r, key)) for r in rows]).argmax(0), *np.indices(
                getattr(first, key).shape)]
    hung = [max(same, key=lambda h: h.force) for same in zip(*(
        r.hung for r in rows))] if len({len(r.hung) for r in rows}) == 1 \
        else max((r.hung for r in rows), key=lambda h: sum(
            x.force for x in h))
    points = [(q, np.concatenate([next((
        p for x, p in r.points if abs(x - q) < .05), np.zeros(len(r.m)))
        for r in rows])) for q in sorted({round(x, 2) for r in rows
                                          for x, _p in r.points})]
    return replace(
        first, n=all_("n"), v=all_("v"), m=all_("m"), t=all_("t"),
        side=all_("side"), names=_named(rows, [r.names for r in rows]),
        service={k: (np.concatenate([r.service[k][0] for r in rows]), _named(
            rows, [r.service[k][1] for r in rows])) for k in first.service},
        own=most("own"), use=most("use"), hung=hung, points=points,
        pull={k: np.concatenate([r.pull[k] for r in rows])
              for k in first.pull}, dead=None if first.dead is None
        else most("dead"), calm=all_("calm"))


def floors(rows: list):
    """One floor of many storeys, with the forces of them all."""
    first = rows[0]

    def field(some):
        f = some[0]
        if f.at is None or f.why:
            return f
        joists = [replace(
            same[0], m=np.concatenate([j.m for j in same]), v=np.concatenate([
                j.v for j in same]), m_rare=np.concatenate([
                    j.m_rare for j in same]), downs={k: (np.concatenate([
                        j.downs[k][0] for j in same]), [
                            n for j in same for n in j.downs[k][1]])
                        for k in same[0].downs},
            m_fire=None if same[0].m_fire is None else np.concatenate([
                j.m_fire for j in same]))
            for same in zip(*(g.joists for g in some))]
        return replace(
            f, m=np.concatenate([g.m for g in some], 1), q=np.concatenate([
                g.q for g in some]), qs=np.concatenate([
                    g.qs for g in some], 1),
            names=_named(rows, [g.names for g in some]), service={
                k: (np.concatenate([g.service[k][0] for g in some]),
                    np.concatenate([g.service[k][1] for g in some], 1), _named(
                        rows, [g.service[k][2] for g in some]))
                for k in f.service},
            own_down=np.max([g.own_down for g in some], 0),
            use_down=np.max([g.use_down for g in some], 0),
            more=max(g.more for g in some), joists=joists)
    posts = [replace(
        same[0], f=np.concatenate([p.f for p in same]), m=np.concatenate([
            p.m for p in same]), names=_named(rows, [p.names for p in same]),
        keep=max(p.keep for p in same)) for same in zip(*(
            r.posts for r in rows))]
    return replace(first, fields=[field(some) for some in zip(*(
        _matched(first, r) for r in rows))], posts=posts, asks={
            k: max(r.asks.get(k, 0.0) for r in rows)
            for k in {k for r in rows for k in r.asks}})


def given_beam(run, d):
    """The bars of one of them in another, held against its forces."""
    out = copy.deepcopy(d)
    out.verdict = None
    calc_beam_bars.judge(run, out)
    return out


def given_floor(first, floor, d, criteria):
    pairs = list(zip(first.fields, _matched(first, floor)))
    host = {a.piece: b.piece for a, b in pairs}
    name = {a.name: b.name for a, b in pairs}
    return calc_slab_bars.completed(floor, [
        replace(s, host=host.get(s.host, s.host), panel=name.get(
            s.panel, s.panel)) for s in d.sheets],
        criteria, copy.deepcopy(d.rings))
