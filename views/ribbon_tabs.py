# SPDX-License-Identifier: GPL-3.0-or-later
"""What the ribbon holds: ConstructCraft's tabs, with **Draw** — the tools
that model freely by faces — after File, and **Topography** on its own, for
a terrain is not made of faces.

A button says what it does as ``"tool:<key>"`` (a tool of the window) or
``"menu:<path>"`` (an entry of the menus, its path in English), the icon
(ConstructCraft's by name; None: the tool's own), its words and whether it is
a big one. A ``LIST`` has, in that last place, what it opens."""
from __future__ import annotations

from core.i18n import tr

BIG, SMALL = True, False
#: In the place of what a button does: it opens the ones that follow.
LIST = "list"

QUICK = (("menu:File>New", "new", "New"), ("menu:File>Open…", "open", "Open"),
         ("menu:File>Save", "save", "Save"), None,
         ("menu:Edit>Undo", "undo", "Undo"),
         ("menu:Edit>Redo", "redo", "Redo"), None,
         ("menu:Camera>Zoom Extents", "zoom-fit", "Zoom Extents"),
         ("tool:tape", "measure", "Tape Measure"),
         ("tool:section", "section", "Section"))

TABS = (
    ("file", "File", (
        ("Project tab group", (
            ("menu:File>New", "new", "New", BIG),
            ("menu:File>Open…", "open", "Open…", BIG),
            ("menu:File>Save", "save", "Save", BIG),
            ("menu:File>Save As…", "save-as", "Save As…", BIG),
            ("menu:File>Close Project", "close-project", "Close project",
             BIG),
            ("menu:File>Open Recent", "home", "Open Recent", SMALL),
            ("menu:File>New from Template…", "view-template",
             "New from Template…", SMALL),
            ("menu:File>Save as Template…", "title-block",
             "Save as Template…", SMALL))),
        ("Import", (
            ("menu:File>Import>AutoCAD DWG (.dwg)…", "cad-import",
             "Import DWG…", BIG),
            ("menu:File>Import>AutoCAD DXF (.dxf)…", "cad-import",
             "Import DXF…", BIG),
            ("menu:File>Import>SKP (.skp)…", "component", "Import SKP…",
             BIG),
            ("menu:File>Import>Image (PNG / JPG)…", "image",
             "Import image…", BIG),
            ("menu:File>Import", "plus", "Other formats", SMALL))),
        ("Export", (
            ("menu:File>Export>IFC (BIM)…", "export", "Export IFC…", BIG),
            ("menu:File>Export>Image (PNG / JPG)…", "image",
             "Export image…", BIG),
            ("menu:File>Sheet composer…", "sheet", "Sheet composer…", BIG),
            ("menu:File>Export", "plus", "Other formats", SMALL))),
        ("Preferences", (
            ("menu:Window>Preferences…", "settings", "Preferences…", BIG),
            ("menu:Window>Language", "keyboard", "Language", SMALL))),
        ("Help", (
            ("menu:Help>About IngeTrazo", "about", "About", BIG),
            ("menu:Help>Check for Updates…", "update", "Check for updates",
             BIG))))),
    ("draw", "Draw tab", (
        ("Selection", (
            ("tool:select", "select", "Select", BIG),
            ("tool:lasso", None, "Lasso Select", SMALL),
            ("tool:eraser", None, "Eraser", SMALL),
            ("menu:Edit>Select All", "select-instances", "Select All",
             SMALL))),
        ("Lines", (
            ("tool:line", "draw-line", "Line", BIG),
            ("tool:freehand", "draw-spline", "Freehand", SMALL),
            ("tool:arc", "draw-arc3", "Arc", SMALL),
            ("tool:arc3", "draw-arc-tangent", "3-Point Arc", SMALL),
            ("tool:center_arc", "draw-arc-center", "Center Arc", SMALL),
            ("tool:pie", None, "Pie", SMALL))),
        ("Shapes", (
            ("tool:rectangle", "draw-rect", "Rectangle", BIG),
            ("tool:circle", "draw-circle", "Circle", BIG),
            ("tool:polygon", "draw-polygon", "Polygon", SMALL),
            ("tool:rotated_rect", None, "Rotated Rect", SMALL),
            ("menu:Tools>Annotations>3D Text…", "text", "3D Text…",
             SMALL))),
        ("Volume", (
            ("tool:pushpull", "push-pull", "Push / Pull", BIG),
            ("tool:followme", "sweep", "Follow Me", BIG),
            ("tool:offset", "offset", "Offset", SMALL),
            ("tool:fillet", "draw-fillet", "Fillet 3D", SMALL),
            ("menu:Tools>Modify>Bridge", None, "Bridge", SMALL),
            ("menu:Tools>Modify>Make Faces", "filled-region", "Make Faces",
             SMALL),
            ("menu:Tools>Modify>Make Faces and Extrude…", "extrusion",
             "Make Faces and Extrude…", SMALL),
            ("menu:Edit>Intersect Faces", "clash-detection",
             "Intersect Faces", SMALL))),
        ("Solids", (
            ("tool:solid_union", "join-geometry", "Union", BIG),
            ("tool:solid_subtract", "unjoin-geometry", "Subtract", BIG),
            ("tool:solid_intersect", None, "Intersect", SMALL),
            ("tool:solid_trim", None, "Trim", SMALL),
            ("tool:solid_split", None, "Split", SMALL),
            ("tool:outer_shell", None, "Outer Shell", SMALL),
            ("tool:solid_split_plane", None, "Split with Plane", SMALL),
            ("menu:Tools>Solid Tools", "plus", "Live booleans", SMALL))),
        ("Materials and components", (
            ("tool:paint", "paint", "Paint", BIG),
            ("menu:Edit>Make Component…", "component", "Make Component…",
             BIG),
            ("menu:Edit>Make Group", "group", "Make Group", SMALL),
            ("menu:Edit>Explode Group", "explode", "Explode Group", SMALL),
            ("menu:Edit>Faces", "fill-patterns", "Faces", SMALL),
            ("menu:Edit>Edges", "line-styles", "Edges", SMALL),
            ("menu:Edit>Geometry", "mass", "Geometry", SMALL))))),
    ("topography", "Topography", (
        ("Terrain", (
            (LIST, "topography", "New Terrain", (
                "tool:terrain_grid", "tool:terrain_contours",
                "tool:terrain_points",
                "menu:Topography>Terrain from the Map (3D)",
                "do:grid_in", "do:cloud_ground")),
            (LIST, "open", "Import and Export", (
                "menu:Topography>Import", "do:points_in", "do:book_in",
                "do:levels_in", "do:shape_in", "do:map_in",
                "do:around", "do:grid_in", "do:landxml_in", "do:epanet_in",
                "do:landxml_out", "do:map_out", "do:grid_out",
                "do:ifc_out")),
            ("menu:Topography>Search a place…", "search", "Search a place…",
             SMALL),
            ("menu:Topography>Simplify Terrain", "finish",
             "Simplify Terrain", SMALL))),
        ("Shape", (
            ("tool:terrain_deform", None, "Deform Terrain", SMALL),
            ("tool:terrain_flatten", None, "Flatten Terrain", SMALL),
            ("tool:terrain_smooth", None, "Smooth Terrain", SMALL),
            ("tool:terrain_contour_drag", None, "Drag Contour", SMALL),
            ("tool:terrain_height", None, "Set Height", SMALL),
            ("tool:terrain_detail", None, "Add Detail", SMALL),
            ("tool:terrain_flip", None, "Flip Edge", SMALL))),
        ("Works", (
            ("tool:terrain_stamp", "pad", "Stamp Platform", BIG),
            ("tool:ramp", "ramp", "Ramp", SMALL),
            ("tool:terrain_drape", None, "Drape", SMALL),
            ("do:breakline", "edit-profile", "Breakline", SMALL),
            (LIST, "topography", "Banks and Slopes", (
                "do:study_mound", "do:study_lineslope", "do:study_keep")),
            ("do:settle", "attach-top", "Rest on the Terrain", SMALL),
            ("do:earthwork", "schedule", "Cut and Fill", BIG),
            ("do:earth_colours", "fill-patterns", "Colours of Cut and Fill",
             SMALL))),
        ("Roads", (
            ("tool:road", None, "Road", BIG),
            ("do:road_line", "pick-lines", "Road from Line", BIG),
            ("do:road_profile", "edit-profile", "Profile of the Road", BIG),
            ("tool:crosswalk", None, "Crosswalk", SMALL),
            ("do:road_sections", "section", "Cross Sections", SMALL),
            ("do:road_sheets", "sheet", "Sheets of the Road…", SMALL),
            (LIST, "sweep", "Studies of the Road", (
                "do:study_route", "do:study_swept", "do:study_beside",
                "do:study_stakes", "do:study_haul", "do:study_tilt",
                "do:study_section", "do:study_sight", "do:study_roadcheck",
                "do:drive")))),
        ("Lots", (
            ("tool:lots", "property-line", "Lots", BIG),
            ("do:lots_table", "property-line-table", "Table of Lots",
             BIG),
            ("do:deeds", "text", "Descriptions of the Lots…", SMALL))),
        ("Site Layout", (
            ("do:study_parking", "property-line", "Parking Lot", BIG),
            (LIST, "wall", "Walls and Paths", (
                "do:study_fence", "do:study_gardenwall", "do:study_path",
                "do:study_steps", "do:study_accessramp",
                "do:study_paving")),
            (LIST, "draw-point", "Planting", (
                "do:study_trees", "do:study_treerow", "do:study_bed",
                "do:study_watering")),
            (LIST, "mass", "What the Lot Allows", (
                "do:study_limits", "do:study_mass", "do:study_sunhours")),
            (LIST, "sun", "Climate", (
                "do:weather_in", "do:study_weather", "do:study_comfort",
                "do:study_sunenergy", "do:study_sunhours",
                "do:study_risks")),
            (LIST, "filled-region", "Erosion control", (
                "do:study_erosion_line", "do:study_erosion_area",
                "do:study_erosion_point")))),
        ("Survey", (
            ("do:study_points", "spot-coordinates", "Survey Points", BIG),
            ("do:cogo", "draw-point", "Points by Calculation…", SMALL),
            ("do:study_traverse", "draw-polygon", "Traverse", SMALL),
            ("do:study_fieldbook", "keyboard", "Field Book", SMALL),
            ("do:study_asbuilt", "lps-check", "Check What Was Built", SMALL),
            ("do:gridded", "topography", "Terrain by a Method…", SMALL),
            (LIST, "measure", "Lines and Notes", (
                "do:study_bearings", "do:study_fit", "do:study_issue")))),
        ("Water", (
            ("do:study_drains", "pipe", "Storm Drains", BIG),
            ("do:study_rain", "plumbing-plan", "Make It Rain", BIG),
            ("do:study_sewer", "pipe", "Sewer", SMALL),
            ("do:study_mains", "valve", "Water Mains", SMALL),
            ("do:study_ditch", "trench", "Ditch", SMALL),
            ("do:study_basin", "pad", "Retention Basin", SMALL),
            ("do:study_river", "draw-spline", "River and Flood", SMALL))),
        ("Infrastructure", (
            ("do:study_railway", "grid", "Railway", BIG),
            ("do:study_powerline", "conduit", "Overhead Power Line", BIG),
            ("do:study_service", "trench", "Buried Service", SMALL),
            ("do:study_solarfield", "array", "Solar Field", SMALL),
            (LIST, "shaft", "Mining", ("do:study_pit", "do:study_ore")),
            (LIST, "communications-plan", "Radio", (
                "do:study_radiolink", "do:study_radiocover")),
            (LIST, "footing", "Soils", (
                "do:study_borings", "do:study_slopesafety",
                "do:study_settlement")),
            (LIST, "area-plan", "Maps", (
                "do:map_in", "do:around", "do:study_crossmaps",
                "do:study_strip")))),
        ("Reading", (
            ("menu:Topography>Topographic Look", "spot-coordinates",
             "Topographic Look", BIG),
            ("menu:Topography>Contour Lines…", "line-styles",
             "Contour Lines…", SMALL),
            ("menu:Topography>Colours by Height", "fill-patterns",
             "Colours by Height", SMALL),
            ("do:study_slopes", "spot-slope", "Slopes and Flow", SMALL),
            ("menu:Topography>Terrain profile of selection",
             "wall-profile", "Terrain profile of selection", SMALL),
            ("tool:geopath", None, "Path", SMALL),
            ("menu:Topography>Site and terrain", "site-location",
             "Site and terrain", SMALL))))),
    ("architecture", "Architecture", (
        ("Build", (
            ("tool:wall", "wall",
             "Wall", BIG),
            ("tool:bim_door", "door",
             "Door", BIG),
            ("tool:bim_window", "window",
             "Window", BIG),
            ("tool:bim_wall_opening", "wall_opening",
             "Wall Opening", BIG),
            ("tool:bim_niche", "niche",
             "Niche", BIG),
            ("do:curtain", "curtain-grid",
             "Curtain Wall", BIG))),
        ("Floors and roofs", (
            ("tool:bim_floor", "floor",
             "Floor", BIG),
            ("tool:bim_ceiling", "ceiling",
             "Ceiling", BIG),
            ("tool:bim_roof", "roof",
             "Roof", BIG),
            ("tool:bim_shaft", "shaft",
             "Shaft", BIG))),
        ("Circulation", (
            ("tool:bim_stair", "stair",
             "Stair", BIG),
            ("tool:bim_ramp", "ramp",
             "Ramp", BIG),
            ("tool:bim_railing", "railing",
             "Railing", BIG))),
        ("Room", (
            ("tool:bim_room", "room",
             "Room", BIG),
            ("tool:bim_separator", "room-separator",
             "Room Separator", BIG))),
        ("From a mass", (
            ("tool:bim_wall_face", "wall-profile",
             "Wall by Face", BIG),
            ("tool:bim_floor_face", "foundation-slab",
             "Floor by Face", BIG),
            ("tool:bim_roof_face", "attach-top",
             "Roof by Face", BIG),
            ("tool:wall_convert", "wall-framing",
             "Turn into Walls", BIG))),
        ("Model", (
            ("tool:bim_component", "component",
             "Component", BIG),
            ("do:load_component", "open",
             "Load Component…", SMALL),
            ("do:library", "library",
             "Component Library", SMALL),
            ("tool:bim_sweep", "sweep",
             "Sweep", BIG))),
        ("Reference", (
            ("tool:bim_grid", "grid",
             "Grid Line", BIG),)),
        ("Modify", (
            ("do:blocks", "blocks",
             "Blocks", BIG),
            ("tool:wall_split", "split",
             "Split Wall", BIG),
            ("tool:bim_hole", "edit-boundary",
             "Opening in Floor or Roof", BIG),
            ("tool:bim_roof_join", "roof-join",
             "Join Roofs", SMALL),
            ("do:roof_unjoin", "roof",
             "Unjoin Roofs", SMALL),
            ("do:finishes", "finishes",
             "Finishes", SMALL))))),
    ("structure", "Structure", (
        ("Drawings", (
            ("do:masks", "cad-import",
             "Drawings under the Storeys", BIG),
            ("do:structure_in", "grid-frame",
             "Structure from a Drawing or an IFC", BIG))),
        ("Structure", (
            ("tool:bim_column", "column",
             "Column", BIG),
            ("tool:bim_beam", "beam",
             "Beam", BIG),
            ("tool:bim_floor", "floor",
             "Slab", BIG),
            ("tool:bim_grid", "grid",
             "Grid Line", BIG),
            ("tool:bim_concrete_stair", "stair",
             "Concrete Stair", BIG),
            (LIST, "floor", "Slabs", (
                "do:slab_kinds",
                "do:slab_turn",
                "tool:bim_slab_slope",
                "tool:bim_slab_line",
                "tool:bim_slab_three",
                "tool:bim_ramp",
                "do:stair_flights",
                "do:slab_list",
                "do:slab_plan")),
            (LIST, "beam", "Beam and Slab", (
                "do:beam_slab",
                "do:beams_under",
                "do:beams_inverted",
                "do:beams_flush")))),
        ("Framing", (
            ("do:columns_at_grids", "columns-at-grids",
             "Columns at Grids", SMALL),
            ("do:beams_on_grids", "beams-on-grids",
             "Beams on Grids", SMALL),
            ("do:beams_between", "beams-between-columns",
             "Beams between Columns", SMALL),
            ("do:grid_frame", "grid-frame",
             "Grid Frame", SMALL),
            ("tool:bim_truss", "truss",
             "Truss", SMALL),
            ("tool:bim_bracing", "brace",
             "Bracing", SMALL),
            ("tool:bim_steel_building", "steel-building",
             "Steel Building", SMALL),
            ("do:steel_studs", "wall-framing",
             "Light Steel Frame", SMALL),
            ("do:wood_studs", "wall-framing",
             "Wood Frame", SMALL))),
        ("Steel", (
            ("do:steel_joints", "connection",
             "Steel Connections", BIG),
            (LIST, "connection", "Usual Connections", (
                "do:joint_base_fixed",
                "do:joint_base_hinged",
                "do:joint_shear_tab",
                "do:joint_clip",
                "do:joint_clip_welded",
                "do:joint_end_flexible",
                "do:joint_end_rigid",
                "do:joint_end_rigid_both",
                "do:joint_flange_welds",
                "do:joint_flange_plates",
                "do:joint_beam_splice",
                "do:joint_column_splice",
                "do:joint_gusset",
                "do:joint_knee",
                "do:timber_bolts",
                "do:hangers")),
            (LIST, "stair", "Access and Platforms", (
                "tool:bim_platform",
                "tool:bim_steel_stair",
                "tool:bim_ladder",
                "tool:bim_guardrail",
                "tool:bim_pipe_rack")),
            (LIST, "schedule", "Lists and Drawings", (
                "do:steel_list",
                "do:steel_drawings",
                "do:base_plan")))),
        ("Foundation", (
            ("tool:bim_footing", "footing",
             "Pad Footing", BIG),
            ("tool:bim_strip_footing", "strip-footing",
             "Strip Footing", BIG),
            ("tool:bim_raft", "foundation-slab",
             "Foundation Slab", BIG),
            ("tool:bim_pile", "rebar-pile",
             "Pile", BIG),
            ("tool:bim_pile_cap", "rebar-pile-cap",
             "Pile Cap", BIG),
            (LIST, "footing", "Kinds and Drawings", (
                "do:foundation_kinds",
                "do:foundation_list",
                "do:foundation_plan")),
            (LIST, "footings-under-columns", "Under the structure", (
                "do:footings_under",
                "do:strips_under",
                "do:caps_under",
                "do:tie_beams")))),
        ("Reinforcement", (
            ("do:rebar_typical", "rebar",
             "Typical Reinforcement", SMALL),
            ("do:rebar_slabs", "rebar",
             "Slab Reinforcement", SMALL),
            ("do:rebar_walls", "rebar",
             "Wall Reinforcement", SMALL),
            ("do:rebar_strips", "rebar",
             "Strip Reinforcement", SMALL),
            ("do:rebar_caps", "rebar-pile-cap",
             "Pile Cap Reinforcement", SMALL),
            ("do:rebar_piles", "rebar-pile",
             "Pile Reinforcement", SMALL),
            ("do:rebar_bars", "rebar-view",
             "Bars of the Piece", SMALL))),
        ("Documentation", (
            ("do:structural_plan", "structural-plan",
             "Structural Plan", BIG),
            (LIST, "schedule", "Tables and marks", (
                "do:number_marks",
                "do:rebar_view",
                "do:slab_supports",
                "do:bending",
                "do:bar_marks_list",
                "do:table_columns",
                "do:table_beams",
                "do:table_foundations")))))),
    ("calculation", "Calculation", (
        ("Criteria", (
            ("do:criteria", "settings",
             "Project Criteria", BIG),)),
        ("Loads", (
            ("do:loads", "loads",
             "Loads", BIG),
            ("do:wind", "wind",
             "Wind and Stability", BIG))),
        ("Calculate", (
            ("do:check_structure", "check-structure",
             "Check the Structure", BIG),
            ("do:calculate", "calculate",
             "Calculate", BIG),
            ("do:design", "design",
             "Design the Structure", BIG))),
        ("Results", (
            ("do:forces", "diagrams",
             "Forces and Diagrams", BIG),
            ("do:slab_maps", "floor",
             "Slabs: Maps and Bars", BIG),
            ("do:column_schedule", "column-schedule",
             "Column Schedule and Bars", BIG),
            ("do:check_rebar", "macro-check",
             "Check Reinforcement", BIG))),
        ("Adjust", (
            ("do:first_sizes", "presize",
             "First Sizes", BIG),
            ("do:adjust", "calculate",
             "Adjust the Sections", BIG),
            ("do:beam_bars", "beam-bars",
             "Bars of the Beam", BIG),
            ("do:piece_bars", "footing",
             "Foundations, Walls and Stairs", BIG),
            ("do:steel_bars", "profiles",
             "Bars of Steel", BIG),
            ("do:standard_bars", "standard-bars",
             "Standard Bars", BIG))),
        ("Documents", (
            ("do:calc_report", "calc-report",
             "Calculation Report", BIG),
            ("do:structure_sheets", "sheet", "Sheets of the Structure",
             BIG),
            ("do:analytical_model", "analytical",
             "Analytical Model", BIG),)))),
    ("services", "Services", (
        ("Plumbing", (
            ("tool:bim_pipe", "pipe",
             "Pipe", BIG),
            ("tool:bim_valve", "valve",
             "Valve", BIG),
            ("tool:bim_fixture", "plumbing-fixture",
             "Plumbing Fixture", BIG),
            ("tool:bim_riser", "arrow-left",
             "Riser", SMALL),
            ("do:supports", "pipe_supports",
             "Pipe Supports", SMALL),
            ("do:trench", "trench",
             "Trench", SMALL))),
        ("Electrical", (
            ("tool:bim_conduit", "conduit",
             "Conduit", BIG),
            ("tool:bim_cable_tray", "cable-tray",
             "Cable Tray", BIG),
            ("tool:bim_device", "outlet",
             "Electrical Device", BIG))),
        ("Communications", (
            ("tool:bim_rack", "rack",
             "Rack", BIG),
            ("tool:bim_data_outlet", "data-outlet",
             "Data Outlet", BIG),
            ("do:cabling_list", "cabling",
             "Cabling per Rack", BIG))),
        ("Lightning Protection", (
            ("tool:bim_lps_conductor", "lightning-conductor",
             "Lightning Conductor", BIG),
            ("tool:bim_air_terminal", "air-terminal",
             "Air Terminal", BIG),
            ("tool:bim_down_conductor", "lightning-conductor",
             "Down Conductor", SMALL),
            ("tool:bim_earth_electrode", "earth-electrode",
             "Earth Electrode", SMALL),
            ("do:earth_ring", "earth-ring",
             "Earth Ring", SMALL),
            ("do:lps_check", "lps-check",
             "Lightning Protection Check", SMALL))),
        ("Systems", (
            ("do:connect", "mep-connect",
             "Connect to Network", BIG),
            ("do:systems", "systems",
             "Systems and Circuits", BIG),
            (LIST, "mep-sizing", "Sizing", (
                "do:mep_sizing",
                "do:size_pipes",
                "do:pressure",
                "do:pipe_series",
                "do:circuit_loads")))),
        ("Documentation", (
            (LIST, "plumbing-plan", "Plans", (
                "do:plumbing_plan",
                "do:electrical_plan",
                "do:communications_plan",
                "do:lightning_plan",
                "do:panel_diagram")),
            (LIST, "schedule", "Tables", (
                "do:table_pipes",
                "do:table_conduits",
                "do:pipe_takeoff",
                "do:trench_takeoff")))))),
    ("modify", "Modify", (
        ("Selection", (
            ("tool:select", "select", "Select", BIG),
            ("menu:Edit>Invert Selection", "interact", "Invert Selection",
             SMALL),
            ("menu:Edit>Select None", "close", "Select None", SMALL))),
        ("Clipboard", (
            ("menu:Edit>Paste", "paste", "Paste", BIG),
            ("menu:Edit>Cut", "cut", "Cut", SMALL),
            ("menu:Edit>Copy", "copy", "Copy", SMALL),
            ("menu:Edit>Paste in Place", "paste", "Paste in Place",
             SMALL))),
        ("Modify", (
            ("tool:move", "move", "Move", BIG),
            ("tool:rotate", "rotate", "Rotate", BIG),
            ("tool:scale", "mep-sizing", "Scale", BIG),
            ("tool:flip", "mirror-pick", "Flip", BIG),
            ("tool:offset", "offset", "Offset", BIG),
            ("tool:pushpull", "push-pull", "Push / Pull", BIG))),
        ("Elements", (
            ("tool:bim_trim", "trim-corner", "Trim to a Corner", BIG),
            ("tool:bim_extend", "trim-extend", "Trim or Extend", BIG),
            ("tool:bim_align", "align", "Align", BIG),
            ("tool:bim_mirror", "mirror-pick", "Mirror", SMALL),
            ("do:turn", "rotate", "Turn or Flip", SMALL),
            ("tool:bim_fillet", "draw-fillet", "Round Corner", SMALL),
            ("do:pin", "pin", "Pin", SMALL),
            ("do:unpin", "unpin", "Unpin", SMALL))),
        ("Group", (
            ("menu:Edit>Make Group", "group", "Make Group", BIG),
            ("menu:Edit>Explode Group", "ungroup", "Explode Group", BIG))),
        ("Phasing", (
            ("do:demolish", "demolish", "Demolish", BIG),)),
        ("Show", (
            ("menu:Edit>Hide", "hide", "Hide", BIG),
            ("menu:Edit>Unhide", "unhide", "Unhide", BIG))))),
    ("annotate", "Annotate", (
        ("Dimension", (
            ("tool:dimension", "dimension", "Dimension", BIG),
            ("tool:dimension_angular", "dim-angular", "Angular Dimension",
             BIG),
            ("do:dimension_walls", "dim-segments", "Dimension the Walls",
             SMALL),
            ("tool:bim_level_mark", "level-mark-plan", "Level Mark",
             SMALL))),
        ("In the drawing", (
            ("tool:bim_detail_line", "detail-line", "Detail Line", BIG),
            ("tool:bim_region", "filled-region", "Filled Region", SMALL),
            ("tool:bim_mask", "masking-region", "Masking Region", SMALL),
            ("tool:bim_cloud", "revision-cloud", "Revision Cloud",
             SMALL))),
        ("Text", (
            ("tool:text", "text", "Text", BIG),
            ("menu:Tools>Annotations>3D Text…", "extrusion", "3D Text…",
             BIG))),
        ("Guides", (
            ("tool:tape", "measure", "Tape Measure", BIG),
            ("tool:protractor", "dim-angular", "Protractor", BIG),
            ("tool:guide_point", "draw-point", "Guide Point", SMALL),
            ("tool:north", "spot-slope", "North", SMALL),
            ("menu:Edit>Geometry>Delete Guides", "delete", "Delete Guides",
             SMALL))))),
    ("view", "View tab", (
        ("Views", (
            ("menu:Camera>Standard Views>Isometric", "view-3d", "3D", BIG),
            ("menu:Camera>Standard Views>Top", "floor-plan", "Top", SMALL),
            ("menu:Camera>Standard Views>Front", "elevation", "Front",
             SMALL),
            ("menu:Camera>Standard Views>Back", "elevation", "Back", SMALL),
            ("menu:Camera>Standard Views>Left", "elevation", "Left", SMALL),
            ("menu:Camera>Standard Views>Right", "elevation", "Right",
             SMALL),
            ("menu:Camera>Standard Views>Bottom", "ceiling-plan", "Bottom",
             SMALL))),
        ("Sections", (
            ("tool:bim_section", "section", "Section View", BIG),
            ("tool:bim_callout", "callout", "Callout", SMALL),
            ("tool:bim_interior", "elevation", "Interior Elevations",
             SMALL),
            ("tool:section", "ref-plane", "Section Plane", BIG),
            ("tool:section_box", "section_box", "Section Box", BIG),
            ("menu:Camera>Sections", "visibility", "Show", SMALL))),
        ("Graphics", (
            ("menu:Camera>Style", "visual-style", "Style", BIG),
            ("menu:Camera>Shadows", "sun", "Shadows", BIG),
            ("menu:Camera>Toggle Perspective / Parallel", "projection",
             "Toggle Perspective / Parallel", BIG),
            ("menu:Camera>Display", "visibility", "Display", SMALL),
            ("menu:Camera>Projection", "projection", "Projection", SMALL),
            ("menu:Camera>Axes", "snap", "Axes", SMALL))),
        ("Navigate", (
            ("menu:Camera>Zoom Extents", "zoom-fit", "Zoom Extents", BIG),
            ("menu:Camera>Zoom Selection", "isolate", "Zoom Selection",
             SMALL),
            ("menu:Camera>Previous View", "arrow-left", "Previous View",
             SMALL),
            ("menu:Camera>Navigation", "interact", "Navigation", SMALL),
            ("menu:Camera>Scenes", "render", "Scenes", SMALL))),
        ("Drawings", (
            ("do:graphics", "visibility", "Visibility and Graphics", BIG),
            ("do:filters", "filter", "Filters", SMALL),
            ("do:templates", "view-template", "View Templates", SMALL),
            ("do:view_hide", "hide", "Hide in the Drawing", SMALL),
            ("do:view_isolate", "isolate", "Isolate in the Drawing", SMALL),
            ("do:view_show_all", "reveal-hidden", "Show All in the Drawing",
             SMALL))),
        ("Tables and sheets", (
            ("do:new_sheet", "sheet", "New Sheet", BIG),
            ("do:revisions", "revisions", "Revisions", SMALL),
            ("do:area_plan", "area-plan", "Area Plan", SMALL),
            ("do:room_colors", "legend", "Room Colours", SMALL),
            ("do:table_walls", "schedule", "Wall Schedule", SMALL),
            ("do:table_doors", "schedule", "Door Schedule", SMALL),
            ("do:table_windows", "schedule", "Window Schedule", SMALL),
            ("do:table_rooms", "schedule", "Room Schedule", SMALL))),
        ("Windows", (
            ("menu:Window>Panels", "interface", "Panels", BIG),
            ("call:classic", "interface", "Menus and toolbars", SMALL))))),
    ("manage", "Manage", (
        ("Phasing", (
            ("do:phases", "phases", "Phases", BIG),
            ("do:options", "design-options", "Design Options", BIG))),
        ("Project tab group", (
            ("do:info", "project-info", "Project Information", BIG),
            ("do:units", "measure", "Project Units", SMALL),
            ("do:parameters", "project-parameters", "Project Parameters",
             SMALL),
            ("do:zones", "zones", "Zones", SMALL))),
        ("Coordination", (
            ("do:clash", "clash-detection", "Clash Detection", BIG),)),
        ("Program", (
            ("menu:Window>Preferences…", "settings", "Preferences…", BIG),
            ("menu:Tools>Inferences", "snap", "Inferences", BIG))),
        ("Extensions", (
            ("menu:Extensions", "plugin", "Extensions", BIG),)),
        ("Workspace", (
            ("menu:Window>Workspace", "interface", "Workspace", BIG),
            ("menu:Window", "plus", "Window", SMALL),
            ("menu:Help", "about", "Help", SMALL))))),
)


def fill(ribbon, window) -> None:
    """Put the quick actions and the tabs in the ``ribbon``."""
    from views.icons import tool_icon
    from views.ribbon import menu_action

    def action(what: str):
        kind, name = what.split(":", 1)
        if kind == "tool":
            return window._tool_actions[name]
        if kind == "menu":
            return menu_action(window, name)
        return window.ribbon_actions[name]

    def icon(what: str, name):
        return name or (lambda key=what.split(":", 1)[1]: tool_icon(
            {"menu": "bridge"}.get(what.split(":", 1)[0], key)))
    for quick in QUICK:
        if quick is None:
            ribbon.add_quick_space()
        else:
            what, name, text = quick
            ribbon.add_quick(action(what), name, tr(text))
    for key, title, groups in TABS:
        ribbon.add_tab(key, tr(title), [(tr(caption), [
            ([action(one) for one in big], name, tr(text), BIG)
            if what == LIST else (action(what), icon(what, name), tr(text),
                                  big)
            for what, name, text, big in buttons])
            for caption, buttons in groups])
