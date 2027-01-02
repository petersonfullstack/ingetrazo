# SPDX-License-Identifier: GPL-3.0-or-later
"""The strength of the columns of concrete, storey by storey (NBR 6118:2023,
Amendment 1 of 2026): the least moments, the second order of each lift, the
section with all its bars bent both ways at once, the shear, a column that is
a wall, the lap at its foot; and the arrangements of bars that serve it.

:func:`lift_of` reads a lift out of the analysis, :func:`verify` holds bars
against it — those in the model or those of :func:`options`. kN, m. The first
of each pair is across the width of the column, the second along its
depth."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from itertools import chain, groupby

import numpy as np
import shapely

from core import calc_columns, calc_fire, column_ties, combinations
from core import concrete_strength as cs
from core import nbr6118 as code
from core.bim_members import Column
from core.calc_answer import MY, MZ, N, T, VY, VZ, Answer
from core.calc_beam_bars import HOURS, HOUR_KG, MARK_KG, STEEL
from core.calc_beams import told
from core.calc_checks import FAIL, PASS, UNVERIFIED, Check, compared
from core.i18n import tr
from core.units import localized

#: The ways the least moments are looked at, from along one axis to along the
#: other (Figure 11.3).
LEAST_WAYS = 7
#: The most steel out of the laps, which double it (17.3.5.3.2).
MOST = code.COLUMN_MOST / 2
#: How many arrangements are tried against the fire.
BURNS = 12
#: Part of what the struts take under which torsion is only of the numbers.
TWIST = 1e-3


@dataclass
class Point:
    """What a section is held against: many forces of one kind at once."""

    where: str
    n: np.ndarray
    mx: np.ndarray
    my: np.ndarray
    names: list


@dataclass
class Lift:
    """A column from one storey to the next, ready to be looked at."""

    name: str
    storey: str
    piece: int
    member: Column
    #: Pressing, by combination; the moments at its foot and top each way.
    n: np.ndarray
    ends: np.ndarray
    shear: np.ndarray
    twist: np.ndarray
    names: list
    #: One each way (:class:`core.calc_columns.Buckling`).
    buckling: tuple
    concrete: code.Concrete
    cover: float
    aggregate: float
    #: ``curvature`` or ``stiffness``.
    by: str
    #: What the forces were multiplied by for being thin (13.2.3).
    thin: float = 1.0
    notes: list = field(default_factory=list)
    #: From the face of the beam to the top, less the cover, when no column
    #: goes on: how far its bars are held there.
    top: float | None = None
    #: How high what it stands on is, by the user, where no foundation is
    #: drawn: its starter bars are of the column.
    stub: float = 0.0
    #: Whether its laps are as long as the steel that is asked for needs.
    eased: bool = False
    #: In a fire (:mod:`core.calc_fire`): what it has to stand, the
    #: combinations without wind, γz, and whether it is the ``last`` of its
    #: stack, ``between`` two others or the ``first``.
    fire: object = None
    calm: np.ndarray | None = None
    sways: float = 1.0
    #: Where it begins and ends.
    z: tuple = (0.0, 0.0)
    place: str = "first"
    #: What :func:`points` found.
    told: tuple | None = field(default=None, repr=False)

    @property
    def size(self) -> tuple:
        return self.member.size

    @property
    def area(self) -> float:
        return self.member.area

    @property
    def wall(self) -> bool:
        return not self.member.round and max(self.size) > code.COLUMN_WALL \
            * min(self.size) + 1e-6

    def axis(self, bars) -> float:
        """From the axis of the bars to the nearest face."""
        if self.member.round:
            return self.size[0] / 2 - float(np.hypot(*bars[:, :2].T).max())
        return float((np.array(self.size) / 2 - np.abs(bars[:, :2])).min())

    @property
    def slender(self) -> float:
        return max(b.slender for b in self.buckling)

    @property
    def most(self) -> float:
        """The most it is pressed with."""
        return float(self.n.max())


def _beam_on(s) -> dict:
    """How deep the beams that come to each node are."""
    out: dict = {}
    for b in s.bars.values():
        if b.kind == "beam":
            for n in (b.i, b.j):
                out[n] = max(out.get(n, 0.0), b.section.size[1])
    for m in s.model["members"]:
        if m["kind"] == "stub":
            deep = max(out.get(m["i"], 0.0), out.get(m["j"], 0.0))
            out[m["i"]] = out[m["j"]] = deep
    return out


def lifts(s, a: Answer, members, criteria, scene) -> tuple:
    """Every lift of the structure that is of concrete, and why each of the
    others is not here: ``(lifts, {piece: why})``."""
    long = calc_columns.buckling(s, scene)
    deep = _beam_on(s)
    hits = {n: (x, y, z) for n, x, y, z in s.hits}
    out, left = [], {}
    for stack in s.stacks:
        rows, mine = a.lifts(stack), []
        for k, row in enumerate(rows):
            m = members.all.get(row.piece)
            if not isinstance(m, Column):
                left[row.piece] = tr("a column of steel: its strength comes "
                                     "with the calculation of steel")
                continue
            if m.why:
                left[row.piece] = m.why
                continue
            mine.append(lift_of(s, a, stack, row, m, criteria, long[row.bar],
                                deep, k == len(rows) - 1, hits.get(
                                    row.piece)))
            one = mine[-1]
            one.place = "first" if k == 0 else "last" if k == len(
                rows) - 1 else "between"
            one.eased = criteria["column"]["short"]
            if k == 0:
                one.stub = ((s.held or {}).get("columns") or {}).get(str(
                    row.piece), {}).get("stub", 0.0)
            one.fire = calc_fire.of(criteria, "column", row.piece,
                                    calc_fire.under(s, m.z[1]))
        out += [_whole(list(some)) for _n, some in groupby(
            mine, key=lambda k: k.piece)]
    return out, left


def _whole(parts: list) -> Lift:
    """A piece that a beam comes to between its foot and its top, as the one
    of a landing, is analysed in parts; its bars are one cage, for the forces
    of all of them."""
    first, last = parts[0], parts[-1]
    if len(parts) == 1:
        return first
    return replace(
        together(parts), name=first.name, storey=last.storey, top=last.top,
        names=[n for p in parts for n in p.names], z=(first.z[0], last.z[1]),
        place=first.place if first.place == "first" else last.place,
        notes=list(dict.fromkeys(n for p in parts for n in p.notes)))


def lift_of(s, a: Answer, stack, row, m: Column, criteria, buckling, deep,
            last: bool, hit=None) -> Lift:
    of = a.lift(row)
    found, rows = a.combos("ultimate", False, True)
    bar = s.bars[row.bar]
    high = deep.get(bar.j, 0.0)
    z = of.x - of.x[0]
    face = max(z[-1] - high, z[-1] / 2)
    f = np.tensordot(rows, of.v[:, :, :6], 1)
    margin = float(criteria["margin"]["column"]) / criteria["target"]
    thin = code.thin_column(min(m.size))
    f = f * margin * thin
    top = np.stack([[np.interp(face, z, f[k, :, c]) for c in range(6)]
                    for k in range(len(f))])
    foot = f[:, 0]
    names = [c.id for c in found]
    n = np.maximum(-foot[:, N], -top[:, N])
    n = np.where(-foot[:, N] < 0, -foot[:, N], n)
    ends = np.stack([foot[:, (MZ, MY)], top[:, (MZ, MY)]], 1)
    shear = np.maximum(np.abs(f[:, :, VY]).max(1), 0), np.abs(
        f[:, :, VZ]).max(1)
    shear, twist = np.stack(shear, 1), np.abs(f[:, :, T]).max(1)
    notes = []
    if margin > 1 + 1e-9:
        notes.append(told(margin))
    if thin > 1 + 1e-9:
        notes.append(tr("the forces are multiplied by {k}: it is thinner "
                        "than 19 cm (Table 13.1)", k=localized(
                            f"{thin:.2f}")))
    out = Lift(stack.name, row.storey, row.piece, m, n, ends, shear, twist,
               names, buckling, criteria.concrete(m.group, m.id),
               criteria.cover(m.group, m.id), criteria.aggregate(m.group, m.id),
               criteria["design"]["second"], thin, notes, max(
                   high - criteria.cover(m.group, m.id), 0.0) if last
               else None, calm=a.calm(True), sways=a.sways, z=tuple(
                   float(s.nodes[i][2]) for i in (bar.i, bar.j)))
    if hit:
        _struck(s, a, out, of, hit, margin * thin)
    return out


def _struck(s, a: Answer, lift: Lift, of, hit, k: float) -> None:
    """A vehicle against the column, one way at a time, with what is
    permanent and part of the use (NBR 6120, 6.6.1; Table 11.3,
    exceptional): held at its two ends."""
    along, across, z = hit
    high = float(of.x[-1] - of.x[0])
    z = min(z, high)
    cases = {c.id: c for c in s.cases}
    rows = np.array([1.2 if cases[i].nature == "dead"
                     else combinations.psis_of(cases[i], s.factors)[2]
                     * cases[i].less if i in cases and cases[i].nature
                     == "use" else 0.0 for i in a.order])
    f = np.tensordot(rows, of.v[:, :, :6], 1) * k
    n = float(-f[:, N].min())
    add_n, add_m, add_v, names = [], [], [], []
    # Which way the vehicle goes is not known: the greater, each way.
    push = max(along, across) * k
    foot = push * z * (high - z) ** 2 / high ** 2
    for way in (0, 1):
        m = [float(np.abs(f[:, c]).max()) for c in (MZ, MY)]
        m[way] += foot
        add_n.append(n)
        add_m.append([m, [0.0, 0.0]])
        v = [0.0, 0.0]
        v[way] = push
        add_v.append(v)
        names.append(tr("vehicle"))
    lift.n = np.concatenate([lift.n, add_n])
    lift.ends = np.concatenate([lift.ends, add_m])
    lift.shear = np.concatenate([lift.shear, add_v])
    lift.twist = np.concatenate([lift.twist, [0.0, 0.0]])
    lift.calm = np.concatenate([lift.calm, [False, False]])
    lift.names = [*lift.names, *names]
    lift.notes.append(tr("a vehicle may run into it: {force} kN at {z} m",
                         force=f"{max(along, across):.0f}",
                         z=localized(f"{z:.1f}")))


# ---- the moments it is for ----------------------------------------------------------------

@dataclass
class Told:
    """How the moments of a way came to be, of the combination that presses
    the most: for the report."""

    way: int
    slender: float
    from_: float
    least: float
    alpha: float
    first: float
    whole: float


def points(lift: Lift) -> tuple:
    """What the section is held against — its ends, its middle with the
    second order, and the least moments all round (11.3.3.4.3, 15.3.2) — and
    how each way was worked out."""
    if lift.told is None:
        lift.told = _points(lift)
    return lift.told


def _points(lift: Lift) -> tuple:
    n, size = lift.n, lift.size
    pressed = np.maximum(n, 0.0)
    middle, least, told = [], [], []
    foot = lift.ends[:, 0].copy()
    for way in (0, 1):
        h, b = size[way], lift.buckling[way]
        ends = lift.ends[:, :, way]
        i = np.abs(ends).argmax(1)
        rows = np.arange(len(n))
        a, other = ends[rows, i], ends[rows, 1 - i]
        long = b.height > 1.3 * lift.member.height
        first, extra, small = (np.zeros(len(n)) for _k in range(3))
        for k in rows:
            nd = pressed[k]
            floor = cs.least_first(nd, h)
            alpha = cs.end_factor(a[k], other[k], floor, b.why == "free"
                                  or long)
            start = cs.slender_from(abs(a[k]) / nd if nd > 0 else 0.0, h,
                                    alpha)
            first[k] = alpha * a[k]
            small[k] = floor
            whole = abs(first[k])
            if b.slender > start and nd > 0:
                whole = cs.second_order(nd, abs(first[k]), h, lift.area,
                                        b.length, b.slender, lift.concrete,
                                        by=lift.by if not lift.member.round
                                        else "curvature")
                extra[k] = whole - abs(first[k])
            if b.slender > 35 and nd > 0:
                small[k] = cs.second_order(
                    nd, floor, h, lift.area, b.length, b.slender,
                    lift.concrete, by=lift.by if not lift.member.round
                    else "curvature")
            if k == int(n.argmax()):
                told.append(Told(way, b.slender, start, floor, alpha,
                                 float(a[k]), max(whole, float(small[k]),
                                                  abs(float(a[k])))))
        sign = np.where(first >= 0, 1.0, -1.0)
        if b.why == "free":
            foot[:, way] = lift.ends[:, 0, way] + np.where(
                lift.ends[:, 0, way] >= 0, 1, -1) * extra
            middle.append(first)
        else:
            middle.append(first + sign * extra)
        least.append(small)
    out = [Point("foot", n, foot[:, 0], foot[:, 1], lift.names),
           Point("top", n, lift.ends[:, 1, 0], lift.ends[:, 1, 1],
                 lift.names),
           Point("middle", n, middle[0], middle[1], lift.names)]
    turn = np.linspace(0, math.pi / 2, LEAST_WAYS)
    for t in turn:
        out.append(Point("least", n, least[0] * math.cos(t),
                         least[1] * math.sin(t), lift.names))
    return out, told


# ---- the bars -----------------------------------------------------------------------------------

@dataclass
class Arm:
    """An arrangement of the bars of a lift: on each side across its width
    and along its depth, corners counted; around a round one, all of
    them."""

    steel: str
    d: float
    count: tuple
    hold: tuple = ("CA-60", .005)
    spacing: float = .15
    used: float = 0.0
    #: Kilograms and hours of the lift, bars and stirrups.
    kg: float = 0.0
    hours: float = 0.0

    #: The bars between the corners when they are of another diameter.
    thin: float = 0.0
    #: What goes round them at each level (:class:`core.column_ties.Shape`);
    #: none of a round one, whose stirrup is its own.
    shapes: tuple = ()
    #: Whether its main bars are those of the lift under it, or of the
    #: foundation, that go on through it.
    from_below: bool = False
    #: The stirrups and the ties the user puts besides, each by the numbers of
    #: the bars it goes round (:func:`stands`).
    free: tuple = ()

    @property
    def many(self) -> int:
        return self.count[0] if len(self.count) == 1 else 2 * sum(
            self.count) - 4

    @property
    def area(self) -> float:
        return self.many * code.area(self.d) if not self.thin else \
            4 * code.area(self.d) + (self.many - 4) * code.area(self.thin)

    def cost(self, prices: dict | None = None) -> float:
        p = prices or {}
        steel = p.get("steel") or 1.0
        hour = p.get("labour") if p.get("steel") else None
        return (self.kg + MARK_KG * self.many / 2) * steel + self.hours * (
            hour or HOUR_KG * steel)

    def text(self) -> str:
        size, thin = (localized(f"{v * 1000:g}") for v in (self.d,
                                                           self.thin))
        return f"4 ø {size} + {self.many - 4} ø {thin}" if self.thin \
            else f"{self.many} ø {size}"


def stands(lift: Lift, arm: Arm) -> np.ndarray:
    """Where the bars stand from the middle of the section, with their
    area."""
    t, one = arm.hold[1], code.area(arm.d)
    if lift.member.round:
        r = lift.size[0] / 2 - lift.cover - t - arm.d / 2
        turn = np.arange(arm.many) * math.tau / arm.many
        return np.column_stack([r * np.cos(turn), r * np.sin(turn),
                                np.full(arm.many, one)])
    nx, ny = arm.count

    def rows(d) -> list:
        """All of them as if they were of ``d``, those at the corners
        first."""
        w, h = (s / 2 - lift.cover - t - d / 2 for s in lift.size)
        return [(x, y, code.area(d)) for y in (-h, h) for x in (-w, w)] + [
            (x, y, code.area(d)) for y in (-h, h) for x in np.linspace(
                -w, w, nx)[1:-1]] + [(x, y, code.area(d)) for x in (-w, w)
                                     for y in np.linspace(-h, h, ny)[1:-1]]
    return np.array(rows(arm.d)[:4] + rows(arm.thin or arm.d)[4:])


def cut_of(lift: Lift, bars: np.ndarray, steel: str) -> cs.Cut:
    if lift.member.round:
        return cs.Cut.circle(lift.concrete, code.fyd(steel), lift.size[0],
                             bars)
    return cs.Cut.rectangle(lift.concrete, code.fyd(steel), *lift.size, bars)


def _worst(cut: cs.Cut, all_: list) -> tuple:
    """How much of a section the points take, which and where."""
    n = np.concatenate([p.n for p in all_])
    mx = np.concatenate([p.mx for p in all_])
    my = np.concatenate([p.my for p in all_])
    used = cut.used_all(n, mx, my)
    k = int(used.argmax())
    size = len(all_[0].n)
    return float(used[k]), all_[k // size], k % size


def verify(lift: Lift, bars: np.ndarray, steel: str, hoops: tuple,
           starters: float | None = None, laps: bool = True) -> list[Check]:
    """The bars held against the lift: ``bars`` rows of ``x, y, area``;
    ``hoops`` ``(steel, diameter, the most between them, legs each way)``;
    ``starters`` the steel that comes up at its foot when it is not its own;
    without ``laps`` nothing is said of what pulls them."""
    out: list = []
    if lift.slender > calc_columns.MOST:
        out.append(compared("Slenderness", "15.8.1", lift.slender,
                            calc_columns.MOST, False, ""))
        return out
    if lift.slender > calc_columns.SLENDER + 1e-6:
        out.append(Check(
            "Slenderness", "15.8.3.3.4", UNVERIFIED, lift.slender,
            calc_columns.SLENDER, False, "", note=tr(
                "over 90 the code asks for the creep of the concrete, which "
                "is not worked out here: give it a larger side or hold it "
                "halfway")))
        return out
    cut = cut_of(lift, bars, steel)
    all_, _told = points(lift)
    used, p, k = _worst(cut, all_)
    where = {"foot": tr("at its foot"), "top": tr("at its top"),
             "middle": tr("halfway up, with the second order"),
             "least": tr("with the least moments")}[p.where]
    out.append(compared(
        "Axial force and bending both ways", "17.2.2", used, 1.0, False, "",
        slack=2e-3, used=used, note=tr(
            "N {n} kN, Mx {x} kNm, My {y} kNm {where}, {combination}",
            n=localized(f"{p.n[k]:.1f}"), x=localized(f"{abs(p.mx[k]):.1f}"),
            y=localized(f"{abs(p.my[k]):.1f}"), where=where,
            combination=p.names[k])))
    area = float(bars[:, 2].sum())
    least = max(.15 * lift.most / code.fyd(steel), code.COLUMN_LEAST
                * lift.area)
    out.append(compared("Least main steel by the axial force", "17.3.5.3.1",
                        area, least, unit="cm²", slack=1e-6))
    if lift.top is not None:
        _held_at_top(lift, out, bars, steel, all_)
    if starters is not None and starters < area - 1e-6:
        less = bars * (1, 1, starters / area)
        u = _worst(cut_of(lift, less, steel), [all_[0]])[0]
        out.append(compared("Starter bars against the forces at the foot",
                            "17.2.2", u, 1.0, False, "", slack=2e-3, used=u))
    pull = pulled(lift, bars, steel) if laps else 0.0
    if pull:
        out.append(Check("Pull on the laps of the main bars", "9.5.2.2",
                         PASS, pull, unit="%", note=tr(
                             "of what they take, at the foot")))
    if laps and lift.eased:
        out.append(Check("Steel the laps hand on", "9.5.2.3", PASS, handed(
            lift, bars, steel), unit="%", note=tr(
                "of what there is, at the foot")))
    _shear(lift, out, bars, hoops)
    if lift.wall:
        _wall(lift, out, bars, steel, hoops)
    return out


def _held_at_top(lift, out, bars, steel, all_) -> None:
    """The bars of the last lift go up into the beam: the part of them that
    is held there (9.4.2.5)."""
    d = math.sqrt(4 * float(bars[:, 2].max()) / math.pi)
    lb = code.basic_anchorage(lift.concrete, steel, d, True)
    part = min(lift.top / lb, 1.0)
    if part >= 1 - 1e-3:
        return
    cut = cut_of(lift, bars * (1, 1, part), steel)
    used = _worst(cut, [all_[1]])[0]
    out.append(compared(
        "Bars held in the beam at its top", "9.4.2.5", used, 1.0, False, "",
        slack=2e-3, used=used, note=tr(
            "they go {a} cm into it, of the {b} cm that hold all they take",
            a=f"{lift.top * 100:.0f}", b=f"{lb * 100:.0f}")))


def _faces(lift, bars, way: int) -> tuple:
    """The steel of the face a moment that way pulls, and how deep it is."""
    x = bars[:, way]
    far = x > x.max() - .012
    return float(bars[far, 2].sum()), lift.size[way] / 2 + float(x.max())


def pulled(lift: Lift, bars, steel: str) -> float:
    """How much of what its bars take they are pulled with at the foot: what
    their lap there has to hand on (9.5.2.2); 0 when nothing pulls them."""
    ends = lift.ends[:, 0]
    off = sum(np.abs(ends[:, way]) / (lift.size[way] / (
        8 if lift.member.round else 6)) for way in (0, 1))
    some = off > np.maximum(lift.n, 0) + 1e-9
    if not some.any():
        return 0.0
    return float(cut_of(lift, bars, steel).pulled_with(
        lift.n[some], *ends[some].T).max())


def handed(lift: Lift, bars, steel: str) -> float:
    """The part of its steel that its laps have to hand on at its foot; all
    of it unless the criteria say so."""
    return at_foot(lift, bars, steel) if lift.eased else 1.0


def at_foot(lift: Lift, bars, steel: str) -> float:
    """The part of its steel that is asked for at its foot (9.4.2.5)."""
    foot = points(lift)[0][:1]
    low, high = 0.0, 1.0
    for _k in range(8):
        mid = (low + high) / 2
        if _worst(cut_of(lift, bars * (1, 1, mid), steel), foot)[0] <= 1:
            high = mid
        else:
            low = mid
    return high


def lap_at_foot(lift: Lift, bars, steel: str) -> float:
    """How far the bars that come up have to go on beside those of a lift."""
    d = math.sqrt(4 * float(bars[:, 2].max()) / math.pi)
    lb = code.basic_anchorage(lift.concrete, steel, d, True)
    lap, pull = code.compression_lap(lb, d, handed(lift, bars, steel)), \
        pulled(lift, bars, steel)
    if pull:
        lap = max(lap, code.tension_lap(lb, d, 1.0, used=pull))
    return math.ceil(lap * 100 - 1e-6) / 100


def _shear(lift, out, bars, hoops) -> None:
    """The shear each way with the axial force (17.4.2.2), and what it asks
    of the stirrups (18.4.3)."""
    held, t, apart, legs = hoops
    c = lift.concrete
    round_ = lift.member.round
    dead = np.maximum(lift.n, 0) / 1.4
    rows: list = []
    for way in (0, 1):
        b, h = lift.size[1 - way] * (.9 if round_ else 1.0), lift.size[way]
        _a, d = _faces(lift, bars, way)
        every = lift.shear[:, way]
        more = np.where(lift.n >= 0, cs.boost(
            dead, np.abs(lift.ends[:, :, way]).max(1), lift.area,
            lift.area * h / (8 if round_ else 6)), 0.0)
        s = cs.Shear(c, b, d)
        ratio = every / np.maximum(s.alone * more, 1e-9)
        k = int(ratio.argmax())
        v, alone = float(every[k]), float(s.alone * more[k])
        strut = float(every.max() / s.strut)
        rows.append(compared(
            "Pressed struts, shear", "17.4.2.2", strut, 1.0, False, "",
            slack=1e-3, used=strut))
        note = tr("{v} kN, {combination}; the concrete takes {vc} kN",
                  v=localized(f"{v:.1f}"), combination=lift.names[k],
                  vc=localized(f"{alone:.1f}"))
        how = localized(
            f"Vc = 0,6·fctd·b·d·(1 + M0/Msd) = {s.alone:.1f}·{more[k]:.2f} = "
            f"{alone:.1f} kN; VRd2 = {s.strut:.1f} kN; Vd = {v:.1f} kN")
        if ratio[k] <= 1:
            rows.append(compared(
                "Shear the concrete takes by itself", "17.4.1.1.2", v, alone,
                False, "kN", slack=1e-3, used=float(ratio[k]), note=note,
                how=how))
            continue
        s = cs.Shear(c, b, d, boost=more)
        need = max(float(s.stirrups(every, held).max()), s.least(held))
        have = legs[way] * code.area(t) / apart if apart else 0.0
        rows.append(compared(
            "Stirrups, shear", "17.4.2.2", have, need, unit="cm²/m",
            slack=1e-7, used=need / max(have, 1e-12), note=note, how=how
            + "; Asw/s = (Vd − Vc)/(0,9·d·fywd)"))
        rows.append(compared(
            "Distance between stirrups, shear", "18.4.3", apart,
            code.beam_stirrups(d, strut > .67), False))
    # Of the two ways, the worst of each.
    for name in dict.fromkeys(q.name for q in rows):
        out.append(max((q for q in rows if q.name == name), key=lambda q: (
            q.result == FAIL, q.used or 0.0, -(q.limit or 0.0))))
    if not round_:
        tube = cs.Torsion.of(c, *lift.size, lift.cover + t + .006)
        twist = float(lift.twist.max()) / tube.strut
        if twist > TWIST:
            out.append(Check("Torsion of the column", "17.5", UNVERIFIED,
                             twist, TWIST, False, "%", note=tr(
                                 "of what its struts take")))


def _wall(lift, out, bars, steel, hoops) -> None:
    """A column longer than five times its side (15.9.2, 15.9.3, 18.5): its
    strips by themselves, bent across it."""
    way = int(np.argmax(lift.size))
    long, h = lift.size[way], lift.size[1 - way]
    clear = lift.buckling[1 - way].length
    slender = math.sqrt(12) * clear / h
    _held, t, apart, _legs = hoops
    if slender > 90:
        out.append(Check("Second order of the parts of the wall", "15.9.3",
                         UNVERIFIED, slender, 90.0, False, ""))
        return
    if slender >= 35:
        many = max(int(math.ceil(long / min(3 * h, 1.0))), 1)
        wide = long / many
        inertia = h * long ** 3 / 12
        worst, whose = 0.0, 0
        for j in range(many):
            y = -long / 2 + wide * (j + .5)
            there = bars[np.abs(bars[:, way] - y) <= wide / 2 + 1e-6].copy()
            if not len(there):
                continue
            there[:, way] -= y
            size = [0.0, 0.0]
            size[way], size[1 - way] = wide, h
            cut = cs.Cut.rectangle(lift.concrete, code.fyd(steel), *size,
                                   there)
            strong = np.abs(lift.ends[:, :, way]).max(1)
            n = lift.n * wide / long + strong * abs(y) / inertia * h * wide
            weak = np.abs(lift.ends[:, :, 1 - way]).max(1) * wide / long
            m = np.array([
                max(cs.second_order(q, max(.6 * cs.least_first(q, h), w), h,
                                    wide * h, clear, slender, lift.concrete),
                    cs.least_first(q, h)) if q > 0 else w
                for q, w in zip(n, weak)])
            zero = np.zeros(len(n))
            used = cut.used_all(n, *((m, zero) if way == 1 else (zero, m)))
            if used.max() > worst:
                worst, whose = float(used.max()), int(used.argmax())
        out.append(compared(
            "Second order of the parts of the wall", "15.9.3", worst, 1.0,
            False, "", slack=2e-3, used=worst, note=tr(
                "strips of {wide} cm, {combination}",
                wide=f"{wide * 100:.0f}", combination=lift.names[whose])))
    # A quarter of the upright steel of a face, lying (18.5).
    face = float(bars[bars[:, 1 - way] > 0, 2].sum()) / long
    have = code.area(t) / apart if apart else 0.0
    out.append(compared("Lying bars of the wall", "18.5", have, .25 * face,
                        unit="cm²/m", slack=1e-7))


# ---- what serves it -----------------------------------------------------------------------------

def _counts(lift: Lift, d: float, t: float, rules: dict) -> list[tuple]:
    """How many bars may stand on each side, laps counted (18.4.2.2), by the
    ``rules`` of the criteria."""
    gap = max(code.clear_between(d, lift.aggregate), rules["gap"]) + 2 * d
    side = min(lift.size)
    most = min(code.column_apart(side), rules["apart"] or math.inf)
    if lift.member.round:
        around = math.pi * (lift.size[0] - 2 * (lift.cover + t) - d)
        low = max(6, math.ceil(around / most - 1e-6))
        return [(n,) for n in range(low, int(around / gap) + 1)]
    rows = []
    for s in lift.size:
        inside = s - 2 * (lift.cover + t) - d
        low = max(3 if rules["face"] and s >= rules["face"] - 1e-6 else 2,
                  1 + math.ceil(inside / most - 1e-6))
        rows.append(range(low, int(inside / gap + 1e-6) + 2))
    return [(a, b) for a in rows[0] for b in rows[1]]


def shaped(lift: Lift, arm: Arm, rules: dict) -> tuple:
    """What goes round the bars of ``arm`` at each level."""
    return () if lift.member.round else tuple(column_ties.laid(
        lift.size, stands(lift, arm), max(arm.d, arm.thin), arm.hold[1],
        rules["ties"], arm.free))


def legs_of(shapes) -> tuple:
    """How many legs take the shear each way."""
    return tuple(column_ties.legs(shapes, way) for way in (0, 1)
                 ) if shapes else (2, 2)


def stirrups_of(lift: Lift, criteria, arm: Arm):
    """The stirrups that go with the bars of ``arm``, one by one: thicker or
    closer ones as the shear asks for them, ``(steel, diameter, distance,
    legs each way, what they are like)``."""
    rules = criteria["column"]
    table = rules["round" if lift.member.round else "sizes"].get(
        f"{arm.d * 1000:g}") or {}
    # The thinnest of them is the first to buckle.
    most = min(code.column_stirrups(min(lift.size), arm.thin or arm.d,
                                    arm.steel), table.get("apart") or 1.0)
    sizes = [b for b in criteria.bars("column_stirrup")
             if b[1] >= max(.005, arm.d / 4) - 1e-6]
    for _t, some in groupby(sorted(sizes, key=lambda b: b[1]),
                            key=lambda b: b[1]):
        yield from sorted((h for b in some for h in _apart(
            lift, arm, rules, b, most)), key=lambda h: -h[2])


def _apart(lift: Lift, arm: Arm, rules: dict, bar: tuple, most: float
           ) -> list[tuple]:
    """A stirrup at each distance it may be, up to the ``most``."""
    held, t = bar
    out = []
    shapes = shaped(lift, replace(arm, hold=(held, t)), rules)
    legs = legs_of(shapes)
    for s in (.20, .15, .12, .10, .09, .08, .07, .06, .05):
        if s <= most + 1e-6:
            out.append((held, t, s, legs, shapes))
    if most < .20 and round(most, 3) not in (
            .15, .12, .10, .09, .08, .07, .06, .05):
        out.append((held, t, math.floor(most * 100 + 1e-6) / 100,
                    legs, shapes))
    return out


def weigh(lift: Lift, arm: Arm, dense: dict | None = None) -> Arm:
    """How much steel and work the lift takes with those bars."""
    high = lift.member.height

    def lap(d) -> float:
        return 0.0 if arm.from_below else code.compression_lap(code.basic_anchorage(
            lift.concrete, arm.steel, d, True), d)
    four = arm.area if not arm.thin else 4 * code.area(arm.d)
    main = STEEL * (four * (high + lap(arm.d)) + (arm.area - four) * (
        high + lap(arm.thin or arm.d)))
    t = arm.hold[1]
    if lift.member.round:
        ring = math.pi * (lift.size[0] - 2 * lift.cover - t) + .10
    else:
        ring = sum(s.long + 2 * code.stirrup_tail(t, 135) * s.closed
                   for s in arm.shapes)
    many = len(levels(lift.member.height, lift.cover, arm.spacing, dense))
    held = many * ring * code.area(t) * STEEL
    arm.kg = main + held
    arm.hours = main * HOURS.get(round(arm.d, 4), .1) + held * HOURS.get(
        round(t, 4), .25)
    return arm


def levels(high: float, cover: float, apart: float, dense: dict | None = None
           ) -> list[float]:
    """The heights of the stirrups of a lift, as the engine puts them, or
    nearer to one another at its ends where the criteria say so."""
    low, top = cover, high - cover
    long, near = (float((dense or {}).get(k) or 0.0) for k in (
        "long", "apart"))

    def even(a, b, most) -> list:
        n = max(math.ceil((b - a) / most - 1e-6), 1)
        return [a + (b - a) * k / n for k in range(n + 1)]
    if not long or not near or near >= apart - 1e-6:
        n = math.floor((top - low) / apart + 1e-9)
        return [low + (top - low - n * apart) / 2 + k * apart
                for k in range(n + 1)]
    if 2 * long >= top - low:
        return even(low, top, near)
    return [*even(low, low + long, near), *even(low + long, top - long, apart
                                                )[1:-1],
            *even(top - long, top, near)]


def options(lift: Lift, criteria, prices: dict | None = None) -> list[Arm]:
    """Every arrangement of the bars of the work that serves the lift, the
    cheapest first; none when it is too slender or too small."""
    if lift.slender > calc_columns.SLENDER + 1e-6:
        return []
    mains = criteria.bars("column_main")
    chosen = criteria["standard"].get("column") or {}
    if chosen.get("first"):
        first = tuple(chosen["first"])
        mains = sorted(mains, key=lambda b: abs(b[1] - first[1]))[
            :max(int(chosen.get("sizes", 2)), 1)]
    rules = criteria["column"]
    tables = rules["round" if lift.member.round else "sizes"]
    lowest = max(code.COLUMN_LEAST, rules["least"])
    highest = min(MOST, rules["most"] / 2 or MOST)
    all_, _told = points(lift)
    side, out = min(lift.size), []
    for steel, d in mains:
        table = tables.get(f"{d * 1000:g}") or {}
        if d > side / 8 + 1e-6 or d < .010 - 1e-6 or not table.get(
                "from", 0.0) - 1e-6 <= side <= (table.get("to") or 99) + 1e-6:
            continue
        least = max(.15 * lift.most / code.fyd(steel), lowest * lift.area)
        between = [0.0] if lift.member.round else [
            0.0 if abs(v - d) < 1e-6 else v for v in table.get("faces") or [d]
            if v <= d + 1e-6]
        for thin in between:
            out += _served(lift, criteria, Arm(steel, d, (2, 2), thin=thin),
                           least, highest * lift.area, all_)
    out.sort(key=lambda a: a.cost(prices))
    if rules["even"] and out:
        # The same on its four faces, where that is not much more steel.
        same = next((a for a in out if len(a.count) == 2 and a.count[
            0] == a.count[1]), None)
        if same is not None and same.kg <= out[0].kg * (1 + rules["even"]):
            out.remove(same)
            out.insert(0, same)
    return out


def _free_in(lift: Lift, arm: Arm, sets) -> tuple:
    """The stirrups and ties of the user's among ``sets``, each by the numbers
    of the bars of ``arm`` it goes round."""
    from core.rebar_check import _drawn_as, shapes_in
    rows = [s for s in sets if _drawn_as(s, "free")]
    if not rows or lift.member.round:
        return ()
    at, out = stands(lift, arm)[:, :2], []
    r = (max(arm.d, arm.thin) + arm.hold[1]) / 2
    for shape in max(shapes_in(lift.member, rows).values(), key=len):
        p = np.array(shape.points)
        ring = shapely.MultiPoint(p).convex_hull.buffer(.004)
        inside = np.flatnonzero(shapely.contains_xy(ring, *at.T))
        if not shape.closed:
            # A tie: the two farthest apart of those it reaches.
            line = np.hypot(*(at[:, None] - p[None]).transpose(2, 0, 1))
            near = np.flatnonzero(line.min(1) < 2.5 * r)
            pairs = [(np.hypot(*(at[a] - at[b])), a, b) for a in near
                     for b in near if a < b]
            inside = max(pairs)[1:] if pairs else ()
        if len(inside) > 1:
            out.append(tuple(int(k) for k in inside))
    return tuple(out)


def as_arm(lift: Lift, got: tuple | None, sets=()) -> Arm:
    """The bars the model has in a lift (:func:`bars_in`) as an arrangement:
    of those that are not the same on opposite faces, the most; and what the
    user put round some of them, of the ``sets``."""
    if got is None:
        return Arm("CA-50", .010, (6,) if lift.member.round else (2, 2))
    rows, steel, hoop = got[:3]
    d = np.sqrt(4 * rows[:, 2] / math.pi).round(4)
    more = {"hold": hoop[:2], "spacing": round(hoop[2], 3) or .15}
    if lift.member.round:
        return Arm(steel, float(d.max()), (len(rows),), **more)
    at = column_ties.corners(rows)
    line = column_ties.level(rows)
    far = np.abs(line).max(0)
    between = [max(int(((abs(line[:, 1 - way] - s * far[1 - way]) < .005)
                        & ~at).sum()) for s in (-1, 1)) for way in (0, 1)]
    big = float(d[at].max()) if at.any() else float(d.max())
    thin = float(d[~at].max()) if (~at).any() else big
    arm = Arm(steel, big, tuple(n + 2 for n in between), thin=0.0 if abs(
        thin - big) < 1e-4 else thin, **more)
    return replace(arm, free=_free_in(lift, arm, sets))


def by_hand(lift: Lift, criteria, arm: Arm) -> tuple[Arm, list[Check]]:
    """An arrangement the user chose, with what goes round its bars, what it
    weighs and how it stands."""
    arm = replace(arm, shapes=shaped(lift, arm, criteria["column"]))
    bars = stands(lift, arm)
    checks = verify(lift, bars, arm.steel, (
        *arm.hold, arm.spacing, legs_of(arm.shapes)))
    thin, side = arm.thin or arm.d, min(lift.size)
    checks += [
        compared("Thickest main bar (side / 8)", "18.4.2.1", arm.d, side / 8,
                 False, "mm", slack=1e-5),
        compared("Diameter of the stirrups", "18.4.3", arm.hold[1], max(
            .005, arm.d / 4), unit="mm", slack=1e-5),
        compared("Distance between stirrups", "18.4.3", arm.spacing,
                 code.column_stirrups(side, thin, arm.steel), False),
        compared("Most main steel, laps counted (8 %)", "17.3.5.3.2",
                 2 * arm.area, code.COLUMN_MOST * lift.area, False, "cm²",
                 slack=1e-6)]
    if not lift.member.round:
        loose = int((~column_ties.holds(arm.shapes, bars, code.buckling_reach(
            arm.hold[1]))).sum())
        checks.append(compared("Bars not held against buckling", "18.2.4",
                               float(loose), 0.0, False, "n"))
    arm.used = max((c.used or 0.0 for c in checks), default=0.0)
    return weigh(lift, arm, criteria["column"]["dense"]), checks


def fits(lift: Lift, criteria, arm: Arm) -> str:
    """Why the bars of ``arm`` do not fit in the section; empty when they
    do."""
    counts = _counts(lift, max(arm.d, arm.thin), arm.hold[1], {
        **criteria["column"], "apart": 0.0, "face": 0.0})
    if arm.count in counts:
        return ""
    return tr("The bars stand too near to one another for their laps, or "
              "farther apart than the code lets (NBR 6118, 18.4.2.2)")


def together(rows: list) -> Lift:
    """Lifts of one size as a single one with the forces of all of them, to
    have the same bars."""
    first = rows[0]
    if len(rows) == 1:
        return first
    return replace(
        first, name=", ".join(r.name for r in rows), told=None,
        n=np.concatenate([r.n for r in rows]), ends=np.concatenate([
            r.ends for r in rows]), shear=np.concatenate([
                r.shear for r in rows]), twist=np.concatenate([
                    r.twist for r in rows]),
        names=[f"{r.name}: {n}" for r in rows for n in r.names],
        calm=None if first.calm is None else np.concatenate([
            r.calm for r in rows]), buckling=tuple(max(
                (r.buckling[way] for r in rows), key=lambda b: b.length)
                for way in (0, 1)), sways=max(r.sways for r in rows),
        cover=max(r.cover for r in rows), top=None if all(
            r.top is None for r in rows) else min(
                r.top for r in rows if r.top is not None))


def _served(lift: Lift, criteria, like: Arm, least: float, most: float, all_
            ) -> list[Arm]:
    """What serves of the diameters of ``like``, the fewest bars first."""
    rules, out, tried = criteria["column"], [], 0
    for count in sorted(_counts(lift, like.d, max(.005, like.d / 4), rules),
                        key=lambda c: (c[0] if len(c) == 1 else sum(c),
                                       abs(c[0] - c[-1]))):
        arm = replace(like, count=count)
        if arm.thin and arm.many == 4 \
                or not least - 1e-7 <= arm.area <= most + 1e-7:
            continue
        hoops = stirrups_of(lift, criteria, arm)
        first = next(hoops, None)
        if first is None:
            break
        arm.hold = first[:2]
        bars = stands(lift, arm)
        used = _worst(cut_of(lift, bars, arm.steel), all_)[0]
        if used > 1.002:
            continue
        for hoop in chain([first], hoops):
            arm.hold = hoop[:2]
            bars = stands(lift, arm)
            got = verify(lift, bars, arm.steel, hoop[:4], laps=False)
            if not any(c.result == FAIL for c in got):
                arm.spacing, arm.shapes, arm.used = hoop[2], hoop[4], used
                out.append(weigh(lift, arm, rules["dense"]))
                break
        tried += 1
        if tried > 8:
            break                         # more bars of it only weigh more
    return out


def stacked(rows: list, criteria, prices: dict | None = None) -> list:
    """The bars of the lifts of a stack, from the foot up (``rows`` are its
    lifts): the cheapest that also go on into the one above, no thinner and
    no fewer below; None where nothing serves."""
    out: list = [None] * len(rows)
    above = None
    for k in range(len(rows) - 1, -1, -1):
        lift = rows[k]
        found = options(lift, criteria, prices)
        rules = criteria["column"]
        fits = [a for a in found if above is None or above[1] is None or len(
                rows) - 1 - k < rules["since"] or (
            not rules["thick"] or a.d >= above[1].d - 1e-6 and a.steel
            == above[1].steel and (a.thin or a.d) >= (
                above[1].thin or above[1].d) - 1e-6) and (
                    not rules["many"] or lift.size != above[0].size or all(
                        p >= q for p, q in zip(a.count, above[1].count)))
                and (not rules["area"] or a.area >= above[1].area - 1e-9)]
        # Of the cheapest, the first that also stands in a fire, before the
        # first that is not known not to.
        some, unsure = fits or found or [None], None
        out[k] = some[0]
        for a in some[:BURNS] if lift.fire and some[0] else ():
            burnt = {c.result for c in calc_fire.column(lift, stands(
                lift, a), a.steel, lift.fire)}
            if burnt == {PASS}:
                out[k] = a
                break
            if unsure is None and FAIL not in burnt:
                unsure = out[k] = a
        above = (lift, out[k] or (above[1] if above else None))
    k = 0
    while k < len(rows) - 1:
        low, high = rows[k:k + 2]
        a, b = out[k:k + 2]
        k += 1
        both = low.member.height + high.member.height
        if not a or not b or low.size != high.size or low.concrete \
                != high.concrete or both > criteria["column"]["join"] + 1e-6:
            continue
        # With the lap into the third, no longer than what may be had.
        past = lap_at_foot(rows[k + 1], stands(rows[k + 1], out[
            k + 1]), out[k + 1].steel) if k + 1 < len(rows) and out[
                k + 1] else 0.0
        if both + past > min(criteria["stock"], criteria["column"][
                "long"] or 99) + 1e-6:
            continue
        # The lower bars, which are no fewer, go on through both.
        arm, checks = by_hand(high, criteria, replace(
            a, from_below=True, spacing=min(a.spacing, b.spacing),
            hold=max(a.hold, b.hold, key=lambda h: h[1])))
        if not any(c.result == FAIL for c in checks):
            out[k] = arm
            k += 1
    return out


# ---- the bars of the model -----------------------------------------------------------------------

def bars_in(lift: Lift, sets) -> tuple | None:
    """What the model has in the lift: the bars that go by the middle of it,
    their steel, the stirrups and what comes up at its foot; None without
    bars."""
    from core.rebar_check import (_is_main, _is_stirrup, _is_tie, _lines,
                                  _places, shapes_in)
    m = lift.member
    main = [s for s in sets if _is_main(s)]
    lines = _lines(m, main, axis=2)
    middle = [b for b in lines if b.start < m.height / 2 < b.end]
    if not middle:
        return None
    rows = np.array([(g[0].v, g[0].z, code.area(max(b.diameter for b in g)))
                     for g in _places(middle)])
    hoops = [s for s in sets if _is_stirrup(s)]
    if hoops:
        at = sorted({round(float(m.local(b.points)[:, 2].mean()), 3)
                     for s in hoops for b in s.bars})
        apart = max((b - a for a, b in zip(at, at[1:])), default=m.height)
        level = max(shapes_in(m, [s for s in sets if _is_stirrup(s) or _is_tie(
            s)]).values(), key=len)
        hoop = (hoops[0].grade, min(s.diameter for s in hoops), apart,
                (2, 2) if m.round else legs_of(level))
    else:
        hoop = ("CA-60", .005, 0.0, (0, 0))
    foot = [b for b in lines if b.start < -.05]
    return rows, main[0].grade, hoop, sum(
        g[0].diameter ** 2 * math.pi / 4 for g in _places(foot)) or None
