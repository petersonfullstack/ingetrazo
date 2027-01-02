# SPDX-License-Identifier: GPL-3.0-or-later
"""A technical drawing as plain strokes on paper: lines, outlines, circles
and words, in millimetres from its upper left corner, ``y`` down, in the look
the sheets of the structure have (bars black, dimensions red, concrete grey,
tables with a black head and amber words). :class:`Draft` records them; views/draft_paint.py paints
them and formats/draft_dxf.py writes them for a CAD. Nothing here knows what
is drawn.

A stroke is a list that goes to the document as it is::

    ["line", points, color, width, closed, fill, dash]
    ["circle", x, y, r, color, width, fill]
    ["text", x, y, words, height, color, align, bold, angle, backed, face]
    ["cut", points, color, seed]
    ["hatch", points, color, step]
"""
from __future__ import annotations

import math
import random

from core.units import localized

#: Each is of its own, by which the layers and the pens of the user know
#: them, though those of the bars and of the outlines look the same.
INK, DIM, BAR, HOOP, THIN = ("#1a1a1a", "#d0201a", "#161616", "#3c4146",
                             "#5f6b76")
FACE, BEYOND = "#d9dcdf", "#d2d6d9"
#: The tables: their head and its words, the names of the pieces, every other
#: row and the lines between.
HEAD, AMBER, NAMED, EVERY, GRID = ("#0c0c0c", "#ffc21a", "#dfe2e4", "#f2f3f4",
                                   "#b4b8bb")
CONCRETE, EARTH, SOIL = "#cfd3d6", "#efe6d8", "#a08058"
#: How dashes go, mm of paper: on, off, …
DASHES = {"": (), "dash": (1.6, .9), "axis": (4.0, .9, .6, .9)}
#: The letters are of Arial set at 88 % of its width; its capitals are 0.716
#: of its size.
NARROW, CAPITAL = .88, .716
#: How wide the letters of Arial are, thousandths of its size.
_WIDE = {" ": 278, "!": 278, "%": 889, "(": 333, ")": 333, "+": 584, ",": 278,
         "-": 333, ".": 278, "/": 278, ":": 278, "=": 584, "ø": 611,
         "Ø": 778, "²": 333, "³": 333, "°": 400, "I": 278, "J": 500,
         "i": 222, "j": 222, "l": 222, "f": 278, "t": 278, "r": 333, "m": 833,
         "w": 722, "M": 833, "W": 944, "c": 500, "k": 500, "s": 500, "v": 500,
         "x": 500, "y": 500, "z": 500, "L": 556, "F": 611, "T": 611,
         "Z": 611, "E": 667, "A": 667, "B": 667, "P": 667, "S": 667,
         "V": 667, "X": 667, "Y": 667, "K": 667, "G": 778, "O": 778,
         "Q": 778, "γ": 500, "–": 556, "—": 1000, "·": 333}


def num(value: float, places: int = 1) -> str:
    """A number with no zeros past its end, as sheets have it."""
    text = f"{value:.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return localized("0" if text == "-0" else text)


#: The face of the titles (Montserrat, resources/fonts), and how much wider
#: than those of Arial its letters are here.
TITLES, BROAD = "titles", 1.33


def text_width(words: str, height: float, bold: bool = False,
               face: str = "") -> float:
    """How wide words are, mm, by the height of their capitals."""
    wide = sum(_WIDE.get(c, 722 if c.isupper() else 556) for c in words)
    return wide / 1000 * height / CAPITAL * NARROW * (
        1.07 if bold else 1.0) * (BROAD if face else 1.0)


def title_lines(words: str, room: float) -> list[str]:
    """The name of a drawing in one line; in two, when it is too long for
    its room."""
    def wide(some) -> float:
        return text_width(" ".join(some), 4.6, face=TITLES)
    parts = words.split(" ")
    if wide(parts) <= room / .7:          # a little smaller
        return [words]
    n = next((n for n in range(len(parts) - 1, 0, -1)
              if wide(parts[:n]) <= room), 0)
    return [" ".join(parts[:n]), " ".join(parts[n:])] if n else [words]


class Draft:
    #: The scales in it, ``[(x0, y0, x1, y1, 1 to how many)]``, the last over
    #: the others: 0 where it is of no scale. None is said of the rest.
    zones: tuple = ()

    """Strokes being put on paper."""

    def __init__(self) -> None:
        self.marks: list = []

    # ---- strokes ----------------------------------------------------------------------
    def zone(self, x0, y0, x1, y1, scale) -> None:
        """A part of it at a scale of its own."""
        self.zones = (*self.zones, (x0, y0, x1, y1, scale))

    def line(self, x1, y1, x2, y2, color=INK, width=.18, dash="") -> None:
        self.path([(x1, y1), (x2, y2)], color, width, dash=dash)

    def path(self, points, color=INK, width=.18, closed=False, fill=None,
             dash="") -> None:
        if not len(points):
            return
        self.marks.append(["line", [[round(float(x), 3), round(float(y), 3)]
                                    for x, y in points], color,
                           round(float(width), 3), bool(closed), fill, dash])

    def box(self, x, y, w, h, color=INK, width=.18, fill=None) -> None:
        self.path([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], color,
                  width, True, fill)

    def circle(self, x, y, r, color=INK, width=.18, fill=None) -> None:
        self.marks.append(["circle", *(round(float(v), 3) for v in (x, y, r)),
                           color, width, fill])

    def text(self, x, y, words, height=2.2, color=INK, align="left",
             bold=False, angle=0.0, backed=False, face="") -> None:
        """Words on the line that goes through ``(x, y)``: from there, about
        it (``center``) or up to it (``right``); in another ``face``, those of
        the titles."""
        if str(words):
            self.marks.append(["text", round(float(x), 3), round(float(y), 3),
                               str(words), height, color, align, bool(bold),
                               round(float(angle), 2), bool(backed), *(
                                   [face] if face else [])])

    def cut(self, points, color=CONCRETE, width=.5) -> None:
        """Concrete that is cut: grey, with its sand and its stones."""
        self.marks.append(["cut", [[round(float(x), 3), round(float(y), 3)]
                                   for x, y in points], color,
                           len(self.marks) + 1])
        self.path(points, INK, width, True)

    def hatch(self, points, color=THIN, step=1.2) -> None:
        self.marks.append(["hatch", [[round(float(x), 3), round(float(y), 3)]
                                     for x, y in points], color, step])

    # ---- figures of a drawing --------------------------------------------------------
    def dim(self, a, b, words=None, start=None, color=DIM, height=1.9,
            side=1) -> None:
        """A dimension from ``a`` to ``b``, level or upright, where its line
        is; ``start`` is where the lines that bring it begin, ``side`` where
        its words stand: 1 over (or left), -1 under (or right)."""
        (x1, y1), (x2, y2) = a, b
        upright = abs(x2 - x1) < abs(y2 - y1)
        self.line(x1, y1, x2, y2, color, .13)
        for x, y in (a, b):
            self.line(x - .8, y + .8, x + .8, y - .8, color, .3)
            if start is not None and upright:
                self.line(start, y, x + math.copysign(1, x - start), y,
                          color, .1)
            elif start is not None:
                self.line(x, start, x, y + math.copysign(1, y - start),
                          color, .1)
        if not words:
            return
        x, y = (x1 + x2) / 2, (y1 + y2) / 2
        fits = text_width(words, height) < abs(
            y2 - y1 if upright else x2 - x1) - .6
        if not upright:
            self.text(x, y - .7 if side > 0 else y + .8 + height, words,
                      height, color, "center")
        elif fits:
            self.text(x - .7 if side > 0 else x + .7 + height, y, words,
                      height, color, "center", angle=-90)
        else:
            self.text(x - 1.2 if side > 0 else x + 1.2, y + height / 2,
                      words, height, color, "right" if side > 0 else "left")

    def leader(self, x, y, tx, ty, words, color=INK, height=1.9) -> None:
        """An arrow at ``(x, y)`` from words at ``(tx, ty)``."""
        right = tx >= x
        wide = text_width(words, height) + 1
        self.path([(x, y), (tx, ty), (tx + wide if right else tx - wide, ty)],
                  color, .15)
        a = math.atan2(ty - y, tx - x)
        self.path([(x, y), *((x + 2 * math.cos(a + t), y + 2 * math.sin(a + t))
                             for t in (.17, -.17))], color, .1, True, color)
        self.text(tx + (.6 if right else -.6), ty - .7, words, height, color,
                  "left" if right else "right")

    def title(self, x, y, number, words, scale, most=None) -> float:
        """The number, the name and the scale of a drawing; how wide: no more
        than ``most``, its words smaller, and then cut, when they are."""
        size, room = 4.6, (most or 1e9) - 12
        lines = title_lines(words, room)
        if len(lines) > 1:
            self.text(x + 11, y - 6.8, lines[0], size, INK, face=TITLES)
            words = lines[1]
        size = max(2.4, min(size, size * room / max(text_width(
            words, size, face=TITLES), 1e-6)))
        while text_width(words, size, face=TITLES) > room + .05 \
                and len(words) > 4:
            words = words[:-2].rstrip("… ") + "…"
        self.box(x, y - 5.2, 8.6, 8.6, HEAD, .1, HEAD)
        self.text(x + 4.3, y + 1.0, number, 3.9 if len(number) < 3 else 3.0,
                  "#ffffff", "center", face=TITLES)
        self.text(x + 11, y - .3, words, size, INK, face=TITLES)
        self.text(x + 11, y + 4.0, scale, 2.4, THIN, face=TITLES)
        return 11 + text_width(words, size, face=TITLES)

    def table(self, x, y, title, head, rows, widths, height=2.0, row=4.6,
              strong=()) -> float:
        """A table; where it ends."""
        whole = sum(widths)
        self.box(x, y, whole, 5.6, HEAD, .1, HEAD)
        size = min(2.6, 2.6 * (whole - 3) / max(text_width(
            title, 2.6, True), 1e-6))
        self.text(x + whole / 2, y + 2.8 + size / 2, title, size, AMBER,
                  "center", True)
        y += 5.6
        for k, cells in enumerate([head, *rows]):
            bold = k == 0 or k - 1 in strong
            self.box(x, y, whole, row, GRID, .1, NAMED if bold and k else
                     EVERY if k and not k % 2 else None)
            if k == 0:
                self.line(x, y + row, x + whole, y + row, INK, .25)
            at = x
            for i, (cell, wide) in enumerate(zip(cells, widths)):
                if i:
                    self.line(at, y, at, y + row, GRID, .1)
                words = str(cell)
                size = height * min(1.0, (wide - .8) / max(text_width(
                    words, height, bold), 1e-6))
                self.text(at + wide / 2, y + row / 2 + size / 2, words, size,
                          INK, "center", bold)
                at += wide
            y += row
        return y

    def level(self, x, y, words, name="") -> None:
        """The mark of a height, its point at ``(x, y)``."""
        self.path([(x, y), (x - 1.4, y - 2.4), (x + 1.4, y - 2.4)], INK, .2,
                  True, INK)
        self.text(x + 2.6, y - 1.2, words, 2.0)
        if name:
            self.text(x + 2.6, y + 2.8, name, 1.7, THIN)

    def broken(self, a, b, color=INK) -> None:
        """The line of a piece that goes on past what is drawn."""
        (x1, y1), (x2, y2) = a, b
        long = math.dist(a, b)
        ux, uy = (x2 - x1) / long, (y2 - y1) / long
        x, y = (x1 + x2) / 2, (y1 + y2) / 2
        out = [(x1 - 1.5 * ux, y1 - 1.5 * uy)]
        for u, v in ((-1.3, 0), (-.6, -1.3), (.6, 1.3), (1.3, 0)):
            out.append((x + u * ux - v * uy, y + u * uy + v * ux))
        self.path([*out, (x2 + 1.5 * ux, y2 + 1.5 * uy)], color, .18)

    # ---- the whole of it -----------------------------------------------------------------
    @property
    def bounds(self) -> tuple:
        return bounds(self.marks)

    def add(self, other, dx: float = 0.0, dy: float = 0.0) -> None:
        """Another drawing in this one."""
        self.marks += moved(other.marks if isinstance(other, Draft)
                            else other, dx, dy)

    def trimmed(self) -> tuple:
        """The strokes with their upper left corner at 0, and their size."""
        x0, y0, x1, y1 = self.bounds
        return moved(self.marks, -x0, -y0), x1 - x0, y1 - y0


def _around(mark) -> list:
    """The corners of a stroke."""
    kind = mark[0]
    if kind in ("line", "cut", "hatch"):
        return mark[1]
    if kind == "circle":
        _k, x, y, r, *_more = mark
        return [(x - r, y - r), (x + r, y + r)]
    _k, x, y, words, height, _c, align, bold, angle, _b, *face = mark
    wide = text_width(words, height, bold, *face)
    left = {"left": 0.0, "center": -wide / 2, "right": -wide}[align]
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    return [(x + u * c - v * s, y + u * s + v * c)
            for u in (left, left + wide) for v in (-height, .3 * height)]


def bounds(marks) -> tuple:
    """``(left, top, right, bottom)`` of some strokes."""
    points = [p for m in marks for p in _around(m)]
    if not points:
        return 0.0, 0.0, 0.0, 0.0
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def moved(marks, dx: float, dy: float) -> list:
    out = []
    for m in marks:
        m = list(m)
        if m[0] in ("circle", "text"):
            m[1], m[2] = round(m[1] + dx, 3), round(m[2] + dy, 3)
        else:
            m[1] = [[round(x + dx, 3), round(y + dy, 3)] for x, y in m[1]]
        out.append(m)
    return out


def scaled(marks, k: float) -> list:
    """Strokes ``k`` times as big; the lines keep their width."""
    out = []
    for m in marks:
        m = list(m)
        if m[0] in ("circle", "text"):
            m[1], m[2] = round(m[1] * k, 3), round(m[2] * k, 3)
            at = 3 if m[0] == "circle" else 4
            m[at] = round(m[at] * k, 3)
        else:
            m[1] = [[round(x * k, 3), round(y * k, 3)] for x, y in m[1]]
        out.append(m)
    return out


def _inside(x: float, y: float, ring) -> bool:
    got = False
    for (x1, y1), (x2, y2) in zip(ring, [*ring[1:], ring[0]]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (
                y2 - y1) + x1:
            got = not got
    return got


def grains(mark) -> tuple:
    """The sand and the stones of a cut: ``(points, triangles)``, always the
    same for the same stroke."""
    _k, ring, _color, seed = mark
    xs, ys = zip(*ring)
    x0, y0 = min(xs), min(ys)
    w, h = max(xs) - x0, max(ys) - y0
    pick = random.Random(seed)
    sand = [(x0 + pick.random() * w, y0 + pick.random() * h)
            for _ in range(min(int(w * h * 1.2), 6000))]
    stones = []
    for _ in range(min(int(w * h * .05) + 1, 400)):
        x, y = x0 + pick.random() * w, y0 + pick.random() * h
        a, r = pick.random() * 6.3, .35 + pick.random() * .45
        stones.append([(x + r * math.cos(a + k * 2.1), y + r * math.sin(
            a + k * 2.1)) for k in range(3)])
    return [p for p in sand if _inside(*p, ring)], [
        t for t in stones if all(_inside(*p, ring) for p in t)]


def strokes(mark) -> list:
    """The lines of a hatch, slanted, cut by its outline."""
    _k, ring, _color, step = mark
    turned = [(x + y, y) for x, y in ring]    # lines of x + y constant
    low, high = min(p[0] for p in turned), max(p[0] for p in turned)
    out = []
    c = low + step / 2
    while c < high:
        hits = []
        for (u1, y1), (u2, y2) in zip(turned, [*turned[1:], turned[0]]):
            if (u1 > c) != (u2 > c):
                hits.append(y1 + (y2 - y1) * (c - u1) / (u2 - u1))
        hits.sort()
        out += [((c - a, a), (c - b, b)) for a, b in zip(hits[::2],
                                                         hits[1::2])]
        c += step
    return out
