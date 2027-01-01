# SPDX-License-Identifier: GPL-3.0-or-later
"""What the BIM tabs place and do, as a table: for each thing the engine's
command, the gesture that gives its points (tools/bim_place.py), the fields
on the tool's line and the types it may take. ``ACTIONS`` are done at once,
to what is selected or to the whole level."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from core import bim_types, steel_code
from core.bim_link import BimCommand, element_id, number
from core.history import CommandRejected
from core.i18n import tr
from core.units import localized

PLUMBING = ("cold_water", "hot_water", "sanitary", "vent", "rainwater")
CIRCUITS = ("power", "lighting", "data")


@dataclass(frozen=True)
class Option:
    """A field on the tool's line. ``kind``: ``length`` (metres), ``percent``,
    ``count``, ``check``, ``choice`` (``choices``: ``((value, words), …)``) or
    ``system`` (``choices``: the kinds of system). None: the engine's own
    default."""
    key: str
    label: str
    kind: str = "length"
    default: object = None
    choices: tuple = ()


@dataclass(frozen=True)
class Place:
    #: ``point``, ``line`` (two), ``chain`` (line after line), ``way`` (two:
    #: where it starts and where to), ``path``, ``outline`` or ``host`` (on
    #: the element of ``host`` under the cursor).
    gesture: str
    command: str
    #: The types it takes: a category, or ``category:sort``.
    category: str
    #: What the points are called in the command.
    at: tuple = ()
    options: tuple = ()
    fixed: dict = field(default_factory=dict)
    host: str = ""
    #: Whether it goes up to the next level, and turns with the arrows.
    rises: bool = False
    turns: bool = False
    #: Whether its command takes a type.
    typed: bool = True
    #: Whether it is drawn in the open drawing (a plan, an elevation, a
    #: section), whose own coordinates its points then have.
    drawn: bool = False
    #: Whether it finds its place on walls and grid lines (core/bim_fit.py).
    fits: bool = False
    #: The category of the one selected element that it changes.
    on: str = ""
    #: What makes its command's arguments out of the fields of its line and
    #: its points, when they are not the command's own.
    ready: object = None

    @property
    def fields(self) -> tuple:
        """All the fields of its line."""
        if self.drawn or self.host or self.on:
            return self.options
        mine = {o.key for o in self.options}
        return (LEVEL, *((TOP,) if self.rises else ()),
                *((HEIGHT,) if self.rises and self.fits
                  and "height" not in mine else ()),
                *((FIT,) if self.fits else ()), *self.options)


_TURN = Option("turn", "Turns", "choice", "left",
               (("left", "Left"), ("right", "Right")))
#: The level it stands on and the one it goes up to; none said, those of the
#: view and the next one up.
LEVEL = Option("level", "Level", "level")
TOP = Option("top_level", "Up to", "level")
HEIGHT = Option("height", "Height")
FIT = Option("fit", "On the wall", "choice", "auto", (
    ("auto", "By the cursor"), ("line", "On its line"),
    ("face", "Level with its face"), ("free", "Free")))
_ABOVE = Option("offset", "Height above the level")
_MATERIAL = Option("sort", "Material", "choice", "Concrete", (
    ("Concrete", "Concrete"), ("Steel", "Steel"), ("Timber", "Timber")))
_FRAME = Option("material", "Material", "choice", "steel", (
    ("steel", "Steel"), ("timber", "Timber")))



# ---- steel: what its commands are asked for ---------------------------------------
# The sizes start at those of NR-12, Annex III (ways of access to machines).

#: A grating's bars, metres, and what it weighs, kg/m², until the maker's is
#: given.
GRATING, GRATING_WEIGHT = .030, 30.0
CHECKERED = .00635
_DECK = Option("deck", "Floor", "choice", "plate", (
    ("plate", "Checkered plate"), ("grating", "Grating")))
_DECK_WEIGHT = Option("deck_weight", "Grating (kg/m²)", "count")


def _platform(given: dict, points) -> dict:
    """Two opposite corners: its length along the longer side."""
    (ax, ay), (bx, by) = points
    x, y = min(ax, bx), min(ay, by)
    long, wide = abs(bx - ax), abs(by - ay)
    if wide > long:
        given.update(origin=[round(x + long, 5), y], rotation=90.0,
                     length=wide, width=long)
    else:
        given.update(origin=[x, y], length=long, width=wide)
    grating = given.pop("deck", "plate") == "grating"
    given["deck_thickness"] = GRATING if grating else CHECKERED
    weight = given.pop("deck_weight", None)
    if grating:
        given["deck_weight"] = float(weight or GRATING_WEIGHT)
    if not given.pop("rails", True):
        given["guardrails"] = []
    return given


def _rack(given: dict, points) -> dict:
    given["start"], given["end"] = points
    given["tiers"] = [given.pop(k) for k in ("tier1", "tier2", "tier3")
                      if given.get(k)]
    return {k: v for k, v in given.items() if not k.startswith("tier")
            or k == "tiers"}


def _ladder(given: dict, points) -> dict:
    given["position"] = points[0]
    params = {"width": given.pop("width", .45)}
    cage = given.pop("cage", "auto")
    if cage != "auto":
        params["cage"] = float(cage == "yes")
    given["params"] = params
    return given


def _guardrail(given: dict, points) -> dict:
    given["path"] = points
    given["sizes"] = {k: given.pop(k) for k in ("height", "mid_rail",
                                                "toe_board") if k in given}
    return given


def _slope(given: dict, points) -> dict:
    given["low"], given["high"] = points
    return given


def _by_line(given: dict, points) -> dict:
    """A level line through two points, and the side it rises to: the slab
    stays as high as it is along it."""
    a, b, c = (np.array(p, float) for p in points)
    way = b - a
    if float(np.hypot(*way)) < 1e-3:
        raise CommandRejected(tr("The two points are the same"))
    out = np.array((-way[1], way[0])) / float(np.hypot(*way))
    side = float((c - a) @ out)
    if abs(side) < 1e-3:
        raise CommandRejected(tr("Click beside the line, where it rises"))
    given["low"], given["high"] = a.tolist(), (a + out * math.copysign(
        1.0, side)).tolist()
    given["rise"] = given.pop("slope") / 100
    return given


def _beam(given: dict, points) -> dict:
    """Its line moved aside, to its left."""
    a, b = (np.array(p, float) for p in points)
    off = given.pop("aside", None) or 0.0
    way = b - a
    if off and float(np.hypot(*way)) > 1e-6:
        move = np.array((-way[1], way[0])) / float(np.hypot(*way)) * off
        a, b = a + move, b + move
    given["start"], given["end"] = a.tolist(), b.tolist()
    return given


def _three(given: dict, points) -> dict:
    """Three points of the slab's top, each at its height."""
    given["points"] = [[*p, given.pop(k) or 0.0]
                       for p, k in zip(points, ("z1", "z2", "z3"))]
    return given


#: ``(icon, name, what to do)`` of each of them, in English.
WORDS = {
    "slab_slope": ("ramp", "Sloping Slab", "With the slab selected, click "
                   "where it is low and then where it is high."),
    "slab_line": ("ramp", "Slab by a Level Line", "With the slab selected, "
                  "click two points of the line that stays level and then the "
                  "side it rises to."),
    "slab_three": ("ramp", "Slab by Three Points", "With the slab selected, "
                   "click three points of its top, each at the height said "
                   "above."),
    "platform": ("floor", "Steel Platform", "Click two opposite corners: "
                 "columns, beams, joists, floor and guardrail are made at "
                 "once."),
    "pipe_rack": ("grid-frame", "Pipe Rack", "Click the middle of the first "
                  "portal and that of the last one."),
    "ladder": ("stair", "Vertical Ladder", "Click its foot; arrows turn it. "
               "The wall is behind the rungs."),
    "guardrail": ("railing", "Steel Guardrail", "Click the points of the "
                  "guardrail; Enter or a double click ends it."),
    "steel_stair": ("stair", "Steel Stair", "Click where the stair starts "
                    "and then where it goes: it climbs to the next "
                    "level."),
    "concrete_stair": ("stair", "Concrete Stair", "Click where the stair "
                       "starts and then where it goes: flights and landings "
                       "on a slab, which the calculation reads."),
    "niche": ("niche", "Niche", "Click the point of a wall where the niche "
              "goes."),
    "stair": ("stair", "Stair", "Click where the stair starts and then where "
              "it goes: it climbs to the next level."),
    "ramp": ("ramp", "Ramp", "Click where the ramp starts and then where it "
             "goes: it climbs to the next level."),
    "railing": ("railing", "Railing", "Click the points of the railing; "
                "Enter or a double click ends it."),
    "separator": ("room-separator", "Room Separator", "Click the two ends of "
                  "the line that divides two rooms without a wall."),
    "sweep": ("sweep", "Sweep", "Click the points the profile follows; Enter "
              "or a double click ends it."),
    "shaft": ("shaft", "Shaft", "Draw the shaft corner by corner: it opens "
              "every floor up to the last level."),
    "grid": ("grid", "Grid Line", "Click the two ends of the grid line; the "
             "names go on by themselves."),
    "component": ("component", "Component", "Click where it goes; arrows "
                  "turn it."),
    "column": ("column", "Column", "Click where each column stands; arrows "
               "turn it."),
    "beam": ("beam", "Beam", "Click the two ends of each beam, one after "
             "the other."),
    "truss": ("truss", "Truss", "Click the two supports of the truss."),
    "bracing": ("brace", "Bracing", "Click the two columns of the bay."),
    "steel_building": ("steel-building", "Steel Building", "Click the first "
                       "corner: frames, purlins and girts are made at "
                       "once."),
    "footing": ("footing", "Pad Footing", "Click where each footing goes; "
                "arrows turn it."),
    "strip_footing": ("strip-footing", "Strip Footing", "Click the ends of "
                      "each strip, one after the other."),
    "raft": ("foundation-slab", "Foundation Slab", "Draw the outline of the "
             "slab corner by corner; Enter closes it."),
    "pile": ("rebar-pile", "Pile", "Click where each pile goes."),
    "pile_cap": ("rebar-pile-cap", "Pile Cap", "Click where each cap goes: its "
                 "piles come with it."),
    "pipe": ("pipe", "Pipe", "Click the ends of each pipe, one after the "
             "other: the fittings come by themselves."),
    "riser": ("arrow-left", "Riser", "Click where the vertical pipe goes and "
              "say its two heights."),
    "valve": ("valve", "Valve", "Click the point of a pipe where the valve "
              "goes."),
    "fixture": ("plumbing-fixture", "Plumbing Fixture", "Click where the "
                "fixture goes; arrows turn it."),
    "conduit": ("conduit", "Conduit", "Click the ends of each conduit, one "
                "after the other."),
    "cable_tray": ("cable-tray", "Cable Tray", "Click the ends of each tray, "
                   "one after the other."),
    "device": ("outlet", "Electrical Device", "Click where the outlet, the "
               "switch, the light or the board goes; arrows turn it."),
    "rack": ("rack", "Rack", "Click where the rack goes; arrows turn it."),
    "data_outlet": ("data-outlet", "Data Outlet", "Click where the outlet "
                    "goes: it is cabled to the rack."),
    "lps_conductor": ("lightning-conductor", "Lightning Conductor", "Click "
                      "the ends of each conductor: it lies on the roof."),
    "down_conductor": ("arrow-left", "Down Conductor", "Click where the "
                       "conductor goes down."),
    "air_terminal": ("air-terminal", "Air Terminal", "Click where each rod "
                     "goes on the roof."),
    "dimension": ("dimension", "Dimension in the Drawing", "Click the two "
                  "points and then where the dimension line goes."),
    "note": ("text", "Note in the Drawing", "Click where the text goes."),
    "detail_line": ("detail-line", "Detail Line", "Click the points of the "
                    "line; Enter or a double click ends it."),
    "region": ("filled-region", "Filled Region", "Draw the region corner by "
               "corner; Enter closes it."),
    "mask": ("masking-region", "Masking Region", "Draw what is to be hidden "
             "corner by corner; Enter closes it."),
    "cloud": ("revision-cloud", "Revision Cloud", "Draw round what changed "
              "corner by corner; Enter closes it."),
    "level_mark": ("level-mark-plan", "Level Mark", "Click the point whose "
                   "level is written."),
    "callout": ("callout", "Callout", "Click two opposite corners: that part "
                "gets a view of its own, larger."),
    "interior": ("elevation", "Interior Elevations", "Click inside a room: "
                 "each of its sides gets an elevation."),
    "earth_electrode": ("earth-electrode", "Earth Electrode", "Click where "
                        "each rod is driven."),
}

_STAIR_SHAPE = Option("shape", "Shape", "choice", "straight_landing", (
    ("straight", "Straight"), ("straight_landing", "Straight with landing"),
    ("l_shaped", "L-shaped"), ("u_shaped", "U-shaped"),
    ("three_flight", "Three flights")))

_STAIR_ANY = Option("shape", "Shape", "choice", "straight", (
    ("straight", "Straight"), ("straight_landing", "Straight with landing"),
    ("l_shaped", "L-shaped"), ("u_shaped", "U-shaped"),
    ("three_flight", "Three flights"), ("spiral", "Spiral")))
#: The shapes of a stair of concrete: those, and many flights that always turn
#: to one side.
_STAIR_CAST = Option("shape", "Shape", "choice", "straight", (
    *_STAIR_ANY.choices, ("half_turns", "Many flights, half turns"),
    ("quarter_turns", "Many flights, quarter turns")))


def flights(turn: float, many: int) -> list[dict]:
    """``many`` flights with a landing that turns as much after each but the
    last."""
    return [*({"turn": float(turn)} for _k in range(max(many, 2) - 1)), {}]

PLACES = {
    # ---- Steel
    "platform": Place("line", "steel_platform_create", "", ("corners",), (
        Option("height", "Height", "length", 3.0),
        Option("bays", "Bays", "count"),
        Option("joist_spacing", "Joists every", "length", 1.0), _DECK,
        _DECK_WEIGHT, Option("legs", "Columns of its own", "check", True),
        Option("rails", "Guardrail", "check", True)), ready=_platform),
    "pipe_rack": Place("line", "pipe_rack_create", "", ("start", "end"), (
        Option("width", "Width", "length", 3.0),
        Option("spacing", "Portals every", "length", 6.0),
        Option("tier1", "1st tier", "length", 4.5),
        Option("tier2", "2nd tier", "length", 6.0),
        Option("tier3", "3rd tier")), ready=_rack),
    "ladder": Place("point", "ladder_create", "", ("position",), (
        Option("height", "Height", "length", 3.0),
        Option("width", "Width", "length", .45),
        Option("cage", "Cage", "choice", "auto", (
            ("auto", "Over 3.5 m"), ("yes", "With"), ("no", "Without"))),
        Option("base_offset", "Height above the level")), turns=True,
        ready=_ladder),
    "guardrail": Place("path", "guardrail_create", "", ("path",), (
        Option("height", "Top rail", "length", 1.10),
        Option("mid_rail", "Middle rail", "length", .70),
        Option("toe_board", "Toe board", "length", .20),
        Option("base_offset", "Height above the level")),
        ready=_guardrail),
    "steel_stair": Place("way", "stair_create", "stair", ("start",), (
        _STAIR_SHAPE, _TURN, _DECK, _DECK_WEIGHT,
        Option("rails", "Guardrail", "check", True)), rises=True,
        typed=False),
    "concrete_stair": Place("way", "stair_create", "stair", ("start",), (
        _STAIR_CAST, _TURN, Option("width", "Width", "length", 1.20),
        Option("waist", "Slab", "length", .12),
        Option("tread", "Tread"), Option("risers", "Risers", "count"),
        Option("landing", "Depth of the landing"),
        Option("gap", "Well between the flights"),
        Option("flights", "Flights", "count", 3),
        Option("inner_radius", "Inner radius (spiral)", "length", 1.0),
        Option("winders", "Turning steps (L-shaped)", "count", 0)),
        rises=True, typed=False),
    # ---- Architecture
    "niche": Place("host", "niche_create", "niche", ("point",), host="wall"),
    "stair": Place("way", "stair_create", "stair", ("start",), (
        _STAIR_ANY, _TURN), rises=True),
    "ramp": Place("way", "ramp_create", "ramp", ("start",), (
        Option("shape", "Shape", "choice", "straight", (
            ("straight", "Straight"), ("l_shaped", "L-shaped"),
            ("u_shaped", "U-shaped"), ("spiral", "Spiral"))),
        _TURN, Option("slope", "Incline", "percent")), rises=True),
    "railing": Place("path", "railing_create", "railing", ("path",), (
        Option("base_offset", "Height above the level"),)),
    "separator": Place("chain", "room_separator_create", "roomseparator",
                       ("start", "end"), typed=False),
    "sweep": Place("path", "sweep_create", "sweep", ("path",), (
        Option("base_offset", "Height above the level"),
        Option("closed", "Closed", "check", False),
        Option("flip", "Other side", "check", False))),
    "shaft": Place("outline", "shaft_create", "shaft", ("outline",)),
    "grid": Place("line", "grid_create", "grid", ("start", "end"),
                  typed=False),
    "component": Place("point", "component_place", "component:Object",
                       ("position",), (
                           Option("base_offset", "Height above the level"),),
                       turns=True),
    # ---- Structure
    "slab_slope": Place("line", "floor_slope_set", "floor", (), (
        Option("rise", "Rises", "length", 1.0),), typed=False, on="floor",
        ready=_slope),
    "slab_three": Place("three", "floor_slope_set", "floor", (), (
        Option("z1", "Height of the 1st", "length", 0.0),
        Option("z2", "Height of the 2nd", "length", 0.0),
        Option("z3", "Height of the 3rd", "length", 1.0)), typed=False,
        on="floor", ready=_three),
    "slab_line": Place("three", "floor_slope_set", "floor", (), (
        Option("slope", "Incline", "percent", 2.0),), typed=False,
        on="floor", ready=_by_line),
    "column": Place("point", "column_create", "column", ("position",),
                    (_MATERIAL,), rises=True, turns=True, fits=True),
    "beam": Place("chain", "beam_create", "beam", ("start", "end"), (
        _MATERIAL, Option("top_offset", "Top above the level"),
        Option("lateral", "Drawn by", "choice", "center", (
            ("center", "Its axis"), ("left", "Its left face"),
            ("right", "Its right face"))),
        Option("aside", "Moved to the left")), ready=_beam),
    "truss": Place("line", "truss_create", "truss", ("start", "end"), (
        _FRAME, Option("height", "Height", "length", 1.2),
        Option("shape", "Shape", "choice", "flat", (
            ("flat", "Flat"), ("mono", "One slope"), ("gable", "Gable"))),
        Option("pattern", "Web", "choice", "pratt", tuple(
            (k, k.capitalize()) for k in ("pratt", "howe", "warren",
                                          "kingpost", "queenpost", "fink"))),
        Option("panels", "Panels", "count"),
        Option("copies", "Copies", "count", 1),
        Option("spacing", "Spacing", "length", 1.5))),
    "bracing": Place("line", "bracing_create", "bracing", ("start", "end"), (
        _FRAME, Option("pattern", "Pattern", "choice", "x", (
            ("x", "X"), ("diagonal", "Diagonal"), ("v", "V"),
            ("chevron", "Chevron"), ("k", "K"))),
        Option("stories", "Storeys", "count", 1))),
    "steel_building": Place("point", "steel_building_create", "", ("origin",),
                            (Option("span", "Span", "length", 20.0),
                             Option("bays", "Bays", "count", 5),
                             Option("bay_spacing", "Spacing", "length", 6.0),
                             Option("eave_height", "Height", "length", 6.0),
                             Option("slope_percent", "Incline", "percent",
                                    10.0),
                             Option("roof", "Roof", "choice", "gable", (
                                 ("gable", "Gable"),
                                 ("mono", "One slope")))), turns=True),
    "footing": Place("point", "footing_create", "foundation:Pad",
                     ("position",), (Option("top_offset",
                                            "Top above the level"),),
                     turns=True),
    "strip_footing": Place("chain", "strip_footing_create",
                           "foundation:Strip", ("start", "end"), (
                               Option("top_offset", "Top above the level"),)),
    "raft": Place("outline", "foundation_slab_create", "foundation:Slab",
                  ("boundary",), (_ABOVE,)),
    "pile": Place("point", "pile_create", "pile", ("position",), (
        Option("length", "Length", "length", 12.0),
        Option("cut_off", "Head above the level"))),
    "pile_cap": Place("point", "pile_cap_create", "foundation:PileCap",
                      ("position",), (Option("top_offset",
                                             "Top above the level"),),
                      turns=True),
    # ---- Services
    "pipe": Place("chain", "pipe_create", "pipe", ("start", "end"), (
        Option("system", "System", "system", None, PLUMBING), _ABOVE,
        Option("slope", "Fall", "percent"),
        Option("end_offset", "End height"))),
    "riser": Place("point", "pipe_create", "pipe", ("start",), (
        Option("system", "System", "system", None, PLUMBING),
        Option("offset", "From", "length", 0.0),
        Option("end_offset", "To", "length", 3.0))),
    "valve": Place("host", "valve_place", "valve", ("point",), (
        Option("kind", "Kind", "choice", "gate", (
            ("gate", "Gate"), ("ball", "Ball"), ("check", "Check"),
            ("globe", "Globe"))),), host="pipe"),
    "fixture": Place("point", "component_place", "component:Fixture",
                     ("position",), turns=True),
    "conduit": Place("chain", "conduit_create", "conduit", ("start", "end"), (
        Option("circuits", "Circuit", "system", None, CIRCUITS), _ABOVE,
        Option("end_offset", "End height"))),
    "cable_tray": Place("chain", "cable_tray_create", "cabletray",
                        ("start", "end"), (
                            Option("circuits", "Circuit", "system", None,
                                   CIRCUITS), _ABOVE)),
    "device": Place("point", "component_place", "component:Device",
                    ("position",), (
                        Option("system", "Circuit", "system", None, CIRCUITS),
                        Option("base_offset", "Height above the level")),
                    turns=True),
    "rack": Place("point", "rack_place", "component:DeviceRack",
                  ("position",), turns=True),
    "data_outlet": Place("point", "data_outlet_place",
                         "component:DeviceDataOutlet", ("position",), (
                             Option("ports", "Jacks", "count", 2),),
                         turns=True),
    "lps_conductor": Place("chain", "lps_conductor_create",
                           "lightningconductor", ("start", "end"), (_ABOVE,)),
    "down_conductor": Place("point", "lps_conductor_create",
                            "lightningconductor", ("start",)),
    "air_terminal": Place("point", "air_terminal_place",
                          "component:DeviceAirTerminal", ("position",), (
                              Option("height", "Height", "length"),)),
    # ---- In the open drawing
    "dimension": Place("measure", "dimension_create", "dimension", ("a", "b"),
                       (Option("kind", "Measure", "choice", "aligned", (
                           ("aligned", "Aligned"),
                           ("horizontal", "Horizontal"),
                           ("vertical", "Vertical"), ("radial", "Radius"),
                           ("diameter", "Diameter"))),), drawn=True),
    "note": Place("point", "text_create", "text", ("position",),
                  (Option("width", "Width on paper (mm)", "count"),),
                  drawn=True),
    "detail_line": Place("path", "detail_line_create", "detailline",
                         ("curves",), (Option("style", "Line", "choice",
                                              "thin", (
                             ("thin", "Thin"), ("medium", "Medium"),
                             ("wide", "Wide"), ("dashed", "Dashed"),
                             ("center", "Center"), ("dotted", "Dotted"))),),
                         typed=False, drawn=True),
    "region": Place("outline", "filled_region_create", "filledregion",
                    ("curves",), drawn=True),
    "mask": Place("outline", "masking_region_create", "", ("curves",),
                  drawn=True),
    "cloud": Place("outline", "revision_cloud_create", "", ("curves",),
                   drawn=True),
    "level_mark": Place("point", "level_mark_create", "levelmark",
                        ("position",), (Option(
                            "spot", "Writes", "choice", "elevation", (
                                ("elevation", "Elevation"),
                                ("coordinates", "Coordinates"),
                                ("slope", "Incline"))),), drawn=True),
    "callout": Place("line", "callout_create", "", ("rect",), drawn=True),
    "interior": Place("point", "interior_elevations_create", "",
                      ("position",)),
    "earth_electrode": Place("point", "earth_electrode_place",
                             "component:DeviceEarthElectrode", ("position",),
                             (Option("length", "Length", "length"),)),
}


def category_of(place: Place, values: dict) -> str:
    """The types it takes now: those of the material chosen."""
    sort = values.get("sort")
    return f"{place.category}:{sort}" if sort else place.category


def level_of(scene, chosen: int | None) -> float | None:
    """The height of the level ``chosen`` on a tool's line; None for none."""
    link = scene.bim
    if chosen is None or link is None or not link.awake:
        return None
    return next((lv["z"] for lv in link.levels() if lv["id"] == chosen),
                None)


def place(what: Place, points, z: float, values: dict, *, angle: float = 0.0,
          host: str | None = None, view: int | None = None) -> BimCommand:
    """The command that makes it. ``points`` (x, y): as many as its gesture
    gives; ``values``: the fields of its line; ``host``: the element it goes
    on; ``view``: the drawing it is in."""
    flat = [[round(float(x), 5), round(float(y), 5)] for x, y in points]

    def work(link, scene):
        level = next((lv for lv in link.levels()
                      if lv["id"] == values.get("level")),
                     None) or link.level_at(scene, z)
        given = {k: v for k, v in values.items()
                 if k not in ("sort", "fit") and v is not None}
        if given.get("circuits") is not None:
            given["circuits"] = [given["circuits"]]
        given.update(what.fixed)
        steel = {k: given.pop(k, None) for k in ("deck", "deck_weight",
                                                 "rails")} if (
            what is PLACES["steel_stair"]) else {}
        cast = {k: given.pop(k, None) for k in ("width", "waist")} if (
            what is PLACES["concrete_stair"]) else {}
        if cast:                          # each shape takes only its own
            many = int(given.pop("flights", None) or 3)
            turn = {"half_turns": 180.0, "quarter_turns": 90.0}.get(
                given.get("shape"))
            if turn:
                given.update(shape="free", legs=flights(turn, min(many, 12)))
                if given.get("landing"):
                    for leg in given["legs"][:-1]:
                        leg["landing"] = given["landing"]
            if given.get("shape") not in ("straight_landing", "u_shaped"):
                given.pop("landing", None)
            if given.get("shape") not in ("u_shaped", "free"):
                given.pop("gap", None)
            if given.get("shape") != "spiral":
                given.pop("inner_radius", None)
            if given.get("shape") != "l_shaped" or not given.get("winders"):
                given.pop("winders", None)
        if what.drawn:
            given["parent" if what.command == "callout_create"
                  else "view"] = view
        elif what.host:
            given[what.host] = number(host)
        elif what.on:
            ids = bim_types.selected_ids(scene, what.on)
            if len(ids) != 1:
                raise CommandRejected(tr("Select one slab first"))
            given["id"] = ids[0]
        else:
            given["level"] = level["id"]
        kind = _type(link, what, values)
        if kind is not None:
            given["type"] = kind
        if what.category == "pipe" and "system" not in given:
            given["system"] = _system_for(link, kind)
        if what.ready is not None:
            given = what.ready(given, flat)
        elif what.at == ("curves",):
            ends = flat[1:] + (flat[:1] if what.gesture == "outline" else [])
            given["curves"] = [{"kind": "line", "start": a, "end": b}
                               for a, b in zip(flat, ends)]
        elif what.gesture == "measure":
            given.update(_measure(flat, given))
        elif len(what.at) == 1 and what.gesture in ("path", "outline",
                                                    "line"):
            given[what.at[0]] = flat
        else:
            given.update(zip(what.at, flat))
        if what.gesture == "way":
            (ax, ay), (bx, by) = flat[:2]
            given["direction"] = round(float(np.degrees(np.arctan2(
                by - ay, bx - ax))), 4)
        if what.rises and "top_level" not in given and not (
                what.fits and "height" in given):
            given["top_level"] = link.top_of(level)
        if what.category == "beam" and "top_offset" not in given and any(
                lv["z"] < level["z"] for lv in link.levels()):
            # On a floor above, its top is at that floor; on the ground the
            # engine puts it over the storey.
            given["top_offset"] = 0.0
        if what.turns and angle:
            given["rotation"] = angle
        if steel:
            given["type"] = steel_stair_type(link, steel)
        if cast:
            given["type"] = concrete_stair_type(link, scene, **cast)
        made = link.run(what.command, **given)
        if steel or what is PLACES["ladder"]:
            step.notes = _access_notes(link, what.command, given, made)
        if steel and steel["rails"]:
            sides = link.run("stair_railings_add", id=made["id"])
            link.run("guardrail_create", railings=_numbers(sides))
        if what.fits and given.get("height"):
            # The engine takes it up to the level above, when there is one.
            link.run("element_set", id=made["id"], params={
                "top": "Unconnected", "height": given["height"]})
        return made_by(link, made)
    step = BimCommand(work)
    return step


def _numbers(answer) -> list[int]:
    """The numbers an answer lists, whatever it calls them."""
    if isinstance(answer, dict):
        for v in answer.values():
            if isinstance(v, list) and v:
                answer = v
                break
    return [n["id"] if isinstance(n, dict) else n for n in answer
            if isinstance(n, (int, dict))]


def steel_stair_type(link, steel: dict) -> int:
    """The type of a steel stair, by NR-12, Annex III, 11: of steel whatever
    the project has, with treads of checkered plate or grating."""
    grating = {"grating": float(steel.get("deck_weight") or GRATING_WEIGHT)
               } if steel.get("deck") == "grating" else {}
    return link.run("steel_stair_type_create", **grating)["type"]


def concrete_stair_type(link, scene, width: float, waist: float) -> int:
    """The type of a stair cast in place of that width, on a slab that
    thick."""
    types = [t["id"] for t in link.types("stair")]
    rows = {n: bim_types.read(link, n)["params"] for n in types}
    for n, p in rows.items():
        if p["build"]["construction"] == "CastInPlace" and abs(
                p["build"]["waist"] - waist) < 1e-4 and abs(
                    p["width"] - width) < 1e-4:
            return n
    like = next(n for n, p in rows.items() if p["material"] == "Concrete")
    return bim_types.make(
        link, scene, like, f"{tr('Concrete Stair')} {width * 100:.0f} x "
        f"{waist * 100:.0f} cm", width=width, build={
            **rows[like]["build"], "construction": "CastInPlace",
            "waist": waist})


def _access_notes(link, name: str, given: dict, made) -> list[str]:
    """What NR-12, Annex III, asks of an access that it does not have."""
    notes = []
    if name == "ladder_create":
        height, width = given.get("height") or 3.0, given["params"]["width"]
        if height > 10.0 + 1e-6:
            notes.append(tr("NR-12, Annex III, 13: a ladder is of 10 m at "
                            "most without a landing; this one has {h} m",
                            h=localized(f"{height:g}")))
        if not .40 - 1e-6 <= width <= .60 + 1e-6:
            notes.append(tr("NR-12, Annex III, 13: a ladder is 0.40 to 0.60 m "
                            "wide"))
    else:
        flight = max(link.query("stair_check", id=made["id"])["flights"])
        if flight > 3.0 + 1e-6:
            notes.append(tr("NR-12, Annex III, 11: a landing every 3 m at "
                            "most; a flight here goes up {h} m",
                            h=localized(f"{round(flight, 2):g}")))
    return notes


def _measure(points, given: dict) -> dict:
    """The dimension between the first two points, its line through the
    third."""
    a, b, at = (np.array(p) for p in points)
    kind = given["kind"]
    if kind in ("radial", "diameter"):
        return {"a": points[0], "b": points[1]}
    way = {"horizontal": np.array((1.0, 0.0)),
           "vertical": np.array((0.0, 1.0))}.get(kind, b - a)
    if (b - a) @ way < 0:
        way = -way
    way = way / (np.linalg.norm(way) or 1.0)
    out = {"a": points[0], "b": points[1], "offset": round(float(
        way[0] * (at - a)[1] - way[1] * (at - a)[0]), 5)}
    if kind != "aligned":
        out.update(kind="linear", direction=kind)
    return out


def _system_for(link, kind: int) -> int | None:
    """The system of a pipe of that type when none was chosen: the drains for
    the drain series, else the cold water."""
    series = bim_types.read(link, kind)["params"].get("series") or ""
    wanted = "sanitary" if "ESG" in series else "cold_water"
    return next((s["id"] for s in link.query("systems_list")
                 if s["kind"] == wanted), None)


def _type(link, what: Place, values: dict) -> int | None:
    if not what.category or not what.typed:
        return None
    category = category_of(what, values)
    kind = bim_types.next_type(link, category)
    if kind is None and values.get("sort"):
        kind = link.run("structural_type_for", category=what.category,
                        material=values["sort"].lower())["id"]
    return kind


def made_by(link, answer) -> list:
    """The ids of what a command made."""
    if isinstance(answer, dict):
        if isinstance(answer.get("created"), list):
            answer = answer["created"]
        elif isinstance(answer.get("members"), list):
            answer = answer["members"]
        elif isinstance(answer.get("id"), int):
            answer = [answer["id"]]
        elif isinstance(answer.get("columns"), list):
            # A frame made at once: all of it.
            answer = [n for v in answer.values() for n in (
                v if isinstance(v, list) else [v])]
        else:
            answer = next((v for v in answer.values() if isinstance(v, list)
                           and v and all(isinstance(n, int) for n in v)), [])
    return [link.id_of(n) for n in answer or () if isinstance(n, int)]


# ---- Done at once ------------------------------------------------------------

@dataclass(frozen=True)
class Action:
    command: str
    #: The category of the selected elements it is done to and what they are
    #: called in the command.
    of: str = ""
    given: str = ""
    #: How many must be selected; with 0 and none, all of the level.
    least: int = 0
    fixed: dict = field(default_factory=dict)
    #: Whether the command takes one element at a time.
    each: bool = False


#: Said of a category: any of them.
ANY = "*"

ACTIONS = {
    "pin": Action("elements_pin", ANY, "ids", 1, {"pinned": True}),
    "unpin": Action("elements_pin", ANY, "ids", 1, {"pinned": False}),
    "turn": Action("elements_turn", ANY, "ids", 1),
    "roof_unjoin": Action("roof_unjoin", "roof", "roof", 1, each=True),
    "columns_at_grids": Action("columns_at_grids"),
    "beams_on_grids": Action("beams_on_grids"),
    "beams_between": Action("beams_between_columns", "column", "columns", 2),
    "grid_frame": Action("grid_frame_create"),
    "footings_under": Action("footings_under_columns", "column", "columns"),
    "strips_under": Action("strip_footings_under_walls", "wall", "walls"),
    "caps_under": Action("pile_caps_under_columns", "column", "columns"),
    "tie_beams": Action("tie_beams_create", "foundation", "caps", 2),
    "slab_turn": Action("slab_span_set", "floor", "floors", 1,
                        {"turn": True}),
    **{f"beams_{k}": Action("beams_fit_slab", "beam", "beams", 1,
                            {"place": k})
       for k in ("under", "inverted", "flush")},
    "slab_supports": Action("slab_join_supports", "floor", "floors"),
    "number_marks": Action("structure_number"),
    # Steel joints with the usual sizes for each profile (core/steel_code.py).
    **{f"joint_{k}": Action("connections_create", kind.of, "members")
       for k, kind in steel_code.KINDS.items()},
    "timber_bolts": Action("connections_create", "beam", "members", 0,
                           {"kind": "timber_bolts"}),
    "hangers": Action("connections_create", "beam", "members", 0,
                      {"kind": "hanger"}),
    "steel_studs": Action("wall_framing_create", "wall", "walls", 1,
                          {"system": "light_steel"}),
    "wood_studs": Action("wall_framing_create", "wall", "walls", 1,
                         {"system": "wood"}),
    "rebar_typical": Action("rebar_typical", "column beam", "elements"),
    "rebar_walls": Action("wall_rebar_create", "wall", "walls", 1),
    "rebar_slabs": Action("slab_rebar_create", "floor foundation", "slabs",
                          1),
    "rebar_strips": Action("strip_rebar_create", "foundation", "strips"),
    "rebar_caps": Action("pile_cap_rebar_create", "foundation", "caps"),
    "rebar_piles": Action("pile_rebar_create", "pile", "piles"),
    "supports": Action("pipe_supports_create", "pipe", "pipes"),
    "trench": Action("trench_create", "pipe", "pipes", 1),
    "connect": Action("mep_connect", "component", "elements", 1),
    "size_pipes": Action("mep_size_apply"),
    "earth_ring": Action("earth_ring_create"),
}
#: ``(icon, name, what it does)`` of each of them, in English.
ACTION_WORDS = {
    "pin": ("pin", "Pin", "The selected elements stay where they are: they "
            "cannot be moved or deleted."),
    "unpin": ("unpin", "Unpin", "The selected elements can be moved again."),
    "turn": ("rotate", "Turn or Flip", "A quarter turn for columns and "
             "components; doors, windows and walls change sides."),
    "roof_unjoin": ("roof", "Unjoin Roofs", "The selected roof as it was "
                    "before it was joined."),
    "columns_at_grids": ("columns-at-grids", "Columns at Grids", "A column "
                         "at every crossing of the grid lines."),
    "beams_on_grids": ("beams-on-grids", "Beams on Grids", "A beam between "
                       "each two columns along the grid lines."),
    "beams_between": ("beams-between-columns", "Beams between Columns",
                      "Beams from one selected column to the next."),
    "grid_frame": ("grid-frame", "Grid Frame", "Columns and beams on the "
                   "grids, storey by storey."),
    "footings_under": ("footings-under-columns", "Footings under Columns",
                       "A footing under each selected column, or under all "
                       "those of the level."),
    "strips_under": ("strip-footing", "Strips under Walls", "A strip footing "
                     "under each selected wall, or under all those of the "
                     "level."),
    "caps_under": ("rebar-pile-cap", "Pile Caps under Columns", "A pile cap "
                   "with its piles under each column."),
    "tie_beams": ("beam", "Tie Beams", "Beams that tie the selected pile "
                  "caps, one to the next."),
    "slab_turn": ("rotate", "Turn the Slab", "The joists, panels or ribs of "
                  "the selected slabs run the other way."),
    "beams_under": ("beam", "Beams under the Slab", "The top of the selected "
                    "beams at the top of their slab."),
    "beams_inverted": ("beam", "Inverted Beams", "The selected beams rise "
                       "over their slab, flush with it below."),
    "beams_flush": ("beam", "Flush Beams", "The selected beams are as deep "
                    "as their slab."),
    "slab_supports": ("slab-supports", "Join Slabs to Supports", "Slabs, "
                      "beams and columns joined: the concrete counts once."),
    "number_marks": ("number-marks", "Number the Marks", "Beams, columns and "
                     "footings numbered in reading order."),
    **{f"joint_{k}": ("connection", kind.name, kind.about)
       for k, kind in steel_code.KINDS.items()},
    "timber_bolts": ("connection", "Timber Bolts", "Bolts where the timber "
                     "beams meet the columns."),
    "hangers": ("connection", "Hangers", "Hangers where a timber beam meets "
                "another."),
    "steel_studs": ("wall-framing", "Light Steel Frame", "The selected walls "
                    "framed in light steel."),
    "wood_studs": ("wall-framing", "Wood Frame", "The selected walls framed "
                   "in wood."),
    "rebar_typical": ("rebar", "Typical Reinforcement", "Bars and stirrups "
                      "for the beams and columns without any."),
    "rebar_walls": ("rebar", "Wall Reinforcement", "Bars in two directions "
                    "in the selected walls."),
    "rebar_slabs": ("rebar", "Slab Reinforcement", "A mesh in the selected "
                    "slabs."),
    "rebar_strips": ("rebar", "Strip Reinforcement", "Bars in the strip "
                     "footings."),
    "rebar_caps": ("rebar-pile-cap", "Pile Cap Reinforcement", "Bars in the "
                   "pile caps without any."),
    "rebar_piles": ("rebar-pile", "Pile Reinforcement", "Bars in the piles "
                    "without any."),
    "supports": ("pipe_supports", "Pipe Supports", "Supports along the "
                 "selected pipes, or along all those of the level."),
    "trench": ("trench", "Trench", "A trench along the selected pipes."),
    "connect": ("mep-connect", "Connect to Network", "The selected fixtures "
                "and devices connected to the nearest pipe or conduit."),
    "size_pipes": ("mep-sizing", "Apply Sizes", "Each pipe takes the size "
                   "its flow asks for."),
    "earth_ring": ("earth-ring", "Earth Ring", "A buried conductor round the "
                   "walls of the level."),
}
#: The actions whose command has no level to say.
_WHOLE = ("grid_frame_create", "mep_size_apply")


#: The actions that lay bars by the criteria of the project
#: (:mod:`core.rebar_code`): those of the typical reinforcement, with the
#: kinds of piece it is for.
REBAR = {"rebar_typical": ("column", "beam"), "rebar_slabs": ("slab", "raft"),
         "rebar_walls": (), "rebar_strips": (), "rebar_caps": (),
         "rebar_piles": ()}


def act(name: str, scene, z: float) -> BimCommand | str:
    """The command of an action, or why it cannot be done to what is
    selected."""
    what = ACTIONS[name]
    link = scene.bim
    groups = [g for g in bim_types.selected(scene)
              if what.of == ANY
              or link.row(element_id(g))["category"] in what.of.split()
              ] if what.of else []
    if len(groups) < what.least:
        return tr("Select first: {what}", what=tr(
            "elements") if what.of == ANY else ", ".join(
                link.names_of(c) for c in what.of.split()).lower())
    ids = [number(element_id(g)) for g in groups]
    if name.startswith("joint_"):
        return steel_code.Connect(
            name.removeprefix("joint_"), ids,
            level=None if ids else link.level_at(scene, z)["id"])
    if name in REBAR:
        from core import rebar_code
        level = link.level_at(scene, z)["id"]
        try:
            return rebar_code.typical(
                scene, ids, REBAR[name], level) if REBAR[name] else \
                rebar_code.others(scene, what.command, ids, level)
        except rebar_code.Needed as why:
            return str(why)

    def work(link, scene):
        given = dict(what.fixed)
        if what.each:
            for n in ids:
                link.run(what.command, **given, **{what.given: n})
            return None
        if ids:
            given[what.given] = ids
        elif what.command not in _WHOLE:
            given["level"] = link.level_at(scene, z)["id"]
        return made_by(link, link.run(what.command, **given))
    return BimCommand(work)
