# SPDX-License-Identifier: GPL-3.0-or-later
"""What goes together on the sheets of the structure: the building and its
cuts; the foundation; each storey with its formwork, its beams and its stair;
its slabs; the columns floor by floor; what is small, over the roof, whole on
one sheet — each with the model in 3D as far as it goes."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from core.i18n import tr
from core.sheet_layout import View
from core.sheet_tables import real_storeys

#: A storey with less than this part of the slabs of the largest goes with its
#: slabs, and with those beside it, on one sheet.
SMALL = .35
#: The sides of the cells of the views, mm.
LARGE, USUAL, STEP = (300.0, 230.0), (230.0, 170.0), (118.0, 92.0)
ALL = ("foundation", "column", "beam", "floor", "stair", "wall")


@dataclass
class Theme:
    """What is on a sheet, or on some that follow one another."""

    words: str
    #: How its tables name it.
    short: str
    #: ``(sort, words, Drawing)``.
    rows: list
    #: ``(View, width, height)`` of its cell.
    views: list = field(default_factory=list)
    #: The tables over the notes.
    side: tuple = ("sizes", "concrete", "forms")
    #: Its drawings by steps, each with its view: ``[(view, rows)]``.
    steps: list = field(default_factory=list)


def themes(whole, rows) -> list[Theme]:
    """The drawings of :func:`core.calc_sheets.drawings`, by sheets."""
    return _Sorted(whole, rows).out


def in_3d(words: str) -> str:
    return tr("3D detail · {words}", words=words)


class _Sorted:
    def __init__(self, whole, rows) -> None:
        self.whole, self.s = whole, whole.structure
        self.floors = real_storeys(self.s) or sorted(
            (st for st in self.s.storeys if st.flat), key=lambda st: st.z)
        self.left = list(rows)
        self.out: list[Theme] = []
        self._general()
        self._foundation()
        self._storeys()
        self._columns()
        for sort, words in (("loads", "Plans of the loads"), (
                "isolines", "Lines of equal value"), (
                    "details", "Typical details")):
            if some := self._take(lambda r, sort=sort: r[0] == sort):
                self.out.append(Theme(tr(words), tr(words), some, side=()))
        if self.left:
            words = ", ".join(dict.fromkeys(self._sort(r[0])
                                            for r in self.left))
            self.out.append(Theme(words, words, self.left))

    @staticmethod
    def _sort(key: str) -> str:
        from core.calc_sheets import KINDS
        return tr(KINDS[key])

    def _take(self, which) -> list:
        got = [r for r in self.left if which(r)]
        self.left = [r for r in self.left if not which(r)]
        return got

    def _span(self, d) -> tuple:
        """From and to which height the pieces of a drawing go."""
        zs = [m.z for n in d.pieces
              if (m := self.whole.members.all.get(n)) is not None
              and np.ndim(getattr(m, "z", None)) == 1]
        return (min(z[0] for z in zs), max(z[1] for z in zs)) if zs \
            else (0.0, 0.0)

    def _under(self, z: float) -> float:
        """The floor under a height."""
        return max((st.z for st in self.floors if st.z < z - .1),
                   default=z - 3.0)

    def _floor_of(self, row) -> str:
        """The storey of the work a drawing goes with: a landing and a stair
        go with the floor they start from."""
        _sort, _words, d = row
        st = next((st for st in self.s.storeys if st.key == d.key[2]), None)
        if st is None:
            g = next((g for g in self.whole.groups
                      if set(g.pieces) & set(d.pieces)), None)
            plates = getattr(getattr(g and g.of, "piece", None), "plates", ())
            z = min((float(np.min(np.asarray(p.ring)[:, 2]))
                     for p in plates), default=0.0)
        else:
            z = st.z
            if st in self.floors:
                return st.key
        under = [f for f in self.floors if f.z <= z + .1]
        return (under[-1] if under else self.floors[0]).key \
            if self.floors else ""

    # ---- the sheets ----------------------------------------------------------------
    def _general(self) -> None:
        cuts = self._take(lambda r: r[0] == "cuts")
        general = self._take(lambda r: r[0] == "general")
        if general:
            high = max([LARGE[1], *(d.h + 24 for _s, _w, d in cuts)])
            views = [(View(in_3d(tr("Structure"))), LARGE[0], high)]
            for make in (self._of_foundation, self._of_beams, self._of_top):
                if (view := make()) is not None:
                    views.append((view, *LARGE))
            self.out.append(Theme(
                tr("General view of the structure") + (
                    f" {tr('and sections')}" if cuts else ""), "", cuts,
                views, ("kinds", "storeys", "work")))
        elif cuts:
            words = self._sort("cuts")
            self.out.append(Theme(words, words, cuts, side=()))

    def _of_foundation(self):
        if not any(g.kind == "footings" for g in self.whole.groups):
            return None
        # As far as the first floor, with its beams.
        to = self.floors[0].z if self.floors else 0.0
        bottoms = [g.of.z[1] for g in self.whole.groups if g.kind
                   == "footings" and getattr(g.of, "z", None) is not None]
        if bottoms and to > max(bottoms) + 3.5:
            to = max(bottoms) + 1.0
        return View(in_3d(tr("Foundation")), (-1e6, to), (
            "foundation", "beam", "column"))

    def _of_beams(self):
        """Of the storey that is most times in the building."""
        rows = [(len(self.whole.same(g)), -st.z, st) for st in self.floors
                for g in self.whole.groups if g.kind == "beams"
                and g.storey == st.key and g.of is not None]
        rows = [r for r in rows if r[2] is not self.floors[0]]
        if not rows:
            return None
        st = max(rows, key=lambda r: r[:2])[2]
        return self._view(st, tr("Beams of {storey}", storey=st.name))

    def _view(self, st, words: str, kinds=("beam", "column")):
        return View(in_3d(words), (self._under(st.z), st.z), kinds)

    def _of_top(self):
        small = [st for some in self._small() for st in some]
        if not small:
            return None
        return View(in_3d(f"{small[0].name} – {small[-1].name}"), (
            self._under(small[0].z), small[-1].z + 1e3), (
                "column", "beam", "floor", "wall"))

    def _foundation(self) -> None:
        zero = self.floors[0].z if self.floors else 0.0

        def starts(r) -> bool:
            if r[0] != "columns":
                return False
            a, b = self._span(r[2])
            return a < zero - .05 and b <= zero + .10
        if not any(r[0] in ("foundation", "footings") for r in self.left):
            return
        rows = self._take(lambda r: r[0] in ("foundation", "footings")
                          or starts(r))
        rows.sort(key=lambda r: ("foundation", "columns", "footings").index(
            r[0]))
        view = self._of_foundation()
        caps = any(getattr(g.of, "kind", "") == "cap"
                   for g in self.whole.groups if g.kind == "footings")
        bars = [r for r in rows if r[0] == "footings"] if caps else []
        rows = [r for r in rows if not caps or r[0] != "footings"]
        self.out.append(Theme(tr(
            "Foundation: formwork, piles, loads and starter bars" if caps else
            "Foundation: places, loads and bars"), tr(
            "Foundation"), rows, [(view, *LARGE)] if view else [], (
                "sizes", "concrete", "forms", "blinding")))
        if bars:                          # the caps, on sheets of their own
            self.out.append(Theme(tr("Foundation: pile caps and piles"), tr(
                "Foundation"), bars, [], (
                    "sizes", "concrete", "forms", "blinding")))

    def _small(self) -> list[list]:
        """The storeys with little of them, those one over another together,
        the ones walls stand on apart."""
        area: dict = {}
        for x in self.s.panels:
            area[x.storey] = area.get(x.storey, 0.0) + x.area.area
        most = max(area.values(), default=0.0)
        walls = [w.z for w in self.s.shells]
        out: list = []
        for st in self.floors[1:]:
            if not 0 < area.get(st.key, 0.0) < SMALL * most:
                continue
            on = any(a - .3 <= st.z <= b + .3 for a, b in walls)
            if out and out[-1][0] == on and self.floors.index(
                    out[-1][1][-1]) == self.floors.index(st) - 1:
                out[-1][1].append(st)
            else:
                out.append((on, [st]))
        return [some for _on, some in out]

    def _storeys(self) -> None:
        from core import calc_sheets
        rows = self._take(lambda r: r[0] in ("forms", "beams", "stairs",
                                             "slabs"))
        by: dict = {}
        for r in rows:
            by.setdefault(self._floor_of(r), []).append(r)
        own = [] if any(r[0] == "details" for r in self.left) else [
            ("details", "", d) for d in calc_sheets._details(self.whole)]
        some = self._small()
        small = {st.key for group in some for st in group}
        slabs, last = [], []
        for st in self.floors:
            mine = by.get(st.key)
            if not mine or st.key in small:
                continue
            slab = [r for r in mine if r[0] == "slabs"]
            rest = [r for r in mine if r[0] != "slabs"]
            names = calc_sheets.typical(self.whole, st.key)
            name = calc_sheets._named(self.whole, names)
            many = f" ({len(names)}x)" if len(names) > 1 else ""
            if rest:
                if not self.out or not any(r[2].key[1] == "own" for t
                                           in self.out for r in t.rows):
                    rest += [r for r in own if r[2].key[1] == "own"]
                self.out.append(self._storey(st, name, many, rest))
            if slab:
                words = tr("Slabs of {storey}", storey=name)
                slabs.append(Theme(
                    words, words + many, [*slab, *(
                        r for r in own if r[2].key[1] in ("edge", "opening"))],
                    [(self._view(st, f"{tr('Slabs')} · {name}", (
                        "beam", "floor", "column")),
                      *LARGE)], ("sizes", "concrete", "forms", "symbols")))
        self.out += slabs
        walls = self._take(lambda r: r[0] == "walls")
        for group in some:
            rows = [r for st in group for r in by.get(st.key, ())]
            zs = group[0].z - .3, group[-1].z + .3
            mine = [r for r in walls if self._touch(r[2], zs)]
            walls = [r for r in walls if not any(r is o for o in mine)]
            if not rows and not mine:
                continue
            last.append(self._top(group, [*mine, *rows], bool(mine)))
        if walls:
            words = tr("Concrete walls")
            last.append(Theme(words, words, walls, [(View(
                in_3d(words), kinds=("wall", "column", "beam")), *USUAL)]))
        self.last = last

    def _touch(self, d, zs) -> bool:
        return any(p.shell.z[0] <= zs[1] and p.shell.z[1] >= zs[0]
                   for g in self.whole.groups if g.kind == "walls"
                   and set(g.pieces) & set(d.pieces) for p in g.of.parts)

    def _storey(self, st, name: str, many: str, rows) -> Theme:
        order = {"forms": 0, "beams": 1, "stairs": 2, "details": 3}
        rows = sorted(rows, key=lambda r: (order[r[0]], -r[2].h if r[0]
                                           == "beams" else 0.0))
        sorts = [r[0] for r in rows]
        parts = [words for k, words in (
            ("forms", tr("formwork")), ("beams", tr("beams")),
            ("stairs", tr("stair"))) if k in sorts]
        words = tr("Storey {name}: {words}", name=name, words=", ".join(
            parts))
        views = []
        if st is self.floors[0] and (view := self._of_foundation()):
            views.append((view, *USUAL))
        elif "beams" in sorts:
            views.append((self._view(st, tr("Beams of {storey}",
                                            storey=name)), *USUAL))
        if "stairs" in sorts and st is not self.floors[0]:
            d = next(r[2] for r in rows if r[0] == "stairs")
            if (view := self._stair(d)) is not None:
                views.append((view, 190.0, USUAL[1]))
        return Theme(words, name + many, rows, views)

    def _stair(self, d):
        g = next((g for g in self.whole.groups if g.kind == "stairs"
                  and set(g.pieces) & set(d.pieces)), None)
        if g is None:
            return None
        q = np.vstack([np.asarray(p.ring, float) for p in g.of.piece.plates])
        a, b = q.min(0), q.max(0)
        return View(in_3d(tr("Stair")), (a[2] - .9, b[2] + .1), (
            "stair", "beam", "column"), (a[0] - .3, a[1] - .3, b[0] + .3,
                                     b[1] + .3), yaw=-60.0)

    def _top(self, group: list, rows: list, walls: bool) -> Theme:
        names = " + ".join(st.name for st in group)
        water = walls and any(c.id == "liquid" for c in self.s.cases)
        words = tr("Water tank") if water else tr(
            "Walls and slabs") if walls else tr("Formwork, beams and slabs")
        kinds = ("column", "beam", "floor", "wall")
        view = View(in_3d(words if water else names), (
            self._under(group[0].z), group[-1].z + .05), kinds)
        return Theme(f"{words}: {names}", words if water else names, rows, [
            (view, 260.0, 190.0)])

    def _columns(self) -> None:
        rows = self._take(lambda r: r[0] == "columns")
        steps: dict = {}
        for r in rows:
            steps.setdefault((r[2].key[2], r[1]), []).append(r)
        if rows:
            words = tr("Structural columns")
            out = []
            for (_key, name), some in steps.items():
                top = max(self._span(r[2])[1] for r in some)
                out.append(((View(in_3d(name), (-1e6, top), ALL), *STEP),
                            some))
            self.out.append(Theme(words, words, [], steps=out))
        self.out += self.last
