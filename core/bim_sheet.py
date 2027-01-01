# SPDX-License-Identifier: GPL-3.0-or-later
"""The properties of the BIM engine's elements and views, in the groups and
with the names ConstructCraft gives them (views/property_table.py draws
them): what each has, what may be typed over and the command that changes
it."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from math import atan2, degrees, dist

from core import bim_types
from core.bim_link import (NOTHING, BimCommand, BimLink, element_id,
                           number)
from core.bim_walls import square_off
from core.i18n import tr
from core.units import fmt_len, localized

#: Values that differ between the elements selected.
VARIES = object()


@dataclass
class Row:
    """A line: its name, its value and how it is written — ``length``
    (metres), ``size`` (centimetres), ``percent`` (of a ratio), ``angle``,
    ``number``, ``text``, ``choice``, ``check``, ``color`` or ``info``.
    ``change(value)`` gives the command; without it the line is only read. A
    ``button``: ``(text, action)`` after the value, the action named for the
    panel."""

    name: str
    value: object
    kind: str = "info"
    change: object = None
    choices: tuple = ()
    button: tuple | None = None


@dataclass
class Section:
    key: str
    title: str
    rows: list = field(default_factory=list)
    #: ``[(material, m² or None, m³ or None)]`` shown with their colours.
    materials: list = field(default_factory=list)


def square(metres: float) -> str:
    """Quantities are read in m² and m³ whatever the drawing's unit is."""
    return localized(f"{metres:.2f} m²")


def cubic(metres: float) -> str:
    return localized(f"{metres:.3f} m³")


def _same(values):
    """The value they all have, or :data:`VARIES`."""
    values = list(values)
    first = values[0]
    return first if all(
        abs(v - first) < 1e-6 if isinstance(v, float)
        and isinstance(first, float) else v == first
        for v in values[1:]) else VARIES


class _Sheet:
    """The properties of some elements of one category."""

    def __init__(self, link: BimLink, scene, groups) -> None:
        self.link, self.scene, self.groups = link, scene, groups
        self.ids = [number(element_id(g)) for g in groups]
        self.all = [link.query("element_get", id=n) for n in self.ids]
        self.first = self.all[0]
        self.category = self.first["category"]

    def word(self, key: str, **given) -> str:
        text = self.link.word(key)
        for name, value in given.items():
            text = text.replace(f"{{ ${name} }}", str(value))
        return text

    def section(self, key: str, rows, word=None, **more) -> Section:
        return Section(key, word or self.word("section-" + key),
                       [r for r in rows if r is not None], **more)

    # ---- values ---------------------------------------------------------------
    def value(self, key: str, where: str = "params"):
        return _same(e[where].get(key) for e in self.all)

    def total(self, key: str) -> float:
        return sum(e["derived"].get(key) or 0.0 for e in self.all)

    def set(self, **params) -> BimCommand:
        ids = self.ids
        return BimCommand(lambda link, _scene: link.run(
            "elements_set", ids=ids, params=params))

    def param(self, key: str, word: str, kind: str = "length",
              choices=()) -> Row | None:
        """A field of theirs that may be typed over."""
        if key not in self.first["params"]:
            return None
        return Row(self.word(word), self.value(key), kind,
                   lambda v: self.set(**{key: v}), choices)

    # ---- what most have -------------------------------------------------------
    def level(self, word: str = "prop-level") -> Row:
        ids = self.ids

        def move(level):
            return BimCommand(lambda link, _scene: link.run(
                "elements_set", ids=ids, level=level))
        return Row(self.word(word), _same(e["level"]["id"] for e in self.all),
                   "choice", move, self.levels())

    def levels(self) -> tuple:
        return tuple((lv["id"], lv["name"])
                     for lv in reversed(self.link.levels()))

    def top(self) -> list[Row]:
        """The top constraint, and the offset or the height it leaves."""
        def reach(**params):
            """A wall told how far up it goes leaves its drawn outline."""
            ids = self.ids

            def work(link, _scene):
                for n in ids:
                    square_off(link, n)
                link.run("elements_set", ids=ids, params=params)
            return BimCommand(work)

        def to(level):
            return reach(top={"Level": {"level": level, "offset": 0.0}}
                         if level else "Unconnected")
        tops = [e["params"]["top"] for e in self.all]
        levels = _same(t["Level"]["level"] if isinstance(t, dict) else 0
                       for t in tops)
        rows = [Row(self.word("prop-top-constraint"), levels, "choice", to,
                    ((0, self.word("top-unconnected")), *(
                        (n, name) for n, name in self.levels())))]
        if levels:
            offset = (VARIES if levels is VARIES else _same(
                t["Level"]["offset"] for t in tops))
            rows.append(Row(
                self.word("prop-top-offset"), offset, "length",
                None if levels is VARIES else lambda v: reach(
                    top={"Level": {"level": levels, "offset": v}})))
        else:
            height = self.param("height", "prop-unconnected-height")
            height.change = lambda v: reach(height=v)
            rows.append(height)
        return rows

    def structural(self) -> Section | None:
        if "structural" not in self.first["params"]:
            return None
        return self.section("structural", [
            self.param("structural", "prop-structural", "check")])

    def height(self) -> object:
        return self._extent(2)

    def _extent(self, axis: int) -> object:
        out = []
        for n in self.ids:
            shown = self.link.shown.get(self.link.id_of(n))
            if shown is None:
                return "—"
            z = shown.points[:, axis]
            out.append(round(float(z.max() - z.min()), 4))
        value = _same(out)
        return value if value is VARIES else fmt_len(value)

    def identity(self) -> Section:
        ids = self.ids

        def write(key):
            return lambda text: BimCommand(lambda link, _scene: link.run(
                "elements_set", ids=ids, **{key: text}))
        return self.section("identity", [
            Row(self.word("col-mark"), _same(e["mark"] for e in self.all),
                "text", write("mark")),
            Row(self.word("col-comments"),
                _same(e["comments"] for e in self.all), "text",
                write("comments"))])

    def own(self) -> list[Section]:
        """The fields the user added to the project for this category."""
        out: dict = {}
        ids = self.ids
        kinds = {"text": "text", "length": "length", "angle": "angle",
                 "yes_no": "check"}
        for p in self.link.query("parameters_list"):
            if p["by_type"] or self.category not in p["categories"]:
                continue

            def put(value, p=p):
                if p["kind"] == "integer":
                    value = round(value)
                return BimCommand(lambda link, _scene: link.run(
                    "elements_set", ids=ids, parameters={p["name"]: value}))
            out.setdefault(p["group"] or tr("Other"), []).append(Row(
                p["name"], _same((e["parameters"] or {}).get(p["name"])
                                 for e in self.all),
                kinds.get(p["kind"], "number"), put))
        return [Section("own:" + name, name, rows)
                for name, rows in out.items()]

    def option(self) -> Section | None:
        """The design option they are in, when the project has any."""
        sets = self.link.query("options_list")["sets"]
        rows = [self.link.project["elements"].get(str(n), {})
                for n in self.ids]
        if not sets or any(r.get("built") is None or r.get("host")
                           for r in rows):
            return None
        ids = self.ids
        return self.section("design-options", [Row(
            self.word("prop-design-option"), _same(
                r["option"] for r in rows), "choice", lambda v: BimCommand(
                    lambda link, _scene: link.run(
                        "elements_option_set", ids=ids,
                        option=NOTHING if v is None else v)),
            ((None, self.word("opt-main-model")), *(
                (o["id"], f"{s['name']}: {o['name']}")
                for s in sets for o in s["options"])))])

    def phasing(self) -> Section | None:
        """The phases they are built and demolished in."""
        from core import bim_phases
        rows = [self.link.project["elements"].get(str(n), {})
                for n in self.ids]
        if any(r.get("built") is None for r in rows):
            return None
        phases = bim_phases.phases(self.link)
        built = _same(phases[r["built"]]["id"] for r in rows)
        razed = _same(None if r["razed"] is None else phases[r["razed"]]["id"]
                      for r in rows)
        first = max(r["built"] for r in rows)
        names = [(p["id"], p["name"]) for p in phases]
        return self.section("phasing", [
            Row(self.word("col-phase-created"), built, "choice",
                lambda v: bim_phases.set_phase(self.ids, created=v),
                tuple(names)),
            Row(self.word("col-phase-demolished"), razed, "choice",
                lambda v: bim_phases.set_phase(self.ids, demolished=v),
                ((None, self.word("ph-not-demolished")), *names[first:]))])

    def ifc(self) -> Section:
        from core.bim_link import CLASSES
        rows = [Row(self.word("prop-ifc-class"), CLASSES.get(
            self.category, "IfcBuildingElementProxy"))]
        return self.section("ifc", rows)

    def materials(self, layers) -> Section:
        rows: dict = {}
        for material, area, volume in layers:
            row = rows.setdefault(material, [0.0, 0.0])
            row[0] += area
            row[1] += volume
        return self.section("materials", [], materials=sorted(
            ((name, *row) for name, row in rows.items()),
            key=lambda r: -r[2]))

    # ---- each category ----------------------------------------------------------
    def wall(self) -> list:
        from core import bim_blocks, bim_walls
        names = [self.link.id_of(n) for n in self.ids]
        m = bim_walls.measure(self.link, names)
        lines = tuple((key, self.word("loc-" + word)) for key, word in (
            ("Centerline", "centerline"), ("CoreCenter", "core-center"),
            ("FinishExterior", "finish-exterior"),
            ("FinishInterior", "finish-interior"),
            ("CoreExterior", "core-exterior"),
            ("CoreInterior", "core-interior")))
        thick = _same(e["derived"]["thickness"] for e in self.all)
        out = [
            self.section("constraints", [
                self.param("location_line", "prop-location-line", "choice",
                           lines),
                self.level("prop-base-constraint"),
                self.param("base_offset", "prop-base-offset"),
                *self.top(),
                self.param("room_bounding", "prop-room-bounding", "check")]),
            self.structural(),
            self.section("dimensions", [
                Row(self.word("prop-length"), fmt_len(m["length"])),
                Row(self.word("prop-height"), self.height() if not any(
                    map(bim_blocks.bare, self.groups)) else _length(_same(
                        e["derived"]["height"] for e in self.all))),
                Row(self.word("prop-thickness"), _centimetres(thick)),
                Row(tr("Area of one side"), square(m["area"])),
                Row(self.word("prop-roof-openings"),
                    f"{m['openings']}  ·  {square(m['open'])}"
                    if m["openings"] else "0"),
                Row(self.word("prop-volume"), cubic(m["volume"]))]),
            self.materials(m["materials"])]
        out.insert(3, self._blocks(names))
        out.insert(3, self._curtain())
        if m["painted"]:
            out.append(Section("painted", tr("Painted by hand"), materials=[
                (name, area, None) for name, area in m["painted"]]))
        return out

    def _curtain(self) -> Section | None:
        """The grid, the bars and the panels of a curtain wall, changed in
        its type."""
        kinds = {e["type"]["id"] for e in self.all}
        kind = bim_types.read(self.link, kinds.pop())
        known = kind["params"].get("curtain")
        if kinds or not known:
            return None

        def put(**what):
            return bim_types.change_type(self.scene, kind["id"], kind["name"],
                                         None, curtain={**known, **what})

        def bars(**what):
            return put(**{k: {**known[k], **what} for k in (
                "border_mullion", "horizontal_mullion",
                "vertical_mullion")})
        bar = known["vertical_mullion"]
        n = [self.link.query("curtain_get", element=i) for i in self.ids]
        return Section("curtain", tr("Curtain wall"), [
            Row(tr("Between vertical bars"), known["vertical"]["spacing"],
                "length", lambda v: put(vertical={
                    **known["vertical"], "spacing": max(v, 0.1)})),
            Row(tr("Between horizontal bars"),
                known["horizontal"]["spacing"], "length", lambda v: put(
                    horizontal={**known["horizontal"],
                                "spacing": max(v, 0.1)})),
            Row(tr("Width of the bars"), bar["width"], "size",
                lambda v: bars(width=max(v, 0.005))),
            Row(tr("Depth of the bars"), bar["depth"], "size",
                lambda v: bars(depth=max(v, 0.005))),
            Row(tr("Panels"), str(sum(c["panel_count"] for c in n))),
            Row(tr("Glazed area"), square(sum(c["glazed_area"] for c in n))),
            Row(tr("Length of the bars"), fmt_len(sum(
                c["mullion_length"] for c in n)))])

    def _blocks(self, names) -> Section | None:
        """How the walls are laid in blocks and what that takes; None when
        one of them is not."""
        from core import bim_blocks
        from core.masonry import Block
        known = [bim_blocks.of(g) for g in self.groups]
        if not known or None in known or any(
                bim_blocks.laid(self.link, i) is None for i in names):
            return None

        def field(key: str, name: str, most: float) -> Row:
            return Row(tr(name), _same(k[key] for k in known), "size",
                       lambda v: bim_blocks.set_blocks(self.groups, **{
                           key: min(max(v, 0.0), most)}))
        block = _same(tuple(k["block"]) for k in known)
        listed = {(b.name, b.width, b.height, b.length): b.name
                  for b in bim_blocks.blocks()}
        listed.update({tuple(k["block"]): k["block"][0] for k in known})
        looks = {json.dumps(key): tr(name)
                 for key, (name, _c) in bim_blocks.SKINS.items()}
        looks[json.dumps(bim_blocks.COUNT)] = tr("By kind of piece")
        for k in known:
            if isinstance(k.get("look"), dict):
                looks[json.dumps(k["look"], sort_keys=True)] = k[
                    "look"].get("mat") or tr("Colour without a name")
        rows = [
            Row(tr("Shown as"), _same(k["shown"] for k in known), "choice",
                lambda v: bim_blocks.set_blocks(self.groups, shown=v),
                ((True, tr("Blocks")), (False, tr("Finished")))),
            Row(tr("Appearance"), _same(json.dumps(
                k.get("look", "clay"), sort_keys=True) for k in known),
                "choice", lambda v: bim_blocks.set_blocks(
                    self.groups, look=json.loads(v)), tuple(looks.items())),
            Row(tr("Block"), block, "choice", lambda v: bim_blocks.set_blocks(
                self.groups, block=Block(*v)), tuple(listed.items())),
            Row(tr("List of blocks"), "", button=(tr("Edit…"),
                                                  "block_list")),
            field("head", "Vertical joint", 0.05),
            field("bed", "Horizontal joint", 0.05),
            field("bearing", "Lintel bearing", 1.0)]
        n = bim_blocks.takes(self.link, names)
        if n is not None:
            gap = _same(n["gap"])
            courses = _same(n["courses"])
            core = _same(bim_blocks.frame(self.link, i).thick for i in names)
            rows += [
                Row(tr("Core of the wall"), _centimetres(core), button=(
                    (tr("Fit to the block"), "block_core")
                    if core is VARIES or abs(core - block[1])
                    > bim_blocks.FITS else None)),
                Row(tr("Courses"), courses if courses is VARIES
                    else str(courses)),
                Row(tr("Left over the last course"), gap if gap is VARIES
                    else _centimetres(gap)),
                *(Row(tr(name), str(n[key])) for key, name in (
                    ("whole", "Whole"), ("half", "Half"), ("cut", "Sawn"))),
                Row(tr("Channel blocks"), str(sum(n[k] for k in (
                    "channel_whole", "channel_half", "channel_cut")))),
                Row(tr("Mortar"), cubic(n["mortar"])),
                Row(tr("Concrete"), cubic(n["concrete"])),
                Row(tr("Loss in the cuts"),
                    localized(f"{n['loss'] * 100:.1f} %"))]
        rows += [Row(tr("Table of blocks"), "", button=(
            tr("Open…"), "block_table")),
            Row(tr("Wall in blocks"), "", button=(
                tr("Take the blocks off"), "block_off"))]
        return Section("blocks", tr("Blocks"), rows)

    def _slab(self) -> list:
        """The rows of what lies flat: a floor, a ceiling, a roof."""
        kind = bim_types.read(self.link, self.first["type"]["id"])
        volume = self.total("volume")
        thick = bim_types.thickness_of(kind)
        same = _same(e["type"]["id"] for e in self.all) is not VARIES
        layers = [(lay["material"], volume / thick,
                   volume * lay["thickness"] / thick)
                  for lay in kind["layers"]] if same and thick else []
        return [volume, thick if same else VARIES, layers]

    def floor(self) -> list:
        volume, thick, layers = self._slab()
        area = sum(_area(e["params"]["boundary"]) - sum(
            map(_area, e["params"].get("openings") or ())) for e in self.all)
        ring = sum(_perimeter(e["params"]["boundary"]) for e in self.all)
        holes = sum(len(e["params"].get("openings") or ()) for e in self.all)
        return [
            self.section("constraints", [
                self.level(),
                self.param("height_offset", "prop-height-offset")]),
            self.section("dimensions", [
                Row(self.word("prop-region-area"), square(area)),
                Row(self.word("prop-region-perimeter"), fmt_len(ring)),
                Row(self.word("prop-thickness"), _centimetres(thick)),
                Row(self.word("prop-volume"), cubic(volume)),
                Row(self.word("prop-roof-openings"), str(holes), button=(
                    (self.word("action-roof-add-opening"), "opening")
                    if len(self.ids) == 1 else None))]),
            Section("structural", self.word("section-structural"), [Row(
                self.word("prop-structural"), _same(bool(
                    e["params"].get("structural")) for e in self.all),
                "check", lambda v: self.set(structural=v))]),
            self.materials(layers)]

    def ceiling(self) -> list:
        return [
            self.section("constraints", [
                self.level(),
                self.param("height_offset", "prop-height-offset")]),
            self.section("dimensions", [
                Row(self.word("prop-region-area"), square(sum(
                    _area(e["params"]["boundary"]) for e in self.all))),
                Row(self.word("prop-volume"), cubic(self.total("volume")))])]

    def roof(self) -> list:
        shapes = [e["params"]["shape"] for e in self.all]
        shape = _same(s if isinstance(s, str) else next(iter(s))
                      for s in shapes)
        rows = [self.param("overhang", "prop-overhang"),
                Row(self.word("prop-roof-openings"), str(sum(
                    len(e["params"].get("holes") or ()) for e in self.all)),
                    button=((self.word("action-roof-add-opening"), "opening")
                            if len(self.ids) == 1 else None)),
                Row(self.word("prop-roof-shape"), shape, "choice",
                    self._reshape, tuple((key, self.word(word)) for key, word
                                         in (("Flat", "roof-flat"),
                                             ("Shed", "roof-shed"),
                                             ("Gable", "roof-gable"),
                                             ("Hip", "roof-hip"))))]
        if shape not in (VARIES, "Flat"):
            fields = shapes[0][shape]
            slope = _same(s[shape]["slope"] for s in shapes)
            rows.append(Row(
                self.word("prop-slope"), slope, "percent", lambda v: self.set(
                    shape={shape: {**fields, "slope": v}})))
            turn = {"Gable": "ridge_deg", "Shed": "direction_deg"}.get(shape)
            if turn:
                rows.append(Row(
                    self.word("prop-ridge-direction" if shape == "Gable"
                              else "prop-direction"),
                    _same(s[shape][turn] for s in shapes), "angle",
                    lambda v: self.set(shape={shape: {**fields, turn: v}})))
        out = [self.section("constraints", [
            self.level(), self.param("base_offset", "prop-base-offset")]),
            self.section("construction", rows)]
        if len(self.ids) == 1 and shape != "Flat":
            out.append(self._edges())
        out.append(self._covering())
        volume, _thick, layers = self._slab()
        roofing = [e["derived"]["roofing"] for e in self.all]
        area = sum(r["sloped_area"] for r in roofing) or sum(
            e["derived"]["plan_area"] for e in self.all)
        out.append(self.section("dimensions", [
            Row(tr("Covering area"), square(area)),
            Row(tr("Area in plan"), square(self.total("plan_area"))),
            Row(self.word("prop-volume"), cubic(volume))]))
        out.append(self.materials(layers))
        return out

    def _covering(self) -> Section | None:
        """What the roof is covered with and carried by, with what that
        takes; changed in its type, or in one of its own when others have
        it."""
        kinds = {e["type"]["id"] for e in self.all}
        if len(kinds) > 1:
            return None
        kind = bim_types.read(self.link, kinds.pop())
        framing = kind["params"]["framing"]
        own = bim_types.count(self.link, kind["id"]) == len(self.ids)

        def put(**what):
            return bim_types.change_type(
                self.scene, kind["id"], kind["name"], None, **what
            ) if own else bim_types.new_type(
                self.scene, kind["id"], kind["name"], None, self.groups,
                **what)
        roofing = [e["derived"]["roofing"] for e in self.all]
        rows = [
            Row(self.word("prop-covering"), kind["params"].get("covering"),
                "choice", lambda v: put(covering=v), tuple(
                    (k, self.word("tile-" + w)) for k, w in (
                        (None, "none"), ("CeramicColonial",
                                         "ceramic-colonial"),
                        ("CeramicFrench", "ceramic-french"),
                        ("CeramicRoman", "ceramic-roman"),
                        ("CeramicPortuguese", "ceramic-portuguese"),
                        ("Concrete", "concrete"),
                        ("FiberCement", "fiber-cement"),
                        ("MetalTrapezoidal", "metal"),
                        ("Sandwich", "sandwich")))),
            Row(self.word("prop-framing"), framing["system"], "choice",
                lambda v: put(framing={**framing, "system": v}), tuple(
                    (k, self.word("framing-" + w)) for k, w in (
                        ("None", "none"), ("Timber", "timber"),
                        ("TimberTrusses", "trusses"), ("Steel", "steel"))))]
        least = roofing[0]["min_slope"]
        if least is not None:
            rows.append(Row(
                self.word("prop-min-slope"), localized(f"{least * 100:g} %")
                + ("" if all(r["ok"] for r in roofing) else "  ⚠  "
                   + tr("the roof is flatter"))))
        for key, name, unit in (("tiles", tr("Tiles"), ""),
                                ("weight", self.word("prop-covering-weight"),
                                 " kg")):
            total = sum(r[key] or 0 for r in roofing)
            if total:
                rows.append(Row(name, localized(f"{total:.0f}") + unit))
        if framing["system"] != "None":
            def total(key):
                return sum(r["framing"][key] for r in roofing)
            for key, name in (("purlins", self.word("prop-purlins")),
                              ("rafters", tr("Rafters")),
                              ("battens", tr("Battens")),
                              ("truss_members", tr("Truss members"))):
                if total(key):
                    rows.append(Row(name, fmt_len(total(key))))
            if total("trusses"):
                rows.append(Row(self.word("prop-truss-count"),
                                str(total("trusses"))))
            rows.append(Row(tr("Volume of the framing"),
                            cubic(total("volume"))))
        return Section("covering", tr("Covering and framing"), rows)

    def _reshape(self, shape: str) -> BimCommand:
        now = self.first["params"]["shape"]
        fields = {} if isinstance(now, str) else next(iter(now.values()))
        slope = fields.get("slope", 0.4)
        foot = self.first["params"]["footprint"]
        a, b = max(zip(foot, foot[1:] + foot[:1]), key=lambda s: dist(*s))
        along = degrees(atan2(b[1] - a[1], b[0] - a[0])) % 360
        return self.set(shape={
            "Flat": "Flat", "Hip": {"Hip": {"slope": slope}},
            "Shed": {"Shed": {"slope": slope, "direction_deg": 90.0}},
            "Gable": {"Gable": {"slope": slope, "ridge_deg": along}}}[shape])

    def _edges(self) -> Section:
        """What the roof does at each edge: its slope there, or none (a
        gable)."""
        foot = self.first["params"]["footprint"]
        own = self.first["params"].get("edge_slopes") or []
        n = self.ids[0]

        def change(k):
            def to(value):
                return BimCommand(lambda link, _scene: link.run(
                    "roof_edge_set", id=n, edge=k,
                    slope=NOTHING if value is None else value))
            return to
        rows = []
        for k, (a, b) in enumerate(zip(foot, foot[1:] + foot[:1])):
            slope = own[k] if k < len(own) else None
            rows.append(Row(
                self.word("prop-roof-edge", n=k + 1,
                          length=fmt_len(dist(a, b))), slope, "edge",
                change(k), ((None, self.word("roof-edge-default")),
                            (0.0, self.word("roof-edge-gable")))))
        return self.section("roof-edges", rows)

    def column(self) -> list:
        return [
            self.section("constraints", [
                self.level("prop-base-constraint"),
                self.param("base_offset", "prop-base-offset"), *self.top(),
                self.param("rotation_deg", "prop-rotation", "angle")]),
            self.structural(), self._section_of(),
            self.section("dimensions", [
                Row(self.word("prop-height"), self.height()),
                Row(self.word("prop-volume"), cubic(self.total("volume")))])]

    def beam(self) -> list:
        return [
            self.section("constraints", [
                self.level(),
                self.param("top_offset", "prop-elevation-offset"),
                Row(tr("Drawn by"), self.value("lateral"), "choice",
                    lambda v: self.set(lateral=v), (
                        ("Center", tr("Its axis")), ("Left", tr(
                            "Its left face")), ("Right", tr(
                                "Its right face"))))]),
            self._section_of(),
            self.section("dimensions", [
                Row(self.word("prop-length"), fmt_len(self.total("length"))),
                Row(self.word("prop-volume"), cubic(self.total("volume")))])]

    def _section_of(self) -> Section | None:
        """The sides of a rectangular section, typed over: the type of that
        size, made when there is none."""
        kind = bim_types.read(self.link, self.first["type"]["id"])
        shape = kind["params"].get("section") or {}
        if "Rectangular" not in shape or _same(
                e["type"]["id"] for e in self.all) is VARIES:
            return None
        size = shape["Rectangular"]

        def side(key):
            return lambda v: _resize(self.scene, self.groups, kind,
                                     {**size, key: v})
        return Section("section", self.word("prop-cross-section"), [
            Row(tr("Width"), size["width"], "size", side("width")),
            Row(tr("Depth"), size["depth"], "size", side("depth"))])

    def door(self) -> list:
        return [self.section("constraints", [
            self.level(), self.param("offset", "prop-offset"),
            self.param("sill_height", "prop-sill")]),
            self.section("orientation", [
                self.param("flip_facing", "prop-flip-facing", "check"),
                self.param("flip_hand", "prop-flip-hand", "check")]),
            self.section("dimensions", [
                Row(self.word("prop-height"), self.height())])]

    window = niche = wallopening = door

    def room(self) -> list:
        return [
            self.section("identity", [
                self.param("name", "prop-name", "text"),
                self.param("number", "prop-room-number", "text")]),
            self.section("constraints", [
                self.level(), self.param("height", "prop-room-height")]),
            self.section("dimensions", [
                Row(self.word("prop-region-area"), square(
                    self.total("area"))),
                Row(self.word("prop-region-perimeter"), fmt_len(
                    self.total("perimeter"))),
                Row(self.word("prop-volume"), cubic(self.total("volume")))])]

    def other(self) -> list:
        """A category without a list of its own: its plain fields."""
        rows = []
        for key, value in self.first["params"].items():
            word = self.link.word("prop-" + key.replace("_", "-"))
            if word.startswith("prop-"):
                continue
            kind = ("check" if isinstance(value, bool) else
                    "angle" if key.endswith("deg") else
                    "length" if isinstance(value, float) else
                    "text" if isinstance(value, str) else None)
            if kind:
                rows.append(self.param(key, "prop-" + key.replace("_", "-"),
                                       kind))
        size = [Row(self.word("prop-volume"), cubic(self.total("volume")))
                ] if self.total("volume") else []
        return [self.section("constraints", [self.level(), *rows]),
                self.section("dimensions", size) if size else None]

    def sections(self) -> list[Section]:
        made = getattr(self, self.category, self.other)()
        made += [*self.own(), self.phasing(), self.option()]
        if self.category != "room":
            made.append(self.identity())
        return [s for s in (*made, self.ifc()) if s is not None
                and (s.rows or s.materials)]


def _resize(scene, groups, kind: dict, size: dict):
    """The column or beam type with that section for ``groups``."""
    link = scene.bim
    same = next((t["id"] for t in link.types(kind["category"])
                 if bim_types.read(link, t["id"])["params"].get(
                     "section") == {"Rectangular": size}), None)
    if same is not None:
        return bim_types.set_type(groups, same)
    name = tr("{what} {a} x {b} cm", what=link.name_of(kind["category"]),
              a=bim_types.centimetres(size["width"]),
              b=bim_types.centimetres(size["depth"]))
    return bim_types.new_type(scene, kind["id"], name, None, groups,
                              section={"Rectangular": size})


def _centimetres(value) -> object:
    return value if value is VARIES else f"{bim_types.centimetres(value)} cm"


def _length(value) -> object:
    return value if value is VARIES else fmt_len(value)


def _area(ring) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(
        ring, ring[1:] + ring[:1]))) / 2


def _perimeter(ring) -> float:
    return sum(dist(a, b) for a, b in zip(ring, ring[1:] + ring[:1]))


def sections(link: BimLink, scene, groups) -> list[Section]:
    """The property groups of the elements in ``groups``, all of one
    category."""
    return _Sheet(link, scene, groups).sections()


def sections_of(link: BimLink, scene, numbers) -> list[Section]:
    """The same, of the engine's elements ``numbers``, shown or not."""
    sheet = _Sheet.__new__(_Sheet)
    sheet.link, sheet.scene, sheet.groups = link, scene, []
    sheet.ids = list(numbers)
    sheet.all = [link.query("element_get", id=n) for n in sheet.ids]
    sheet.first = sheet.all[0]
    sheet.category = sheet.first["category"]
    return sheet.sections()


# ---- Types --------------------------------------------------------------------

def type_sections(link: BimLink, kind: dict) -> list[Section]:
    """What a type is, to read: its layers, its section or its sizes."""
    rows = []
    if kind["layers"]:
        rows.append(Row(link.word("prop-thickness"), _centimetres(
            bim_types.thickness_of(kind))))
    size = kind["params"].get("section") or {}
    if "Rectangular" in size:
        rows += [Row(tr("Width"), _centimetres(size["Rectangular"]["width"])),
                 Row(tr("Depth"), _centimetres(size["Rectangular"]["depth"]))]
    for key in ("width", "height", "thickness"):
        if isinstance(kind["params"].get(key), float):
            rows.append(Row(link.word("prop-" + key), _centimetres(
                kind["params"][key])))
    if isinstance(kind["params"].get("material"), str):
        rows.append(Row(link.word("prop-material"),
                        kind["params"]["material"]))
    for param in (kind["params"].get("def") or {}).get("params") or ():
        if param["kind"] == "Length":
            rows.append(Row(param["name"], fmt_len(param["value"])))
    out = [Section("dimensions", link.word("section-dimensions"), rows)]
    if kind["layers"]:
        out.append(Section(
            "layers", tr("Layers, from the outside in"),
            [Row(lay["material"], _centimetres(lay["thickness"]))
             for lay in kind["layers"]]))
    return [s for s in out if s.rows]


# ---- Views --------------------------------------------------------------------

#: The icon of each category of view.
VIEW_ICONS = {"floor_plan": "floor-plan", "ceiling_plan": "ceiling-plan",
              "3d": "view-3d", "three_d": "view-3d",
              "elevation": "elevation", "section": "section",
              "legend": "legend", "drafting": "drafting-view",
              "schedule": "schedule", "diagram": "systems",
              "sheet": "sheet"}
SCALES = (10, 20, 25, 50, 75, 100, 125, 200, 250, 500, 1000)


def view_look(link: BimLink, known: dict) -> tuple[str, str]:
    """``(icon, what it is)`` of a view."""
    category = known["category"]
    words = {"floor_plan": "browser-floor-plans",
             "ceiling_plan": "browser-ceiling-plans",
             "three_d": "browser-3d-views", "3d": "browser-3d-views",
             "elevation": "browser-elevations", "section": "browser-sections",
             "legend": "browser-legends",
             "drafting": "browser-drafting-views",
             "schedule": "browser-schedules", "diagram": "browser-diagrams",
             "sheet": "browser-sheets"}
    return (VIEW_ICONS.get(category, "floor-plan"),
            link.word(words.get(category, "browser-title")))


PAPERS = ("A0", "A1", "A2", "A3", "A4")


def _paper_of(link: BimLink, sheet: int, params: dict) -> list[Section]:
    """A sheet's number, paper and title block, with its fields."""
    known = link.query("sheet_fields", sheet=sheet)

    def put(**what):
        return BimCommand(lambda link, _scene: link.run(
            "sheet_set", sheet=sheet, **what))
    size = params["size"]
    wide, high = link.ask("sheet", view=sheet)["paper"]
    papers = [(p, p) for p in PAPERS]
    if size not in PAPERS:
        papers.append((size, size if isinstance(size, str) else
                       f"{wide:g} x {high:g} mm"))
    blocks = [(t["id"], t["name"]) for t in link.types("titleblock")]
    rows = [
        Row(link.word("prop-sheet-number"), params["number"], "text",
            lambda v: put(number=v)),
        Row(link.word("prop-sheet-size"), size, "choice",
            lambda v: put(size=v), tuple(papers)),
        Row(link.word("prop-portrait"), high > wide, "check",
            lambda v: put(portrait=v)),
        Row(link.word("prop-title-block"), params.get("title_block"),
            "choice", lambda v: put(title_block=NOTHING if v is None else v),
            ((None, link.word("prop-title-block-none")), *blocks)),
        Row(link.word("prop-issue-date"), known["fields"]["issue_date"],
            "text", lambda v: put(issue_date=v))]
    fields = [Row(p.get("label") or p["name"], p.get("value") or "", "text",
                  lambda v, p=p: put(fields={p["name"]: v or None}))
              for p in known["params"]]
    return [Section("sheet", link.word("browser-sheets"), rows),
            Section("sheet-fields", link.word("section-sheet-fields"),
                    fields)]


def _options_of(link: BimLink, known: dict) -> list[Row]:
    """The option a view shows of each set."""
    if known.get("design_options") is None:
        return []
    chosen = {o["set"]["id"]: o["choice"] and o["choice"]["id"]
              for o in known["design_options"]}
    rows = []
    for s in link.query("options_list")["sets"]:
        names = {o["id"]: o["name"] for o in s["options"]}

        def put(v, s=s):
            return BimCommand(lambda link, _scene: link.run(
                "view_options_set", view=known["id"], set=s["id"],
                option=v))
        rows.append(Row(s["name"], chosen.get(s["id"]), "choice", put, (
            (None, link.word("opt-automatic").replace(
                "{ $option }", names[s["primary"]])), *names.items())))
    return rows


def view_sections(link: BimLink, known: dict) -> list[Section]:
    """The properties of a view, as ConstructCraft groups them."""
    view, category = known["id"], known["category"]
    params = known.get("params") or {}

    def put(**given):
        return BimCommand(lambda link, _scene: link.run(
            "view_set", view=view, **given))

    def param(key, word, kind="length", choices=()):
        if key not in params:
            return None
        return Row(link.word(word), params[key], kind,
                   lambda v: put(params={key: v}), choices)
    graphics = []
    if known.get("scale"):
        graphics.append(Row(
            link.word("prop-scale"), known["scale"], "choice",
            lambda v: put(scale=v), tuple(
                (n, f"1:{n}") for n in sorted({*SCALES, known["scale"]}))))
    if known.get("detail"):
        graphics.append(Row(
            link.word("prop-detail-level"), known["detail"], "choice",
            lambda v: put(detail=v), tuple(
                (k, link.word("detail-" + k))
                for k in ("coarse", "medium", "fine"))))
    if known.get("visual_style"):
        graphics.append(Row(
            link.word("prop-visual-style"), known["visual_style"], "choice",
            lambda v: put(visual_style=v), tuple(
                (k, link.word("style-" + k.replace("_", "-"))) for k in (
                    "wireframe", "hidden_line", "shaded",
                    "consistent_colors", "textures"))))
    extents = [
        param("cut_height", "prop-cut-height"),
        param("depth", "prop-depth"),
        param("view_depth", "prop-view-depth-distance")]
    if category == "floor_plan":
        graphics += [param("structural", "prop-structural-plan", "check"),
                     param("structure_tags", "prop-structure-tags",
                           "check")]
    phasing = []
    if known.get("phase"):
        from core import bim_phases
        chosen = known.get("phase_filter")
        phasing = [
            Row(link.word("prop-phase"), known["phase"]["id"], "choice",
                lambda v: put(phase=v), tuple(
                    (p["id"], p["name"]) for p in bim_phases.phases(link))),
            Row(link.word("prop-phase-filter"), chosen and chosen["id"],
                "choice", lambda v: put(phase_filter=NOTHING if v is None
                                        else v),
                ((None, link.word("ph-filter-none")), *(
                    (f["id"], f["name"])
                    for f in bim_phases.filters(link))))]
    out = [
        *(_paper_of(link, view, params) if category == "sheet" else ()),
        Section("phasing", link.word("section-phasing"), phasing),
        Section("design-options", link.word("section-design-options"),
                _options_of(link, known)),
        Section("graphics", link.word("section-graphics"), graphics),
        Section("extents", link.word("section-extents"), extents),
        Section("identity", link.word("section-identity"), [
            Row(link.word("prop-name"), known["name"], "text",
                lambda v: put(name=v))])]
    for section in out:
        section.rows = [r for r in section.rows if r is not None]
    return [s for s in out if s.rows]
