# SPDX-License-Identifier: GPL-3.0-or-later
"""The criteria of the structural design: concrete, steel and bars of the
work, exposure, cover, coefficients, soil and prices, as the user decides them
in Calculation › Project Criteria.

They are document data (:mod:`core.calc_store`, sections ``criteria``,
``soil`` and ``prices``). Until the user confirms them there are none: what
:data:`SUGGESTED` proposes is shown, never used in silence. A value the code
does not allow is refused (:class:`Refused`), naming the clause. A piece may
have a concrete, an exposure or a cover of its own (``pieces``)."""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field

from PySide6.QtCore import QSettings

from core import calc_store
from core import nbr6118 as code
from core.cold_formed import STEELS as SHEETS
from core.i18n import tr
from core.units import localized

#: The groups of pieces that have a concrete, with what is written for them.
GROUPS = {"foundation": "Foundations", "column": "Concrete columns", "beam": "Beams",
          "slab": "Slabs"}
#: What the bars are for: the piece, the use, and whether it is a stirrup.
USES = {
    "beam_main": ("beam", "Beams: main bars"),
    "beam_hanger": ("beam", "Beams: hanger bars"),
    "beam_skin": ("beam", "Beams: skin bars"),
    "beam_stirrup": ("beam", "Beams: stirrups"),
    "column_main": ("column", "Columns: main bars"),
    "column_stirrup": ("column", "Columns: stirrups and ties"),
    "slab_bottom": ("slab", "Slabs: bottom mesh"),
    "slab_top": ("slab", "Slabs: top bars"),
    "foundation_main": ("foundation", "Foundations: main bars"),
    "foundation_beam": ("foundation", "Foundations: strap beams"),
    "foundation_stirrup": ("foundation", "Foundations: stirrups")}
STIRRUPS = ("beam_stirrup", "column_stirrup", "foundation_stirrup")
#: Structural steels (NBR 8800:2024, Annex A), by name: fy and fu, MPa.
STEELS = {"MR250": (250, 400), "AR350": (350, 450), "A36": (250, 400),
          "A572 Gr 50": (345, 450), "A992": (345, 450),
          "A500 Gr B": (290, 400), "NBR 8261 Gr B": (290, 400),
          "NBR 8261 Gr C": (317, 427)}
#: Of every profile, those bent from a sheet too (NBR 14762, Table 1).
ALL_STEELS = {**STEELS, **SHEETS}
#: What stiffens a beam in torsion, as a part of its whole stiffness
#: (14.6.6.2): 15 %, or none at the ultimate limit state.
TORSION = (0.15, 0.0)
#: The classes of consequence of a construction (NBR 6118:2023, Amendment 1,
#: Table 5.1); 0: not said yet.
CLASSES = {1: "CC1: a house of up to two storeys, a farm building",
           2: "CC2: flats and offices of up to five storeys, earth held up to "
              "2.5 m",
           3: "CC3: over five storeys, basements, schools, hospitals, halls, "
              "industry, canopies"}
#: What is under the floors and on beams and columns, of its worth in a fire
#: as concrete (NBR 15200, 8.2).
MORTARS = {"cement": "Cement and sand, all of it",
           "lime": "Lime and sand, 67 % of it",
           "gypsum": "Gypsum that holds on by itself, 2.5 times it"}
#: The stirrups that keep the starter bars in place in a foundation.
HOOPS = {"usual": "ø 5 every 20 cm", "code": "As those of the column",
         "three": "Three of ø 5", "own": "As it is said here",
         "none": "None"}
#: How far into what holds a beam its stirrups go.
INTO = {"face": "To its face", "axis": "To its axis", "out": "To its far "
        "side"}
#: How the work goes up, for what weighs all along (NBR 6118, 11.4.1.4): each
#: floor laid level on columns that have shortened already, with all that is
#: permanent or with its own weight alone; or the whole at once.
BUILT = {"floors": "Floor by floor, with all that is permanent",
         "own": "Floor by floor, the own weight alone",
         "once": "All at once"}

SUGGESTED = {
    "grade": {"foundation": 25, "column": 25, "beam": 25, "slab": 25},
    "exposure": 2, "dry_inside": False, "reduced_cover": False,
    "screed": False, "cover": {},
    "rock": "granite", "aggregate": .019, "badly_cast": False,
    "bars": {
        "beam_main": [["CA-50", .010], ["CA-50", .0125], ["CA-50", .016],
                      ["CA-50", .020]],
        "beam_hanger": [["CA-50", .008], ["CA-50", .010]],
        "beam_skin": [["CA-50", .0063], ["CA-50", .008]],
        "beam_stirrup": [["CA-60", .005], ["CA-50", .0063], ["CA-50", .008]],
        "column_main": [["CA-50", .010], ["CA-50", .0125], ["CA-50", .016],
                        ["CA-50", .020], ["CA-50", .025]],
        "column_stirrup": [["CA-60", .005], ["CA-50", .0063],
                           ["CA-50", .008]],
        "slab_bottom": [["CA-60", .005], ["CA-50", .0063], ["CA-50", .008],
                        ["CA-50", .010]],
        "slab_top": [["CA-50", .0063], ["CA-50", .008], ["CA-50", .010]],
        "foundation_main": [["CA-50", .010], ["CA-50", .0125],
                            ["CA-50", .016]],
        "foundation_beam": [["CA-50", .010], ["CA-50", .0125],
                            ["CA-50", .016], ["CA-50", .020]],
        "foundation_stirrup": [["CA-60", .005], ["CA-50", .0063]]},
    "hook": 135, "stock": 12.0, "waste": .10, "blinding": .05,
    "target": 1.0, "consequence": 0, "torsion": .15, "built": "floors", "steel": "MR250", "pieces": {},
    # What the engineer multiplies the forces by, over the code.
    "margin": {"beam": 1.0, "column": 1.0, "slab": 1.0, "foundation": 1.0},
    # The bars the work is to keep to, by kind of piece: the ``first`` one,
    # how many ``sizes`` at most, and which proposal to ``choose``.
    "standard": {},
    # How beams and columns are designed: the model of shear and the angle of
    # its struts (17.4.2); the shear near a column taken half a depth from its
    # face (17.4.1.2.1); the slab as the flange of a beam (14.6.2.2); the part
    # of the moments over inner supports that is kept (14.6.4.3); the torsion
    # that is left out, as a part of what the struts take; the age at which
    # the load comes on, months (17.3.2.1.2); whether the beams carry walls
    # (Table 13.3); how the second order of a column is found (15.8.3.3); and
    # the part of the steel of a beam the engineer accepts it without.
    # Of the steel structure (NBR 8800): whether the slabs are fixed to the
    # beams under them, with connectors or the flange in the concrete, and so
    # hold it from going sideways; whether who walks on the floor is looked
    # at and what ceilings and partitions damp there (Table I.2); and what the
    # maker gives of the steel deck: fy (MPa), the effective
    # area (m²/m, 0 for the one of its shape), the constants of its tests
    # (MPa) and their coefficient.
    # Of the columns, over what the code asks, 0 where it is the code alone:
    # the clear ``gap`` between the main bars and how far ``apart`` they may
    # stand, the side from which a ``face`` has bars between its corners, the
    # ``least`` and the ``most`` steel, as parts of the section. By the bar
    # at the corners, in mm, for ``sizes`` and for ``round`` ones: those that
    # may stand between them, the most between the stirrups and the sides it
    # is for. The ``ties`` (:mod:`core.column_ties`). How ``long`` the ends
    # with stirrups nearer to one another are, and how far ``apart`` those
    # stand. How much more steel is taken for the same bars on the four faces
    # (``even``); whether a lift has bars no ``thick``er and no fewer
    # (``many``) than the one under it; whether laps are ``short``ened by the
    # steel there is to spare (9.4.2.5). The longest upright bar, and two
    # lifts that are no higher than ``join`` together have the same bars, with
    # no lap between them. How the ``starter`` bars go up from the foundation:
    # lapped to those of the column or as its own, ``whole``; the ``bend`` at
    # their foot,
    # and the stirrups that keep them in place in it (:data:`HOOPS`). The
    # part of the points of a wall of concrete whose bars have to do
    # (``walls``): less than all of them is the word of the engineer.
    "column": {"gap": 0.0, "apart": 0.0, "face": 0.0, "least": 0.0,
               "most": 0.0, "sizes": {}, "round": {},
               "ties": {"form": "hooks", "each": 1, "free": 0.0,
                        "over": False, "loops": False, "diamond": False},
               "dense": {"long": 0.0, "apart": 0.0}, "even": 0.0,
               "thick": True, "many": True, "short": False, "long": 0.0,
               "join": 0.0, "walls": 1.0,
               "starter": {"whole": False, "bend": 0.0, "hoops": "usual", "d": .005,
                           "apart": .20}},
    # Of the bars of the beams, over what the code asks. The bars along the
    # top go from end to end, ``whole``, or only hold the stirrups between the
    # bars over the supports (``lapped``), that go ``overlap`` beside them and
    # are no shorter than ``shortest``. Top bars of a single span alike at its
    # two ends when they differ by no more than ``alike``. The hooks of the
    # ``top`` and of the ``low`` bars, 0: of the code; the low ones bent at the
    # last supports always or where they have to (``bend``); what reinforces a
    # span ``centred`` in it. How far into columns and into beams the stirrups
    # go (:data:`INTO`), the shortest stretch of one distance (``run``), the
    # same from both ends of a span (``even``), ties that hold every bar
    # (``tied``), more than one size in a line (``sizes``). The part of the
    # steel of each face the bars from end to end have to be (``part_top``,
    # ``part_low``), the clear ``gap`` between bars, and, by the bar that goes
    # from end to end, those that may reinforce it. What the moments are
    # multiplied by: all along, or their peaks alone (``peaks``).
    "beam": {"hangers": "whole", "overlap": .20, "shortest": 4.0,
             "alike": 0.0, "top": 0.0, "low": 0.0, "bend": True,
             "centred": False, "column": "face", "beam": "face", "run": .50,
             "even": False, "tied": False, "sizes": False, "part_top": 0.0,
             "part_low": 0.0, "gap": 0.0, "with_top": {}, "with_low": {},
             "more_top": 1.0, "more_low": 1.0, "peaks": False},
    # Of the footings, over what the code asks: a mesh on ``top`` and bars
    # round their sides (``belt``) in all of them, how the bars of the bottom
    # are ``bend``ed at their ends (-1: up the whole side; 0: not; m; or four
    # of them, of the two ends of each way), the
    # least ``side`` and the sharpest ``corner``, degrees, of one of a free
    # outline; whether they are ``plain``, of concrete with no bars (NBR 6118,
    # 24); and whether a strap beam has its bars cut where its moment has
    # fallen, a tie from there on (``halves``).
    "footing": {"top": False, "belt": False, "bend": -1.0, "side": .60,
                "corner": 45.0, "plain": False, "halves": False},
    # In a fire (NBR 15200): the time the structure is asked to stand, minutes
    # (None: not said; 0: exempt), of the storeys under the ground when it is
    # another; whether the floors keep the fire in one storey; the plaster
    # by kind of piece and of what it is, and what is laid on the slabs, m.
    "fire": {"time": None, "below": None, "parts": True,
             "plaster": {"beam": 0.0, "column": 0.0, "slab": 0.0},
             "mortar": "cement", "floor": 0.0},
    # Also of them: the steel of the profiles bent from a sheet, and whether
    # the roof, screwed to the purlins, holds their top flange (NBR 14762,
    # Annex F).
    "metal": {"slab_holds": False, "cold": "CF-26", "tiles_hold": False,
              "walk": True, "damps": 0.0, "deck": {
        "fy": 280.0, "area": 0.0, "m": 0.0, "k": 0.0, "gamma": 1.25}},
    "design": {"model": 1, "angle": 45.0, "near": True, "flange": True,
               "redistribute": 1.0, "no_torsion": 0.0, "loaded": 1.0,
               "walls": True, "second": "curvature", "short": 0.0}}
SOIL = ("pressure", "depth", "spring", "piles", "friction", "weight",
        "angle", "water", "sound")
PRICES = ("steel", "concrete", "formwork", "labour", "profile")


class Refused(ValueError):
    """What the code does not allow, said to the user."""


def confirmed(scene) -> bool:
    return calc_store.section(scene, "criteria") is not None


@dataclass(frozen=True)
class Criteria:
    """The criteria as the design reads them."""

    data: dict = field(default_factory=lambda: copy.deepcopy(SUGGESTED))

    def __getitem__(self, key: str):
        kept = self.data.get(key, SUGGESTED[key])
        if key == "bars":
            # Strap beams had the bars of the beams before they had their own.
            return {**SUGGESTED[key], "foundation_beam": kept["beam_main"],
                    **kept}
        # What came later than a document has its usual value there.
        return {**SUGGESTED[key], **kept} if key in (
            "margin", "design", "metal", "fire", "column", "beam",
            "footing") else kept

    def own(self, piece) -> dict:
        """What the piece (the engine's number) has of its own."""
        return self["pieces"].get(str(piece), {}) if piece is not None else {}

    def exposure(self, group: str, piece=None) -> int:
        """The class of aggressiveness of the piece, the milder one of dry
        rooms taken when it is allowed."""
        k = self.own(piece).get("exposure", self["exposure"])
        dry = self["dry_inside"] and group not in ("foundation", "pile")
        return max(k - dry, 1)

    def grade(self, group: str, piece=None) -> int:
        kept = self["grade"]
        return self.own(piece).get("grade", kept.get(group, kept["foundation"]))

    def gamma(self) -> float:
        return round(code.GAMMA_C * (code.BADLY_CAST if self["badly_cast"]
                                     else 1.0), 4)

    def concrete(self, group: str, piece=None) -> code.Concrete:
        return code.Concrete(self.grade(group, piece), self.gamma(),
                             self["rock"])

    def least_cover(self, group: str, piece=None) -> float:
        """What the code asks for the piece."""
        return code.cover(group, self.exposure(group, piece),
                          self.grade(group, piece),
                          reduced=self["reduced_cover"])

    def cover(self, group: str, piece=None) -> float:
        """The nominal cover of the piece: the code's, or more when the user
        asked for it."""
        return max(self.least_cover(group, piece),
                   self["cover"].get(group) or 0.0,
                   self.own(piece).get("cover") or 0.0)

    def footing(self, piece) -> dict:
        """How that footing is made: as all of them, or its own."""
        return {**self["footing"], **self.own(piece).get("footing", {})}

    def bars(self, use: str) -> list[tuple[str, float]]:
        """The bars the work uses for ``use``: steel and diameter, the
        thinnest first."""
        return sorted(((s, d) for s, d in self["bars"][use]),
                      key=lambda bar: (bar[1], bar[0]))


def of(scene) -> Criteria | None:
    """The criteria of the document; None until they are confirmed."""
    kept = calc_store.section(scene, "criteria")
    return None if kept is None else Criteria(kept)


def shown(scene) -> Criteria:
    """The criteria of the document, or those proposed."""
    return of(scene) or Criteria()


# ---- what the code does not allow ------------------------------------------------

def class_name(k: int) -> str:
    return ("I", "II", "III", "IV")[k - 1]


def _cm(value: float) -> str:
    return localized(f"{value * 100:.2f}".rstrip("0").rstrip(".")) + " cm"


def _mm(value: float) -> str:
    return localized(f"{value * 1000:.1f}".rstrip("0").rstrip(".")) + " mm"


def refusal(criteria: Criteria) -> str | None:
    """The first thing in ``criteria`` the code does not allow; None when it
    allows them."""
    pieces = [(g, None) for g in GROUPS] + [
        (own["group"], n) for n, own in criteria["pieces"].items()]
    for group, piece in pieces:
        grade, k = criteria.grade(group, piece), criteria.exposure(group,
                                                                   piece)
        where = tr(GROUPS[group]) + (f" [{piece}]" if piece else "")
        if grade not in code.GRADES:
            return tr("{where}: C{grade} is out of the classes taken on, C20 "
                      "to C50 (NBR 6118, 8.2.1)", where=where, grade=grade)
        if grade < code.LEAST_GRADE[k]:
            return tr("{where}: C{grade} is below C{least}, the least in "
                      "class {k} of aggressiveness (NBR 6118, Table 7.1)",
                      where=where, grade=grade, least=code.LEAST_GRADE[k],
                      k=class_name(k))
        nominal = criteria.cover(group, piece)
        if criteria["aggregate"] > code.most_aggregate(nominal) + 1e-9:
            return tr("{where}: gravel of {size} is over 1.2 times the cover "
                      "of {cover} (NBR 6118, 7.4.7.6)", where=where,
                      size=_mm(criteria["aggregate"]), cover=_cm(nominal))
    d = criteria["design"]
    if d["model"] not in (1, 2) or not 30 <= d["angle"] <= 45:
        return tr("The struts turn from 30° to 45° (NBR 6118, 17.4.2.3)")
    if not .75 - 1e-9 <= d["redistribute"] <= 1:
        return tr("No more than 25 % of the moment over a support may be "
                  "taken off (NBR 6118, 14.6.4.3)")
    if not 0 <= d["short"] <= .05 + 1e-9:
        return tr("The steel of a beam may be short by 5 % at the most")
    if criteria["steel"] not in STEELS or criteria["metal"]["cold"] \
            not in ALL_STEELS or any(
            own.get("steel", "MR250") not in ALL_STEELS
            for own in criteria["pieces"].values()):
        return tr("The steel of the profiles is not one of the list")
    for own in criteria["pieces"].values():
        mixed = own.get("mixed")
        if mixed and (mixed.get("kind") not in ("cased", "between", "filled")
                      or not 20 <= mixed.get("fck", 30) <= 50):
            return tr("The concrete of a composite column goes from C20 to "
                      "C50 (NBR 8800, M.1)")
    f = criteria["fire"]
    if any(t not in (None, 0, 30, 60, 90, 120, 180) for t in (
            f["time"], f["below"], *(own.get("fire") for own in criteria[
                "pieces"].values()))):
        return tr("The time a structure stands in a fire is of 30, 60, 90, "
                  "120 or 180 minutes (NBR 15200)")
    f = criteria["footing"]
    if f["side"] < .60 - 1e-9 or not 30 <= f["corner"] <= 90:
        return tr("The least side of a footing is of 60 cm (NBR 6122, 7.7.1) "
                  "and its sharpest corner goes from 30° to 90°")
    k = criteria["column"]
    if k["apart"] > .40 + 1e-9:
        return tr("The bars of a column stand 40 cm apart at the most "
                  "(NBR 6118, 18.4.2.2)")
    if k["most"] > code.COLUMN_MOST + 1e-9 or k["most"] and k[
            "most"] < 2 * max(k["least"], code.COLUMN_LEAST):
        return tr("The steel of a column goes from 0.4 % to 8 %, laps counted, "
                  "which double it (NBR 6118, 17.3.5.3)")
    b = criteria["beam"]
    if b["more_top"] < 1 or b["more_low"] < 1:
        return tr("The margin of the engineer is never under 1")
    if not 0 <= b["alike"] <= 1 or max(b["part_top"], b["part_low"]) > 1:
        return tr("A part goes from 0 to 100 %")
    if not .9 - 1e-9 <= k["walls"] <= 1 + 1e-9:
        return tr("At least 90 % of the points of a wall have to do")
    if any(k < 1 for k in criteria["margin"].values()):
        return tr("The margin of the engineer is never under 1")
    for use, (_group, name) in USES.items():
        bars = criteria.bars(use)
        if not bars:
            return tr("{where}: leave at least one bar", where=tr(name))
        for steel, d in bars:
            if d not in code.DIAMETERS[steel]:
                return tr("{where}: {steel} is not sold in {size} (NBR 7480)",
                          where=tr(name), steel=steel, size=_mm(d))
            if use == "column_main" and d < .010 - 1e-9:
                return tr("{where}: {size} is under 10 mm (NBR 6118, "
                          "18.4.2.1)", where=tr(name), size=_mm(d))
            if use in STIRRUPS and d < .005 - 1e-9:
                return tr("{where}: {size} is under 5 mm (NBR 6118, 18.3.3.2 "
                          "and 18.4.3)", where=tr(name), size=_mm(d))
    return None


# ---- changes -----------------------------------------------------------------

def _merged(kept: dict, change: dict) -> dict:
    out = copy.deepcopy(kept)
    for key, value in change.items():
        if key in ("grade", "cover", "bars", "margin", "design",
                   "standard", "metal", "fire", "column", "beam",
                   "footing"):
            out[key] = {**out.get(key, {}), **value}
        else:
            out[key] = copy.deepcopy(value)
    return out


def changed(criteria: Criteria, **change) -> tuple[Criteria, list[str]]:
    """``criteria`` with ``change`` — fields of :data:`SUGGESTED`; those of
    ``grade``, ``cover`` and ``bars`` one by one — and what had to go with it.
    A harsher class raises the concretes that are below its least one.
    Raises :class:`Refused` for what the code does not allow."""
    if unknown := set(change) - set(SUGGESTED):
        raise KeyError(*unknown)
    new, notes = Criteria(_merged({**SUGGESTED, **criteria.data}, change)), []
    if {"exposure", "dry_inside"} & set(change):
        for group in GROUPS:
            least = code.LEAST_GRADE[new.exposure(group)]
            if new.grade(group) < least:
                notes.append(tr(
                    "{where}: C{grade} raised to C{least}, the least in class "
                    "{k} (NBR 6118, Table 7.1)", where=tr(GROUPS[group]),
                    grade=new.grade(group), least=least,
                    k=class_name(new.exposure(group))))
                new = Criteria(_merged(new.data, {"grade": {group: least}}))
    if why := refusal(new):
        raise Refused(why)
    return new, notes


def pruned(criteria: Criteria, there) -> Criteria:
    """``criteria`` without what was kept for pieces that are not ``there``
    any more (their numbers, as texts)."""
    pieces = {n: own for n, own in criteria["pieces"].items() if n in there}
    return criteria if len(pieces) == len(criteria["pieces"]) else Criteria(
        {**criteria.data, "pieces": pieces})


def with_piece(criteria: Criteria, group: str, piece, **own) -> Criteria:
    """``criteria`` with something of the piece's own: ``grade``,
    ``exposure``, ``cover``, ``pressure`` or how its ``footing`` is made
    (None: as its group)."""
    pieces = copy.deepcopy(criteria["pieces"])
    kept = {**pieces.pop(str(piece), {}), **own}
    kept = {k: v for k, v in kept.items() if v is not None and k != "group"}
    if kept:
        pieces[str(piece)] = {"group": group, **kept}
    return changed(criteria, pieces=pieces)[0]


def keep(scene, criteria: Criteria):
    """The step that keeps ``criteria`` in the document."""
    return calc_store.set_sections(scene, criteria=criteria.data)


# ---- the user's own standard ------------------------------------------------------

#: Where they are kept on this computer, for other projects.
_OWN = "calc/criteria"


def own_standard() -> Criteria | None:
    """The criteria the user keeps for other projects, when the code still
    takes them."""
    try:
        kept = json.loads(QSettings().value(_OWN, "") or "null")
        made = Criteria({k: v for k, v in kept.items() if k in SUGGESTED})
        return None if refusal(made) else made
    except (ValueError, TypeError, AttributeError, KeyError):
        return None


def keep_standard(criteria: Criteria) -> None:
    """``criteria`` for other projects from now on; what single pieces have of
    their own stays in this one."""
    QSettings().setValue(_OWN, json.dumps({**criteria.data, "pieces": {}}))


# ---- soil and prices -----------------------------------------------------------

def soil(scene) -> dict:
    """What the report of the soundings gives: ``pressure`` (admissible,
    kN/m²), ``depth`` of the bearing level (m), ``spring`` (kN/m³), ``piles``
    (what each kind takes, see :func:`of_pile`), ``friction`` of
    the concrete on the ground (a ratio), and of the earth against a wall its
    ``weight`` (kN/m³), the ``angle`` of its own friction (degrees) and how
    deep the ``water`` is (m); and whether it is ``sound`` round the piles:
    it neither settles beside them nor leaves them free. What is not there was not given, and nothing
    stands for it."""
    return dict(calc_store.section(scene, "soil") or {})


def pile_key(pile) -> str:
    """What the piles of a kind, of a size and of a length are kept by."""
    return f"{pile.kind} {'ø' if pile.round else '□'}" \
        f"{round(pile.size * 1000)} {pile.long:.1f}"


def of_pile(known: dict, pile) -> dict:
    """What the ground takes from a pile of that kind and size, kN: ``pile``
    pressed, ``wind`` the same with the wind as the main action, and ``pull``
    pulled. What is not there was not given."""
    return (known.get("piles") or {}).get(pile_key(pile)) or {}


def keep_pile(scene, of, **values):
    """The step that keeps what the ground takes from the piles like that
    one."""
    piles = dict(soil(scene).get("piles") or {})
    own = {k: v for k, v in {**of_pile({"piles": piles}, of), **values
                             }.items() if v}
    piles.pop(pile_key(of), None)
    if own:
        piles[pile_key(of)] = own
    return keep_values(scene, "soil", piles=piles)


def one_load(scene) -> dict:
    """What documents of before have for all their piles together: ``pile``
    and ``pull``, which count for none until they are given to a kind."""
    return {k: v for k, v in soil(scene).items() if k in ("pile", "pull")}


def share_load(scene, kinds):
    """The step that gives those to each of the ``kinds`` that has none."""
    known, old = soil(scene), one_load(scene)
    piles = {**{pile_key(p): old for p in kinds}, **(known.get("piles")
                                                     or {})}
    return calc_store.set_sections(scene, soil={
        **{k: v for k, v in known.items() if k not in old}, "piles": piles})


def under(criteria: Criteria, known: dict, piece) -> dict:
    """What is known of the ground under a foundation: the pressure may be its
    own."""
    own = criteria.own(piece).get("pressure")
    return {**known, "pressure": own} if own else dict(known)


def prices(scene) -> dict:
    """The user's prices: ``steel`` a kg, ``concrete`` a m³, ``formwork`` a
    m² and ``labour`` an hour of a steel fixer."""
    return dict(calc_store.section(scene, "prices") or {})


def keep_values(scene, name: str, **values):
    """The step that keeps ``values`` of ``soil`` or of ``prices`` (None, or
    zero: not given)."""
    known = {"soil": SOIL, "prices": PRICES}[name]
    if unknown := set(values) - set(known):
        raise KeyError(*unknown)
    kept = {**(calc_store.section(scene, name) or {}), **values}
    # The water may be at the very surface.
    kept = {k: v for k, v in kept.items() if v or k == "water"
            and v is not None}
    return calc_store.set_sections(scene, **{name: kept or None})
