# SPDX-License-Identifier: GPL-3.0-or-later
"""What the drawings of the bars have in common: a dimension with words over
and under it, a stirrup with its hooks, the end of a piece that goes on."""
from __future__ import annotations

import math

import numpy as np

from core.drafting import BAR, DIM, INK, THIN, Draft, text_width


def measured(d: Draft, a: float, b: float, y: float, over="", under="",
             size: float = 1.9) -> None:
    """A level dimension: its length ``over`` it and something else of that
    stretch ``under`` it."""
    d.line(a, y, b, y, DIM, .13)
    for x in (a, b):
        d.line(x - .7, y + .7, x + .7, y - .7, DIM, .3)
        d.line(x, y - 1.2, x, y + 1.2, DIM, .1)
    if over:
        d.text((a + b) / 2, y - .9, over, size, DIM, "center")
    if under:
        d.text((a + b) / 2, y + .9 + size, under, size, INK, "center")


def upright(d: Draft, x: float, a: float, b: float, words: str,
            size: float = 1.9) -> None:
    """An upright dimension with its words at its left."""
    d.line(x, a, x, b, DIM, .13)
    for y in (a, b):
        d.line(x - .7, y + .7, x + .7, y - .7, DIM, .3)
        d.line(x - 1.2, y, x + 1.2, y, DIM, .1)
    d.text(x - .9, (a + b) / 2, words, size, DIM, "center", angle=-90)


def stirrup(d: Draft, x: float, y: float, w: float, h: float,
            width: float = .35, hook: float = 2.6) -> None:
    """A stirrup: its corners round and its hooks at 135 degrees."""
    r = min(1.0, w / 5, h / 5)
    at = []
    for cx, cy, a in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                      (x + r, y + h - r, 90), (x + r, y + r, 180)):
        at += [(cx + r * math.cos(math.radians(a + t)),
                cy + r * math.sin(math.radians(a + t)))
               for t in (0, 30, 60, 90)]
    d.path(at, BAR, width, True)
    g = min(hook, .55 * min(w, h)) * .7
    d.line(x + .25, y + r, x + .25 + g, y + r + g, BAR, width)
    d.line(x + r, y + .25, x + r + g, y + .25 + g, BAR, width)


def goes_on(d: Draft, x0: float, x1: float, y: float) -> None:
    """The line of a column that goes on past what is drawn."""
    m = (x0 + x1) / 2
    d.path([(x0 - 1.6, y), (m - 1.3, y), (m - .5, y - 1.9), (m + .5, y + 1.9),
            (m + 1.3, y), (x1 + 1.6, y)], INK, .2)


def named(d: Draft, x: float, y: float, words: str, scale: str) -> None:
    """The name of a cut, about ``x``, with its scale."""
    wide = text_width(words, 2.5)
    d.text(x, y, words, 2.5, INK, "center")
    d.line(x - wide / 2 - 1, y + 1, x + wide / 2 + 1, y + 1, INK, .2)
    d.text(x, y + 4, scale, 2.0, THIN, "center")


def spread(at: list, gap: float) -> list:
    """Places for words one under the other, as near ``at`` as may be."""
    order = np.argsort(at)
    out, last = list(at), -1e9
    for i in order:
        last = out[i] = max(at[i], last + gap)
    back = (max(out) - max(at)) / 2 if out else 0.0
    return [v - back for v in out]
