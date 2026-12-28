# SPDX-License-Identifier: GPL-3.0-or-later
"""Sizes of standard steel joints, millimetres: those of the manual "Ligações
para Estruturas de Aço", Gerdau, 7th ed. (2018), by profile. Sizes only: the
strengths the manual gives with them follow the 2008 edition of NBR 8800 and
are not used.

Left out, for the manual contradicts itself or its bolts stand nearer to the
edge than NBR 8800:2024, Table 16, lets them: the rigid end plate of the
W 610 x 82 and 92 (six bolts written, twelve drawn) and of the W 610 x 155 to
217 (1" bolts 30 mm from the edge)."""
from __future__ import annotations

import re

#: Bolts and anchors, by the inch: diameter.
INCH = {"5/8": 16.0, "3/4": 19.0, "7/8": 22.0, "1": 25.0, "1-1/8": 28.6,
        "1-1/4": 32.0, "1-1/2": 38.0, "1-3/4": 44.0, "2": 50.0}
#: Holes for bolts (2.4.2).
HOLES = {16.0: 18.0, 19.0: 21.0, 22.0: 24.0, 25.0: 27.0}
#: Holes for anchors in the base plate (NBR 8800:2024, Table 18).
ANCHOR_HOLES = {19.0: 33.0, 22.0: 40.0, 25.0: 45.0, 32.0: 50.0, 38.0: 60.0,
                44.0: 70.0, 50.0: 80.0}
#: Anchors: how deep in the concrete and how far over it (10.5, 11.5).
ANCHORS = {19.0: (450.0, 150.0), 25.0: (500.0, 150.0), 32.0: (650.0, 200.0),
           38.0: (750.0, 250.0)}
#: Levelling mortar under the plates.
GROUT = 50.0

#: Shear joints by the nominal height of the beam: the rows of bolts the
#: manual gives, the bolt, from the beam's top to the first row, between rows
#: and from the last to the edge along them; and the angle's leg, thickness
#: and gauge (3.5). ``plate``: the thickness of the flexible end plate (4.5).
SHEAR = {
    150: ((2,), 16.0, 45.0, 60.0, 25.0, (76.0, 6.4, 45.0), 6.3),
    200: ((2,), 16.0, 75.0, 75.0, 30.0, (76.0, 6.4, 45.0), 6.3),
    250: ((2,), 19.0, 75.0, 75.0, 40.0, (76.0, 6.4, 45.0), 6.3),
    310: ((2, 3), 19.0, 75.0, 75.0, 40.0, (76.0, 6.4, 45.0), 6.3),
    360: ((3,), 19.0, 75.0, 75.0, 40.0, (76.0, 6.4, 45.0), 6.3),
    410: ((3, 4), 19.0, 75.0, 75.0, 40.0, (76.0, 6.4, 45.0), 6.3),
    460: ((3, 4, 5), 19.0, 75.0, 75.0, 40.0, (76.0, 6.4, 45.0), 6.3),
    530: ((4, 5, 6), 22.0, 75.0, 75.0, 40.0, (102.0, 8.0, 65.0), 8.0),
    610: ((4, 5, 6), 22.0, 75.0, 75.0, 40.0, (102.0, 8.0, 65.0), 8.0)}
#: Shear tabs (5.5): rows, bolt, plate, weld, and the heights they are for.
TABS = (
    (2, 16.0, 6.3, 5.0, (150, 200)), (2, 19.0, 6.3, 5.0, (250, 310)),
    (3, 19.0, 6.3, 5.0, (310, 360, 410, 460)),
    (3, 22.0, 8.0, 6.0, (310, 360)), (4, 19.0, 8.0, 6.0, (410, 460, 530, 610)),
    (4, 22.0, 8.0, 6.0, (410, 460, 530, 610)),
    (5, 19.0, 8.0, 6.0, (460, 530, 610)), (5, 22.0, 8.0, 6.0, (460, 530, 610)),
    (6, 22.0, 9.5, 8.0, (530, 610)), (6, 25.0, 12.5, 10.0, (530, 610)))
#: The tab beside welded flanges (7.5), by height: rows, bolt, plate, weld.
WELDED = {150: (2, 16.0, 6.3, 5.0), 200: (2, 16.0, 6.3, 5.0),
          250: (2, 19.0, 6.3, 5.0), 310: (3, 19.0, 6.3, 5.0),
          360: (3, 19.0, 6.3, 5.0), 410: (4, 22.0, 8.0, 6.0),
          460: (5, 22.0, 8.0, 6.0), 530: (6, 22.0, 9.5, 8.0),
          610: (6, 25.0, 12.5, 10.0)}

#: Rigid end plates (6.5): bolt, from the flange to the bolts, the lines of
#: bolts (edge, gauge, and the outer lines' distance), then each profile with
#: its plate and the fillets of its flanges and its web (0: full penetration).
RIGID = (
    ("5/8", 30, (30, 70, 0), "W200x15 16 5 4; W200x19,3 16 7 6; "
     "W200x22,5 16 8 6; W250x17,9 16 5 5; W250x22,3 16 7 6"),
    ("3/4", 30, (40, 80, 0), "W200x26,6 19 8 6; W200x31,3 25 0 6"),
    ("3/4", 30, (30, 70, 0), "W250x25,3 16 8 6; W250x28,4 25 0 6; "
     "W310x21 16 6 5; W310x23,8 16 7 6; W310x28,3 25 0 6; "
     "W310x32,7 25 0 7"),
    ("7/8", 35, (40, 80, 0), "W250x32,7 25 0 6; W250x38,5 31,5 0 7; "
     "W250x44,8 31,5 0 8; W410x38,8 25 0 6; W410x46,1 31,5 0 7"),
    ("7/8", 35, (35, 80, 0), "W360x32,9 25 0 6; W360x39 31,5 0 7"),
    ("1", 40, (45, 100, 0), "W310x38,7 31,5 0 6; W310x44,5 31,5 0 7; "
     "W310x52 31,5 0 8; W530x66 31,5 0 9; W530x74 31,5 0 0; "
     "W530x85 31,5 0 0"),
    ("1", 40, (60, 110, 0), "W310x60 31,5 0 8; W310x67 31,5 0 9; "
     "W310x74 31,5 0 0; W360x64 31,5 0 8; W360x72 31,5 0 9; "
     "W360x79 31,5 0 0"),
    ("1", 40, (50, 100, 0), "W360x44,6 31,5 0 7; W360x51 31,5 0 7; "
     "W360x58 31,5 0 8; W410x53 31,5 0 8; W410x60 31,5 0 8; "
     "W410x67 31,5 0 0; W410x75 31,5 0 0; W410x85 31,5 0 0"),
    ("1", 40, (45, 90, 0), "W460x52 31,5 0 8; W460x60 31,5 0 8; "
     "W460x68 31,5 0 9"),
    ("1", 40, (55, 110, 0), "W460x74 31,5 0 9; W460x82 31,5 0 0; "
     "W460x89 31,5 0 0; W460x97 31,5 0 0; W460x106 31,5 0 0"),
    ("3/4", 30, (30, 70, 60), "W530x72 25 0 9; W530x82 25 0 0; "
     "W530x92 25 0 0; W610x101 25 0 0; W610x113 25 0 0; W610x125 25 0 0; "
     "W610x153 25 0 0"),
    ("7/8", 35, (35, 70, 70), "W530x101 31,5 0 0; W530x109 31,5 0 0; "
     "W530x123 31,5 0 0; W530x138 31,5 0 0"))

#: Bases that hold a moment (11.5): profile, plate along its height and
#: across it, anchors apart along and across, lines of them across, anchor,
#: plate and the web's fillet (0: full penetration).
FIXED = """
W150x13 300 200 220 100 2 3/4 25 5; W150x18 300 200 220 100 2 3/4 25 6;
W150x22,5 300 200 220 100 2 3/4 25 6; W150x24 350 250 250 130 2 1 31,5 7;
W150x29,8 350 250 250 130 2 1 31,5 7; W150x37,1 350 250 250 130 2 1 31,5 8;
W200x15 400 200 280 100 2 3/4 25 5; W200x19,3 400 200 280 100 2 3/4 25 6;
W200x22,5 400 200 280 100 2 3/4 25 6; W200x26,6 400 300 300 130 2 1 31,5 6;
W200x31,3 400 300 300 130 2 1 31,5 6; W200x35,9 400 300 300 160 2 1-1/4
31,5 6; W200x41,7 450 350 330 190 2 1-1/2 37,5 7; W200x46,1 450 350 330 190
2 1-1/2 37,5 7; W200x52 450 400 330 200 2 1-1/2 37,5 7; HP200x53 450 400
330 200 2 1-1/2 37,5 0; W200x59 450 400 330 200 2 1-1/2 37,5 0; W200x71 450
400 330 200 2 1-1/2 37,5 0; W200x86 450 400 330 200 2 1-1/2 37,5 0;
W200x100 500 400 380 200 2 1-1/2 50 0; W250x17,9 450 300 340 130 2 1 31,5
5; W250x22,3 450 300 340 130 2 1 31,5 6; W250x25,3 450 300 340 130 2 1 31,5
6; W250x28,4 450 300 340 130 2 1 31,5 0; W250x32,7 500 350 360 160 2 1-1/4
37,5 0; W250x38,5 500 350 360 160 2 1-1/4 37,5 0; W250x44,8 500 350 360 160
2 1-1/4 37,5 0; HP250x62 450 450 350 160 3 1-1/4 37,5 0; W250x73 500 350
380 190 2 1-1/2 50 9; W250x80 500 350 380 190 2 1-1/2 50 0; HP250x85 500
500 380 190 3 1-1/2 50 0; W250x89 500 500 380 190 3 1-1/2 50 0; W250x101
500 500 380 190 3 1-1/2 50 0; W250x115 500 500 380 190 3 1-1/2 50 0;
W250x131 550 500 430 190 3 1-1/2 50 0; W250x149 550 500 430 190 3 1-1/2 50
0; W250x167 550 500 430 190 3 1-1/2 50 0; W310x21 550 350 410 160 2 1-1/4
37,5 6; W310x23,8 550 350 410 160 2 1-1/4 37,5 6; W310x28,3 550 350 410 160
2 1-1/4 37,5 6; W310x32,7 600 350 430 190 2 1-1/2 50 0; W310x38,7 600 350
430 190 2 1-1/2 50 6; W310x44,5 600 350 430 190 2 1-1/2 50 0; W310x52 600
350 430 190 2 1-1/2 50 0; W310x60 600 350 430 190 2 1-1/2 50 0; W310x67 550
500 430 190 3 1-1/2 50 0; W310x74 550 500 430 190 3 1-1/2 50 0; HP310x79
500 450 400 160 3 1-1/4 37,5 0; HP310x93 550 500 430 190 3 1-1/2 50 0;
W310x97 550 500 430 190 3 1-1/2 50 0; W310x107 550 500 430 190 3 1-1/2 50
0; HP310x110 550 500 430 190 3 1-1/2 50 0; W310x117 550 500 430 190 3 1-1/2
50 0; HP310x125 550 500 430 190 3 1-1/2 50 0; W310x129 600 500 460 190 3
1-1/2 50 0; HP310x132 600 550 460 190 3 1-1/2 50 0; W310x143 600 550 460
190 3 1-1/2 63 0; W310x158 600 530 460 180 3 1-1/2 63 0; W310x179 600 530
460 180 3 1-1/2 63 0; W310x202 600 530 460 180 3 1-1/2 63 0; W360x32,9 600
350 470 190 2 1-1/2 50 0; W360x39 600 350 470 190 2 1-1/2 50 0; W360x44,6
600 350 470 190 2 1-1/2 50 0; W360x51 600 350 470 190 2 1-1/2 50 0; W360x58
600 350 470 190 2 1-1/2 50 0; W360x64 600 350 470 190 2 1-1/2 50 0; W360x72
600 350 470 190 2 1-1/2 50 0; W360x79 600 350 470 190 2 1-1/2 50 0; W360x91
600 500 470 190 3 1-1/2 50 0; W360x101 600 500 470 190 3 1-1/2 50 0;
W360x110 650 500 520 190 3 1-1/2 50 0; W360x122 650 500 520 190 3 1-1/2 50
0; W410x38,8 600 250 490 130 2 1 25 6; W410x46,1 600 300 500 150 2 1 25 7;
W410x53 600 300 500 150 2 1 31,5 8; W410x60 600 300 500 150 2 1 31,5 8;
W410x67 600 350 500 180 2 1 31,5 0; W410x75 600 350 510 160 2 1-1/4 37,5 0;
W410x85 650 350 530 190 2 1-1/2 50 0; W460x52 650 250 550 130 2 1 31,5 8;
W460x60 650 250 550 130 2 1 31,5 8; W460x68 650 300 550 150 2 1 31,5 0;
W460x74 650 300 560 160 2 1-1/4 37,5 0; W460x82 650 300 560 160 2 1-1/4
37,5 0; W460x89 650 300 560 160 2 1-1/4 37,5 0; W460x97 750 500 600 190 3
1-1/2 50 0; W460x106 750 500 600 190 3 1-1/2 50 0; W530x66 750 300 630 160
2 1-1/4 31,5 0; W530x72 750 300 630 160 2 1-1/4 37,5 0; W530x74 750 350 630
160 2 1-1/4 31,5 0; W530x82 750 350 630 160 2 1-1/4 37,5 0; W530x85 750 300
630 160 2 1-1/4 37,5 0; W530x92 750 400 630 200 2 1-1/4 37,5 0; W530x101
800 500 660 190 3 1-1/2 50 0; W530x109 800 500 660 190 3 1-1/2 50 0;
W530x123 800 500 680 190 3 1-1/2 63 0; W530x138 800 500 680 190 3 1-1/2 63
0; W610x82 800 350 700 160 2 1-1/4 37,5 0; W610x92 800 350 700 160 2 1-1/4
37,5 0; W610x113 850 350 730 190 2 1-1/2 50 0; W610x125 850 350 730 190 2
1-1/2 50 0; W610x140 850 500 730 190 3 1-1/2 50 0; W610x153 900 500 760 190
3 1-1/2 50 0; W610x155 850 500 720 190 3 1-1/2 50 0; W610x174 850 500 720
190 3 1-1/2 50 0; W610x195 900 550 760 190 3 1-1/2 63 0; W610x217 900 550
760 190 3 1-1/2 63 0"""

#: Hinged bases (10.5): profile, anchor, and the plates the manual gives,
#: along its height x across it x thickness, the lightest first. Two anchors
#: 150 mm apart across the web.
HINGED = """
W150x13 1 250x250x16 250x250x19; W150x18 1 250x250x19 250x250x25; W150x22,5
1 250x250x16 250x250x19; W150x24 1 250x250x19 250x250x25 250x250x31,5;
W150x29,8 1 250x250x19 250x250x25; W150x37,1 1 250x250x19 250x250x25
300x250x31,5; W200x15 1 250x250x19 250x250x25; W200x19,3 1 250x250x19
250x250x25; W200x22,5 1 250x250x19 300x250x25; W200x26,6 1 250x250x19
300x250x31,5; W200x31,3 1 250x250x25 350x300x31,5; W200x35,9 1 250x250x19
300x250x25; W200x41,7 1 250x250x19 350x300x25 350x300x31,5; W200x46,1 1
250x250x19 300x300x25 350x300x31,5; W200x52 1-1/2 250x250x19 350x300x25
350x350x37,5; HP200x53 1-1/2 250x250x19 350x300x25 350x350x37,5; W200x59
1-1/2 250x250x25 350x300x31,5 350x350x37,5; W200x71 1-1/2 250x250x25
350x350x31,5 350x350x37,5; W200x86 1-1/2 350x300x31,5 350x350x37,5
400x400x50; W200x100 1-1/2 350x300x31,5 350x350x37,5
400x400x50; W250x17,9 1
300x250x19 300x250x25; W250x22,3 1 300x250x19 300x250x25; W250x25,3 1
300x250x19 300x300x31,5; W250x28,4 1 300x250x19 350x300x31,5; W250x32,7 1
300x250x19 350x300x31,5; W250x38,5 1 300x250x19 350x300x31,5; W250x44,8
1-1/2 300x250x25 350x250x31,5 350x300x37,5; HP250x62 1-1/2 300x300x25
400x400x31,5 400x400x37,5; W250x73 1-1/2 300x300x25 400x400x31,5
400x400x37,5 450x450x50; W250x80 1-1/2 300x300x25 400x400x31,5 400x400x37,5
500x450x50; HP250x85 1-1/2 300x300x25 400x400x31,5 400x400x37,5 500x500x50;
W250x89 1-1/2 300x300x31,5 400x400x37,5 550x500x50; W250x101 1-1/2
300x300x31,5 450x400x37,5 550x500x50; W250x115 1-1/2 300x300x31,5
450x400x37,5 550x500x50; W250x131 1-1/2 300x300x31,5 450x400x37,5
550x500x50; W250x149 1-1/2 350x350x31,5 450x400x37,5 550x500x50; W250x167
1-1/2 350x350x31,5 450x400x37,5 550x500x50; W310x21 1 350x250x19
350x250x25; W310x23,8 1 350x250x19 350x250x25; W310x28,3 1 350x250x19
350x250x25; W310x32,7 1 350x250x19 350x250x25; W310x38,7 1 350x250x19
350x300x31,5; W310x44,5 1 350x250x19 450x300x31,5; W310x52 1 350x250x19
450x300x31,5; W310x60 1-1/2 350x350x31,5 450x400x37,5 550x500x50; W310x67
1-1/2 350x300x31,5 450x400x37,5 550x500x50; W310x74 1-1/2 350x350x31,5
450x400x37,5 550x500x50; HP310x79 1-1/2 350x350x31,5 450x450x37,5
500x500x50; HP310x93 1-1/2 350x350x31,5 450x450x37,5 550x500x50; W310x97
1-1/2 350x350x31,5 450x450x37,5 600x550x50; W310x107 1-1/2 350x350x31,5
450x450x37,5 550x550x50 650x650x63; HP310x110 1-1/2 350x350x31,5
450x450x37,5 550x550x50 650x650x63; W310x117 1-1/2 350x350x37,5 550x550x50
700x650x63; HP310x125 1-1/2 350x350x37,5 550x550x50 700x650x63; W310x129
1-1/2 400x400x37,5 550x550x50 700x650x63; HP310x132 1-1/2 400x400x37,5
550x550x50 700x650x63; W310x143 1-1/2 400x400x37,5 550x550x50 700x650x63;
W310x158 1-1/2 550x550x50 700x650x63 700x700x75; W310x179 1-1/2 550x550x50
700x650x63 700x700x75; W310x202 1-1/2 550x550x50 700x650x63 700x700x75;
W360x32,9 1 400x250x19 450x300x31,5; W360x39 1 400x250x19 450x300x31,5;
W360x44,6 1 400x250x19 450x300x31,5; W360x51 1 400x250x19 450x300x31,5;
W360x58 1 400x250x19 450x300x31,5; W360x64 1-1/2 400x250x25 500x350x37,5;
W360x72 1-1/2 400x250x25 500x350x37,5; W360x79 1-1/2 400x250x31,5
500x350x37,5 550x400x50; W360x91 1-1/2 400x400x37,5 550x500x50 650x600x63;
W360x101 1-1/2 400x400x37,5 550x500x50 650x600x63; W360x110 1-1/2
400x400x37,5 500x450x50 650x600x63; W360x122 1-1/2 400x400x37,5 500x450x50
700x650x75; W410x38,8 1 450x250x19 550x300x31,5; W410x46,1 1 450x250x19
550x300x31,5; W410x53 1 450x250x19 550x300x31,5; W410x60 1 450x250x25
550x300x31,5; W410x67 1-1/2 450x250x25 550x350x37,5; W410x75 1-1/2
450x250x25 550x350x37,5 550x400x50; W410x85 1-1/2 450x250x25 550x350x37,5
550x400x50; W460x52 1 500x250x19 550x250x25 550x300x31,5; W460x60 1-1/2
500x250x19 600x350x37,5; W460x68 1-1/2 500x250x25 600x350x50; W460x74 1-1/2
500x250x25 600x350x37,5; W460x82 1-1/2 500x250x25 600x350x37,5; W460x89
1-1/2 500x250x31,5 600x350x37,5 600x400x50; W460x97 1-1/2 500x250x31,5
600x350x37,5 600x400x50; W460x106 1-1/2 500x250x31,5 600x350x37,5
600x400x50; W530x66 1 550x250x19 600x300x25 650x300x31,5; W530x72 1-1/2
550x250x25 650x350x37,5; W530x74 1-1/2 550x250x25 650x350x50; W530x82 1-1/2
550x250x31,5 650x400x50; W530x85 1-1/2 550x250x25 650x400x50; W530x92 1-1/2
550x250x31,5 700x350x37,5 700x400x50; W530x101 1-1/2 550x250x31,5
650x350x37,5 700x400x50; W530x109 1-1/2 550x250x31,5 650x350x37,5
700x400x50; W530x123 1-1/2 650x400x50 700x500x63 700x600x75; W530x138 1-1/2
650x400x50 700x500x63 700x600x75; W610x82 1-1/2 650x300x31,5 800x400x50;
W610x92 1-1/2 650x300x31,5 800x400x50; W610x101 1-1/2 650x300x31,5
800x400x50; W610x113 1-1/2 650x300x31,5 850x450x50; W610x125 1-1/2
650x300x37,5 850x450x50; W610x140 1-1/2 650x400x31,5 600x350x37,5
850x450x50; W610x153 1-1/2 650x450x50 900x700x75; W610x155 1-1/2
650x400x37,5 850x700x75; W610x174 1-1/2 650x400x50 900x700x75; W610x195
1-1/2 650x450x50 900x700x75; W610x217 1-1/2 650x450x50 900x700x75"""

#: Column splices (9.3, 9.4), by the height of the upper column: the angle's
#: leg, thickness and gauge, its bolt, their edge and spacing, the fillet of
#: the plate between equal columns, and the plate over a deeper one.
SPLICES = {
    150: ((76.0, 8.0, 45.0), 16.0, 25.0, 60.0, 6.0, 37.5),
    200: ((102.0, 9.5, 65.0), 19.0, 35.0, 80.0, 8.0, 37.5),
    250: ((102.0, 9.5, 65.0), 19.0, 35.0, 80.0, 8.0, 50.0),
    310: ((102.0, 9.5, 65.0), 19.0, 35.0, 80.0, 8.0, 50.0)}


#: The fillets of the hinged bases, on the flanges and on the web (0: full
#: penetration, as in all those not here).
HINGED_WELDS = """
W150x13 5 5; W150x18 6 6; W150x22,5 6 6; W150x24 0 6; W150x29,8 8 6;
W200x15 6 5; W200x19,3 6 6; W200x22,5 0 6; W200x35,9 0 6; W200x41,7 0 6;
W200x52 0 6; W250x17,9 6 5; W250x22,3 6 6; W250x25,3 8 6; W250x28,4 0 6;
W250x38,5 0 6; W310x21 6 6; W310x23,8 6 6; W310x28,3 6 6; W310x32,7 6 6
"""

#: The profiles the manual gives its shear joints for (3.5 to 7.5): of any
#: other the sizes are its height's, but not its standard.
BEAMS = {150: "13 18 24", 200: "15 19,3 22,5 26,6 31,3",
         250: "17,9 22,3 25,3 28,4 32,7 38,5 44,8",
         310: "21 23,8 28,3 32,7 38,7 44,5 52 60 67 74",
         360: "32,9 39 44,6 51 58 64 72 79", 410: "", 460: "", 530: "",
         610: ""}

#: What a size is called, in English.
WORDS = {
    "length": "Length", "width": "Width", "thickness": "Plate thickness",
    "bolt_diameter": "Bolt diameter", "hole": "Hole diameter",
    "rows": "Rows of bolts", "columns": "Bolts in a row",
    "spacing": "Row to row", "gauge": "Between the lines of bolts",
    "gauge_outer": "To the outer lines", "first": "Beam top to first row",
    "pitch": "Flange to its rows", "edge": "Bolt to the edge",
    "edge_end": "Last row to the edge", "clearance": "Gap",
    "standoff": "Support to the bolts",
    "extend_top": "Plate past the top", "extend_bottom":
    "Plate past the bottom", "weld": "Fillet on the web",
    "weld_flange": "Fillet on the flanges", "leg": "Leg of the angle",
    "leg_thickness": "Thickness of the angle",
    "flange_thickness": "Flange plate thickness",
    "flange_width": "Flange plate width",
    "flange_rows": "Rows on the flanges",
    "flange_first": "Support to the flange bolts",
    "stiffener": "Stiffener thickness", "haunch_length": "Haunch length",
    "haunch_depth": "Haunch depth", "grout": "Levelling mortar",
    "projection": "Anchor over the concrete",
    "anchor_length": "Anchor in the concrete"}


def of_the_manual(name: str) -> bool:
    """Whether its shear joints are given for the profile."""
    known = re.fullmatch(r"W(\d+)x([\d,]+)", name)
    if not known or int(known[1]) not in BEAMS:
        return False
    listed = BEAMS[int(known[1])].split()
    return not listed or known[2] in listed


def hinged_welds(name: str) -> tuple[float, float]:
    """The fillets of a hinged base, on the flanges and on the web."""
    for row in " ".join(HINGED_WELDS.split()).split("; "):
        profile, flange, web = row.split()
        if profile == name:
            return _number(flange), _number(web)
    return 0.0, 0.0


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def rigid() -> dict:
    """The rigid end plates, by profile."""
    out = {}
    for bolt, pitch, (edge, gauge, outer), rows in RIGID:
        for row in rows.split("; "):
            name, plate, flange, web = row.split()
            out[name] = {"bolt": INCH[bolt], "pitch": float(pitch),
                         "edge": float(edge), "gauge": float(gauge),
                         "outer": float(outer), "plate": _number(plate),
                         "flange": _number(flange), "web": _number(web)}
    return out


def fixed() -> dict:
    """The bases that hold a moment, by profile."""
    out = {}
    for row in " ".join(FIXED.split()).split("; "):
        name, a, b, along, across, lines, bolt, plate, web = row.split()
        out[name] = {"length": _number(a), "width": _number(b),
                     "along": _number(along), "across": _number(across),
                     "lines": int(lines), "bolt": INCH[bolt],
                     "plate": _number(plate), "web": _number(web)}
    return out


def hinged() -> dict:
    """The hinged bases: profile → its anchor and its plates."""
    out = {}
    for row in " ".join(HINGED.split()).split("; "):
        name, bolt, *plates = row.split()
        out[name] = (INCH[bolt], [tuple(map(_number, p.split("x")))
                                  for p in plates])
    return out
