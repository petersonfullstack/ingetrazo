# SPDX-License-Identifier: GPL-3.0-or-later
"""Concrete in a fire (NBR 15200:2024, with its erratum of October): the least
sizes and distances from the axis of the bars to the heated face of beams,
slabs, columns and walls (tabular method, 8.2), the time a column stands
(8.3.2; general tables, Annex E), and how hot a section gets and what it still
takes (general analytic method, 8.3.1, with Annexes C and F), which is not of
columns. kN, m, minutes, °C.

Four cells of Annex E are misprinted in it and are here as in the edition of
2012, which it keeps: Table E.1 at 90 minutes, λ 60 ("55/25" for 550/25), E.5
at 120, λ 50 ("550/45" for 600/45), E.6 at 180, λ 50 ("500:60") and E.9 at 60,
λ 50 ("250:25")."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property, lru_cache

import numpy as np

from core import concrete_strength as cs
from core.nbr6118 import E_S, Concrete

#: The times a structure may be asked to stand for.
TIMES = (30, 60, 90, 120, 180)
#: The forces in a fire, as a part of those of the design without wind (8.1).
PART = .70
#: The edition what is asked here is of, as the report names it.
EDITION = "NBR 15200:2024"

# Least width and distance of the axis of the bars, mm, by time.
_SIMPLE = {30: "80/25 120/20 160/15 190/15", 60: "120/40 160/35 190/30 300/25",
           90: "140/60 190/45 300/40 400/35",
           120: "190/68 240/60 300/55 500/50",
           180: "240/80 300/70 400/65 600/60"}
_CONTINUOUS = {30: "80/15 160/12", 60: "120/25 190/12", 90: "140/37 250/25",
               120: "190/45 300/35 450/35 500/30",
               180: "240/60 400/50 550/50 600/40"}
#: The least web (bw) of a beam.
_WEB = {30: 80, 60: 100, 90: 100, 120: 120, 180: 140}
#: Slabs: the height that keeps the fire below, and the distance of the bars
#: of one held all round and up to 1.5 times as long as wide, up to twice,
#: of one that spans one way, and of one that goes on over its supports.
_SLAB = {30: (60, 10, 10, 10, 10), 60: (80, 10, 15, 20, 10),
         90: (100, 15, 20, 30, 15), 120: (120, 20, 25, 40, 20),
         180: (150, 30, 40, 55, 30)}
#: Flat slabs: the height, and the distance of the bars.
_FLAT = {30: (150, 10), 60: (180, 15), 90: (200, 25), 120: (200, 35),
         180: (200, 45)}
#: Ribs: of both ways, simply held or going on past an edge; of one way.
_RIBS = {
    "simple": {30: "80/15", 60: "100/35 120/25 190/15",
               90: "120/45 160/40 250/30", 120: "160/60 190/55 300/40",
               180: "220/75 260/70 410/60"},
    "continuous": {30: "80/10", 60: "100/25 120/15 190/10",
                   90: "120/35 160/25 250/15", 120: "160/45 190/40 300/30",
                   180: "310/60 600/50"},
    "one": {30: "80/25 100/20", 60: "100/45 120/40", 90: "130/60 150/50",
            120: "160/65 220/50", 180: "220/80"}}
#: Column walls heated on one face and on both, by μfi (0.35 and 0.70).
_WALLS = {1: {30: "100/10 120/10", 60: "110/10 130/10", 90: "120/20 140/25",
              120: "150/25 160/35", 180: "180/40 210/50"},
          2: {30: "120/10 120/10", 60: "120/10 140/10", 90: "140/10 170/25",
              120: "160/25 220/35", 180: "200/45 270/55"}}
#: How many times its thickness one may be high.
HIGHEST = 40
#: Columns heated on more than one face (Annex E), by the mechanical ratio of
#: their steel and the eccentricity: 0, up to 10 mm (a fortieth of a side over
#: 40 cm); 1, a quarter of it (10 cm); 2, half of it (20 cm). By line: the
#: time, λfi, and ``b/c1`` for νfi of 0.15, 0.3, 0.5 and 0.7. ``-``: over
#: 60 cm.
_COLUMNS = {
    # Table E.1
    (0.1, 0): """
        30 30  150/25 150/25 150/25 150/25
        30 40  150/25 150/25 150/25 150/25
        30 50  150/25 150/25 150/25 200/25
        30 60  150/25 150/25 200/25 250/25
        30 70  150/25 150/25 250/25 300/25
        30 80  150/25 200/25 250/30:300/25 350/25
        60 30  150/25 150/25 200/25 200/30:250/25
        60 40  150/25 150/25 200/25 250/25
        60 50  150/25 200/25 250/25 300/25
        60 60  150/25 200/40:250/25 250/40:300/25 350/30:400/25
        60 70  200/25 250/30:300/25 300/40:350/25 450/35:550/25
        60 80  200/30:250/25 250/40:300/25 400/30:450/25 550/60:600/35
        90 30  150/25 200/25 200/50:250/25 250/30:300/25
        90 40  150/35:200/25 200/30:250/25 250/25 300/25
        90 50  200/25 250/25 300/25 350/50:400/25
        90 60  200/35:250/25 250/40:300/25 350/35:400/25 450/50:550/25
        90 70  250/25 300/35:350/25 400/45:550/25 600/40
        90 80  250/30:300/25 350/35:400/25 550/40:600/25 -
        120 30  200/25 250/25 250/25 300/45:350/25
        120 40  250/25 250/25 300/25 400/25
        120 50  250/25 300/25 350/50:400/25 450/50:500/25
        120 60  250/25 350/25 450/40:500/25 550/50
        120 70  250/50:300/25 400/25 500/60:550/25 -
        120 80  300/25 450/40:500/25 600/45 -
        180 30  250/25 250/25 350/25 400/50:450/25
        180 40  250/25 300/30:350/25 400/25 450/50:500/25
        180 50  250/50:300/25 350/50:400/25 450/40:500/25 550/60:600/35
        180 60  300/40:350/25 450/25 550/40:600/25 -
        180 70  350/30:400/25 500/25 600/80 -
        180 80  400/30:450/25 550/45:600/25 - -
    """,
    # Table E.2
    (0.1, 1): """
        30 30  150/25 150/25 200/30:250/25 300/30:350/25
        30 40  150/25 150/30:200/25 300/25 500/40:550/25
        30 50  150/25 200/40:250/25 350/40:500/25 550/25
        30 60  150/25 300/25 550/25 600/30
        30 70  200/25 350/40:500/25 550/30:600/25 -
        30 80  250/25 550/25 - -
        60 30  150/30:200/25 200/40:300/25 300/40:500/25 500/25
        60 40  200/30:250/25 300/35:350/25 450/50:550/25 550/40:600/25
        60 50  200/40:300/25 350/45:550/25 550/30:600/30 600/55
        60 60  250/35:400/25 450/50:550/25 600/35 -
        60 70  300/40:500/25 550/30:600/25 600/80 -
        60 80  400/40:550/25 600/30 - -
        90 30  200/40:250/25 300/40:400/25 500/50:550/25 550/40:600/25
        90 40  250/40:350/25 350/50:550/25 550/35:600/25 600/50
        90 50  300/40:500/25 500/60:550/25 600/40 -
        90 60  300/50:550/25 550/45:600/25 - -
        90 70  400/50:550/25 600/45 - -
        90 80  500/60:600/25 - - -
        120 30  250/50:350/25 400/50:550/25 550/25 550/60:600/45
        120 40  300/50:500/25 500/50:550/25 550/50:600/25 -
        120 50  400/50:550/25 550/50:600/25 600/60 -
        120 60  500/50:550/25 550/55:600/50 - -
        120 70  500/60:600/25 600/60 - -
        120 80  550/50:600/25 - - -
        180 30  400/50:500/25 500/60:550/25 550/60:600/30 -
        180 40  500/50:550/25 550/50:600/25 600/80 -
        180 50  550/25 600/60 - -
        180 60  550/50:600/25 600/80 - -
        180 70  600/55 - - -
        180 80  600/70 - - -
    """,
    # Table E.3
    (0.1, 2): """
        30 30  150/25 400/40:550/25 500/25 -
        30 40  200/25 550/25 550/35:600/30 -
        30 50  250/30:300/25 550/30:600/25 - -
        30 60  300/40:550/25 600/25 - -
        30 70  400/40:550/25 - - -
        30 80  550/25 - - -
        60 30  300/35:500/25 500/50:550/25 550/50:600/40 -
        60 40  350/40:550/25 550/40:600/30 - -
        60 50  450/50:550/25 550/50:600/40 - -
        60 60  550/30 600/80 - -
        60 70  550/35 - - -
        60 80  550/40 - - -
        90 30  350/50:550/25 550/45:600/40 600/80 -
        90 40  500/60:600/30 550/60:600/50 - -
        90 50  550/40 600/80 - -
        90 60  550/50:600/45 - - -
        90 70  550/60:600/50 - - -
        90 80  600/70 - - -
        120 30  550/40:600/30 550/50 - -
        120 40  550/50:600/45 600/70 - -
        120 50  550/55:600/50 - - -
        120 60  550/60:600/50 - - -
        120 70  600/70 - - -
        120 80  - - - -
        180 30  550/50 600/80 - -
        180 40  550/60 - - -
        180 50  600/70 - - -
        180 60  - - - -
        180 70  - - - -
        180 80  - - - -
    """,
    # Table E.4
    (0.5, 0): """
        30 30  150/25 150/25 150/25 150/25
        30 40  150/25 150/25 150/25 150/25
        30 50  150/25 150/25 150/25 200/25
        30 60  150/25 150/25 150/25 200/30:250/25
        30 70  150/25 150/25 200/25 250/25
        30 80  150/25 150/25 200/30:250/25 300/25
        60 30  150/25 150/25 150/30:200/25 200/35:250/25
        60 40  150/25 150/25 200/25 250/30:300/25
        60 50  150/25 150/35:200/25 200/40:250/25 250/40:350/25
        60 60  150/25 200/30:250/25 250/30:300/25 300/40:450/25
        60 70  150/25 200/35:250/25 250/40:350/25 350/45:600/25
        60 80  150/35:200/25 250/30:300/25 300/40:500/25 450/50:600/35
        90 30  150/25 150/40:200/25 200/40:250/25 250/40:300/25
        90 40  150/25 200/35:250/25 250/30:300/25 300/40:400/25
        90 50  150/40:200/25 200/45:250/25 250/45:350/25 350/45:550/25
        90 60  200/25 250/35:300/25 300/45:400/25 400/50:600/35
        90 70  200/35:250/25 250/45:350/25 350/45:600/25 550/50:600/45
        90 80  200/45:250/25 250/50:400/25 400/50:600/35 600/60
        120 30  150/35:200/25 200/40:250/25 250/45:300/25 350/45:500/25
        120 40  200/25 250/25 300/45:350/25 400/50:550/25
        120 50  200/40:250/25 250/45:300/25 350/45:450/25 450/50:600/25
        120 60  200/50:250/25 300/45:350/25 400/50:550/25 500/60:600/35
        120 70  250/35:300/25 350/45:450/25 500/50:600/40 600/45
        120 80  250/45:300/25 400/50:550/25 500/60:600/45 600/60
        180 30  200/45:250/25 250/35:300/25 350/45:400/25 450/45:500/25
        180 40  250/25 300/45:350/25 450/25 500/55:600/50
        180 50  250/35:300/25 350/45:400/25 500/40:550/25 600/65
        180 60  300/40:350/25 450/25 500/60:600/55 600/80
        180 70  350/25 500/40:550/25 600/65 -
        180 80  400/30:450/25 500/55:600/45 600/80 -
    """,
    # Table E.5
    (0.5, 1): """
        30 30  150/25 150/25 150/25 200/30:250/25
        30 40  150/25 150/25 150/25 300/45:350/25
        30 50  150/25 150/25 200/30:250/25 350/40:450/25
        30 60  150/25 150/25 250/30:300/25 500/30:550/25
        30 70  150/25 150/35:200/25 350/30:400/25 550/35:600/30
        30 80  150/25 200/30:250/25 400/40:500/25 600/50
        60 30  150/25 150/35:200/25 250/35:350/25 350/40:550/25
        60 40  150/25 200/30:300/25 300/35:500/25 450/50:600/30
        60 50  150/30:200/25 200/40:350/25 300/45:550/25 500/50:600/35
        60 60  150/35:200/25 250/40:500/25 400/45:600/30 600/45
        60 70  200/30:300/25 300/40:500/25 500/40:600/35 600/80
        60 80  200/35:300/25 350/40:600/25 550/55:600/40 -
        90 30  150/35:200/25 200/45:300/25 300/45:550/25 550/50:600/40
        90 40  200/35:250/25 250/45:500/25 350/50:600/25 550/50:600/45
        90 50  200/40:300/25 300/45:550/25 550/50:600/35 600/55
        90 60  200/50:400/25 350/50:600/25 550/50:600/45 -
        90 70  300/35:500/25 400/50:600/35 600/50 -
        90 80  300/40:600/25 500/55:600/40 600/80 -
        120 30  200/45:300/25 300/45:550/25 450/50:600/25 550/60:600/50
        120 40  200/50:350/25 350/50:550/25 500/50:600/40 600/55
        120 50  250/45:450/25 450/50:600/25 550/55:600/45 600/80
        120 60  300/50:500/25 500/45:600/40 550/60:600/60 -
        120 70  350/50:550/25 500/50:550/45 600/75 -
        120 80  400/50:600/25 500/55:550/50 - -
        180 30  300/45:450/25 450/50:600/25 500/60:600/50 600/75
        180 40  350/50:500/25 500/50:600/25 600/60 -
        180 50  450/50:500/25 500/60:600/50 600/70 -
        180 60  500/50:600/25 550/60:600/55 - -
        180 70  500/55:600/35 600/65 - -
        180 80  500/60:600/55 600/75 - -
    """,
    # Table E.6
    (0.5, 2): """
        30 30  150/25 150/25 250/35:300/25 500/40:550/25
        30 40  150/25 150/30:200/25 300/35:450/25 550/30
        30 50  150/25 200/30:250/25 400/40:500/25 550/50:600/40
        30 60  150/25 200/35:300/25 450/50:550/25 -
        30 70  150/25 250/40:400/25 500/40:600/30 -
        30 80  150/25 300/40:500/25 550/50:600/40 -
        60 30  150/30:200/25 200/40:450/25 450/50:550/30 550/50:600/40
        60 40  150/35:250/25 250/40:500/25 500/40:550/35 600/60
        60 50  200/35:300/25 300/45:550/25 500/55:550/40 -
        60 60  200/40:500/25 400/40:600/30 550/50:600/45 -
        60 70  200/40:550/25 500/40:550/35 600/60 -
        60 80  250/40:600/25 500/45:600/35 - -
        90 30  250/40:450/25 300/50:500/25 500/55:600/40 600/80
        90 40  200/50:500/25 350/50:550/35 550/60:600/50 -
        90 50  250/45:550/25 500/45:550/40 600/60 -
        90 60  250/50:550/30 500/50:550/45 600/80 -
        90 70  300/50:550/35 550/50:600/45 - -
        90 80  350/50:600/35 550/60:600/50 - -
        120 30  250/50:550/25 500/50:550/40 550/50 -
        120 40  300/50:600/25 500/55:550/45 550/60:600/55 -
        120 50  400/50:550/35 500/60:600/45 600/80 -
        120 60  450/50:600/40 550/50 - -
        120 70  500/50:550/45 550/60:600/55 - -
        120 80  550/60:600/45 600/70 - -
        180 30  500/45:550/30 550/55 600/75 -
        180 40  500/50:600/40 550/60 - -
        180 50  500/60:550/50 600/70 - -
        180 60  550/50 600/75 - -
        180 70  550/60 - - -
        180 80  600/60 - - -
    """,
    # Table E.7
    (1.0, 0): """
        30 30  150/25 150/25 150/25 150/25
        30 40  150/25 150/25 150/25 150/25
        30 50  150/25 150/25 150/25 150/30:200/25
        30 60  150/25 150/25 150/25 200/30:250/25
        30 70  150/25 150/25 150/30:200/25 250/25
        30 80  150/25 150/25 200/30:250/25 250/30:300/25
        60 30  150/25 150/25 150/25 200/40:300/25
        60 40  150/25 150/25 200/30:250/25 250/35:350/25
        60 50  150/25 150/30:200/25 200/40:250/25 250/40:350/25
        60 60  150/25 150/40:250/25 250/35:300/25 300/40:600/25
        60 70  150/25 200/35:250/25 250/40:400/25 350/40:450/35
        60 80  150/30:200/25 200/40:300/25 300/40:550/25 350/45:450/40
        90 30  150/25 200/25 200/40:250/25 250/45:600/25
        90 40  150/25 200/35:250/25 250/35:350/25 300/45:600/30
        90 50  150/35:200/25 200/40:250/25 250/45:400/25 350/45:600/35
        90 60  150/40:250/25 250/55:300/25 300/45:550/25 400/50:600/40
        90 70  200/35:250/25 300/35:350/25 350/45:600/35 550/50:600/45
        90 80  200/40:250/25 300/40:500/25 350/50:600/40 550/65:600/55
        120 30  150/40:200/25 200/45:250/25 250/40:400/25 400/40:600/25
        120 40  200/30:250/25 250/25 300/45:400/25 400/50:600/30
        120 50  200/40:250/25 250/35:300/25 350/40:550/25 550/45:600/40
        120 60  200/45:250/25 250/45:400/25 400/50:600/25 550/60:600/50
        120 70  250/25 350/35:450/25 550/40:600/35 600/70
        120 80  250/35:300/25 350/40:550/25 550/50:600/45 -
        180 30  200/50:250/25 300/25 350/45:450/25 500/50:600/45
        180 40  250/25 300/45:350/25 450/45:550/25 550/60:600/55
        180 50  250/30:300/25 350/40:450/25 450/50:600/40 600/70
        180 60  250/40:350/25 350/50:500/25 550/55:600/50 600/80
        180 70  300/45:400/25 450/45:600/35 550/70:600/65 -
        180 80  350/40:450/25 550/50:600/40 600/75 -
    """,
    # Table E.8
    (1.0, 1): """
        30 30  150/25 150/25 150/25 200/30:300/25
        30 40  150/25 150/25 150/25 250/30:450/25
        30 50  150/25 150/25 200/25 300/35:500/25
        30 60  150/25 150/25 200/30:250/25 400/40:550/25
        30 70  150/25 150/25 250/35:300/25 500/35:600/30
        30 80  150/25 150/30:250/25 300/35:500/25 500/60:600/35
        60 30  150/25 150/30:200/25 200/40:400/25 300/50:600/30
        60 40  150/25 150/40:250/25 250/40:500/25 400/50:600/35
        60 50  150/25 200/35:400/25 300/40:600/25 500/45:600/40
        60 60  150/30:200/25 200/40:450/25 400/40:600/30 550/40:600/40
        60 70  150/35:200/25 240/40:550/25 450/45:500/35 600/60
        60 80  200/30:250/25 300/40:550/25 500/50:600/40 600/80
        90 30  200/25 200/40:300/25 250/40:550/25 500/50:600/45
        90 40  200/30:250/25 200/50:400/25 300/50:600/35 500/60:600/50
        90 50  200/35:300/25 250/50:550/25 400/50:600/40 600/55
        90 60  200/40:400/25 300/45:600/25 500/50:600/45 600/70
        90 70  200/45:450/25 300/50:600/35 550/55:600/50 -
        90 80  200/50:500/25 400/50:600/35 600/55 -
        120 30  200/40:250/25 250/50:400/25 450/45:600/30 600/60
        120 40  200/45:300/25 300/40:500/25 500/50:600/35 -
        120 50  250/40:400/25 400/40:550/25 550/50:600/45 -
        120 60  250/50:450/25 400/50:500/35 600/55 -
        120 70  300/40:500/25 500/45:600/35 - -
        120 80  300/50:550/25 500/60:600/40 - -
        180 30  300/35:400/25 450/50:550/25 500/60:600/45 -
        180 40  300/40:450/25 500/40:600/30 550/65:600/60 -
        180 50  400/40:500/25 500/45:600/35 600/75 -
        180 60  400/45:550/25 500/55:600/45 - -
        180 70  400/50:600/30 500/65:600/50 - -
        180 80  500/45:600/35 600/70 - -
    """,
    # Table E.9
    (1.0, 2): """
        30 30  150/25 150/25 200/30:300/25 500/30:550/25
        30 40  150/25 150/25 250/30:450/25 500/40:600/30
        30 50  150/25 150/30:200/25 300/35:500/25 550/35
        30 60  150/25 200/30:250/25 350/40:500/25 550/50
        30 70  150/25 200/30:300/25 450/50:550/25 -
        30 80  150/25 250/30:350/25 500/35:600/30 -
        60 30  150/25 200/35:450/25 350/40:600/30 550/45:600/40
        60 40  150/30:200/25 200/40:500/25 450/50:500/35 600/60
        60 50  150/35:250/25 250/40:550/25 500/40:600/35 600/80
        60 60  200/30:350/25 300/40:600/25 500/50:600/40 -
        60 70  250/30:450/25 350/40:600/30 550/50:600/45 -
        60 80  250/55:500/25 450/40:500/35 600/70 -
        90 30  200/35:300/25 250/50:550/25 500/50:600/40 600/70
        90 40  200/40:450/25 300/50:600/30 500/55:600/45 -
        90 50  200/45:500/25 350/50:600/35 550/50 -
        90 60  200/50:550/25 450/50:600/40 600/60 -
        90 70  250/45:600/30 500/50:600/45 600/80 -
        90 80  250/50:500/35 500/55:600/45 - -
        120 30  200/50:450/25 450/45:600/25 550/55:600/50 -
        120 40  250/50:500/25 500/40:600/30 600/65 -
        120 50  300/40:550/25 500/50:600/35 - -
        120 60  350/45:550/25 500/60:600/40 - -
        120 70  450/40:600/30 550/60:600/50 - -
        120 80  450/45:600/30 600/65 - -
        180 30  350/45:550/25 500/45:600/40 600/80 -
        180 40  450/45:600/30 500/60:600/45 - -
        180 50  450/50:600/35 500/70:600/55 - -
        180 60  500/45:600/40 550/70:600/65 - -
        180 70  500/50:600/40 600/75 - -
        180 80  500/55:600/45 - - -
    """,
}


def _pairs(text: str) -> list[tuple[float, float]]:
    """``80/25 120/20`` in metres, the narrowest first."""
    return [tuple(float(v) / 1000 for v in p.split("/"))
            for p in text.replace(":", " ").split()]


def _between(pairs, b: float) -> float | None:
    """The distance the bars need in a piece ``b`` wide (8.2: in a straight
    line from one pair to the next); None when it is too narrow."""
    if b < pairs[0][0] - 1e-6:
        return None
    return float(np.interp(b, *zip(*pairs)))


@dataclass(frozen=True)
class Asked:
    """What a piece needs: the least ``size`` and, as it is, the distance of
    the axis of its bars from the heated face; None: it is too narrow for
    any."""

    size: float
    c1: float | None
    #: The table it is of.
    table: str
    #: What the bars at the corners need from the side.
    corner: float | None = None


def beam(minutes: int, b: float, continuous: bool, layers: int = 1) -> Asked:
    """A beam heated below and on its sides (8.2.2)."""
    pairs = _pairs((_CONTINUOUS if continuous else _SIMPLE)[minutes])
    c1 = _between(pairs, b)
    # One layer in a narrow beam: its corners are the hottest.
    narrow = pairs[1 if continuous else 2][0]
    return Asked(max(pairs[0][0], _WEB[minutes] / 1000), c1,
                 "Table 5" if continuous else "Table 4",
                 None if c1 is None else c1 + .010 if layers < 2
                 and b <= narrow + 1e-6 else c1)


def web(minutes: int) -> float:
    """The least web of a beam that keeps the fire on one side (8.2.2)."""
    return _WEB[minutes] / 1000


def spare(asked: float, there: float) -> float:
    """What the bars of a slab that spans one way may come nearer to the fire
    for the steel there is to spare (8.2.1)."""
    return (24.5 - 35 * PART * min(max(asked / max(there, 1e-12), .7),
                                   1.0)) / 1000


def slab(minutes: int, kind: str, ratio: float = 1.0) -> Asked:
    """A solid slab: ``simple`` (``ratio`` is ly/lx), ``one`` way,
    ``continuous`` or ``flat`` (8.2.3)."""
    if kind == "flat":
        h, c1 = _FLAT[minutes]
        return Asked(h / 1000, c1 / 1000, "Table 8")
    h, square, long, one, on = _SLAB[minutes]
    c1 = on if kind == "continuous" else one if kind == "one" or ratio > 2 \
        else long if ratio > 1.5 else square
    return Asked(h / 1000, c1 / 1000,
                 "Table 7" if kind == "continuous" else "Table 6")


def rib(minutes: int, b: float, kind: str) -> Asked:
    """A rib: ``simple``, ``continuous`` (both ways) or ``one`` way."""
    pairs = _pairs(_RIBS[kind][minutes])
    return Asked(pairs[0][0], _between(pairs, b), {
        "simple": "Table 9", "continuous": "Table 10", "one": "Table 11"}[
            kind])


def topping(minutes: int, one: bool) -> Asked:
    """The topping of a ribbed slab, as the slab it is."""
    h, square, _long, one_, _on = _SLAB[minutes]
    return Asked(h / 1000, (one_ if one else square) / 1000,
                 "Table 6" if one else "Table 9")


def wall(minutes: int, mu: float, faces: int = 2) -> Asked | None:
    """A column that is a wall, heated on so many faces (Table 13); None when
    it is pressed more than the table goes to."""
    if mu > .702:                         # what the cold check lets go by
        return None
    low, high = _pairs(_WALLS[faces][minutes])
    t = min(max((mu - .35) / .35, 0.0), 1.0)
    return Asked(*(p + (q - p) * t for p, q in zip(low, high)), "Table 13")


# ---- columns ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Stands:
    """How long a column stands (8.3.2), with the parts it is made of."""

    load: float
    axis: float
    length: float
    size: float
    bars: float

    @property
    def minutes(self) -> float:
        all_ = self.load + self.axis + self.length + self.size + self.bars
        return 120 * (max(all_, 0.0) / 120) ** 1.8


def stands(mu: float, c1: float, length: float, b: float, h: float,
           area: float, many: int, steel: float, off: float) -> Stands | str:
    """How long a column with more than one face heated stands: ``mu`` is
    NSd,fi/NRd, ``length`` ℓef,fi, ``steel`` the area of its ``many`` bars and
    ``off`` the eccentricity of the first order. What is out of the reach of
    the formula is told instead: its name."""
    b, h = min(b, h), max(b, h)
    size = 2 * area / (b + h) if h <= 1.5 * b + 1e-9 else 1.2 * b
    if size < .190 - 1e-6:
        return "size"
    if off > .15 * b + 1e-6:
        return "eccentricity"
    if steel > .04 * area + 1e-9:
        return "steel"
    if length > 6 + 1e-6:
        return "length"
    if c1 < .025 - 1e-6:
        return "axis"
    return Stands(83 * (1 - mu), 1.6 * (min(c1, .080) * 1000 - 30),
                  9.6 * (5 - length), .09 * min(size, .450) * 1000,
                  12.0 if many > 4 else 0.0)


#: The widest column of the tables of Annex E: over it, a study of its own.
WIDEST = .60
_LOADS, _SLENDER = (.15, .3, .5, .7), (30, 40, 50, 60, 70, 80)
_STEELS = (.1, .5, 1.0)


@lru_cache
def _tabled(steel: float, off: int) -> dict:
    out = {}
    for line in _COLUMNS[steel, off].split("\n"):
        if line.strip():
            t, slender, *cells = line.split()
            out[int(t), int(slender)] = [
                None if c == "-" else _pairs(c) for c in cells]
    return out


def _weights(at, x: float) -> list[tuple]:
    """The two of ``at`` beside ``x``, each with its part."""
    x = min(max(x, at[0]), at[-1])
    i = min(max(int(np.searchsorted(at, x)) - 1, 0), len(at) - 2)
    t = (x - at[i]) / (at[i + 1] - at[i])
    return [(k, w) for k, w in ((i, 1 - t), (i + 1, t)) if w > 1e-9]


def column(minutes: int, ratio: float, load: float, slender: float,
           off: float, b: float, c1: float) -> Asked | str:
    """The least side of a column by the general tables (Annex E): ``ratio``
    is ω, ``load`` νfi, ``slender`` λfi and ``off`` the eccentricity of the
    first order. What is out of the reach of the tables is told instead: its
    name; ``side`` where they leave a column this wide to a study of its
    own."""
    most = (.010, .25 * b, .5 * b) if b <= .4 + 1e-9 else (.025 * b, .1, .2)
    if ratio < .1 - 1e-6 or ratio > 1 + 1e-6:
        return "steel"
    if load > .7 + 1e-6:
        return "load"
    if slender > 80 + 1e-6:
        return "length"
    if off > most[2] + 1e-6:
        return "eccentricity"
    side, least, over = 0.0, 0.0, False
    for o, p in _weights(_STEELS, ratio):
        for e, q in _weights(most, off):
            table = _tabled(_STEELS[o], e)
            for s, r in _weights(_SLENDER, slender):
                for n, t in _weights(_LOADS, load):
                    cell = table[minutes, _SLENDER[s]][n]
                    if cell is None:      # over 60 cm: no less than that
                        cell, over = [(WIDEST, .025)], True
                    w = p * q * r * t
                    least += w * cell[-1][1]
                    # With its bars farther in, it may be narrower.
                    c, width = zip(*((c, b_) for b_, c in reversed(cell)))
                    side += w * float(np.interp(c1, c, width))
    return "side" if over and b >= side - 1e-6 else Asked(side, least,
                                                          "Annex E")


# ---- how hot it gets ------------------------------------------------------------------------

#: Of the concrete and of the bars (Tables 1 and 2), by temperature.
HEAT = np.array([20, *range(100, 1300, 100)], float)
KC = np.array([1, 1, .95, .85, .75, .60, .45, .30, .15, .08, .04, .01, 0])
PULL = {"CA-50": np.array([1, 1, 1, 1, 1, .78, .47, .23, .11, .06, .04, .02,
                           0]),
        "CA-60": np.array([1, 1, 1, 1, .94, .67, .40, .12, .11, .08, .05, .03,
                           0])}
PRESS = np.array([1, 1, .89, .78, .67, .56, .33, .10, .08, .06, .04, .02, 0])
KE = {"CA-50": np.array([1, 1, .90, .80, .70, .60, .31, .13, .09, .07, .04,
                         .02, 0]),
      "CA-60": np.array([1, 1, .87, .72, .56, .40, .24, .08, .06, .05, .03,
                         .02, 0])}
#: Of the air to the concrete (Annex F), and how the concrete weighs (kg/m³):
#: with it the temperatures are those of Annex A of EN 1992-1-2.
CONVECTION, EMITS, STEFAN, WEIGHS = 25.0, .7, 5.67e-8, 2300.0
#: The specific heat between 100 and 115 °C of a concrete 1.5 % damp (C.2).
DAMP = 1470.0


def gas(t):
    """The standard fire (3.7)."""
    return 20 + 345 * np.log10(8 * np.asarray(t, float) + 1)


def _conducts(q):
    q = q / 100
    return 1.36 - .136 * q + .0057 * q * q


def _holds(q):
    """What a cubic metre takes to be a degree hotter (C.2, C.4)."""
    c = np.interp(q, (100, 100.01, 115, 200, 400), (900, DAMP, DAMP, 1000,
                                                     1100))
    return c * WEIGHS * np.interp(q, (115, 200, 400, 1200), (1, .98, .95,
                                                             .88))


@lru_cache(maxsize=256)
def heated(w: float, h: float, faces: str, minutes: int) -> tuple:
    """How hot a section gets with the ``faces`` heated, of ``l``, ``r``,
    ``b`` and ``t``: the middles of its cells across and up, from its middle,
    and their temperatures (rows up). No heat goes out by the others, which
    is on the safe side."""
    # The same on two sides: half of it, which hands no heat over its middle.
    if "l" in faces and "r" in faces:
        x, y, q = heated(w / 2, h, faces.replace("r", ""), minutes)
        return (np.concatenate([x - w / 4, w / 4 - x[::-1]]), y,
                np.concatenate([q, q[:, ::-1]], 1))
    if "b" in faces and "t" in faces:
        x, y, q = heated(w, h / 2, faces.replace("t", ""), minutes)
        return (x, np.concatenate([y - h / 4, h / 4 - y[::-1]]),
                np.concatenate([q, q[::-1]]))
    def cells(size, one):
        # Fine enough near the fire; one that is cold that way is one cell.
        return max(int(round(size / (.005 if size <= .25 else .010))), 4) \
            if one else 1
    nx, ny = cells(w, "l" in faces or "r" in faces), cells(
        h, "b" in faces or "t" in faces)
    dx, dy = w / nx, h / ny
    q = np.full((ny, nx), 20.0)
    worst = (2 * 2 / dx ** 2 if nx > 1 else 0) + (2 * 2 / dy ** 2
                                                  if ny > 1 else 0)
    many = int(math.ceil(minutes * 60 / (.9 * 900 * WEIGHS * .9 / (
        1.36 * worst))))
    dt = minutes * 60 / many
    skin = {f: None for f in faces}

    def into(edge, d, f, air):
        """Through half a cell, from the skin, which is as hot as what comes
        from the fire and what goes in leave it."""
        k = 2 * _conducts(edge) / d
        s = skin[f] if skin[f] is not None else edge
        for _turn in range(2):
            a = CONVECTION + EMITS * STEFAN * (
                (air + 273) ** 2 + (s + 273) ** 2) * (air + s + 546)
            s = (a * air + k * edge) / (a + k)
        skin[f] = s
        return k * (s - edge)
    for step in range(many):
        air = float(gas((step + 1) * dt / 60))
        net = np.zeros_like(q)
        k = _conducts(q)
        if nx > 1:
            f = (k[:, 1:] + k[:, :-1]) / 2 * np.diff(q, axis=1) / dx
            net[:, :-1] += f / dx
            net[:, 1:] -= f / dx
            for side, at in (("l", 0), ("r", -1)):
                if side in faces:
                    net[:, at] += into(q[:, at], dx, side, air) / dx
        if ny > 1:
            f = (k[1:] + k[:-1]) / 2 * np.diff(q, axis=0) / dy
            net[:-1] += f / dy
            net[1:] -= f / dy
            for side, at in (("b", 0), ("t", -1)):
                if side in faces:
                    net[at] += into(q[at], dy, side, air) / dy
        q = q + net * dt / _holds(q)
    return ((np.arange(nx) + .5) * dx - w / 2, (np.arange(ny) + .5) * dy
            - h / 2, q)


def at(field: tuple, x, y) -> np.ndarray:
    """How hot it is at those places of a section."""
    gx, gy, q = field
    x, y = np.atleast_1d(x), np.atleast_1d(y)

    def part(g, v):
        if len(g) == 1:
            return np.zeros(len(v), int), np.zeros(len(v), int), np.zeros(
                len(v))
        t = np.clip((v - g[0]) / (g[1] - g[0]), 0, len(g) - 1)
        i = np.minimum(t.astype(int), len(g) - 2)
        return i, i + 1, t - i
    i, i2, s = part(gx, x)
    j, j2, t = part(gy, y)
    return (q[j, i] * (1 - s) + q[j, i2] * s) * (1 - t) + (
        q[j2, i] * (1 - s) + q[j2, i2] * s) * t


@dataclass(frozen=True)
class Hot(cs.Cut):
    """A section after the fire went on for a time, with what is left of its
    concrete and of its bars, γc and γs of 1.0 and no 0.85 (6.2.3, 8.3.1): the
    strains are those of NBR 6118."""

    #: By fibre what is left of the concrete; by bar, of the steel pulled and
    #: pressed and of its modulus; and how hot the bars are.
    left: np.ndarray = None
    pull: np.ndarray = None
    press: np.ndarray = None
    firm: np.ndarray = None
    hot: np.ndarray = None

    @classmethod
    def of(cls, concrete: Concrete, steel: str, fyk: float, w: float,
           h: float, bars, faces: str, minutes: int, plaster: float = 0.0,
           slow: bool = True, cells: int = 18, cool=None) -> Hot:
        """A rectangle with ``bars`` rows of ``x, y, area``; ``plaster``, as
        concrete, over the faces that are heated. ``slow``: the bars do not
        get to 2 % of strain, as those of columns, and follow the curve of the
        pressed ones. ``cool``: how hot each bar is, when it is known
        otherwise (inf where it is not)."""
        bars = np.reshape(bars, (-1, 3)).astype(float)
        off = {f: plaster if f in faces else 0.0 for f in "lrbt"}
        field = heated(round(w + off["l"] + off["r"], 4),
                       round(h + off["b"] + off["t"], 4), faces, minutes)
        ox, oy = (off["l"] - off["r"]) / 2, (off["b"] - off["t"]) / 2
        nx = min(cells, max(int(round(w / .01)), 6))
        ny = min(cells, max(int(round(h / .01)), 6))
        # Each fibre is the mean of nine places of it.
        px = ((np.arange(3 * nx) + .5) / (3 * nx) - .5) * w
        py = ((np.arange(3 * ny) + .5) / (3 * ny) - .5) * h
        gx, gy = np.meshgrid(px, py)
        kc = np.interp(at(field, gx.ravel() + ox, gy.ravel() + oy), HEAT, KC
                       ).reshape(ny, 3, nx, 3).mean((1, 3))
        x, y = np.meshgrid(px[1::3], py[1::3])
        fibres = np.column_stack([x.ravel(), y.ravel(), np.full(
            nx * ny, w * h / (nx * ny))])
        corners = np.array([(sx * w / 2, sy * h / 2) for sx in (-1, 1)
                            for sy in (-1, 1)])
        q = at(field, bars[:, 0] + ox, bars[:, 1] + oy)
        if cool is not None:
            q = np.where(np.isfinite(cool), cool, q)
        press = np.interp(q, HEAT, PRESS)
        return cls(Concrete(concrete.grade, 1.0, concrete.rock), fyk, fibres,
                   bars, corners, kc.ravel(), press if slow else np.interp(
                       q, HEAT, PULL.get(steel, PULL["CA-60"])), press,
                   np.interp(q, HEAT, KE.get(steel, KE["CA-60"])), q)

    def _concrete(self, e, left):
        return cs._stress(self.concrete, e) / cs.STRESS * left

    def _steel(self, e):
        return np.clip(E_S * self.firm * e, -self.fy * self.pull,
                       self.fy * self.press)

    @property
    def mean(self) -> float:
        """What is left of the concrete, over all of it."""
        return float((self.left * self.fibres[:, 2]).sum() / self.area)

    @cached_property
    def presses(self) -> float:
        fc = self.concrete.eta * self.concrete.fcd
        here = self._at_bars
        return fc * (self.mean * self.area - float((
            here * self.bars[:, 2]).sum())) + float((self._steel(
                np.full(len(self.bars), cs.PEAK)) * self.bars[:, 2]).sum())

    @property
    def pulls(self) -> float:
        return float((self.pull * self.bars[:, 2]).sum()) * self.fy

    @cached_property
    def _at_bars(self) -> np.ndarray:
        return np.interp(self.hot, HEAT, KC)

    @cached_property
    def even(self) -> bool:
        """Heated all round and with the same bars on both sides."""
        side = self.left.reshape(len(np.unique(self.fibres[:, 1])), -1)
        same = np.allclose(side, side[::-1], atol=1e-3) and np.allclose(
            side, side[:, ::-1], atol=1e-3)
        return bool(same) and cs.Cut.even.func(self)

    @cached_property
    def surface(self) -> tuple:
        turn = np.arange(self.TURNS // 4 + 1 if self.even else self.TURNS
                         ) * math.tau / self.TURNS
        way = np.stack([np.cos(turn), np.sin(turn)])
        reach = (self.corners @ way).max(0)
        h = reach - (self.corners @ way).min(0)
        deep = reach[:, None] - (self.fibres[:, :2] @ way).T
        down = reach[:, None] - (self.bars[:, :2] @ way).T
        x, slope = cs.strains(h, down.max(1))
        e = slope[:, :, None] * (x[:, :, None] - deep[:, None, :])
        c = self._concrete(e, self.left) * self.fibres[:, 2]
        e = slope[:, :, None] * (x[:, :, None] - down[:, None, :])
        s = (self._steel(e) - self._concrete(e, self._at_bars)
             ) * self.bars[:, 2]
        return tuple(c @ a + s @ b for a, b in zip(
            (np.ones(len(self.fibres)), *self.fibres[:, :2].T),
            (np.ones(len(self.bars)), *self.bars[:, :2].T)))
