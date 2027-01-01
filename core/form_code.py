# SPDX-License-Identifier: GPL-3.0-or-later
"""Kinds of slab and of foundation as they are made here: the sizes each one
starts with, what NBR 6118, NBR 6122 and NBR 14859 say of them, and how they
go to the engine. Sizes that hang on a maker (forms, cores, decks) are only a
start: what they carry is in the maker's tables and is not checked here."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from core.bim_link import BimCommand
from core.calc_checks import UNVERIFIED, Check, compared
from core.history import CommandRejected
from core.i18n import tr

CM = .01
#: Hollow clay blocks 30 cm wide and 20 long, by their height in cm: the
#: kilograms of each (Faulim, 1998, in P. S. Bastos, "Lajes de Concreto",
#: Table 20).
CLAY = {7: 2.3, 10: 3.0, 12: 3.8, 16: 4.8, 20: 5.2}
#: Expanded polystyrene and hollow blocks of concrete, kN/m³ (NBR 6120:2019,
#: Tables 7 and 1).
FOAM, HOLLOW = .3, 14.0
#: What goes between the joists, by how the sizes tell it; ``mould`` is taken
#: away and leaves nothing.
FILLERS = {"clay": "Clay block", "foam": "Expanded polystyrene",
           "concrete": "Concrete block", "mould": "Mould, taken away"}


def clay_weight(height: float) -> float:
    """kN per cubic metre of the room a clay block takes, by the nearest
    height the table has."""
    h = min(CLAY, key=lambda k: abs(k * CM - height))
    return round(CLAY[h] * 9.81e-3 / (h * CM * .30 * .20), 2)


@dataclass(frozen=True)
class SlabSort:
    name: str
    about: str
    #: The engine's kind, "" for a solid slab.
    engine: str
    sizes: dict = field(default_factory=dict)
    #: The sizes that are changed by hand, in their order.
    fields: tuple = ()
    #: Whether its sizes are a maker's.
    maker: bool = False


_RIBS = ("fill", "topping", "spacing", "rib")
_FOOT = {"foot_width": .13, "foot_height": .03}
_CAST = {"foot_width": 0.0, "foot_height": 0.0}
_MADE = (*_RIBS, "block", "cross_spacing", "cross_rib", "foot_width",
         "foot_height", "web_width", "web_height", "bearing")

SLABS = {
    "solid": SlabSort("Solid Slab", "Concrete all through.", "",
                      {"thickness": .12}, ("thickness",)),
    "clay": SlabSort(
        "Lattice Joists, Clay Blocks", "Precast joists with a lattice "
        "girder, hollow clay blocks between them and a topping; a stiffener "
        "every 2 m.", "joists",
        {"fill": .12, "topping": .04, "spacing": .42, "rib": .12,
         "cross_spacing": 2.0, "cross_rib": .10, "bearing": .05, **_FOOT,
         "block": .20, "sort": "clay"},
        (*_RIBS, "block", "cross_spacing", "cross_rib", "foot_width",
         "foot_height", "bearing")),
    "foam": SlabSort(
        "Lattice Joists, Foam", "The same joists with blocks of expanded "
        "polystyrene, cut to any length.", "joists",
        {"fill": .12, "topping": .04, "spacing": .50, "rib": .12,
         "cross_spacing": 2.0, "cross_rib": .10, "bearing": .05, **_FOOT,
         "block": 0.0, "sort": "foam"},
        (*_RIBS, "block", "cross_spacing", "cross_rib", "foot_width",
         "foot_height", "bearing")),
    "reinforced": SlabSort(
        "Reinforced Joists, Clay Blocks", "Precast joists of reinforced "
        "concrete, with no girder: their web comes made on the foot.",
        "joists",
        {"fill": .12, "topping": .04, "spacing": .42, "rib": .09,
         "cross_spacing": 2.0, "cross_rib": .10, "bearing": .05, **_FOOT,
         "web_width": .05, "web_height": .06, "block": .20, "sort": "clay"},
        _MADE, True),
    "prestressed": SlabSort(
        "Prestressed Joists, Clay Blocks", "The same with prestressed "
        "joists, for longer spans and fewer props.", "joists",
        {"fill": .16, "topping": .04, "spacing": .45, "rib": .09,
         "cross_spacing": 2.0, "cross_rib": .10, "bearing": .05, **_FOOT,
         "web_width": .06, "web_height": .08, "block": .20, "sort": "clay"},
        _MADE, True),
    "cast": SlabSort(
        "Ribs One Way, Cast in Place", "Ribs cast one way with the topping, "
        "over a form, with foam that stays between them.", "joists",
        {"fill": .16, "topping": .05, "spacing": .50, "rib": .10,
         "cross_spacing": 2.0, "cross_rib": .10, **_CAST, "block": 0.0,
         "sort": "foam"},
        (*_RIBS, "cross_spacing", "cross_rib")),
    "foam_both": SlabSort(
        "Lattice Joists Both Ways", "Joists one way and ribs cast the other "
        "way, foam between them.", "joists",
        {"fill": .16, "topping": .05, "spacing": .50, "rib": .12,
         "cross_spacing": .50, "cross_rib": .12, "both": True,
         "bearing": .05, **_FOOT, "block": 0.0, "sort": "foam"},
        (*_RIBS, "cross_spacing", "cross_rib", "foot_width", "foot_height",
         "bearing")),
    "waffle": SlabSort(
        "Waffle, Plastic Forms", "Ribs both ways cast on forms that are "
        "taken away, solid round the columns.", "waffle",
        {"fill": .20, "topping": .05, "spacing": .80, "rib": .125,
         "rib_top": .17, "cross_spacing": .80, "cross_rib": .125,
         "both": True, "solid_column": .60, "solid_edge": 0.0, **_CAST},
        (*_RIBS, "rib_top", "cross_spacing", "cross_rib", "solid_column",
         "solid_edge"), True),
    "box": SlabSort(
        "Waffle, Boxes Left in", "Ribs both ways with boxes or foam that "
        "stay in the slab.", "joists",
        {"fill": .20, "topping": .05, "spacing": .60, "rib": .10,
         "cross_spacing": .60, "cross_rib": .10, "both": True,
         "solid_column": .60, "solid_edge": 0.0, **_CAST, "block": 0.0,
         "sort": "foam"},
        (*_RIBS, "cross_spacing", "cross_rib", "solid_column",
         "solid_edge")),
    "panels": SlabSort(
        "Precast Panels", "Panels with lattice girders side by side, foam "
        "over them when there is a filler, and a topping.", "panels",
        {"base": .04, "fill": .08, "topping": .04, "spacing": .40,
         "rib": .10, "module": 1.25, "bearing": .05, **_CAST, "block": 0.0,
         "sort": "foam"},
        ("base", *_RIBS, "module", "bearing"), True),
    "hollow": SlabSort(
        "Hollow Core Panels", "Prestressed panels with round cores under a "
        "topping.", "hollow_core",
        {"base": .025, "fill": .15, "topping": .05, "spacing": .19,
         "rib": .035, "module": 1.25, "bearing": .08, **_CAST},
        ("base", *_RIBS, "module", "bearing"), True),
    "deck": SlabSort(
        "Steel Deck", "A corrugated steel sheet that is the form and part "
        "of the steel, under the concrete.", "steel_deck",
        {"fill": .075, "topping": .065, "spacing": .274, "rib": .119,
         "rib_top": .155, "sheet": .0008, **_CAST},
        (*_RIBS, "rib_top", "sheet"), True)}

#: What each size is called, in English.
WORDS = {
    "thickness": "Thickness", "base": "Panel or lower flange",
    "fill": "Height of the filler", "topping": "Topping",
    "spacing": "Axis to axis of the ribs", "rib": "Width of the ribs",
    "rib_top": "Width of the ribs at the topping",
    "block": "Length of a block", "cross_spacing": "Cross ribs, axis to axis",
    "cross_rib": "Width of the cross ribs", "foot_width": "Joist foot, width",
    "foot_height": "Joist foot, height", "web_width": "Joist web, width",
    "web_height": "Joist web, height", "bearing": "Bearing on the support",
    "solid_column": "Solid round the columns",
    "solid_edge": "Solid along the supports", "module": "Width of a panel",
    "sheet": "Steel sheet"}


def sizes_of(sort: str, own: dict | None = None) -> dict:
    """The sizes of a kind with those changed by hand."""
    return {**SLABS[sort].sizes, **(own or {})}


def depth(sizes: dict) -> float:
    return sizes.get("thickness") or sum(
        sizes.get(k) or 0.0 for k in ("base", "fill", "topping"))


def slab_checks(sort: str, sizes: dict) -> list[Check]:
    """A kind's sizes against NBR 6118, 13.2.4, and NBR 14859-1."""
    s, what = _laid(sizes), SLABS[sort]
    if not what.engine:
        return []                    # with its use: 13.2.4.1, in the check
    out = []
    room = s["spacing"] - (s.get("rib_top") or s["rib"])
    if what.engine in ("joists", "waffle"):
        out.append(compared("Topping over the ribs", "NBR 6118, 13.2.4.2",
                            s["topping"], max(.04, room / 15)))
        out.append(compared("Width of the ribs", "NBR 6118, 13.2.4.2", s["rib"], .05))
        if s["spacing"] > 1.10 + 1e-9:
            out.append(Check("Axis to axis of the ribs", "NBR 6118, 13.2.4.2",
                             UNVERIFIED, s["spacing"], 1.10, False,
                             note=tr("the topping is designed as a solid slab "
                                     "on a grid of beams")))
        elif s["spacing"] > .65 + 1e-9:
            # As in a slab up to 90 cm with ribs over 12 cm in the mean.
            mean = (s["rib"] + (s.get("rib_top") or s["rib"])) / 2
            alike = s["spacing"] < .90 + 1e-9 and mean > .12
            out.append(Check("Axis to axis of the ribs", "NBR 6118, 13.2.4.2",
                             UNVERIFIED, s["spacing"], .65, False,
                             note=tr("the bending of the topping is to be "
                                     "checked") if alike else tr(
                                         "the bending of the topping and the "
                                         "shear of the ribs, as beams, are "
                                         "to be checked")))
    if what.engine == "joists" and s.get("foot_width") and (
            not s.get("web_height")):
        out.append(compared("Joist foot, width", "NBR 14859-1",
                            s["foot_width"], .13))
        out.append(compared("Joist foot, height", "NBR 14859-1",
                            s["foot_height"], .03))
    if s.get("web_height"):
        # Tables 1 and 2: a reinforced joist and a prestressed one.
        wide, high = (.10, .09) if sort == "prestressed" else (.08, .08)
        out += [compared("Joist foot, width", "NBR 14859-1, 4.1",
                         s["foot_width"], wide),
                compared("Joist, height", "NBR 14859-1, 4.1",
                         s["foot_height"] + s["web_height"], high),
                compared("Joist foot, height", "NBR 14859-1, 4.1",
                         s["foot_height"], .03),
                compared("Joist foot, past the web", "NBR 14859-1, 4.1",
                         (s["foot_width"] - s["web_width"]) / 2, .015)]
    if sort == "panels":
        # Table 5, and Table 4 up to 40 cm wide.
        out.append(compared("Panel or lower flange", "NBR 14859-1, 4.1",
                            s["base"], .04 if s["module"] > .40 else .03))
    return out


def slab_notes(sort: str, sizes: dict) -> list[str]:
    """What is to be known of it, and is no size against a limit."""
    out = []
    if SLABS[sort].engine in ("joists", "waffle") and sizes["rib"] < .08:
        out.append(tr("Ribs under 8 cm take no compression bars (13.2.4.2)."))
    if SLABS[sort].maker:
        out.append(tr("These sizes are only a start: put those of your maker, "
                      "whose tables say what the slab carries."))
    return out


class NoSort(CommandRejected):
    """Why something cannot be made of what is selected."""


def _laid(sizes: dict) -> dict:
    """The sizes as the slab has them: with twin joists its ribs are as much
    wider, and farther apart, as the other joist's foot."""
    if not sizes.get("twin"):
        return sizes
    more = sizes["foot_width"]
    return {**sizes, "rib": round(sizes["rib"] + more, 5),
            "spacing": round(sizes["spacing"] + more, 5)}


def _system(sort: str, sizes: dict) -> dict:
    """The sizes as the engine takes them."""
    s = {k: v for k, v in _laid(sizes).items() if k not in ("block", "sort")}
    sort_ = sizes.get("sort")
    if sort_ and sort_ != "mould" and s.get("fill"):
        s["filler"] = {
            "material": tr(FILLERS[sort_]),
            "length": sizes.get("block") or 0.0,
            "weight": clay_weight(s["fill"]) if sort_ == "clay" else
            HOLLOW if sort_ == "concrete" else FOAM}
    if sizes.get("lattice"):
        s["lattice"] = sizes["lattice"]
    return s


def slab_type(link, sort: str, sizes: dict) -> int:
    """The engine's type of a kind of slab, made when missing; in a
    command."""
    what = SLABS[sort]
    if what.engine:
        return link.run("slab_type_create", kind=what.engine,
                        sizes=_system(sort, sizes),
                        name=slab_name(sort, sizes))["type"]
    name = slab_name(sort, sizes)
    known = next((t["id"] for t in link.types("floor")
                  if t["name"] == name), None)
    if known is not None:
        return known
    like = min(t["id"] for t in link.types("floor"))
    layers = link.query("type_get", type=like)["params"]["layers"]
    core = next((x for x in layers if x["function"] == "Structure"),
                layers[-1])
    made = link.run("type_duplicate", type=like, name=name)["id"]
    link.run("type_set", type=made, params={"system": None, "layers": [{
        **core, "function": "Structure", "thickness": sizes["thickness"]}]})
    return made


def slab_name(sort: str, sizes: dict) -> str:
    """``Laje treliçada, lajota 16 (12+4)``."""
    def cm(v: float) -> str:
        return f"{v / CM:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    parts = [cm(sizes[k]) for k in ("base", "fill", "topping")
             if sizes.get(k)]
    whole = cm(depth(sizes))
    twin = f", {tr('twin joists')}" if sizes.get("twin") else ""
    kind = sizes.get("sort")
    if kind and kind != SLABS[sort].sizes.get("sort"):
        twin += f", {tr(FILLERS[kind]).lower()}"
    return f"{tr(SLABS[sort].name)} {whole}" + (
        f" ({'+'.join(parts)})" if len(parts) > 1 else "") + twin


def use_slab(sort: str, sizes: dict, ids=()) -> BimCommand:
    """The next slabs of that kind, and those of ``ids``."""
    def work(link, _scene):
        kind = slab_type(link, sort, sizes)
        link.next["floor"] = kind
        if ids:
            link.run("elements_set_type", type=kind, ids=list(ids))
        return kind
    return BimCommand(work)


#: The sides of a slab, by where they look in plan.
SIDES = {"left": -1 + 0j, "right": 1 + 0j, "down": -1j, "up": 1j}


def eave(outline, out: float, sides=tuple(SIDES)) -> list[list[float]]:
    """The ``outline`` with the edges that look to one of ``sides`` moved
    ``out`` metres outwards: a slab that goes on past its beams."""
    ring = [complex(*p) for p in outline]
    n = len(ring)
    turn = sum((a.conjugate() * b).imag for a, b in zip(
        ring, ring[1:] + ring[:1]))
    moved = []
    for i, a in enumerate(ring):
        along = ring[(i + 1) % n] - a
        look = along / abs(along) * (-1j if turn > 0 else 1j)
        # Of a slanted edge, the side it looks to most.
        best = max(SIDES, key=lambda k: (look.conjugate() * SIDES[k]).real)
        moved.append((a + look * (out if best in sides else 0.0), along))
    new = []
    for i in range(n):
        (p, u), (q, v) = moved[i - 1], moved[i]
        cross = (u.conjugate() * v).imag
        if abs(cross) < 1e-9 * abs(u) * abs(v):
            new.append(q)            # one goes on in the line of the other
            continue
        t = ((q - p).conjugate() * v).imag / cross
        new.append(p + u * t)
    return [[p.real, p.imag] for p in new]


def make_eave(ids, out: float, sides=tuple(SIDES)) -> BimCommand:
    """The slabs ``ids`` with a free edge ``out`` metres past the present
    one, on those sides."""
    def work(link, _scene):
        for i in ids:
            now = link.query("element_get", id=i)["params"]
            ring = eave(now["boundary"], out, sides)
            # A slope is measured from the first corner, which may have moved.
            sx, sy = now.get("slope") or (0.0, 0.0)
            (x0, y0), (x1, y1) = now["boundary"][0], ring[0]
            link.run("element_set", id=i, params={
                "boundary": ring, "height_offset": now["height_offset"]
                + sx * (x1 - x0) + sy * (y1 - y0)})
        return [link.id_of(i) for i in ids]
    return BimCommand(work)


# ---- foundations -----------------------------------------------------------------

@dataclass(frozen=True)
class FootSort:
    name: str
    about: str
    sizes: dict
    fields: tuple
    #: Columns it is made for, selected: how few; 0 for the next ones placed.
    columns: int = 0


_PAST = {"left": .025, "right": .30, "down": .45, "up": .45}

FOOTINGS = {
    "pad": FootSort("Pad Footing", "A flat pad under one column.",
                    {"width": 1.2, "length": 1.2, "thickness": .40},
                    ("width", "length", "thickness")),
    "pyramid": FootSort(
        "Pyramid Footing", "Straight sides up to the edge, then the top "
        "slopes to a flat round the column.",
        {"width": 1.6, "length": 1.6, "thickness": .50, "edge": .20,
         "top_width": .40, "top_length": .40},
        ("width", "length", "thickness", "edge", "top_width", "top_length")),
    "strip": FootSort(
        "Continuous Footing", "A pad along a wall or a line of columns.",
        {"width": .60, "thickness": .30}, ("width", "thickness")),
    "grade": FootSort(
        "Grade Beam", "A beam along the ground: it ties the columns and "
        "carries the walls.", {"width": .20, "thickness": .40},
        ("width", "thickness")),
    "raft": FootSort(
        "Foundation Slab", "One slab under the whole building.",
        {"thickness": .30}, ("thickness",)),
    "eccentric": FootSort(
        "Eccentric Footing", "A flat pad that goes its own way past each "
        "face of the column: at the boundary of the lot, beside another "
        "building or in a corner.", _PAST | {"thickness": .60},
        ("left", "right", "down", "up", "thickness"), 1),
    "eccentric_pyramid": FootSort(
        "Eccentric Pyramid Footing", "The same with a top that slopes up to "
        "a flat round the column.", _PAST | {
            "thickness": .40, "edge": .25, "lip": .03},
        ("left", "right", "down", "up", "thickness", "edge", "lip"), 1),
    "combined": FootSort(
        "Combined Footing", "One pad under two or more columns, past their "
        "faces by the margin.", {"margin": .50, "thickness": .50},
        ("margin", "thickness"), 2),
    "combined_beam": FootSort(
        "Combined Footing with a Beam", "The same with a stiffening beam "
        "over it, along the columns.",
        {"margin": .50, "thickness": .40, "beam_width": .40,
         "beam_rise": .50},
        ("margin", "thickness", "beam_width", "beam_rise"), 2),
    "trapezoid": FootSort(
        "Combined Footing, Trapezoid", "One pad under two or more columns, "
        "wider at the one that carries more.",
        {"width": 1.2, "end_width": 2.0, "margin": .50, "thickness": .60},
        ("width", "end_width", "margin", "thickness"), 2),
    "strap": FootSort(
        "Footing at the Boundary", "A pad that starts at the boundary of the "
        "lot and the strap beam that ties it to an inner column. Select the "
        "two columns and see below which is at the boundary.",
        {"width": 1.0, "length": 2.0, "thickness": .60, "gap": .025,
         "beam_width": .30, "beam_height": .60, "beam_end": .60},
        ("width", "length", "thickness", "gap", "beam_width", "beam_height",
         "beam_end"), 2),
    "corner": FootSort(
        "Footing at a Corner", "A pad that starts at the two boundaries that "
        "meet and a strap beam to an inner column along each. Select the "
        "column in the corner and the two inner ones.",
        {"width": 1.4, "length": 1.4, "thickness": .60, "gap": .025,
         "beam_width": .30, "beam_height": .60, "beam_end": .60},
        ("width", "length", "thickness", "gap", "beam_width", "beam_height",
         "beam_end"), 3),
    "caisson": FootSort(
        "Caisson", "A wide shaft dug down to firm ground, with a widened "
        "base or without.",
        {"diameter": .80, "bell": 1.60, "bell_foot": .20,
         "bell_height": .90},
        ("diameter", "bell", "bell_foot", "bell_height")),
    "cap": FootSort(
        "Pile Cap", "A cap over piles, by how many they are.",
        {"diameter": .30, "spacing": .90, "edge_distance": .45,
         "thickness": .80, "pile_length": 12.0, "embedment": .10},
        ("diameter", "spacing", "edge_distance", "thickness",
         "pile_length", "embedment"))}

#: The layouts of the piles of a cap.
LAYOUTS = (("single", "1 pile"), ("pair", "2 piles"),
           ("triangle", "3 piles"), ("square", "4 piles"),
           ("quincunx", "5 piles, one in the middle"),
           ("pentagon", "5 piles in a pentagon"),
           ("hexagon", "6 piles in a hexagon"),
           ("pentagon_center", "6 piles, one in the middle"),
           ("hexagon_center", "7 piles, one in the middle"),
           ("line", "Piles in a line"), ("grid", "Piles in rows"))
#: How near two piles are, of their spacing: in a pentagon, that in the middle.
NEAREST = {"pentagon_center": .5 / math.sin(math.pi / 5)}
#: How piles are made, by the engine's name.
PILES = (("bored", "Bored"), ("cfa", "Continuous flight auger"),
         ("precast", "Precast, driven"), ("steel", "Steel, driven"),
         ("micro", "Micropile"))

FOOT_WORDS = {
    "width": "Width", "length": "Length", "thickness": "Height",
    "edge": "Height of the straight sides", "top_width": "Flat on top, width",
    "top_length": "Flat on top, length", "margin": "Past the columns",
    "end_width": "Width at the other end", "left": "Past the column, left",
    "right": "Past the column, right", "down": "Past the column, down",
    "up": "Past the column, up", "lip": "Flat on top, past the column",
    "beam_width": "Width of the beam", "beam_rise": "Beam over the slab",
    "beam_height": "Height of the beam", "beam_end": "Height at its other "
    "end", "gap": "Boundary to the column", "diameter": "Diameter",
    "bell": "Diameter of the base", "bell_foot": "Straight foot of the base",
    "bell_height": "Height of the base", "spacing": "Pile to pile",
    "edge_distance": "Pile to the edge", "pile_length": "Length of the piles",
    "embedment": "Piles into the cap"}
#: The side across it.
_OTHER = {"left": "down", "right": "up", "down": "left", "up": "right"}
#: Of the boundary footing the pad's sides are along and across the beam.
OWN_WORDS = {
    "strap": {"width": "From the boundary in",
              "length": "Along the boundary"},
    "corner": {"width": "From the boundary in",
               "length": "From the other boundary in"},
    "trapezoid": {"width": "Width at the first column"}}


def _slope(rise: float, run: float) -> float:
    return math.degrees(math.atan2(rise, run)) if run > 1e-6 else 0.0


def _foot_sides(sort: str, s: dict, column) -> tuple[float, float] | None:
    """How large a footing is in plan; an eccentric one, only over a known
    ``column``."""
    if sort in ("pad", "pyramid", "strap", "corner"):
        return s["width"], s["length"]
    if sort == "trapezoid":
        return min(s["width"], s["end_width"]), math.inf
    if sort in ("eccentric", "eccentric_pyramid") and column:
        return (s["left"] + column[0] + s["right"],
                s["down"] + column[1] + s["up"])
    return None


def foot_checks(sort: str, s: dict, pile: str = "bored", layout: str = "pair",
                column: tuple | None = None,
                across: float | None = None) -> list[Check]:
    """A kind's sizes against NBR 6122:2022 and what P. S. Bastos asks of
    footings, caissons and caps ("Sapatas", "Blocos de Fundação");
    ``column``: the sides in plan of the one it goes under; ``across``: its
    side across the strap beam."""
    out = []
    sides = _foot_sides(sort, s, column)
    if sides:
        out.append(compared("Least side of a footing", "NBR 6122, 7.7.1",
                            min(sides), .60))
    if sort in ("eccentric", "eccentric_pyramid") and column:
        for near, far, k in (("left", "right", 0), ("down", "up", 1)):
            if min(s[near], s[far]) < .05:
                out.append(compared(
                    "From the boundary in", "Bastos, Sapatas, 1.11", sides[k],
                    1.5 * column[k], least=False))
                if min(s[_OTHER[near]], s[_OTHER[far]]) >= .05:
                    out.append(compared(
                        "Along the boundary", "Bastos, Sapatas, 1.11",
                        sides[1 - k], 2 * sides[k], least=False))
    if "edge" in s:
        runs = [(s[a] - s[b]) / 2 for a, b in (
            ("width", "top_width"), ("length", "top_length"))
                ] if sort == "pyramid" else [
                    s[k] - s["lip"] for k in ("left", "right", "down", "up")]
        steep = max(_slope(s["thickness"] - s["edge"], r) for r in runs)
        out += [compared("Height of the straight sides", "Bastos, Sapatas, "
                         "1.6", s["edge"], max(.15, s["thickness"] / 3)),
                compared("Slope of the top, degrees", "Bastos, Sapatas, 1.6",
                         steep, 30.0, least=False, unit="", slack=.05)]
    if sort in ("strap", "corner"):
        out.append(compared("Height of the beam", "Bastos, Sapatas, 1.10.3",
                            s["beam_height"], s["thickness"]))
        if across:
            out.append(compared("Width of the beam", "Bastos, Sapatas, 1.10.3",
                                s["beam_width"], across + .05))
    if sort == "caisson":
        out.append(compared("Shaft a person goes down", "Bastos, Blocos, "
                            "16.1", s["diameter"], .70))
    if sort == "caisson" and s["bell"] > s["diameter"]:
        lean = math.degrees(math.atan2(
            s["bell_height"] - s["bell_foot"],
            (s["bell"] - s["diameter"]) / 2))
        out += [compared("Height of the base", "NBR 6122, 8.2.3.6.1",
                         s["bell_height"], 1.80, least=False),
                compared("Straight foot of the base", "NBR 6122, 8.2.3.6.1",
                         s["bell_foot"], .20),
                compared("Slope of the base, degrees", "NBR 6122, 8.2.3.6.1",
                         lean, 60.0, unit="", slack=.05)]
    if sort == "cap":
        times = 2.5 if pile == "precast" else 3.0
        out.append(compared("Pile to pile", "Bastos, Blocos, 14.1",
                            s["spacing"] * NEAREST.get(layout, 1.0),
                            times * s["diameter"]))
    return out


def foot_notes(sort: str) -> list[str]:
    """What is to be known of it, and is no size against a limit."""
    if sort in ("eccentric", "eccentric_pyramid"):
        return [tr("With no strap beam the footing itself bends under the "
                   "column: from the boundary in, keep it within 1.5 times "
                   "the column (Bastos, Sapatas, 1.11)."),
                tr("At the boundary a footing goes down 1.5 m at least, but "
                   "on rock and in small works (NBR 6122, 7.7.2).")]
    if sort in ("strap", "corner"):
        return [tr("At the boundary a footing goes down 1.5 m at least, but "
                   "on rock and in small works (NBR 6122, 7.7.2)."),
                tr("Its sizes come with the loads and the soil: these are "
                   "only a start.")]
    if sort in ("combined", "combined_beam", "trapezoid"):
        return [tr("The footing is centered on the columns; with loads that "
                   "are not alike it moves with the calculation.")]
    return [tr("Its sizes come with the loads and the soil: these are only a "
               "start.")]


def _corner(link, columns) -> list[int]:
    """The three columns, that in the corner first: from it the other two are
    seen the squarest."""
    at = {c: link.query("element_get", id=c)["params"]["position"]
          for c in columns}

    def lean(c: int) -> float:
        a, b = (complex(*at[o]) - complex(*at[c]) for o in columns if o != c)
        return abs((a.conjugate() * b).real) / (abs(a) * abs(b) or 1.0)
    first = min(columns, key=lean)
    return [first, *(c for c in columns if c != first)]


def ends(link, columns) -> tuple[int, int]:
    """The two columns farthest apart, as the engine takes them: the line of
    a footing under several goes from the first to the second."""
    at = {c: complex(*link.query("element_get", id=c)["params"]["position"])
          for c in columns}
    pairs = [(a, b) for i, a in enumerate(columns) for b in columns[i + 1:]]
    return max(pairs, key=lambda p: round(abs(at[p[0]] - at[p[1]]), 6))


def across_beam(link, sort: str, columns) -> float | None:
    """The side of the column at the boundary, or in the corner, across its
    strap beams, the larger of two; None when they are not chosen yet."""
    if sort not in OWN_WORDS or len(columns) != FOOTINGS[sort].columns or (
            sort == "trapezoid"):
        return None
    first, *inner = columns if sort == "strap" else _corner(link, columns)
    sides = column_sides(link, first)
    at = {c: complex(*link.query("element_get", id=c)["params"]["position"])
          for c in columns}
    if sides is None:
        return None
    along = [at[c] - at[first] for c in inner]
    return max(sides[1] if abs(d.real) > abs(d.imag) else sides[0]
               for d in along)


def column_sides(link, column: int) -> tuple[float, float] | None:
    """The sides in plan of the room a column takes, None when it is not
    shown."""
    shown = link.shown.get(link.id_of(column))
    if shown is None:
        return None
    at = [p for f in shown.group.mesh.faces for t in f.triangulate()
          for p in t]
    if not at:
        return None
    return (max(p.x() for p in at) - min(p.x() for p in at),
            max(p.y() for p in at) - min(p.y() for p in at))

#: What the engine calls the kinds that are drawn along a line or an outline.
DRAWN = {"strip": "Strip", "grade": "Strip", "raft": "Slab"}


def _drawn_type(link, sort: str, s: dict) -> int:
    """The type of a strip, a grade beam or a raft of those sizes."""
    what = FOOTINGS[sort]
    name = f"{tr(what.name)} " + " x ".join(
        _cm(s[k]) for k in what.fields) + " cm"
    known = [t for t in link.types("foundation")
             if t.get("sort") == DRAWN[sort]]
    same = next((t["id"] for t in known if t["name"] == name), None)
    if same is not None:
        return same
    made = link.run("type_duplicate", type=min(t["id"] for t in known),
                    name=name)["id"]
    link.run("type_set", type=made, params={k: s[k] for k in what.fields})
    return made


def make_footing(sort: str, s: dict, columns=(), *, layout: str = "pair",
                 pile: str = "bored", count=(3, 2), walls=(),
                 ids=()) -> BimCommand:
    """The footing under the selected ``columns``, or the type of the next
    ones placed (and of those of ``ids``); ``count`` of the piles in a line,
    or along and across rows; a strip, under the ``walls`` when given."""
    what = FOOTINGS[sort]
    exact = {"strap": "Select the column at the boundary and the inner one",
             "corner": "Select the column in the corner and the two inner "
                       "ones"}
    if len(columns) < what.columns or (
            sort in exact and len(columns) != what.columns):
        raise NoSort(tr(exact[sort]) if sort in exact else tr(
            "Select the columns first") if what.columns == 1 else tr(
                "Select {n} columns or more first", n=what.columns))

    def work(link, _scene):
        if sort in ("eccentric", "eccentric_pyramid"):
            top = {k: s[k] for k in ("edge", "lip")} if "edge" in s else {}
            made = link.run("eccentric_footing_create", columns=list(columns),
                            past=[s[k] for k in ("left", "right", "down",
                                                 "up")],
                            thickness=s["thickness"], **top)
            return [link.id_of(i) for i in made["created"]]
        if sort == "trapezoid":
            made = link.run("combined_footing_create", columns=list(columns),
                            **{k: s[k] for k in what.fields})
            return [link.id_of(made["id"])]
        if sort in ("combined", "combined_beam"):
            beam = {"beam": [s["beam_width"], s["beam_rise"]]} if (
                sort == "combined_beam") else {}
            made = link.run("combined_footing_create", columns=list(columns),
                            margin=s["margin"], thickness=s["thickness"],
                            **beam)
            return [link.id_of(made["id"])]
        if sort in ("strap", "corner"):
            first, to, *also = columns if sort == "strap" else _corner(
                link, columns)
            made = link.run("strap_footing_create", column=first, to=to,
                            **({"also": also[0]} if also else {}),
                            **{k: s[k] for k in what.fields})
            return [link.id_of(i) for i in (
                made["pad"], *made["beams"], *made["inners"])]
        if sort == "caisson":
            bell = {k: s[k] for k in ("bell", "bell_foot", "bell_height")
                    } if s["bell"] > s["diameter"] else {}
            kind = _named_type(
                link, "pile", foot_name(sort, s), "pile_type_create",
                kind="caisson", diameter=s["diameter"], **bell)
            key = "pile"
        elif sort == "cap":
            own = _named_type(
                link, "pile", f"{tr(dict(PILES)[pile])} "
                f"Ø{_cm(s['diameter'])}", "pile_type_create", kind=pile,
                diameter=s["diameter"])
            kind = _named_type(
                link, "foundation", foot_name(sort, s, layout, count, pile),
                "pile_cap_type_create", layout=layout, pile_type=own,
                **({"count": count[0]} if layout == "line" else {
                    "count": count[0], "rows": count[1]
                } if layout == "grid" else {}),
                **{k: s[k] for k in ("spacing", "edge_distance", "thickness",
                                     "pile_length", "embedment")})
            key = "foundation:PileCap"
        elif sort in DRAWN:
            kind = _drawn_type(link, sort, s)
            key = f"foundation:{DRAWN[sort]}"
            if walls:
                made = link.run("strip_footings_under_walls",
                                walls=list(walls), type=kind)
                return [link.id_of(i) for i in made["created"]]
        else:
            kind = link.run("footing_type_create",
                            **{k: s[k] for k in what.fields})["type"]
            key = "foundation:Pad"
        if sort == "cap" and len(columns) > 1:
            return [link.id_of(link.run(
                "shared_pile_cap_create", columns=list(columns),
                type=kind)["id"])]
        link.next[key] = kind
        if ids:
            link.run("elements_set_type", type=kind, ids=list(ids))
        return []
    return BimCommand(work)


def _cm(v: float) -> str:
    return f"{v / CM:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _named_type(link, category: str, name: str, command: str, **args) -> int:
    """The type of that name, which says all its sizes, made when missing."""
    known = next((t["id"] for t in link.types(category)
                  if t["name"] == name), None)
    return known if known is not None else link.run(
        command, name=name, **args)["id"]


def foot_name(sort: str, s: dict, layout: str = "", count=(3, 2),
              pile: str = "bored") -> str:
    cm = _cm
    if sort == "caisson":
        base = f", {tr('base')} Ø{cm(s['bell'])} x {cm(s['bell_height'])}" \
            f" ({cm(s['bell_foot'])})" if s["bell"] > s["diameter"] else ""
        return f"{tr('Caisson')} Ø{cm(s['diameter'])}{base}"
    words = tr(dict(LAYOUTS)[layout]) + {
        "line": f" ({count[0]})", "grid": f" ({count[0]}x{count[1]})"
    }.get(layout, "")
    return f"{tr('Pile Cap')} {words}, {tr(dict(PILES)[pile])} " \
        f"Ø{cm(s['diameter'])} x {cm(s['pile_length'])}, " \
        f"{cm(s['spacing'])}/{cm(s['edge_distance'])}, h " \
        f"{cm(s['thickness'])}" + ("" if abs(s["embedment"] - .10) < 1e-6
                                   else f", {tr('piles {cm} in', cm=cm(
                                       s['embedment']))}")
