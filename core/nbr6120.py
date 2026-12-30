# SPDX-License-Identifier: GPL-3.0-or-later
"""Loads of buildings as NBR 6120:2019 gives them: of use (Table 10, with the
vehicles of Table 13), of masonry (Table 2), of finishes (Tables 4 and 8), of
roofs (Table 6 and 6.4), of partitions with no place yet (Table 11), and how
much less those of use weigh on columns and foundations (6.12). Every value is
the least the standard takes; kN, m.

Left out of Table 10: halls not open to the public. The printed page has
11,5 kN/m² for them, where the public ones have 3,0: a misprint, it seems,
and which value it stands for is not ours to say."""
from __future__ import annotations

from dataclasses import dataclass

#: How the loads of use combine (NBR 6118, Table 11.2): homes and places few
#: go in; where equipment stays or many people gather; libraries, archives,
#: workshops and garages, with storage and roofs as NBR 8800:2024, Table 2,
#: has them.
SORTS = ("home", "public", "store")


@dataclass(frozen=True)
class Use:
    key: str
    place: str
    name: str
    #: kN/m².
    q: float
    sort: str
    #: Whether 6.12 lets it be less on columns and foundations.
    less: bool
    #: Of storage: up to which height ``q`` stands, and what each metre more
    #: adds.
    stock: tuple = ()
    #: The push on the railing of its free edges, kN/m (Table 12); such an
    #: edge has 2 kN/m down too (Table 10, note j).
    edge: float = 0.0
    #: A load on spots, instead of ``q``: kN on each, the side of its square,
    #: how many across (1.80 m apart) and along (1.20 m; Figures 3 to 6).
    spot: tuple = ()
    #: A vehicle against a column: along its way, across it (kN), and how high
    #: over the floor (m).
    hit: tuple = ()

    def load(self, stock: float = 0.0) -> float:
        """``q`` with goods ``stock`` metres high."""
        if not self.stock:
            return self.q
        most, more = self.stock
        return self.q + max(stock - most, 0.0) * more


_TABLE = (
    ("home", "Homes", "home", True, (
        ("bedroom", "Bedrooms", 1.5, {}),
        ("living", "Living room, pantry, kitchen", 1.5, {}),
        ("bathroom", "Bathrooms", 1.5, {}),
        ("laundry", "Larder, service area and laundry", 2.0, {}),
        ("court", "Sports courts", 5.0, {"less": False}),
        ("party", "Party room, games room", 3.0, {"less": False}),
        ("common", "Common areas", 3.0, {"less": False}),
        ("gym", "Gym", 3.0, {"less": False}),
        ("ceiling", "Ceilings reached only for upkeep, with nothing stored",
         0.1, {"less": False}),
        ("attic", "Attic", 2.0, {"less": False}),
        ("corridor", "Corridors inside the units", 1.5, {}),
        ("common_corridor", "Common corridors", 3.0, {}),
        ("storage", "Storage rooms", 3.0, {"sort": "store"}))),
    ("balcony", "Balconies, verandas and terraces", "home", True, (
        ("home", "Of homes", 2.5, {"edge": 1.0}),
        ("office", "Of shops and offices",
         3.0, {"edge": 1.0, "sort": "public"}),
        ("public", "Open to the public (hotels, hospitals, schools, theatres)",
         4.0, {"edge": 1.0, "sort": "public"}))),
    ("stairs", "Stairs and walkways", "public", True, (
        ("home_inside", "Homes and hotels, inside the units",
         2.5, {"sort": "home"}),
        ("home_common", "Homes and hotels, common", 3.0, {"sort": "home"}),
        ("hospital", "Hospitals", 3.0, {}),
        ("office", "Shops, clubs, offices, libraries", 3.0, {}),
        ("exhibition", "Exhibition centres", 5.0, {}),
        ("assembly", "Convention centres, theatres, churches", 5.0, {}),
        ("school", "Schools", 3.0, {}),
        ("mall", "Cinemas and shopping centres", 4.0, {}),
        ("stand", "Serving stands", 5.0, {}),
        ("public", "Open to the public", 3.0, {}),
        ("private", "Not open to the public", 2.5, {"sort": "home"}))),
    ("roof", "Roofs over concrete slabs", "store", False, (
        ("upkeep", "Reached only for upkeep or inspection", 1.0, {}),
        ("solar", "With solar panels", 1.5, {}))),
    ("garage", "Garages and vehicles", "store", False, (
        ("i", "Category I: up to 30 kN and 2.30 m high",
         3.0, {"spot": (12.0, 0.1, 1, 1), "hit": (100.0, 50.0, 0.5)}),
        ("ii", "Category II: up to 90 kN and 2.60 m high",
         5.0, {"spot": (30.0, 0.2, 2, 1), "hit": (180.0, 90.0, 0.5)}),
        ("iii", "Category III: up to 160 kN and 3.00 m high",
         7.0, {"spot": (50.0, 0.3, 2, 1), "hit": (240.0, 120.0, 1.0)}),
        ("iv", "Category IV: over 160 kN",
         10.0, {"spot": (42.5, 0.3, 2, 3), "hit": (320.0, 160.0, 1.0)}),
        ("v", "Category V: fire engines, up to 230 kN",
         10.0, {"spot": (42.5, 0.3, 2, 2), "hit": (320.0, 160.0, 1.0)}))),
    ("office", "Shops and offices", "public", True, (
        ("room", "General rooms and toilets", 2.5, {}),
        ("files", "Sliding filing shelves", 5.0, {"sort": "store"}),
        ("call", "Call centre", 3.0, {}),
        ("corridor", "Corridors inside the units", 2.5, {}),
        ("common_corridor", "Common corridors", 3.0, {}))),
    ("hall", "Entrance halls", "public", False, (
        ("public", "Open to the public", 3.0, {}),
        ("home", "Homes, hotels, hospitals, common", 3.0, {"sort": "home"}),
        ("office", "Shops and offices", 3.0, {}),
        ("club", "Clubs, schools, libraries", 3.0, {}),
        ("assembly", "Convention centres, theatres, churches", 5.0, {}),
        ("mall", "Cinemas and shopping centres", 4.0, {}),
        ("stand", "Serving stands", 5.0, {}))),
    ("shop", "Shops and shopping centres", "public", False, (
        ("general", "Shops in general and circulation", 4.0, {}),
        ("mezzanine_under", "Shops with a steel mezzanine, counted in",
         7.5, {"spot": (20.0, 0.2, 1, 1)}),
        ("mezzanine", "Steel mezzanine, its use alone", 2.0, {}),
        ("food", "Food court, public", 5.0, {}),
        ("food_kitchen", "Food court, kitchens and services", 7.5, {}),
        ("cinema", "Cinema and theatre, fixed seats", 4.0, {}),
        ("cinema_access", "Cinema and theatre, access and corridors", 4.0, {}),
        ("cinema_under", "Cinema and theatre, the floor that carries it",
         12.5, {"spot": (50.0, 0.3, 1, 1)}),
        ("toilet", "Toilets", 2.0, {}),
        ("storage", "Storage rooms", 5.0, {"sort": "store"}),
        ("admin", "Administration", 2.5, {}),
        ("atm", "Cash machines", 12.0, {"spot": (10.0, 0.735, 1, 1)}))),
    ("market", "Supermarkets", "public", False, (
        ("sales", "Sales floor with shelves, chilled or not", 8.0, {}),
        ("sales_pallet", "Sales floor with pallet racks",
         20.0, {"sort": "store", "stock": (3.0, 3.0)}),
        ("storage", "Storage, with pallet racks or without",
         20.0, {"sort": "store", "stock": (3.0, 5.0)}),
        ("food", "Bakery, butcher, fish and other food areas", 8.0, {}),
        ("tills", "Check-outs", 4.0, {}),
        ("toilet", "Toilets", 2.0, {}),
        ("admin", "Administration", 2.5, {}),
        ("atm", "Cash machines", 12.0, {"spot": (10.0, 0.735, 1, 1)}),
        ("vault", "Vaults and strong rooms", 10.0, {}))),
    ("storage", "General storage", "store", False, (
        ("general", "Storage, by the height of the goods",
         7.5, {"stock": (2.5, 3.0)}),
        ("access", "Where goods pile up, with the ways to them", 7.5, {}))),
    ("school", "Schools", "public", False, (
        ("class", "Classroom", 3.0, {}),
        ("fixed", "Auditorium, fixed seats", 4.0, {}),
        ("movable", "Auditorium, movable seats", 5.0, {}),
        ("corridor", "Corridor", 3.0, {}),
        ("admin", "Administration", 2.5, {}),
        ("bedroom", "Bedrooms", 2.5, {}),
        ("restaurant", "Cafés, restaurants", 3.0, {}),
        ("gym", "Sports hall, gym", 5.0, {}),
        ("dance", "Dance hall", 5.0, {}),
        ("toilet", "Toilets, changing rooms", 2.0, {}),
        ("kitchen", "Kitchens", 3.0, {}),
        ("storage", "Storage rooms", 5.0, {"sort": "store"}),
        ("lab", "Laboratories", 3.0, {}),
        ("files", "Sliding filing shelves", 5.0, {"sort": "store"}),
        ("court", "Sports courts", 5.0, {}))),
    ("library", "Libraries", "store", False, (
        ("reading", "Reading room, no shelves", 3.0, {}),
        ("reading_shelves", "Reading room, with shelves", 4.0, {}),
        ("shelves", "Book shelves, by their height",
         6.0, {"stock": (2.2, 2.0)}),
        ("files", "Sliding filing shelves", 5.0, {}),
        ("admin", "Administration", 2.5, {}),
        ("toilet", "Toilets", 2.0, {}),
        ("corridor", "Corridors", 3.0, {}))),
    ("hotel", "Hotels", "home", True, (
        ("bedroom", "Bedrooms", 1.5, {}),
        ("bathroom", "Bathrooms inside the units", 1.5, {}),
        ("toilet", "Other toilets, changing rooms", 2.0, {}),
        ("gym", "Sports hall, gym", 5.0, {"less": False}),
        ("party", "Party room, games room", 3.0, {"less": False}),
        ("common", "Common areas", 3.0, {"less": False}),
        ("corridor", "Corridors inside the units", 1.5, {}),
        ("common_corridor", "Common corridors", 3.0, {}),
        ("restaurant", "Restaurant", 3.0, {"less": False}),
        ("fixed", "Assembly room, fixed seats",
         4.0, {"less": False, "sort": "public"}),
        ("movable", "Assembly room, movable seats",
         5.0, {"less": False, "sort": "public"}),
        ("kitchen", "Kitchens", 3.0, {"less": False}),
        ("storage", "Storage rooms", 5.0, {"less": False, "sort": "store"}),
        ("admin", "Administration", 2.5, {}))),
    ("hospital", "Hospitals", "public", True, (
        ("ward", "Bedrooms, wards, recovery, toilets", 2.0, {}),
        ("surgery", "X-ray and operating rooms", 3.0, {"less": False}),
        ("lab", "Laboratory", 3.0, {"less": False}),
        ("corridor", "Corridors", 3.0, {}),
        ("restaurant", "Dining room, café, restaurant", 3.0, {"less": False}),
        ("storage", "Storage, by the height of the goods",
         20.0, {"less": False, "sort": "store", "stock": (3.0, 5.0)}),
        ("admin", "Administration", 2.5, {}))),
    ("restaurant", "Restaurants", "public", False, (
        ("room", "Dining room", 3.0, {}),
        ("toilet", "Toilets", 2.0, {}),
        ("storage", "Storage rooms", 5.0, {"sort": "store"}),
        ("admin", "Administration", 2.5, {}))),
    ("kitchen", "Kitchens, laundries and laboratories", "public", False, (
        ("kitchen", "Kitchen", 3.0, {}),
        ("cold", "Cold room", 5.0, {"sort": "store"}),
        ("laundry", "Laundry, with its machines", 3.0, {}),
        ("lab", "Laboratory, with its equipment", 3.0, {}))),
    ("industry", "Industrial buildings", "store", False, (
        ("canteen", "Canteen", 3.0, {}),
        ("toilet", "Toilets, changing rooms", 2.0, {}),
        ("kitchen", "Kitchens", 3.0, {}),
        ("admin", "Administration", 2.5, {}),
        ("corridor", "Corridors", 3.0, {}))),
    ("bank", "Banks", "public", False, (
        ("office", "Offices", 2.5, {}),
        ("toilet", "Toilets", 2.0, {}),
        ("board", "Management", 2.5, {}),
        ("vault", "Vault", 30.0, {}),
        ("branch", "Branch, open to the public", 3.0, {}),
        ("files", "Sliding filing shelves", 5.0, {"sort": "store"}),
        ("atm", "Cash machines", 12.0, {"spot": (10.0, 0.735, 1, 1)}))),
    ("assembly", "Convention centres, theatres, churches", "public", False, (
        ("fixed", "Audience, fixed seats", 4.0, {}),
        ("movable", "Audience, movable seats", 5.0, {}),
        ("toilet", "Toilets", 2.0, {}),
        ("access", "Access, corridors", 5.0, {}),
        ("platform", "Platforms", 5.0, {}),
        ("stage", "Stage", 5.0, {}))),
    ("cinema", "Cinemas", "public", False, (
        ("fixed", "Audience, fixed seats", 4.0, {}),
        ("toilet", "Toilets", 2.0, {}),
        ("access", "Access, corridors", 4.0, {}))),
    ("exhibition", "Exhibition centres", "public", False, (
        ("people", "People alone", 5.0, {}),
        ("stands", "Exhibition stands", 10.0, {}),
        ("vehicles", "Vehicles and equipment on show", 30.0, {}))),
    ("museum", "Museums, art galleries", "public", False, (
        ("show", "Exhibition", 3.0, {}),
        ("toilet", "Toilets", 2.0, {}),
        ("storage", "Storage rooms", 5.0, {"sort": "store"}),
        ("admin", "Administration", 2.5, {}),
        ("access", "Access, corridors", 5.0, {}))),
    ("club", "Clubs", "public", False, (
        ("canteen", "Canteen", 3.0, {}),
        ("fixed", "Assembly room, fixed seats", 4.0, {}),
        ("movable", "Assembly room, movable seats", 5.0, {}),
        ("gym", "Gym", 5.0, {}),
        ("sports", "Sports hall", 5.0, {}),
        ("dance", "Dance hall", 5.0, {}),
        ("games", "Billiards, games room", 3.0, {}),
        ("bowling", "Bowling alley", 4.0, {}),
        ("toilet", "Toilets, changing rooms", 2.0, {}),
        ("kitchen", "Kitchens", 3.0, {}),
        ("storage", "Storage rooms", 5.0, {"sort": "store"}),
        ("admin", "Administration", 2.5, {}),
        ("corridor", "Corridors", 3.0, {}),
        ("court", "Sports courts", 5.0, {}))),
    ("stand", "Stands and sports halls", "public", False, (
        ("fixed", "Stands, fixed seats", 4.0, {}),
        ("movable", "Stands, movable seats", 5.0, {}),
        ("hall", "Gymnasium", 5.0, {}))),
    ("station", "Passenger stations and airports", "public", False, (
        ("station", "Access, stairs, corridors and platforms", 5.0, {}),
        ("airport", "Airport: public areas, shops, administration", 5.0, {}),
        ("luggage", "Airport: luggage handling", 10.0, {"sort": "store"}))),
    ("prison", "Prisons", "public", False, (
        ("cell", "Cells", 3.0, {}),
        ("corridor", "Corridors", 3.0, {}),
        ("toilet", "Toilets", 2.0, {}),
        ("admin", "Administration", 2.5, {}))),
    ("garden", "Gardens", "home", False, (
        ("open", "People may go in", 3.0, {}),
        ("closed", "Upkeep alone", 1.0, {}))),
    ("technical", "Technical areas", "store", False, (
        ("pipes", "Pipe room under the tank", 1.5, {}),
        ("general", "In general, off the equipment", 3.0, {}),
        ("fans", "Fans, stair pressure, exhaust", 3.0, {}),
        ("air", "Air conditioning (fan coil)", 4.0, {}),
        ("boards", "Low-voltage boards", 4.0, {}),
        ("generator_known", "Generator and transformer, placed", 3.0, {}),
        ("generator", "Generator and transformer, not placed yet", 10.0, {}),
        ("ups", "Uninterruptible power supply", 7.5, {}),
        ("batteries", "Batteries", 10.0, {}),
        ("data", "Data centre", 5.0, {}),
        ("lift_slow", "Lift machine room, up to 1 m/s", 30.0, {}),
        ("lift_fast", "Lift machine room, over 1 m/s", 50.0, {}),
        ("lift_pit", "Lift pit", 50.0, {}),
        ("platform_pit", "Pit of a lifting platform", 2.5, {}))),
)
PLACES = {key: name for key, name, *_rest in _TABLE}
USES = {f"{place}.{key}": Use(f"{place}.{key}", place, name, q, **{
    "sort": sort, "less": less, **more})
    for place, _n, sort, less, rows in _TABLE for key, name, q, more in rows}

#: Down on the free edge of a balcony (Table 10, note j), kN/m; how high its
#: railing is pushed (6.3), m.
EDGE, RAIL = 2.0, 1.10

#: Walls of blocks, kN/m², by the thickness of the block in cm: bare, and with
#: 1 and 2 cm of mortar on each face (Table 2); structural ones first.
MASONRY = {
    "concrete_bearing": ("Concrete block, structural", {
        14: (2.0, 2.3, 2.7), 19: (2.7, 3.0, 3.4)}),
    "clay_solid_walls": ("Clay block with solid walls, structural", {
        14: (2.0, 2.3, 2.7)}),
    "clay_bearing": ("Clay block with hollow walls, structural", {
        9: (1.1, 1.5, 1.9), 11.5: (1.4, 1.8, 2.2), 14: (1.7, 2.1, 2.5),
        19: (2.3, 2.7, 3.1)}),
    "clay_brick": ("Solid clay brick", {
        9: (1.6, 2.0, 2.4), 11.5: (2.1, 2.5, 2.9), 14: (2.5, 2.9, 3.3),
        19: (3.4, 3.8, 4.2)}),
    "lime_hollow": ("Sand-lime block, hollow", {
        9: (1.1, 1.5, 1.9), 14: (1.5, 1.9, 2.3), 19: (1.9, 2.3, 2.7)}),
    "lime_drilled": ("Sand-lime block, drilled", {
        11.5: (1.9, 2.3, 2.7), 14: (2.1, 2.5, 2.9), 17.5: (2.8, 3.2, 3.6)}),
    "concrete": ("Concrete block, for closing", {
        6.5: (1.0, 1.4, 1.8), 9: (1.1, 1.5, 1.9), 11.5: (1.3, 1.7, 2.1),
        14: (1.4, 1.8, 2.2), 19: (1.8, 2.2, 2.6)}),
    "clay": ("Clay block, holes lying, for closing", {
        9: (0.7, 1.1, 1.6), 11.5: (0.9, 1.3, 1.7), 14: (1.1, 1.5, 1.9),
        19: (1.4, 1.8, 2.3)}),
    "aerated": ("Aerated concrete block", {
        7.5: (0.5, 0.9, 1.3), 10: (0.6, 1.0, 1.4), 12.5: (0.8, 1.2, 1.6),
        15: (0.9, 1.3, 1.7), 17.5: (1.1, 1.5, 1.9), 20: (1.2, 1.6, 2.0)}),
    "glass": ("Glass block", {
        8: (0.8,)}),
}
#: The mortar of coats and joints, kN/m³ (Table 2, note).
MORTAR = 19.0
CONCRETE, STEEL, WATER = 25.0, 78.5, 10.0
#: Doors and windows, kN/m² (Table 3): of aluminium, of iron, floor to floor.
FRAMES = {"aluminium": ("Aluminium", 0.2), "iron": ("Iron", 0.3),
          "tall": ("Floor to floor", 0.5)}
#: A dry wall of four boards with wool, kN/m² (Table 3).
DRYWALL = 0.5
#: What lies on a slab (Table 4) and under it (Table 8; mortar by its weight),
#: kN/m².
FLOORS = {
    "none": ("None", 0.0),
    "home5": ("Floor finish of homes and shops, 5 cm", 1.0),
    "home7": ("Floor finish of homes and shops, 7 cm", 1.4),
    "industry5": ("Floor finish of industry, 5 cm", 1.7),
    "industry7": ("Floor finish of industry, 7 cm", 2.4),
    "proof10": ("Roof waterproofing with its cover, 10 cm", 1.8),
    "proof15": ("Roof waterproofing with its cover, 15 cm", 2.7),
    "sheet3": ("Asphalt sheet of 3 mm alone", 0.08),
    "sheet4": ("Asphalt sheet of 4 mm alone", 0.1),
    "sheet5": ("Asphalt sheet of 5 mm alone", 0.11),
    "raised_steel": ("Raised floor, steel plates", 0.5),
    "raised_plastic": ("Raised floor, plastic plates", 0.15),
}
UNDER = {
    "none": ("None", 0.0),
    "mineral": ("Mineral fibre ceiling", 0.1),
    "drywall": ("Plasterboard ceiling", 0.25),
    "plaster": ("Plaster tile ceiling", 0.15),
    "pvc": ("PVC ceiling", 0.1),
    "aluminium": ("Aluminium ceiling", 0.1),
    "ducts": ("Ventilation ducts", 0.2),
    "ducts_cold": ("Air conditioning ducts, lagged", 0.3),
    "sprinkler65": ("Sprinklers, pipes up to 65 mm", 0.1),
    "sprinkler80": ("Sprinklers, pipes up to 80 mm", 0.15),
    "coat1": ("Mortar under the slab, 1 cm", 0.19),
    "coat15": ("Mortar under the slab, 1.5 cm", 0.285),
    "coat2": ("Mortar under the slab, 2 cm", 0.38),
}
#: Roofs with what holds them, kN/m² on plan (Table 6).
ROOFS = {
    "clay": ("Clay tiles on timber, up to 40 %", 0.7),
    "colonial": ("Colonial or German clay tiles on timber, up to 40 %", 0.85),
    "fibre": ("Corrugated fibre cement up to 5 mm on timber", 0.4),
    "aluminium_steel": ("Aluminium up to 0.8 mm on steel", 0.3),
    "aluminium": ("Aluminium up to 0.8 mm on aluminium", 0.2),
    "channel": ("Fibre cement channels of 8 mm on timber", 0.35),
}
#: Those of them the table has only up to a slope of 40 %.
STEEP = {"clay": .40, "colonial": .40}
#: Tiles alone, kN/m² along the slope (Table 5): their frame is drawn, or
#: weighs by itself.
TILES = {
    "t_clay": ("Clay tiles alone", 0.45),
    "t_colonial": ("Colonial or German clay tiles alone", 0.6),
    "t_fibre4": ("Fibre cement tiles alone, 4 mm", 0.14),
    "t_fibre5": ("Fibre cement tiles alone, 5 mm", 0.16),
    "t_fibre6": ("Fibre cement tiles alone, 6 mm", 0.18),
    "t_fibre8": ("Fibre cement tiles alone, 8 mm", 0.24),
    "t_module8": ("Fibre cement modules alone, 8 mm", 0.26),
    "t_channel8": ("Fibre cement channels alone, 8 mm", 0.25),
    "t_aluminium6": ("Aluminium tiles alone, 0.6 mm", 0.025),
    "t_aluminium8": ("Aluminium tiles alone, 0.8 mm", 0.035),
    "t_plastic": ("Plastic tiles alone", 0.05),
    "t_plastic_colonial": ("Colonial plastic tiles alone", 0.15),
    "t_steel5": ("Steel tiles alone, 0.5 mm", 0.06),
    "t_steel8": ("Steel tiles alone, 0.8 mm", 0.1),
    "t_steel12": ("Steel tiles alone, 1.25 mm", 0.14),
    "t_glass": ("Glass tiles alone", 0.45),
}


def wall_weight(kind: str, block: float, coats: float = 0.0) -> float | None:
    """kN on a square metre of a wall of blocks ``block`` metres thick with
    ``coats`` metres of mortar, both faces together: as the table has it with
    1 and 2 cm a face, in proportion between, and past that by the weight of
    the mortar. A thickness the table has not weighs as the next one it has;
    None past the thickest."""
    table = MASONRY[kind][1]
    thick = next((t for t in sorted(table) if t / 100 >= block - 1e-4), None)
    if thick is None:
        return None
    row, face = table[thick], coats * 50
    k = min(int(face), len(row) - 1)
    return row[k] + (face - k) * (row[k + 1] - row[k] if k + 1 < len(row)
                                  else MORTAR / 50)


def partitions(weight: float) -> float | None:
    """What partitions with no place yet add to the load of use, kN/m², by
    their own weight in kN/m (Table 11); None: they must be placed."""
    return next((q for most, q in ((1.0, .5), (2.0, .75), (3.0, 1.0))
                 if weight <= most + 1e-9), None)


def roof_use(slope: float) -> float:
    """The load of use on plan of a roof reached only for upkeep, by its slope
    (0.02 for 2 %; 6.4 and Figure 2): 0.50 up to 2 %, 0.25 from 3 % on."""
    return .25 + .25 * min(max(3.0 - 100.0 * slope, 0.0), 1.0)


def less(floors: int) -> float:
    """What the load of use of the ``floors``-th floor from the top of its
    group is multiplied by, on columns and foundations (6.12, Table 19)."""
    return {4: .8, 5: .6}.get(floors, 1.0 if floors < 4 else .4)


def reductions(floors) -> list[float]:
    """The factor of each of the ``floors``, from the top down: ``(group,
    area)`` of each, or None for one whose load of use is never less. Floors
    of one use and one area are a group while no other use comes between
    (6.12, Figures 12 to 14); one that is never less does not break it."""
    out, last, count = [], None, 0
    for floor in floors:
        if floor is None:
            out.append(1.0)
            continue
        same = last is not None and floor[0] == last[0] and abs(
            floor[1] - last[1]) <= .01 * max(floor[1], last[1])
        count = count + 1 if same else 1
        last = floor
        out.append(less(count))
    return out
