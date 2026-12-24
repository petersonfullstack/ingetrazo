# SPDX-License-Identifier: GPL-3.0-or-later
"""The view's scale bar: how long a round length is on the screen, and how
its number is written."""
from __future__ import annotations

import math

from core import units

#: The bar is the longest round length that fits in this many pixels.
MAX_PX = 140.0


def round_length(px_per_metre: float, unit: str = "m",
                 max_px: float = MAX_PX) -> float:
    """The longest 1, 2 or 5 × 10ⁿ — of metres, or of feet in a model in
    feet and inches — no wider than ``max_px``. In metres."""
    from core.grid import default_spacing
    base = default_spacing(unit)
    fits = max_px / (px_per_metre * base)
    ten = 10.0 ** math.floor(math.log10(fits))
    return base * ten * next(k for k in (5.0, 2.0, 1.0)
                             if k * ten <= fits * (1.0 + 1e-9))


def short_length(metres: float, unit: str = "m") -> str:
    """``metres`` with only the decimals it needs: «50 m», «0.5 m»."""
    for decimals in range(6):
        text = units.format_length(metres, unit, decimals)
        read = units.parse(text, "length", unit)
        if read.ok and abs(read.value - metres) <= 1e-6 * metres:
            break
    return units.localized(text)
