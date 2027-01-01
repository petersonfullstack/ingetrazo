# SPDX-License-Identifier: GPL-3.0-or-later
"""A drawing of a CAD as strokes of :mod:`core.drafting`: the title block of
an office, a typical detail. Its lines, its curves, its solid fills and its
words come as they are seen; blocks and dimensions come apart. A DWG is read
through the bridge of LibreDWG."""
from __future__ import annotations

from pathlib import Path

from core.calc_sheets import field_of
from core.drafting import INK, Draft

#: What one unit of the file is, mm, by its ``$INSUNITS``.
UNITS = {1: 25.4, 4: 1.0, 5: 10.0, 6: 1000.0}
#: More strokes than this are not a detail or a title block.
MOST = 20_000


class Unread(Exception):
    """What keeps a file from being read: ``kind`` is ``empty``, ``big`` or
    ``broken``."""

    def __init__(self, kind: str, why: str = "") -> None:
        super().__init__(why or kind)
        self.kind = kind


def strokes_of(path: str | Path) -> tuple[list, float, float, float | None]:
    """``(strokes, width, height, mm of one unit)``: the strokes with their
    upper left corner at 0, in units of a thousandth of the drawing; the last
    is None when the file does not say what its own are."""
    import ezdxf
    from ezdxf import bbox, recover
    path, made = Path(path), None
    if path.suffix.lower() == ".dwg":
        from formats import dwg_bridge
        path = made = dwg_bridge.dwg_to_dxf(path)
    try:
        try:
            doc = ezdxf.readfile(path)
        except ezdxf.DXFError:
            doc, _audit = recover.readfile(path)
    except (ezdxf.DXFError, UnicodeDecodeError) as why:
        raise Unread("broken", str(why)) from why
    finally:
        if made is not None:
            dwg_bridge.discard_temp_dxf(made)
    spaces = [doc.modelspace(), *(doc.layout(n) for n in
                                  doc.layout_names_in_taborder()
                                  if n != "Model")]
    for space in spaces:
        size = bbox.extents(space, fast=True)
        if not size.has_data:
            continue
        k = 1000.0 / max(*size.size.vec2, 1e-9)
        d = _drawn(doc, space, k)
        if d.marks:
            marks, w, h = d.trimmed()
            unit = UNITS.get(doc.header.get("$INSUNITS", 0))
            return marks, w, h, unit and unit / k
    raise Unread("empty")


def _drawn(doc, space, k: float) -> Draft:
    """What is in a space, ``k`` times as big."""
    from ezdxf import disassemble, path as paths
    d, fine = Draft(), .15 / k
    off = {layer.dxf.name.lower() for layer in doc.layers
           if layer.is_off() or layer.is_frozen()}
    for e in disassemble.recursive_decompose(space):
        if e.dxf.get("invisible", 0) or e.dxf.get(
                "layer", "0").lower() in off:
            continue
        kind, ink = e.dxftype(), _ink(doc, e)
        if kind in ("TEXT", "ATTRIB", "ATTDEF"):
            _words(d, e, ink, k)
        elif kind == "MTEXT":
            _many_words(d, e, ink, k)
        elif kind == "HATCH":
            if e.dxf.solid_fill:
                for p in paths.from_hatch(e):
                    _line(d, p, k, fine, ink, 0.0, ink)
        elif kind in ("SOLID", "TRACE"):
            points = [v.vec2 for v in e.wcs_vertices()]
            d.path([(v.x * k, -v.y * k) for v in points], ink, 0.0, True, ink)
        else:
            try:
                p = paths.make_path(e)
            except TypeError:             # a point, an image, a viewport
                continue
            _line(d, p, k, fine, ink, _width(doc, e))
        if len(d.marks) > MOST:
            raise Unread("big")
    return d


def _line(d: Draft, p, k: float, fine: float, ink, width: float, fill=None
          ) -> None:
    for part in p.sub_paths() if p.has_sub_paths else (p,):
        points = [(v.x * k, -v.y * k) for v in part.flattening(fine)]
        if len(points) > 1:
            closed = part.is_closed and len(points) > 2
            d.path(points[:-1] if closed else points, ink, width, closed,
                   fill)


def _ink(doc, e) -> str:
    """Its colour on white paper."""
    from ezdxf import colors
    true = e.dxf.get("true_color")
    if true is not None:
        rgb = colors.int2rgb(true)
    else:
        index = e.dxf.get("color", 256)
        if index == 256 and e.dxf.layer in doc.layers:
            layer = doc.layers.get(e.dxf.layer)
            if layer.rgb is not None:
                return _dark(layer.rgb)
            index = abs(layer.dxf.color)
        if index in (0, 7, 255, 256) or not 0 < index < 256:
            return INK
        rgb = colors.aci2rgb(index)
    return _dark(rgb)


def _dark(rgb) -> str:
    """Yellow and the like cannot be read on paper: darker."""
    r, g, b = rgb
    light = .3 * r + .59 * g + .11 * b
    if light > 235:
        return INK
    k = min(1.0, 150.0 / max(light, 1.0))
    return "#" + "".join(f"{round(v * k):02x}" for v in (r, g, b))


def _width(doc, e) -> float:
    w = e.dxf.get("lineweight", -1)
    if w == -1 and e.dxf.layer in doc.layers:
        w = doc.layers.get(e.dxf.layer).dxf.get("lineweight", -3)
    return w / 100 if w > 0 else .18


def _words(d: Draft, e, ink, k: float) -> None:
    from ezdxf.enums import TextEntityAlignment as Align
    words = e.dxf.get("text", "")
    tag = "" if e.dxftype() == "TEXT" else e.dxf.get("tag", "")
    if e.dxftype() == "ATTDEF" or tag and (not words.strip() or field_of(
            tag) is not None):
        words = "{" + tag + "}"           # what goes there is the sheet's
    words = words.replace("%%d", "°").replace("%%c", "ø").replace(
        "%%p", "±").replace("%%D", "°").replace("%%C", "ø").replace(
            "%%P", "±")
    how, at, to = e.get_placement()
    high = e.dxf.height
    name = how.name if isinstance(how, Align) else "LEFT"
    if name in ("ALIGNED", "FIT") and to is not None:
        at = at.lerp(to)
    side = "right" if "RIGHT" in name else "center" if "CENTER" in name \
        or name in ("MIDDLE", "ALIGNED", "FIT") else "left"
    down = high if name.startswith("TOP") else high / 2 if name.startswith(
        "MIDDLE") else 0.0
    _put(d, at * k, down * k, words, high * k, ink, side, e.dxf.get("rotation", 0.0))


def _put(d, at, down, words, high, ink, side, turn) -> None:
    """Words whose line lies ``down`` under ``at``, across their way."""
    import math
    a = math.radians(turn)
    d.text(at.x + down * math.sin(a), -(at.y - down * math.cos(a)), words,
           high, ink, side, angle=-turn)


def _many_words(d: Draft, e, ink, k: float) -> None:
    lines = e.plain_text(split=True)
    high = e.dxf.char_height * k
    step = high * 5 / 3 * e.dxf.get("line_spacing_factor", 1.0)
    point = e.dxf.get("attachment_point", 1)
    side = ("left", "center", "right")[(point - 1) % 3]
    whole = high + step * (len(lines) - 1)
    first = high - ((point - 1) // 3) * whole / 2
    for i, words in enumerate(lines):
        _put(d, e.dxf.insert * k, first + step * i, words, high, ink, side,
             e.get_rotation())
