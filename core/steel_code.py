# SPDX-License-Identifier: GPL-3.0-or-later
"""Steel joints as they are made here: for a member's profile the sizes of the
Gerdau manual (:mod:`core.steel_tables`), or ones worked out from its section
where the manual has none, and what NBR 8800:2024 says of where bolts, holes
and welds may be. The engine draws them; no strength is worked out here: every
joint is "not checked" until the design of the steel."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace

from core import steel_tables as tables
from core.bim_link import BimCommand
from core.calc_checks import Check, compared
from core.history import CommandRejected
from core.i18n import tr
from core.units import localized

MM = 0.001
SPEC = {"steel": "ASTM A36", "bolts": "ASTM A325N", "electrode": "E70XX"}
#: Plates as they are sold, millimetres.
PLATES = (6.3, 8.0, 9.5, 12.5, 16.0, 19.0, 22.4, 25.0, 31.5, 37.5, 50.0, 63.0,
          75.0)
#: The manual's names of the bolts of a joint.
LETTER = {16.0: "A", 19.0: "B", 22.0: "C", 25.0: "D"}


@dataclass(frozen=True)
class Kind:
    name: str
    about: str
    #: The engine's kind, and the category of the members that take it.
    engine: str
    of: str = "beam"


KINDS = {
    "base_fixed": Kind("Fixed Base", "A base plate that holds a moment, its "
                       "anchors outside the flanges.", "base_plate",
                       "column"),
    "base_hinged": Kind("Hinged Base", "A base plate with two anchors "
                        "between the flanges.", "base_plate", "column"),
    "end_flexible": Kind("Flexible End Plate", "A thin plate welded to the "
                         "beam's end and bolted to the column.",
                         "end_plate"),
    "end_rigid": Kind("Rigid End Plate", "A thick plate past the top flange, "
                      "with bolts on both sides of it.", "end_plate"),
    "end_rigid_both": Kind("Rigid End Plate, Both Ways", "The same past both "
                           "flanges, for a moment that changes sign.",
                           "end_plate"),
    "shear_tab": Kind("Shear Tab", "A plate welded to the support and bolted "
                      "to the beam's web.", "fin_plate"),
    "clip": Kind("Bolted Web Angles", "Two angles bolted to the beam's web "
                 "and to its support; the beam is notched round the flanges "
                 "of the one it meets.", "clip_angle"),
    "clip_welded": Kind("Welded Web Angles", "Two angles welded to the "
                        "beam's web in the shop and bolted to its support.",
                        "clip_angle"),
    "flange_welds": Kind("Rigid, Flanges Welded", "The flanges welded to the "
                         "column in the field, the web on a shear tab.",
                         "flange_welds"),
    "flange_plates": Kind("Rigid, Flange Plates", "Plates bolted over and "
                          "under the beam, the web on a shear tab.",
                          "flange_plates"),
    "beam_splice": Kind("Beam Splice", "Plates bolted to the flanges and the "
                        "web of two beams in line.", "beam_splice"),
    "column_splice": Kind("Column Splice", "The upper column welded on a "
                          "plate over the lower one, set by an angle.",
                          "column_splice", "column"),
    "gusset": Kind("Bracing Gusset", "A plate in the corner a brace runs "
                   "into: angles and flats bolted, tubes slotted and "
                   "welded.", "gusset"),
    "knee": Kind("Portal Corner", "The rafter's end plate on the column, "
                 "with a haunch and stiffeners.", "knee")}


@dataclass(frozen=True)
class Piece:
    """A steel column or beam: its profile and its section, metres."""

    id: int
    category: str
    profile: str
    d: float
    b: float
    tw: float = 0.0
    tf: float = 0.0
    length: float = 0.0

    @property
    def framed(self) -> bool:
        """Whether it has a web and flanges."""
        return self.tw > 0 and self.tf > 0


@dataclass(frozen=True)
class Joint:
    """A joint ready to be made: the engine's kind and sizes."""

    kind: str
    #: The standard it is of, "" when worked out from the section.
    standard: str
    params: dict = field(default_factory=dict)
    spec: dict = field(default_factory=lambda: dict(SPEC))

    def title(self) -> str:
        """Its standard; of those worked out, what tells one from another."""
        if self.standard:
            return self.standard
        if KINDS[self.kind].engine == "base_plate":
            return tr("From the section")
        n = self.params["columns" if self.kind == "gusset" else "rows"]
        return tr("From the section, {n} bolts" if self.kind == "gusset"
                  else "From the section, {n} rows of Ø{d}", n=n,
                  d=round(self.params["bolt_diameter"] / MM))


class NoJoint(CommandRejected):
    """Why a member takes none of a kind."""


# ---- what the manual has ---------------------------------------------------------

_ALIAS = {"W360x44": "W360x44,6", "W360x57,8": "W360x58"}


def designation(profile: str) -> str:
    """``W 360 x 51,0 (H)`` as the tables write it: ``W360x51``."""
    text = re.sub(r"\(H\)|\s", "", profile).replace("X", "x").replace(".", ",")
    text = re.sub(r",0$", "", text)
    return _ALIAS.get(text, text)


def height_class(piece: Piece) -> int:
    """The nominal height its joints go by: its profile's, or the highest
    the section reaches."""
    known = re.match(r"(?:W|HP)(\d+)x", designation(piece.profile))
    if known and int(known[1]) in tables.SHEAR:
        return int(known[1])
    return max((h for h in tables.SHEAR if h * MM <= piece.d * 1.03),
               default=0)


def plate(thickness: float) -> float:
    """The thinnest plate sold of at least ``thickness`` (metres)."""
    return next((t * MM for t in PLATES if t * MM >= thickness - 1e-5),
                PLATES[-1] * MM)


def _hole(bolt: float) -> float:
    return tables.HOLES.get(bolt, bolt + 2.0) * MM


def _rows(piece: Piece) -> tuple:
    """The rows of a shear joint the piece may have, the fewest first; more
    of them for what is higher than the tables go."""
    known = tables.SHEAR[height_class(piece)][0]
    if height_class(piece) != 610 or piece.d < .7:
        return known
    # The angle at least half the section high (3.1.1), 10 rows at most.
    least = math.ceil((piece.d / 2 - .08) / .075) + 1
    return tuple(n for n in range(least, least + 3) if n <= 10) or (10,)


def _framed(piece: Piece, kind: str) -> None:
    if not piece.framed:
        raise NoJoint(tr("{joint}: {profile} has no web and flanges",
                         joint=tr(KINDS[kind].name), profile=piece.profile))
    if not height_class(piece):
        raise NoJoint(tr("{joint}: {profile} is too low for it",
                         joint=tr(KINDS[kind].name), profile=piece.profile))


def _named(piece: Piece, standard: str) -> str:
    """``standard``, for the profiles the manual gives it for."""
    known = tables.of_the_manual(designation(piece.profile))
    return standard if known else ""


def _angles(piece: Piece, kind: str) -> list[Joint]:
    _, bolt, first, apart, edge, (leg, t, gauge), _ = tables.SHEAR[
        height_class(piece)]
    welded = kind == "clip_welded"
    h = height_class(piece)
    weld = .004 if h <= 200 else .005 if h <= 460 else .006     # 3.6
    name = "LCSP" if welded else "LCPP"
    return [Joint(kind, _named(piece, f"{name} {n}0-{LETTER[bolt]}"), {
        "rows": n, "columns": 2, "bolt_diameter": bolt * MM,
        "hole": _hole(bolt), "spacing": apart * MM, "edge": edge * MM,
        "first": first * MM, "thickness": t * MM, "leg": leg * MM,
        "gauge": gauge * MM, "clearance": .010, "shop_welded": welded,
        "weld": weld if welded else 0.0}) for n in _rows(piece)]


def _flexible(piece: Piece, kind: str) -> list[Joint]:
    _, bolt, first, apart, _, _, t = tables.SHEAR[height_class(piece)]
    return [Joint(kind, _named(piece, f"LCHE {n}0-{LETTER[bolt]}"), {
        "rows": n, "columns": 2, "bolt_diameter": bolt * MM,
        "hole": _hole(bolt), "spacing": apart * MM, "edge": .040,
        "first": first * MM, "thickness": t * MM, "width": .200,
        "gauge": .120, "weld": .005 if t < 8 else .006,
        "weld_flange": .005 if t < 8 else .006}) for n in _rows(piece)]


def _tab(piece: Piece, row: tuple) -> dict:
    n, bolt, t, weld = row[:4]
    small = bolt == 16.0
    first = {150: .045, 200: .070}.get(height_class(piece), .075)
    return {"rows": n, "columns": 1, "bolt_diameter": bolt * MM,
            "hole": _hole(bolt), "spacing": .060 if small else .075,
            "edge": .040, "edge_end": .025 if small else .040,
            "first": first, "standoff": .075, "clearance": .010,
            "thickness": t * MM, "weld": weld * MM}


def _tabs(piece: Piece, kind: str) -> list[Joint]:
    here = [r for r in tables.TABS if height_class(piece) in r[4]]
    return [Joint(kind, _named(piece, f"LCHS {r[0]}0-{LETTER[r[1]]}"),
                  _tab(piece, r)) for r in here]


def _rigid(piece: Piece, kind: str) -> list[Joint]:
    known = tables.rigid().get(designation(piece.profile))
    both = kind == "end_rigid_both"
    if known is None:
        # As the manual does it: bolts 40 mm off the flanges, a plate as wide
        # as the beam and 25 mm more, as thick as a bolt and a quarter.
        bolt = 19.0 if piece.d < .30 else 25.0
        pitch = 30.0 if bolt == 19.0 else 40.0
        width = math.ceil((piece.b + .025) / MM / 10) * 10
        gauge = max(min(.55 * width, width - 2 * pitch - 10),
                    piece.tw / MM + 3 * bolt)
        known = {"bolt": bolt, "pitch": pitch, "edge": (width - gauge) / 2,
                 "gauge": gauge, "outer": 0.0, "flange": 0.0,
                 "plate": plate(1.25 * bolt * MM) / MM,
                 "web": 0.0 if piece.tw > .0125 else max(
                     math.ceil(piece.tw / MM), 5.0)}
        name = ""
    else:
        name = f"LMPA {designation(piece.profile)}"
    over = 2 * known["pitch"]
    width = 2 * (known["edge"] + known["outer"]) + known["gauge"]
    return [Joint(kind, name and name + (" (±M)" if both else ""), {
        "rows": 2, "columns": 4 if known["outer"] else 2,
        "bolt_diameter": known["bolt"] * MM, "hole": _hole(known["bolt"]),
        "spacing": .075, "gauge": known["gauge"] * MM,
        "gauge_outer": known["outer"] * MM, "edge": known["edge"] * MM,
        "pitch": known["pitch"] * MM, "width": width * MM,
        "thickness": known["plate"] * MM, "extend_top": over * MM,
        "extend_bottom": (over if both else 20.0) * MM,
        "weld_flange": known["flange"] * MM,
        "penetration": known["flange"] == 0,
        "weld": known["web"] * MM, "web_penetration": known["web"] == 0,
        "stiffener": plate(piece.tf) if both or not name else 0.0})]


def _welded(piece: Piece, kind: str) -> list[Joint]:
    row = tables.WELDED[height_class(piece)]
    return [Joint(kind, _named(piece, f"LMSS {designation(piece.profile)}"),
                  {**_tab(piece, row), "penetration": True})]


def _across(piece: Piece) -> tuple[float, float, float]:
    """The bolts of a flange: their diameter, their edge and between them."""
    b = piece.b / MM
    bolt = 16.0 if b < 120 else 19.0 if b < 190 else 22.0
    edge = 30.0 if bolt == 16.0 else 40.0
    gauge = b - 2 * edge
    return bolt, edge, max(gauge, min(piece.tw / MM + 2.4 * bolt, b - 2 * 22))


def _plates(piece: Piece, kind: str) -> list[Joint]:
    bolt, edge, gauge = _across(piece)
    row = tables.WELDED[height_class(piece)]
    # One bolt for both plates: the engine's joint has a single diameter.
    row = (row[0], bolt, row[2], row[3])
    return [Joint(kind, "", {
        **_tab(piece, row), "spacing": .060 if bolt == 16.0 else .075,
        "edge": edge * MM, "gauge": gauge * MM, "penetration": True,
        "flange_thickness": plate(1.1 * piece.tf), "flange_rows": 3,
        "flange_first": (edge + 10) * MM})]


def _splice(piece: Piece, kind: str) -> list[Joint]:
    bolt, edge, gauge = _across(piece)
    apart = 60.0 if bolt == 16.0 else 75.0
    room = piece.d - 2 * piece.tf - .040
    rows = max(2, min(int((room - 2 * edge * MM) / (apart * MM)) + 1, 10))
    return [Joint(kind, "", {
        "rows": rows, "columns": 2, "bolt_diameter": bolt * MM,
        "hole": _hole(bolt), "spacing": apart * MM, "edge": edge * MM,
        "gauge": gauge * MM, "clearance": .010,
        "thickness": plate(max(.6 * piece.tw, .0063)),
        "flange_thickness": plate(1.1 * piece.tf), "flange_rows": 3})]


def _column(piece: Piece, kind: str) -> list[Joint]:
    h = min(tables.SPLICES, key=lambda h: abs(h * MM - piece.d))
    (leg, t, gauge), bolt, edge, apart, weld, thick = tables.SPLICES[h]
    if designation(piece.profile) in ("W200x86", "W200x100"):
        thick = 50.0
    same = {"rows": 1, "columns": 2, "bolt_diameter": bolt * MM,
            "hole": _hole(bolt), "spacing": apart * MM, "edge": edge * MM,
            "leg": leg * MM, "leg_thickness": t * MM, "gauge": gauge * MM,
            "penetration": True}
    return [Joint(kind, "EP 1", {**same, "thickness": .0125,
                                 "weld": weld * MM}),
            Joint(kind, "EP 2", {**same, "thickness": thick * MM,
                                 "extend_top": .020, "extend_bottom": .010})]


def _base(params: dict, bolt: float) -> dict:
    deep, over = tables.ANCHORS.get(bolt, (15 * bolt, 200.0))
    return {**params, "bolt_diameter": bolt * MM,
            "hole": tables.ANCHOR_HOLES.get(bolt, 1.6 * bolt) * MM,
            "anchor_length": deep * MM, "projection": over * MM,
            "grout": tables.GROUT * MM}


#: Of the anchors, at least (NBR 8800:2024, Table 18): from their axis to the
#: plate's edge or the column (a1), from one to the next (a2) and in the
#: concrete (h1).
_ANCHOR_ROOM = {19.0: (40.0, 80.0, 450.0), 22.0: (45.0, 90.0, 465.0),
                25.0: (50.0, 100.0, 465.0), 32.0: (65.0, 130.0, 525.0),
                38.0: (80.0, 160.0, 610.0), 44.0: (90.0, 180.0, 700.0),
                50.0: (100.0, 200.0, 850.0)}
#: The name of a base with its anchors as far apart as that table asks.
SPACED = "NBR 8800 Tab. 18"


def _ten(v: float) -> float:
    """``v`` metres up to the next 10 mm, millimetres."""
    return math.ceil(v / MM / 10 - 1e-6) * 10.0


def _spaced(piece: Piece, joint: Joint) -> Joint:
    """The base with the same anchors and plate, these no nearer to its
    edges, to the column and to one another than Table 18 lets them."""
    p = dict(joint.params)
    near, apart, _ = _ANCHOR_ROOM[round(p["bolt_diameter"] / MM, 1)]
    if p["rows"] == 1:
        # Between the flanges, one on each side of the web.
        across = max(p["gauge"] / MM, apart, _ten(piece.tw + 2 * near * MM))
        along = 0.0
    else:
        along = max(p["spacing"] / MM, _ten(piece.d + 2 * near * MM))
        across = max(p["gauge"] / MM, apart)
        p["spacing"] = along * MM
    p["gauge"] = across * MM
    lines = across * (p["columns"] - 1)
    p["length"] = max(p["length"], _ten((along + 2 * near) * MM) * MM)
    p["width"] = max(p["width"], _ten((lines + 2 * near) * MM) * MM)
    return Joint(joint.kind, SPACED, p, joint.spec)


def _fixed(piece: Piece, kind: str) -> list[Joint]:
    name = designation(piece.profile)
    known = tables.fixed().get(name)
    if known:
        joint = Joint(kind, f"PBE {name}", _base({
            "length": known["length"] * MM, "width": known["width"] * MM,
            "thickness": known["plate"] * MM, "rows": 2,
            "columns": known["lines"], "gauge": known["across"] * MM,
            "spacing": known["along"] * MM, "weld": known["web"] * MM,
            "web_penetration": known["web"] == 0, "penetration": True},
            known["bolt"]), {**SPEC, "bolts": "ASTM A36"})
        spaced = _spaced(piece, joint)
        return [joint] if spaced.params == joint.params else [joint, spaced]
    # Four anchors outside the section, by the distances of Table 18.
    bolt = 19.0 if piece.d < .20 else 25.0 if piece.d < .35 else 32.0
    near, apart, _ = _ANCHOR_ROOM[bolt]
    along = _ten(piece.d + 2 * near * MM)
    across = max(_ten(.5 * piece.b), apart)
    return [Joint(kind, "", _base({
        "length": (along + 2 * near) * MM,
        "width": max(across + 2 * near, _ten(piece.b + .050)) * MM,
        "thickness": plate(max(bolt * MM, .019)), "rows": 2, "columns": 2,
        "gauge": across * MM, "spacing": along * MM, "weld": .006,
        "weld_flange": .006}, bolt), {**SPEC, "bolts": "ASTM A36"})]


def _hinged(piece: Piece, kind: str) -> list[Joint]:
    name = designation(piece.profile)
    spec = {**SPEC, "bolts": "ASTM A36"}
    known = tables.hinged().get(name)
    if known is None:
        if not piece.framed:
            raise NoJoint(tr("{joint}: {profile} has no web and flanges",
                             joint=tr(KINDS[kind].name),
                             profile=piece.profile))
        side = [math.ceil((v + .050) / .050 - 1e-6) * 50 for v in (
            piece.d, max(piece.b, .200))]
        known = (25.0, [(side[0], side[1], 19.0 if piece.d < .4 else 25.0)])
        name = ""
    bolt, plates = known
    flange, web = tables.hinged_welds(name) if name else (0.0, 6.0)
    found = [Joint(kind, name and "PBR {0} {1:g} x {2:g} x {3:g}".format(
        name, a, b, t).replace(".", ","), _base({
            "length": a * MM, "width": b * MM, "thickness": t * MM,
            "rows": 1, "columns": 2, "gauge": .150, "spacing": .150,
            "weld": web * MM, "web_penetration": web == 0,
            "weld_flange": flange * MM, "penetration": flange == 0}, bolt),
        spec) for a, b, t in plates]
    spaced = _spaced(piece, found[0])
    return found if any(j.params == spaced.params for j in found) else [
        *found, spaced]


def _gusset(piece: Piece, kind: str) -> list[Joint]:
    small = piece.d < .070
    bolt, edge, apart = (16.0, 30.0, 60.0) if piece.d < .100 else (
        19.0, 40.0, 75.0)
    return [Joint(kind, "", {
        "rows": 1, "columns": n, "bolt_diameter": bolt * MM,
        "hole": _hole(bolt), "spacing": apart * MM, "edge": edge * MM,
        "clearance": .025, "thickness": .008 if small else .0095,
        "length": max(round(1.5 * piece.d, 2), .10), "weld": .006})
        for n in (2, 3, 4)]


def _knee(piece: Piece, kind: str) -> list[Joint]:
    joint = _rigid(piece, "end_rigid_both")[0]
    # A haunch out of the same profile, a fifth of the rafter long.
    long = max(math.ceil(piece.length / 5 / .05) * .05, 2 * piece.d)
    return [Joint(kind, "", {
        **joint.params, "stiffener": plate(piece.tf),
        "flange_thickness": piece.tf, "haunch_length": round(long, 3),
        "haunch_depth": round(piece.d - piece.tf, 3)})]


_MAKERS = {
    "base_fixed": _fixed, "base_hinged": _hinged, "end_flexible": _flexible,
    "end_rigid": _rigid, "end_rigid_both": _rigid, "shear_tab": _tabs,
    "clip": _angles, "clip_welded": _angles, "flange_welds": _welded,
    "flange_plates": _plates, "beam_splice": _splice,
    "column_splice": _column, "gusset": _gusset, "knee": _knee}


def joints(kind: str, piece: Piece) -> list[Joint]:
    """The joints of a kind for a piece, the lightest first (of a brace, the
    one with three bolts); raises :class:`NoJoint` when it takes none."""
    if kind not in ("base_fixed", "base_hinged", "gusset"):
        _framed(piece, kind)
    found = [replace(j, params={k: round(v, 5) if isinstance(v, float) else v
                                for k, v in j.params.items()})
             for j in _MAKERS[kind](piece, kind)]
    return found


def usual(kind: str, piece: Piece) -> Joint:
    """The one a piece gets when none is chosen: of a brace three bolts, of a
    column the first base whose anchors are where the code lets them."""
    found = joints(kind, piece)
    if KINDS[kind].engine == "base_plate":
        return next((j for j in found if not any(
            c.result == "fail" for c in _anchors(j.params, piece))),
            found[0])
    return found[1] if kind == "gusset" else found[0]


# ---- what NBR 8800 says of where things are --------------------------------------

#: Table 16: from a hole to an edge, at least.
_EDGES = ((12.7, 19.0), (16.0, 22.0), (19.05, 25.0), (20.0, 26.0),
          (22.3, 28.0), (24.0, 30.0), (25.4, 32.0), (27.0, 34.0),
          (30.0, 38.0), (32.0, 41.0))


def least_edge(bolt: float) -> float:
    d = bolt / MM
    return next((e for most, e in _EDGES if d <= most + .05), 1.25 * d) * MM


def least_fillet(thickness: float) -> float:
    """Table 11, by the thinner of the two plates."""
    t = thickness / MM
    return (3 if t <= 6.35 else 5 if t <= 12.7 else 6 if t <= 19.05
            else 8) * MM


def _anchors(params: dict, piece: Piece) -> list[Check]:
    """The anchors of a base against Table 18; nothing of a diameter that it
    has not."""
    room = _ANCHOR_ROOM.get(round(params["bolt_diameter"] / MM, 1))
    if room is None:
        return []
    near, apart, deep = (v * MM for v in room)
    rows, lines = params["rows"], params["columns"]
    along, across = params["spacing"], params["gauge"] or params["spacing"]
    places = [(along * (i - (rows - 1) / 2), across * (k - (lines - 1) / 2))
              for i in range(rows) for k in range(lines)]
    out = [compared("Anchors in the concrete", "Tab. 18",
                    params["anchor_length"], deep, unit="mm")]
    if params.get("length") and params.get("width"):
        out.append(compared("Anchor to the plate's edge", "Tab. 18", min(
            min(params["length"] / 2 - abs(x), params["width"] / 2 - abs(y))
            for x, y in places), near, unit="mm"))
    # The column as its flanges and its web, or as one block.
    d, b = piece.d / 2, piece.b / 2
    parts = [(d - piece.tf, d, -b, b), (-d, piece.tf - d, -b, b),
             (-d, d, -piece.tw / 2, piece.tw / 2)] if piece.framed else [
        (-d, d, -b, b)]
    out.append(compared("Anchor to the column", "Tab. 18", min(math.hypot(
        max(x0 - x, x - x1, 0.0), max(y0 - y, y - y1, 0.0))
        for x, y in places for x0, x1, y0, y1 in parts), near, unit="mm"))
    apart_now = ([along] if rows > 1 else []) + ([across] if lines > 1
                                                 else [])
    if apart_now:
        out.append(compared("Anchor to anchor", "Tab. 18", min(apart_now),
                            apart, unit="mm"))
    return out


#: The parts of a joint on the web of its member; the others on its flanges.
_ON_WEB = ("fin", "angle", "web")
_EDGE = {"member": "Bolt to the edge of the beam",
         "support": "Bolt to the edge of the column"}


def _bolts(kind: str, params: dict, piece: Piece, rooms) -> list[Check]:
    """The holes as the engine measured them (``rooms``)."""
    d = params["bolt_diameter"]
    hole = params.get("hole") or _hole(round(d / MM, 1))
    out = []
    for r in rooms:
        out.append(compared(_EDGE.get(r["of"], "Bolt to the edge"), "Tab. 16",
                            r["edge"], least_edge(d), unit="mm"))
        if r["edge_far"] is not None:
            out.append(compared("Farthest edge from a bolt", "6.3.12",
                                r["edge_far"], min(12 * r["thickness"], .150),
                                least=False, unit="mm"))
        if r["apart"] is not None:
            thin = min(v for v in (r["thickness"], piece.tw if r["of"] in
                                   _ON_WEB else piece.tf) if v)
            out += [
                compared("Bolt to bolt", "6.3.9", r["apart"], 2.7 * d,
                         unit="mm"),
                compared("Between the edges of the holes", "6.3.9",
                         r["apart"] - hole, d, unit="mm"),
                compared("Farthest bolt from another", "6.3.10",
                         r["apart_far"], min(24 * thin, .300), least=False,
                         unit="mm")]
    if kind == "gusset" and rooms:
        # The brace is drilled this far from its end.
        out.append(compared("Bolt to the edge of the beam", "Tab. 16",
                            params["edge"], least_edge(d), unit="mm"))
    # Of each, the worst place alone.
    worst: dict[tuple, Check] = {}
    for c in out:
        key, by = (c.name, c.clause), (c.value - c.limit) * (
            1 if c.least else -1)
        was = worst.get(key)
        if was is None or by < (was.value - was.limit) * (
                1 if was.least else -1):
            worst[key] = c
    return list(worst.values())


def _fillets(kind: str, params: dict, piece: Piece) -> list[Check]:
    """The legs against Table 11, by the thinner of what each one joins."""
    t = params["thickness"]
    # A tab and a gusset are welded to the support, not to the beam.
    apart = KINDS[kind].engine in ("fin_plate", "flange_plates",
                                   "flange_welds", "gusset", "column_splice")
    out = []
    for name, key, other in (("Fillet on the web", "weld", piece.tw),
                             ("Fillet on the flanges", "weld_flange",
                              piece.tf)):
        leg = params.get(key)
        if leg:
            thin = min(v for v in (t, 0.0 if apart else other) if v)
            out.append(compared(name, "Tab. 11", leg, least_fillet(thin),
                                unit="mm"))
    return out


def checks(kind: str, params: dict, piece: Piece, rooms=()) -> list[Check]:
    """Where the bolts and the welds of a joint are, against the code;
    ``rooms``: what the engine measured of it. Its strength is not looked
    at."""
    first = _anchors(params, piece) if KINDS[
        kind].engine == "base_plate" else _bolts(kind, params, piece, rooms)
    return first + _fillets(kind, params, piece)


# ---- in the model ----------------------------------------------------------------

def pieces(link) -> dict[int, Piece]:
    """The steel columns and beams of the project, by number."""
    out = {}
    for m in link.query("steel_list")["members"]:
        s = m["section"]
        out[m["id"]] = Piece(m["id"], m["category"], m["profile"], s["d"],
                             s["b"], s["tw"], s["tf"], m["length"])
    return out


WHY = {
    "missing_member": "its member is gone",
    "unsuitable": "nothing there takes it",
    "does_not_fit": "it does not fit on the profiles",
    "skewed": "the beam comes out of square on its support",
    "sloped": "the beam is not level",
    "no_partner": "there is no member to join it to",
    "does_not_match": "the two profiles are not alike",
    "not_steel": "what it comes to is not of steel",
    "not_flat": "the face it would lie on is not flat",
    "one_sided": "a channel has flanges on one side only",
    "too_short": "the column ends too low under it"}


def tried(link, joint: Joint, piece: Piece) -> dict:
    """What the engine would make of a joint on a piece: its ``rooms``, or
    the ``warning`` of why it does not go there."""
    return link.query("connection_try", kind=KINDS[joint.kind].engine,
                      member=piece.id, params=joint.params)


def kind_of(engine: str, params: dict) -> str | None:
    """What a joint of the engine is here."""
    if engine == "base_plate":
        return "base_hinged" if params["rows"] == 1 else "base_fixed"
    if engine == "end_plate":
        if not params["pitch"]:
            return "end_flexible"
        return ("end_rigid_both" if params["extend_bottom"] > params["pitch"]
                else "end_rigid")
    if engine == "clip_angle":
        return "clip_welded" if params["shop_welded"] else "clip"
    return next((k for k, v in KINDS.items() if v.engine == engine), None)


def engine_code(name: str) -> str:
    """``EndPlate`` as the command has it: ``end_plate``."""
    return "".join("_" + c.lower() if c.isupper() else c
                   for c in name).lstrip("_")


def _make(link, joint: Joint, members, **more) -> dict:
    """The joint on the members; one of angles is named after the notches
    the beam got (LCPP 30, 31 or 32: none, one or both flanges), and a rigid
    plate cut at the column's top is no more the manual's."""
    answer = link.run("connections_create", kind=KINDS[joint.kind].engine,
                      members=members, params=joint.params,
                      spec={**joint.spec, "standard": joint.standard}, **more)
    if joint.standard.startswith(("LCPP", "LCSP", "LMPA")):
        for n in answer["created"]:
            got = link.query("element_get", id=n)
            cut = len(got["derived"]["copes"])
            name = "" if got["derived"]["short"] else (
                joint.standard.replace("0-", f"{cut}-") if cut
                else joint.standard)
            if name != joint.standard:
                link.run("element_set", id=n, params={"spec": {
                    **got["params"]["spec"], "standard": name}})
    return answer


class Connect(BimCommand):
    """Joints of one kind put on steel members. ``left``: those left without,
    and why; ``there``: the ends that had one."""

    def __init__(self, kind: str, ids, *, level: int | None = None,
                 joint: Joint | None = None, end: str | None = None,
                 again: bool = False) -> None:
        self._left: dict[str, int] = {}
        self.there = 0
        what = KINDS[kind]

        def work(link, _scene):
            known = pieces(link)
            rows = link.project["elements"]
            some = [n for n in ids if n in known] if ids else [
                n for n in known if rows[str(n)]["level"] == level]
            some = [n for n in some if known[n].category == what.of]
            if ids and not some:
                if any(rows[str(n)]["category"] == what.of for n in ids):
                    raise NoJoint(tr("What is selected is not of steel"))
                raise NoJoint(tr("Select steel columns first")
                              if what.of == "column"
                              else tr("Select steel beams first"))
            self._left.clear()
            self.there = 0
            made, groups = [], {}
            for n in some:
                try:
                    tries = [joint] if joint else (
                        joints(kind, known[n]) if kind == "column_splice"
                        else [usual(kind, known[n])])
                except NoJoint as why:
                    self._left[str(why)] = self._left.get(str(why), 0) + 1
                    continue
                key = (known[n].profile, repr([j.params for j in tries]))
                groups.setdefault(key, (tries, []))[1].append(n)
            for tries, members in groups.values():
                for i, j in enumerate(tries):
                    answer = _make(link, j, members, replace=again,
                                   **({"end": end} if end else {}))
                    made += answer["created"]
                    self.there += answer["skipped"]
                    members = list(dict.fromkeys(
                        r["member"] for r in answer["refused"]))
                    if not members:
                        break
                    if i == len(tries) - 1:
                        self._tell(answer)
            return [link.id_of(n) for n in made]
        super().__init__(work)

    def _tell(self, answer) -> None:
        """Why ends are left without. That one is free is no news when the
        other one has a joint, and is told once when none has."""
        served = {*answer["members"], *answer["skipped_members"]}
        told: dict[int, set] = {}
        for r in answer["refused"]:
            told.setdefault(r["member"], set()).add(r["why"])
        for member, reasons in told.items():
            known = reasons - {"unsuitable"}
            if not known and member not in served:
                known = {"unsuitable"}
            for why in sorted(known):
                text = tr(WHY[why])
                self._left[text] = self._left.get(text, 0) + 1

    def left(self) -> list[str]:
        return [f"{why} ({n})" for why, n in self._left.items()]


def change(ids, params: dict | None = None,
           spec: dict | None = None) -> BimCommand:
    """The sizes or the materials of joints already made: only what is given
    changes, each joint keeps the rest of its own. Changed by hand its sizes
    are no more a standard's, but are for the profile it has now."""
    def work(link, _scene):
        known = pieces(link) if params else {}
        for n in ids:
            now = link.query("element_get", id=n)["params"]
            own = {k: v for k, v in (now.get("spec") or {}).items()
                   if v is not None}
            more = dict(spec or {})
            if "forces" in more:
                more["forces"] = {**(own.get("forces") or {}),
                                  **more["forces"]}
            if params:
                piece = known.get(now["member"])
                more.update(standard="",
                            profile=piece.profile if piece else "")
            given = {"spec": {**own, **more}}
            if params:
                given["params"] = params
            link.run("element_set", id=n, params=given)
    return BimCommand(work)


def renew(ids) -> BimCommand:
    """Joints whose member changed of profile, made again by the usual one of
    that it has now, with their own materials and forces."""
    def work(link, _scene):
        known, made = pieces(link), []
        for n in ids:
            now = link.query("element_get", id=n)["params"]
            kind = kind_of(engine_code(now["kind"]), now["params"])
            piece = known.get(now["member"])
            if kind is None or piece is None:
                continue
            joint = usual(kind, piece)
            own = {k: v for k, v in (now.get("spec") or {}).items()
                   if v and k not in ("standard", "profile")}
            end = engine_code(now["end"])
            made += _make(link, replace(joint, spec={**joint.spec, **own}),
                          [piece.id], replace=True,
                          **({} if end == "base" else {"end": end}))[
                              "created"]
        return [link.id_of(n) for n in made]
    return BimCommand(work)


def mass_text(kg: float) -> str:
    """Kilograms, or tonnes from one on."""
    return localized(f"{kg / 1000:.2f} t" if kg >= 1000 else f"{kg:.1f} kg")
