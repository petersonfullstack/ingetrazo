# SPDX-License-Identifier: GPL-3.0-or-later
"""The sheets of the structure as a DXF for a CAD: each sheet at paper size,
in millimetres, one beside the other, their strokes on layers by what they
are — concrete, bars, stirrups, dimensions, words — so that the pens and the
colours are the CAD's to change. A DWG is the same through LibreDWG, when its
``dxf2dwg`` is there."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from core import calc_sheets, drafting

#: The layer of each colour of the strokes, with its colour in the CAD.
LAYERS = {"outline": ("EST-CONTORNO", 7), "dimensions": ("EST-COTA", 1),
          "bars": ("EST-ARMADURA", 5), "stirrups": ("EST-ESTRIBO", 3),
          "thin": ("EST-FINO", 8), "words": ("EST-TEXTO", 7),
          "others": ("EST-OUTROS", 8), "fills": ("EST-FUNDO", 9),
          "concrete": ("EST-CONCRETO", 252)}
_BY_INK = {ink: role for role, ink in calc_sheets.ROLES.items()}
#: Between one sheet and the next, mm.
APART = 50.0


class _Names:
    """The layers of a drawing: those of :data:`LAYERS`, by the names and the
    colours the user gave them, ``{role: [name, colour]}``."""

    def __init__(self, doc, own: dict | None) -> None:
        self.doc, self.own = doc, {**LAYERS, **{
            k: v for k, v in (own or {}).items() if k in LAYERS and v}}

    def role(self, role: str) -> str:
        name, index = self.own[role]
        if name not in self.doc.layers:
            self.doc.layers.add(name, color=int(index))
        return name

    def ink(self, color, words: bool = False) -> str:
        role = _BY_INK.get(color, "others")
        return self.role("words" if words and role == "outline" else role)


def good_name(name: str) -> bool:
    """Whether a CAD takes it as the name of a layer."""
    return bool(name.strip()) and not set(name) & set('<>/\\":;?*|=`,')


def _rgb(color: str) -> int:
    from ezdxf.colors import rgb2int
    return rgb2int(tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)))


def _fill(msp, names, points, color) -> None:
    hatch = msp.add_hatch(dxfattribs={"layer": names.role("fills")})
    hatch.dxf.true_color = _rgb(color)
    hatch.paths.add_polyline_path(points, is_closed=True)


def write_marks(msp, names: _Names, marks, x: float, top: float) -> None:
    """Strokes with their corner at ``(x, top)``, ``y`` turned up."""
    from ezdxf.enums import TextEntityAlignment as Align
    align = {"left": Align.LEFT, "center": Align.CENTER,
             "right": Align.RIGHT}

    def at(p):
        return x + p[0], top - p[1]
    for m in marks:
        kind = m[0]
        if kind == "line":
            _k, points, color, width, closed, fill, dash = m
            if fill:
                _fill(msp, names, [at(p) for p in points], fill)
            if color and width > 0:
                msp.add_lwpolyline([at(p) for p in points], close=closed,
                                   dxfattribs={
                    "layer": names.ink(color), "lineweight": _weight(width),
                    "linetype": {"dash": "DASHED", "axis": "CENTER"}.get(
                        dash, "BYLAYER"), "ltscale": .25})
        elif kind == "circle":
            _k, u, v, r, color, width, fill = m
            if fill and r > .25:
                hatch = msp.add_hatch(dxfattribs={
                    "layer": names.ink(color)})
                hatch.paths.add_edge_path().add_arc(at((u, v)), r, 0, 360)
            msp.add_circle(at((u, v)), r, dxfattribs={
                "layer": names.ink(color), "lineweight": _weight(width)})
        elif kind == "text":
            _k, u, v, words, height, color, side, _b, angle, _w, *_f = m
            # Those on the head of a table keep their own colour.
            own = {} if color in _BY_INK else {"true_color": _rgb(color)}
            msp.add_text(words, height=height, rotation=-angle, dxfattribs={
                "layer": names.ink(color, True), "style": "EST", **own}
                ).set_placement(at((u, v)), align=align[side])
        elif kind == "hatch":
            for a, b in drafting.strokes(m):
                msp.add_line(at(a), at(b), dxfattribs={
                    "layer": names.ink(m[2])})
        elif kind == "cut":
            hatch = msp.add_hatch(dxfattribs={
                "layer": names.role("concrete")})
            hatch.set_pattern_fill("AR-CONC", scale=.02)
            hatch.paths.add_polyline_path([at(p) for p in m[1]],
                                          is_closed=True)


def _weight(width: float) -> int:
    from ezdxf.lldxf.const import VALID_DXF_LINEWEIGHTS
    return min(VALID_DXF_LINEWEIGHTS, key=lambda w: abs(w - width * 100))


def document(comps, layers: dict | None = None, link=None):
    """The sheets as a drawing, on the ``layers`` of the user; the views of
    the project on them, as the engine of the document (``link``) has them."""
    from views import sheet_drawing
    import ezdxf
    doc = ezdxf.new("R2010", setup=True, units=4)     # millimetres
    doc.styles.add("EST", font="arialn.ttf")
    msp = doc.modelspace()
    names, x = _Names(doc, layers), 0.0
    for comp in comps:
        w, h = comp.page_size_mm()
        write_marks(msp, names, calc_sheets.sheet_marks(comp), x, h)
        for item in comp.drawings:
            if item.role == "view" and not item.hidden:
                write_marks(msp, names, drafting.moved(
                    sheet_drawing.marks_of(item, link), item.x_mm,
                    item.y_mm), x, h)
        x += w + APART
    return doc


def dxf2dwg() -> Path | None:
    from formats.dwg_bridge import _find_tool
    return _find_tool("dxf2dwg")


def save(comps, path: str | Path, layers: dict | None = None, link=None
         ) -> None:
    """The sheets as a DXF or a DWG, by the name of the file."""
    path = Path(path)
    doc = document(comps, layers, link)
    if path.suffix.lower() != ".dwg":
        doc.saveas(path)
        return
    tool = dxf2dwg()
    if tool is None:
        raise FileNotFoundError("dxf2dwg")
    with tempfile.TemporaryDirectory(prefix="ingetrazo-dwg-") as folder:
        source = Path(folder) / "sheets.dxf"
        doc.saveas(source)
        out = Path(folder) / "sheets.dwg"
        got = subprocess.run([str(tool), "-y", "-o", str(out), str(source)],
                             capture_output=True, text=True, timeout=300,
                             errors="replace", check=False,
                             creationflags=getattr(
                                 subprocess, "CREATE_NO_WINDOW", 0))
        if not out.is_file() or out.stat().st_size < 1000:
            raise RuntimeError((got.stderr or got.stdout or "")[-300:])
        path.write_bytes(out.read_bytes())
