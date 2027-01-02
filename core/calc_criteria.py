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
from core.concrete_strength import WIDEST
from core.i18n import tr
from core.units import localized

#: The groups of pieces that have a concrete, with what is written for them.
GROUPS = {"foundation": "Foundations", "column": "Concrete columns", "beam": "Beams",
          "slab": "Slabs"}
#: Kinds of piece within a group: what is not said of them is of the group.
SORTS = {"wall": ("column", "Concrete walls"), "stair": ("slab", "Stairs"),
         "ribbed": ("slab", "Ribbed slabs"),
         "joists": ("slab", "Slabs of joists or panels"),
         "hollow": ("slab", "Hollow core slabs"),
         "deck": ("slab", "Composite slabs"), "raft": ("foundation", "Rafts"),
         "cap": ("foundation", "Pile caps"),
         "pile": ("foundation", "Piles and caissons")}
#: The sort of a slab by the kind of its system, as the engine has it.
SYSTEMS = {"Waffle": "ribbed", "Joists": "joists", "Panels": "joists",
           "HollowCore": "hollow", "SteelDeck": "deck"}
#: Of a composite slab, the cover of a bar in its ribs over the sheet and
#: beside it, which keeps it from the weather: no code is read for them here.
IN_DECK = .015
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
    "slab_shear": ("slab", "Slabs: against punching"),
    "rib_low": ("slab", "Ribs of slabs: bottom bars"),
    "rib_top": ("slab", "Ribs of slabs: top bars"),
    "stair": ("slab", "Stairs"),
    "wall_up": ("column", "Concrete walls: upright bars"),
    "wall_level": ("column", "Concrete walls: level bars"),
    "foundation_main": ("foundation", "Foundations: main bars"),
    "foundation_beam": ("foundation", "Foundations: strap beams"),
    "foundation_stirrup": ("foundation", "Foundations: stirrups")}
STIRRUPS = ("beam_stirrup", "column_stirrup", "foundation_stirrup")


#: The uses that follow those of others until they are told.
FOLLOW = ("slab_shear", "rib_low", "rib_top", "stair", "wall_up",
          "wall_level")


def _as_others(bars: dict) -> dict:
    """The bars of the uses nothing is said of, from those of others."""
    def sizes(*uses, least=0.0, most=1.0) -> list:
        return sorted({(s, d) for use in uses for s, d in bars[use]
                       if least - 1e-6 <= d <= most + 1e-6},
                      key=lambda b: (b[1], b[0]))
    ribs = sorted({("CA-50", .008), *sizes("beam_main", most=.016)},
                  key=lambda b: (b[1], b[0]))
    mesh = sizes("slab_bottom", "foundation_main")
    return {"slab_shear": [("CA-60", .005), ("CA-50", .0063), (
                "CA-50", .008), ("CA-50", .010)], "rib_low": ribs,
            "rib_top": sorted({*ribs, *sizes("slab_top")},
                              key=lambda b: (b[1], b[0])),
            "stair": [b for b in mesh if b[1] >= .005 - 1e-6],
            "wall_up": mesh, "wall_level": mesh}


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
#: What keeps the fire from the steel (NBR 14323:2013, 8.5.1.2): along the
#: outline of the profile, in a box about it, or a paint that swells, which is
#: of the tables of its maker.
SHIELDS = {"": "Nothing", "spray": "Sprayed, along its outline",
           "board": "Boards, in a box about it",
           "paint": "Paint that swells in the heat"}
#: The level force on a corbel as a part of the one down on it (NBR 6118,
#: 22.5.1.2 d; NBR 9062:2017, its level actions), by what is between the two.
PULLS = ((.50, "Set on mortar"), (.80, "Dry"), (.16, "On elastomer"),
         (.08, "On PTFE"), (.25, "Steel plates on one another"),
         (.40, "Concrete on a steel plate"),
         (0.0, "None, by a study of its own"))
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
    # The widest crack of what holds water, m: the code asks for less than
    # its table and does not say how much (13.4.3). 0: not said.
    "tight": 0.0,
    # Of some groups or sorts of piece alone: the class of aggressiveness,
    # the largest gravel and its rock.
    "exposures": {}, "gravel": {}, "rocks": {},
    "rock": "granite", "aggregate": .019, "badly_cast": False,
    # Of some groups or sorts alone, whether they are hard to cast well.
    "hard": {},
    # The steels of the user: ``{name: {"fy", "fu", "bent"}}``, MPa.
    "steels": {},
    # What the lengths of the columns are multiplied by where they have none of
    # their own, across their width and their depth; 0: found by the model.
    "beta": {"concrete": [0.0, 0.0], "steel": [0.0, 0.0]},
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
        "foundation_stirrup": [["CA-60", .005], ["CA-50", .0063],
                               ["CA-50", .008], ["CA-50", .010]]},
    "hook": 135, "stock": 12.0, "waste": .10, "blinding": .05,
    "target": 1.0, "consequence": 0, "torsion": .15, "built": "floors",
    # How stiff the columns are in torsion and, of each stack, where the last
    # one is held by its floor: a part of what they are.
    "twist": 1.0, "head": 1.0,
    "steel": "MR250", "pieces": {},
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
                        "over": False, "loops": False, "diamond": False,
                        # Of :data:`core.column_ties.LIMITS`, those changed.
                        "limits": {}},
               # From which lift down ``thick`` and ``many`` go: 1, the one
               # under the last; 2, the next.
               "since": 1,
               # Whether a lift has no less steel than the one over it.
               "area": False,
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
    # The ``needle`` of the vibrator between the top bars, m; how many
    # ``layers`` of bars by the height of the beam and how many in a layer
    # (``row``) by its width, ``[[how many, up to, m]]``. How far past its
    # support the top reinforcement of each layer goes (``past``) and how long
    # that of the bottom is (``under``), as parts of the span; that of two
    # supports is one bar when together they pass a part of it (``join``).
    # Alike at both sides of an inner support when they differ by no more than
    # ``over``. Top hooks that go ``down`` the whole height, up to, m; the
    # least a bar is held by (``hold``), and the width of a column from which
    # bars are held from its near face and not taken to the far one
    # (``inside``). The shortest stretch of stirrups as a part of the span, and
    # that of the middle (``run_part``, ``run_middle``). The skin: from what
    # height, no farther ``apart`` than, and its ``least`` on a face, a part
    # of the section. Lengths of whole bars by a ``step``, m.
    "beam": {"hangers": "whole", "overlap": .20, "shortest": 4.0,
             "alike": 0.0, "top": 0.0, "low": 0.0, "bend": True,
             "centred": False, "column": "face", "beam": "face", "run": .50,
             "even": False, "tied": False, "sizes": False, "part_top": 0.0,
             "part_low": 0.0, "gap": 0.0, "with_top": {}, "with_low": {},
             # What the slab pulls a ledge by, as a part of what it puts on
             # it, by what it lies on (:data:`PULLS`).
             "pull": .50,
             # The moments no span and no support is armed for less than: the
             # ``n`` of P·L²/n, P being all there is on the span; 0: none.
             "least_low": 0.0, "least_top": 0.0,
             "needle": .035, "layers": [], "row": [], "past": [0.0, 0.0, 0.0],
             "under": [0.0, 0.0], "join": 0.0, "over": 0.0, "down": 0.0,
             "hold": 0.0, "inside": 0.0, "run_part": 0.0, "run_middle": 0.0,
             "skin": {"from": 0.0, "apart": 0.0, "least": 0.0}, "step": 0.0,
             "more_top": 1.0, "more_low": 1.0, "peaks": False},
    # Of the stairs: the ``same`` bars on top and below; the distances of
    # those of a face one a multiple of the other (``multiple``); and how far
    # past a fold the bars go into the next flight or landing, m.
    "stair": {"same": False, "multiple": False, "into": .20},
    # Of the bars of the plates, over what the code asks: the least of the
    # bottom (``low``) and of the ``top``, parts of the section; the least of
    # the bottom across the main bars as a part of those (``other``); how far
    # past its axis the top goes over a beam with a slab at each side
    # (``over``) and at an edge (``rim``), parts of the smaller span; the
    # ``step`` of those lengths, m; and whether their ends over a beam are
    # bent down to stand on the formwork (``fold``).
    "slab": {"low": 0.0, "top": 0.0, "other": 0.0, "over": 0.0, "rim": 0.0,
             "step": .05, "fold": True},
    # How what has no mark is called: its letter; whether those along X come
    # ``first``; and from which side, 1 the way the axis goes, they are
    # counted along ``x`` and along ``y``.
    "names": {"beam": {"stem": "V", "first": "x", "x": 1, "y": -1},
              "slab": {"stem": "L", "first": "x", "x": 1, "y": -1},
              "column": {"stem": "P"}},
    # Of the steel lost in cutting, the kinds of piece that lose another part.
    "losses": {},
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
             "mortar": "cement", "floor": 0.0,
             # What protects the steel (:data:`SHIELDS`): what it is, its
             # conductivity (W/m°C), specific heat (J/kg°C) and weight
             # (kg/m³), of its tests, and the least it is put, m.
             "steel": {"kind": "", "name": "", "k": 0.0, "c": 0.0,
                       "rho": 0.0, "least": 0.0}},
    # Also of them: the steel of the profiles bent from a sheet, and whether
    # the roof, screwed to the purlins, holds their top flange (NBR 14762,
    # Annex F).
    "metal": {"slab_holds": False, "cold": "CF-26", "tiles_hold": False,
              "walk": True, "damps": 0.0, "deck": {
        "fy": 280.0, "area": 0.0, "m": 0.0, "k": 0.0, "gamma": 1.25}},
    "design": {"model": 1, "angle": 45.0, "near": True, "flange": True,
               "redistribute": 1.0, "no_torsion": 0.0, "loaded": 1.0,
               "walls": True, "second": "curvature", "short": 0.0,
               # The widest crack, m, when it is to be less than that of the
               # class of aggressiveness (0).
               "crack": 0.0}}
SOIL = ("pressure", "depth", "spring", "piles", "friction", "weight",
        "angle", "water", "sound", "gust", "grip", "shock")
PRICES = ("steel", "concrete", "formwork", "labour", "profile")


class Refused(ValueError):
    """What the code does not allow, said to the user."""


def confirmed(scene) -> bool:
    return calc_store.section(scene, "criteria") is not None


@dataclass(frozen=True)
class Criteria:
    """The criteria as the design reads them."""

    data: dict = field(default_factory=lambda: copy.deepcopy(SUGGESTED))
    #: The sort (:data:`SORTS`) of each piece that has one, by its number.
    sorts: dict = field(default_factory=dict, compare=False, repr=False)

    def __getitem__(self, key: str):
        kept = self.data.get(key, SUGGESTED[key])
        if key == "bars":
            # Strap beams had the bars of the beams before they had their own.
            kept = {**SUGGESTED[key], "foundation_beam": kept["beam_main"],
                    **kept}
            return {**_as_others(kept), **kept}
        # What came later than a document has its usual value there.
        return {**SUGGESTED[key], **kept} if key in (
            "margin", "design", "metal", "fire", "column", "beam", "slab",
            "names", "footing", "beta", "stair") else kept

    def own(self, piece) -> dict:
        """What the piece (the engine's number) has of its own."""
        return self["pieces"].get(str(piece), {}) if piece is not None else {}

    def sort(self, group: str, piece=None) -> str:
        """The sort of a piece of a group, or the group itself."""
        found = self.sorts.get(str(piece))
        return found if found and SORTS[found][0] == group else group

    def _told(self, key: str, group: str, piece, usual):
        """What is said in the table ``key`` of its sort, or of its group."""
        sort, table = self.sort(group, piece), self[key]
        found = table.get(sort)
        if found is None and sort in SORTS:
            found = table.get(SORTS[sort][0])
        return usual if found is None else found

    def exposure(self, group: str, piece=None) -> int:
        """The class of aggressiveness of the piece, the milder one of dry
        rooms taken when it is allowed."""
        k = self.own(piece).get("exposure") or self._told(
            "exposures", group, piece, self["exposure"])
        dry = self["dry_inside"] and SORTS.get(group, (group,))[
            0] != "foundation"
        return max(k - dry, 1)

    def grade(self, group: str, piece=None) -> int:
        return self.own(piece).get("grade") or self._told(
            "grade", group, piece, self["grade"]["foundation"])

    def aggregate(self, group: str, piece=None) -> float:
        """The largest gravel of its concrete, m."""
        return self._told("gravel", group, piece, self["aggregate"])

    def rock(self, group: str, piece=None) -> str:
        return self._told("rocks", group, piece, self["rock"])

    def hard(self, group: str, piece=None) -> bool:
        """Whether its concrete is hard to cast well (12.4.1)."""
        return bool(self._told("hard", group, piece, self["badly_cast"]))

    def gamma(self, group: str = "beam", piece=None) -> float:
        return round(code.GAMMA_C * (code.BADLY_CAST if self.hard(
            group, piece) else 1.0), 4)

    def crack(self, exposure: int) -> float:
        """The widest crack let in a class of aggressiveness, m (13.4.2)."""
        return min(WIDEST[exposure], self["design"]["crack"] or 1.0)

    def steels(self, bent: bool = False) -> dict:
        """``{name: (fy, fu)}`` a profile may be of, with those of the
        user; of one ``bent`` from a sheet, those of a sheet too."""
        return {**(ALL_STEELS if bent else STEELS), **{
            k: (s["fy"], s["fu"]) for k, s in self["steels"].items()
            if bent or not s.get("bent")}}

    def concrete(self, group: str, piece=None) -> code.Concrete:
        return code.Concrete(self.grade(group, piece), self.gamma(
            group, piece),
                             self.rock(group, piece))

    def least_cover(self, group: str, piece=None) -> float:
        """What the code asks for the piece."""
        row = group if group in code.COVER else SORTS[group][0]
        return code.cover(row, self.exposure(group, piece),
                          self.grade(group, piece),
                          reduced=self["reduced_cover"])

    def cover(self, group: str, piece=None) -> float:
        """The nominal cover of the piece: the code's, or more when the user
        asked for it."""
        return max(self.least_cover(group, piece),
                   self._told("cover", group, piece, 0.0),
                   self.own(piece).get("cover") or 0.0)

    def over_cover(self, group: str, piece=None) -> float:
        """The cover of the top bars of a slab: of their own, or the one
        below."""
        own = self["cover"].get("slab_over") or 0.0
        return max(self.least_cover(group, piece), own) if own \
            else self.cover(group, piece)

    def lost(self, kind: str) -> float:
        """The part of the steel of that kind of piece lost in cutting."""
        return self["losses"].get(kind, self["waste"])

    def in_deck(self, where: str) -> float:
        """The cover of a bar in the ribs of a composite slab: over the sheet
        (``low``) or beside it (``side``)."""
        return self["cover"].get(f"deck_{where}") or IN_DECK

    def told(self, every: bool = False) -> list[tuple[str, str]]:
        """The groups, and the sorts that are in the work with a concrete or
        a cover of their own — or ``every`` one —: ``(key, words)``."""
        there = set(self.sorts.values())
        return [*GROUPS.items(), *(
            (k, words) for k, (group, words) in SORTS.items() if k in there
            and (every or k != "pile" and (self.grade(k), self.cover(k)) != (
                self.grade(group), self.cover(group))))]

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
    return None if kept is None else Criteria(kept, sorts_of(scene.bim))


def sorts_of(link) -> dict:
    """The sort of each piece of the model that has one."""
    if link is None or not link.has_project:
        return {}
    now = link.project["revision"]
    known = getattr(link, "sorts", None)
    if known is None or known[0] != now and link.awake:
        kinds = {t["id"]: t for t in link.project["types"]}
        slabs: dict = {}

        def slab(kind):
            if kind not in slabs:
                slabs[kind] = SYSTEMS.get((link.query("type_get", type=kind)[
                    "params"].get("system") or {}).get("kind"))
            return slabs[kind]
        of = {"wall": lambda t: "wall", "stair": lambda t: "stair",
              "pile": lambda t: "pile", "floor": slab, "foundation":
              lambda t: {"Slab": "raft", "PileCap": "cap"}.get(
                  kinds[t]["sort"])}
        out = {n: of[r["category"]](r["type"]) for n, r in link.project[
            "elements"].items() if r["category"] in of}
        known = link.sorts = now, {n: k for n, k in out.items() if k}
    return known[1]


def shown(scene) -> Criteria:
    """The criteria of the document, or those proposed."""
    return of(scene) or Criteria()


# ---- what the code does not allow ------------------------------------------------

def class_name(k: int) -> str:
    return ("I", "II", "III", "IV")[k - 1]


def name_of(key: str) -> str:
    return GROUPS.get(key) or SORTS[key][1]


def _cm(value: float) -> str:
    return localized(f"{value * 100:.2f}".rstrip("0").rstrip(".")) + " cm"


def _mm(value: float) -> str:
    return localized(f"{value * 1000:.1f}".rstrip("0").rstrip(".")) + " mm"


def refusal(criteria: Criteria) -> str | None:
    """The first thing in ``criteria`` the code does not allow; None when it
    allows them."""
    pieces = [(g, None) for g in (*GROUPS, *SORTS) if g != "pile"] + [
        (own["group"], n) for n, own in criteria["pieces"].items()]
    for group, piece in pieces:
        grade, k = criteria.grade(group, piece), criteria.exposure(group,
                                                                   piece)
        where = tr(name_of(group)) + (f" [{piece}]" if piece else "")
        if grade not in code.GRADES:
            return tr("{where}: C{grade} is out of the classes taken on, C20 "
                      "to C50 (NBR 6118, 8.2.1)", where=where, grade=grade)
        if grade < code.LEAST_GRADE[k]:
            return tr("{where}: C{grade} is below C{least}, the least in "
                      "class {k} of aggressiveness (NBR 6118, Table 7.1)",
                      where=where, grade=grade, least=code.LEAST_GRADE[k],
                      k=class_name(k))
        nominal = criteria.cover(group, piece)
        gravel = criteria.aggregate(group, piece)
        if gravel > code.most_aggregate(nominal) + 1e-9:
            return tr("{where}: gravel of {size} is over 1.2 times the cover "
                      "of {cover} (NBR 6118, 7.4.7.6)", where=where,
                      size=_mm(gravel), cover=_cm(nominal))
    d = criteria["design"]
    if d["model"] not in (1, 2) or not 30 <= d["angle"] <= 45:
        return tr("The struts turn from 30° to 45° (NBR 6118, 17.4.2.3)")
    if not .75 - 1e-9 <= d["redistribute"] <= 1:
        return tr("No more than 25 % of the moment over a support may be "
                  "taken off (NBR 6118, 14.6.4.3)")
    if not 0 <= d["short"] <= .05 + 1e-9:
        return tr("The steel of a beam may be short by 5 % at the most")
    every = criteria.steels(True)
    if any(not 0 < s["fy"] <= 450 or s["fu"] < (1.08 if s.get("bent")
                                                else 1.15) * s["fy"]
           for s in criteria["steels"].values()):
        return tr("A steel yields at 450 MPa at the most and breaks at no "
                  "less than 1.15 times that (NBR 8800:2024, 4.6.2.2.1), or 1.08 "
                  "times when it is bent from a sheet (NBR 14762:2010, 4.1.1)")
    if criteria["steel"] not in criteria.steels() or criteria["metal"][
            "cold"] not in every or any(
            own.get("steel", "MR250") not in every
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
    shield = f["steel"]
    if shield["kind"] not in SHIELDS or min(
            shield[k] for k in ("k", "c", "rho", "least")) < 0:
        return tr("What protects the steel is not one of the list")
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
    if not 0 <= b["alike"] <= 1 or max(b["part_top"], b["part_low"], b[
            "pull"]) > 1 or b["pull"] < 0:
        return tr("A part goes from 0 to 100 %")
    if b["skin"]["from"] > code.BEAM_SKIN + 1e-9 or b["skin"]["apart"] \
            > code.SKIN_APART + 1e-9:
        return tr("Beams over 60 cm have skin bars, no more than 20 cm apart "
                  "(NBR 6118:2023, 17.3.5.2.3 and 18.3.5)")
    if not .9 - 1e-9 <= k["walls"] <= 1 + 1e-9:
        return tr("At least 90 % of the points of a wall have to do")
    if any(0 < criteria["beam"][k] < 8 for k in ("least_low", "least_top")):
        return tr("P·L²/8 is all a span has: the least moments go from there "
                  "down")
    if criteria["stair"]["into"] < .10:
        return tr("The bars of a stair go 10 cm past a fold at the least "
                  "(NBR 6118:2023, 9.4.2.5)")
    b = criteria["slab"]
    if max(b["low"], b["top"]) > .04 or max(b["other"], b["over"], b[
            "rim"]) > 1 or not .01 - 1e-9 <= b["step"] <= .50:
        return tr("A part goes from 0 to 100 %")
    if not all(n["stem"].strip() for n in criteria["names"].values()):
        return tr("The names of the pieces begin with a letter")
    if not 0 < criteria["twist"] <= 1 or not 0 < criteria["head"] <= 1:
        return tr("A part goes from 0 to 100 %")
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
            if steel == "CA-25" and use not in STIRRUPS:
                return tr("{where}: smooth bars pulled take a hook half round "
                          "at each end (NBR 6118, 9.4.2.1 and 9.4.2.3), which "
                          "the bars of the program do not have: CA-25 is for "
                          "stirrups", where=tr(name))
            if steel == "CA-25" and criteria["hook"] < 135:
                return tr("{where}: smooth bars take no hooks at a right "
                          "angle (NBR 6118, 9.4.6.1)", where=tr(name))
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
                   "footing", "exposures", "gravel", "rocks", "slab",
                   "names", "losses", "hard", "steels", "beta", "stair"):
            out[key] = {k: v for k, v in {**out.get(key, {}), **value
                                          }.items() if v is not None}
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
    new, notes = Criteria(_merged({**SUGGESTED, **criteria.data}, change),
                          criteria.sorts), []
    if {"exposure", "dry_inside", "exposures"} & set(change):
        for group in (*GROUPS, *(k for k in SORTS if k != "pile")):
            least = code.LEAST_GRADE[new.exposure(group)]
            if new.grade(group) < least:
                notes.append(tr(
                    "{where}: C{grade} raised to C{least}, the least in class "
                    "{k} (NBR 6118, Table 7.1)", where=tr(name_of(group)),
                    grade=new.grade(group), least=least,
                    k=class_name(new.exposure(group))))
                new = Criteria(_merged(new.data, {"grade": {group: least}}),
                               criteria.sorts)
    if why := refusal(new):
        raise Refused(why)
    return new, notes


def replaced(criteria: Criteria, data: dict | None = None) -> Criteria:
    """Those of ``data`` in place of all of ``criteria`` â€” the ones the
    program proposes, when none is given â€”; what single pieces have of their
    own stays."""
    new = Criteria({**copy.deepcopy(SUGGESTED), **copy.deepcopy(data or {}),
                    "pieces": criteria["pieces"]}, criteria.sorts)
    if why := refusal(new):
        raise Refused(why)
    return new


def pruned(criteria: Criteria, there) -> Criteria:
    """``criteria`` without what was kept for pieces that are not ``there``
    any more (their numbers, as texts)."""
    pieces = {n: own for n, own in criteria["pieces"].items() if n in there}
    return criteria if len(pieces) == len(criteria["pieces"]) else Criteria(
        {**criteria.data, "pieces": pieces}, criteria.sorts)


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
    it neither settles beside them nor leaves them free. ``gust``: how many
    times that pressure it takes with the wind as the main action, 1.15 when
    it is not said; ``shock``: the pressure it takes in an earthquake, when it
    is another; ``grip``: what it holds the concrete by, kN/m². What is not there was not given, and nothing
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
