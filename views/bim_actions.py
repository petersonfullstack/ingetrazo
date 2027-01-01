# SPDX-License-Identifier: GPL-3.0-or-later
"""What the BIM tabs do at once (core/bim_place.py's ``ACTIONS``), the plans
of each discipline and the reports of the engine: one :class:`QAction` for
each, by its key."""
from __future__ import annotations

from PySide6.QtGui import QAction

from core import (bim_blocks, bim_link, bim_phases, bim_place, bim_types,
                  calc_criteria, project_views)
from core.i18n import tr
from tools.bim import level_z
from views import ribbon_icons

#: The plans of the level worked on: the engine's kind → icon and name.
PLANS = {
    "structural_plan": ("structural-plan", "Structural Plan"),
    "plumbing_plan": ("plumbing-plan", "Plumbing Plan"),
    "electrical_plan": ("electrical-plan", "Electrical Plan"),
    "communications_plan": ("communications-plan", "Communications Plan"),
    "lightning_plan": ("lightning-plan", "Lightning Protection Plan")}
#: Tables of a category, and the bending schedule.
TABLES = {
    "table_columns": ("column", "Column Schedule", "column"),
    "table_beams": ("beam", "Beam Schedule", "beam"),
    "table_foundations": ("footing", "Foundation Schedule", "foundation"),
    "table_pipes": ("pipe", "Pipe Schedule", "pipe"),
    "table_conduits": ("conduit", "Conduit Schedule", "conduit"),
    "table_walls": ("wall", "Wall Schedule", "wall"),
    "table_doors": ("door", "Door Schedule", "door"),
    "table_windows": ("window", "Window Schedule", "window"),
    "table_rooms": ("room", "Room Schedule", "room")}
#: Answers shown in a window: the engine's command → icon and name.
REPORTS = {
    "mep_sizing": ("mep-sizing", "Sizing"),
    "circuit_loads": ("systems", "Circuit Loads"),
    "cabling_list": ("cabling", "Cabling per Rack"),
    "lps_check": ("lps-check", "Lightning Protection Check"),
    "pipe_takeoff": ("schedule", "Pipe Takeoff"),
    "trench_takeoff": ("schedule", "Trench Takeoff"),
    "analytical_model": ("analytical", "Analytical Model"),
    "bar_marks_list": ("rebar", "Bar Marks")}


#: Windows over the project: icon, name and what they are for.
WINDOWS = {
    "graphics": ("visibility", "Visibility and Graphics", "What the open "
                 "drawing shows of each category and how it draws it."),
    "filters": ("filter", "Filters", "Elements picked by what they are, to "
                "hide them or draw them otherwise in a view."),
    "templates": ("view-template", "View Templates", "The look of a view, "
                  "kept for others."),
    "revisions": ("revisions", "Revisions", "What was changed after the "
                  "sheets were issued, by number and date."),
    "library": ("library", "Component Library", "The components of your "
                "folders, to load into the project."),
    "info": ("project-info", "Project Information", "The names the title "
             "blocks of the sheets write."),
    "units": ("measure", "Project Units", "How the plans and the tables "
              "write lengths, areas and volumes."),
    "finishes": ("finishes", "Finishes", "What the floors, walls, ceilings "
                 "and skirtings of the rooms are finished with, measured."),
    "pipe_series": ("pipe_catalog", "Pipe Series", "The makers' lines of "
                    "pipe the project uses, with their sizes."),
    "pressure": ("mep-sizing", "Pressure in the Network", "The flow, the "
                 "speed and the pressure from the source to each outlet."),
    "options": ("design-options", "Design Options", "Alternatives for a part "
                "of the project, one shown at a time."),
    "clash": ("clash-detection", "Clash Detection", "Where elements of the "
              "project go through each other."),
    "zones": ("zones", "Zones", "Rooms gathered, with their area."),
    "parameters": ("project-parameters", "Project Parameters", "Fields of "
                   "your own for the elements, in their properties and "
                   "tables."),
    "systems": ("systems", "Systems and Circuits", "Plumbing systems, circuits and "
                "cabling: what is in each and what feeds it.")}


#: What is done to the selected elements in the open drawing alone.
DRAWN = {
    "view_hide": ("hide", "Hide in the Drawing", "The selected elements out "
                  "of the open drawing; they stay in the model."),
    "view_isolate": ("isolate", "Isolate in the Drawing", "Only the selected "
                     "elements in the open drawing."),
    "view_show_all": ("reveal-hidden", "Show All in the Drawing", "What was "
                      "hidden in the open drawing, back.")}


#: The windows of the Calculation tab.
CALC = {
    "criteria": ("settings", "Project Criteria", "Concrete, steel, bars of "
                 "the work, cover, coefficients, soil and prices of the "
                 "structure."),
    "check_rebar": ("macro-check", "Check Reinforcement", "The bars drawn "
                    "against the rules of NBR 6118: what does not pass, by "
                    "how much and by which clause."),
    "rebar_bars": ("rebar-view", "Bars of the Piece", "The bars of the "
                   "selected piece: which, how many, how far apart."),
    "loads": ("loads", "Loads", "What each storey, slab and room is used for, "
              "the walls, the roofs, loads by hand, and how they combine."),
    "wind": ("wind", "Wind and Stability", "The wind by NBR 6123 on each floor "
             "and on sheds, being out of plumb, the second order, "
             "temperature, shrinkage and supports that move."),
    "check_structure": ("check-structure", "Check the Structure", "What keeps "
                        "the structure from being calculated, and how it was "
                        "read: beams, slabs, columns and what holds them."),
    "calculate": ("calculate", "Calculate", "Works the structure out under "
                  "its loads, step by step and piece by piece."),
    "forces": ("diagrams", "Forces and Diagrams", "Moments, shears, axial "
               "forces, reactions and movements, by case, combination or "
               "envelope."),
    "first_sizes": ("presize", "First Sizes", "Slabs, beams, columns and "
                    "footings by their spans and the area they carry, before "
                    "the calculation."),
    "design": ("design", "Design the Structure", "Gives every beam, column, "
               "slab, foundation, wall and stair its bars, by the forces of "
               "the calculation, and says what does not pass."),
    "adjust": ("presize", "Adjust the Sections", "Tries each size a step "
               "smaller, or larger where it does not pass, on a copy of the "
               "project, and proposes what saves concrete, forms and steel."),
    "slab_maps": ("floor", "Slabs: Maps and Bars", "The slabs and the rafts "
                  "in colour — moments, shear, sag, the steel they ask for — "
                  "and their meshes, chosen and changed by you."),
    "piece_bars": ("footing", "Foundations, Walls and Stairs", "Each "
                   "foundation, concrete wall and stair with its bars drawn, "
                   "changed and verified at once."),
    "beam_bars": ("beam-bars", "Bars of the Beam", "A beam with its bars, the "
                  "steel asked for against the steel there is: change them and "
                  "see at once whether it passes."),
    "steel_bars": ("profiles", "Bars of Steel", "Each beam, column and bar of "
                   "steel by NBR 8800: how much of it is used all along, its "
                   "joints, and the lightest profile that passes."),
    "column_schedule": ("column-schedule", "Column Schedule and Bars",
                        "The columns storey by storey, those alike together, "
                        "and the bars that serve each."),
    "standard_bars": ("standard-bars", "Standard Bars", "The sizes of bars "
                      "the work keeps to, with what each set costs."),
    "structure_sheets": ("sheet", "Sheets of the Structure", "The formwork, "
                         "beams, columns, slabs, foundations, walls and "
                         "stairs drawn on sheets with their bars, lists and "
                         "title block, as PDF, DXF or DWG."),
    "calc_report": ("calc-report", "Calculation Report", "Each formula of "
                    "NBR 6118 with its numbers and its clause, piece by "
                    "piece."),
    "copy_storeys": ("copy-storey", "Copy or Tie Storeys", "A storey copied "
                     "to others, or typical storeys that change together."),
    "masks": ("cad-import", "Drawings under the Storeys", "A DXF or DWG "
              "under each storey to draw the structure over it: its layers, "
              "its scale, and reading the file again."),
    "structure_in": ("grid-frame", "Structure from a Drawing or an IFC",
                     "Columns, beams and slabs created from the layers of a "
                     "drawing under a storey or from an IFC.")}


#: What is made and shown of the steel structure.
STEEL = {
    "steel_joints": ("connection", "Steel Connections", "The joint of the "
                     "selected columns, beams and braces: its standard, its "
                     "sizes, its bolts and welds."),
    "steel_list": ("schedule", "Steel Material List", "The profiles, plates, "
                   "bolts and other pieces of steel, with what they "
                   "weigh.")}


#: The windows of slabs, beams and foundations, and their lists.
FORMS = {
    "slab_kinds": ("floor", "Kinds of Slab", "Solid, with joists, ribbed, of "
                   "panels or on a steel deck, with its sizes."),
    "beam_slab": ("beam", "Beam and Slab", "The selected beams under, over "
                  "or in their slab, and deeper at their ends."),
    "foundation_kinds": ("footing", "Kinds of Foundation", "Footings alone, "
                         "under several columns or at the boundary, caissons "
                         "and caps from one to seven piles."),
    "stair_flights": ("stair", "Stair, Flight by Flight", "The width, the "
                      "treads, the risers of each flight, the landings and "
                      "the well of a stair; and one of flights of any kind, "
                      "straight or turning."),
    "slab_list": ("schedule", "Slab List", "Joists, panels, blocks, forms, "
                  "concrete and own weight."),
    "foundation_list": ("schedule", "Foundation List", "Footings, caps, piles "
                        "and caissons, with their sizes and concrete.")}
#: The drawings of a level that follow the model: the engine's kind of view.
FOLLOWING = {
    "base_plan": ("structural-plan", "Plan of the Bases", "The base plates "
                  "of the level with their anchors, dimensioned.", "bases"),
    "slab_plan": ("structural-plan", "Slab Plan", "Which way the joists and "
                  "panels of the level run, a section of each slab and the "
                  "lists.", "slabs"),
    "foundation_plan": ("structural-plan", "Foundation Plan", "Where each "
                        "footing, cap and pile of the level is, dimensioned, "
                        "with their table.", "foundations")}


class BimActions:
    def __init__(self, window) -> None:
        self._window = window
        self.actions: dict = {}
        for key, (icon, name, about) in bim_place.ACTION_WORDS.items():
            self._add(key, icon, name, about, self.do)
        for key, (icon, name) in PLANS.items():
            self._add(key, icon, name, "", self.plan)
        for key, (icon, name, _category) in TABLES.items():
            self._add(key, icon, name, "", self.table)
        self._add("bending", "schedule", "Bending Schedule", "", self.bending)
        self._add("rebar_view", "rebar-view", "Reinforcement in the View",
                  "Shows or hides the bars in the open plan, elevation or "
                  "section.", self.rebar)
        self._add("dimension_walls", "dim-segments", "Dimension the Walls",
                  "The selected walls, or all those of the open plan, with "
                  "their openings.", self.dimension_walls)
        self._add("new_sheet", "sheet", "New Sheet", "", self.sheet)
        self._add("area_plan", "area-plan", "Area Plan",
                  "The gross area of the level, bounded by its walls.",
                  self.area_plan)
        self._add("room_colors", "legend", "Room Colours",
                  "Colours the rooms of the open plan by their names, or "
                  "takes the colours off.", self.room_colors)
        for key, (icon, name) in REPORTS.items():
            self._add(key, icon, name, "", self.report)
        self._add("phases", "phases", "Phases",
                  "The phases of the work, what each view shows of them and "
                  "how.", self.phases)
        for key, (icon, name, about) in WINDOWS.items():
            self._add(key, icon, name, about, self.open_window)
        for key, (icon, name, about) in CALC.items():
            self._add(key, icon, name, about, self.calculation)
        for key, (icon, name, about) in STEEL.items():
            self._add(key, icon, name, about, self.steel)
        self._add("steel_drawings", "sheet", "Steel Drawings",
                  "A detail of each kind of connection, the plan of the "
                  "bases and the lists of materials, on new sheets.",
                  self.steel_drawings)
        for key, (icon, name, about) in FORMS.items():
            self._add(key, icon, name, about, self.form)
        for key, (icon, name, about, _kind) in FOLLOWING.items():
            self._add(key, icon, name, about, self.level_plan)
        self._add("curtain", "curtain-grid", "Curtain Wall",
                  "The selected walls, or the next ones drawn, of glass "
                  "panels between bars.", self.curtain)
        for key, (icon, name, about) in DRAWN.items():
            self._add(key, icon, name, about, self.in_drawing)
        self._add("panel_diagram", "systems", "Board Diagram",
                  "The single-line diagram of the selected distribution "
                  "board.", self.panel_diagram)
        self._add("load_component", "open", "Load Component…",
                  "A component from a file: ConstructCraft, SketchUp, glTF or "
                  "STEP.", self.load_component)
        self._add("demolish", "demolish", "Demolish",
                  "The selected elements are demolished in the phase the "
                  "model shows.", self.demolish)
        self._add("blocks", "blocks", "Blocks",
                  "Lays the selected walls in blocks, counted, or shows them "
                  "finished again.", self.blocks)

    def _add(self, key, icon, name, about, act) -> None:
        action = QAction(ribbon_icons.icon(icon), tr(name), self._window)
        if about:
            action.setStatusTip(tr(about))
        action.triggered.connect(lambda _on=False: act(key))
        self.actions[key] = action

    # ---- what they need ---------------------------------------------------------
    def _link(self):
        """The engine up; None, and why, when it cannot be had."""
        link = bim_link.of(self._window.viewport.scene)
        reason = link.asleep()
        if reason:
            self._window.viewport.flash_status(reason, 8000)
            return None
        return link

    def _z(self) -> float:
        scene = self._window.viewport.scene
        shown = [link.points[:, 2].min() for link in scene.bim.shown.values()
                 if link.group in scene.selection and len(link.points)]
        return level_z(scene, float(min(shown, default=0.0)) + 1e-3)

    # ---- doing ------------------------------------------------------------------
    def do(self, key: str) -> None:
        link, viewport = self._link(), self._window.viewport
        if link is None:
            return
        if key in bim_place.REBAR and not calc_criteria.confirmed(
                viewport.scene):
            # The bars are laid by the criteria: they come first.
            viewport.flash_status(tr("Confirm the project's criteria first"),
                                  8000)
            self.calculation("criteria")
            return
        command = bim_place.act(key, viewport.scene, self._z())
        if isinstance(command, str):
            viewport.flash_status(command, 8000)
        elif self._window.run_bim(command):
            texts = [tr("Made: {n}", n=len(command.result)) if command.result
                     else tr("Done") if command._stepped
                     else tr("There was nothing to do")]
            left = getattr(command, "left", list)()
            texts += [tr("Left without a joint: {what}" if key.startswith(
                "joint_") else "Left without bars: {what}", what="; ".join(
                left[:3]) + ("…" if len(left) > 3 else ""))] if left else []
            there = getattr(command, "there", 0)
            if there:
                texts.append(tr("With a connection already: {n}", n=there))
            viewport.flash_status("  ·  ".join(texts), 12000 if left
                                  else 6000)

    def calculation(self, key: str) -> None:
        if self._link() is not None:
            from views import (adjust_dialog, calc_dialogs, design_dialogs,
                               load_dialogs, mask_dialog, result_dialogs,
                               slab_dialogs,
                               steel_bar_dialogs, structure_in_dialog,
                               structure_sheets,
                               wind_dialog)
            calc_dialogs.opened(self._window, {
                "criteria": calc_dialogs.CriteriaDialog,
                "check_rebar": calc_dialogs.CheckDialog,
                "rebar_bars": calc_dialogs.BarsDialog,
                "loads": load_dialogs.LoadsDialog,
                "wind": wind_dialog.WindDialog,
                "check_structure": load_dialogs.StructureDialog,
                "calculate": result_dialogs.CalculateDialog,
                "forces": result_dialogs.ResultsDialog,
                "design": design_dialogs.DesignDialog,
                "beam_bars": design_dialogs.BeamDialog,
                "column_schedule": design_dialogs.ColumnsDialog,
                "slab_maps": slab_dialogs.SlabsDialog,
                "piece_bars": slab_dialogs.PiecesDialog,
                "steel_bars": steel_bar_dialogs.SteelBarDialog,
                "standard_bars": design_dialogs.StandardDialog,
                "calc_report": design_dialogs.MemoDialog,
                "structure_sheets": structure_sheets.SheetsDialog,
                "first_sizes": load_dialogs.PresizeDialog,
                "adjust": adjust_dialog.AdjustDialog,
                "copy_storeys": load_dialogs.StoreysDialog,
                "masks": mask_dialog.MasksDialog,
                "structure_in": structure_in_dialog.StructureInDialog}[key])

    def steel(self, key: str) -> None:
        if self._link() is not None:
            from views import steel_dialogs
            {"steel_joints": steel_dialogs.JointsDialog,
             "steel_list": steel_dialogs.SteelListDialog}[key](
                 self._window).show()

    def steel_drawings(self, _key: str) -> None:
        """The drawings of the steel that are missing, on new sheets; the
        first of them opened."""
        if self._link() is None:
            return
        from core import calc_design, calc_joints
        whole = calc_design.read(self._window.viewport.scene)
        said = calc_joints.found_of(whole, False) if whole is not None else []

        def work(link, _scene):
            if said:                      # what the calculation found of them
                link.run("connections_checked", joints=said)
            return link.run("steel_drawings_create")
        command = bim_link.BimCommand(work)
        if not self._window.run_bim(command):
            return
        made = command.result or {}
        if made.get("sheets"):
            self._window.open_project_view(("view", made["sheets"][0]))
        self._window.viewport.flash_status(tr(
            "Made: {n}", n=len(made["views"])) if made.get("views") else tr(
                "There was nothing to do"), 6000)

    def form(self, key: str) -> None:
        if self._link() is None:
            return
        from views import form_dialogs, stair_dialogs
        window = {"slab_kinds": form_dialogs.SlabsDialog,
                  "stair_flights": stair_dialogs.StairDialog,
                  "beam_slab": form_dialogs.BeamsDialog,
                  "foundation_kinds": form_dialogs.FoundationsDialog}.get(key)
        (window(self._window) if window else form_dialogs.ListDialog(
            self._window, key)).show()

    def level_plan(self, key: str) -> None:
        """The drawing of the level that follows the model: the one there
        is, or a new one."""
        link = self._link()
        if link is None:
            return
        level = link.level_at(self._window.viewport.scene, self._z())["id"]
        for view in link.query("views_list"):
            if view["category"] == "drafting":
                params = link.query("view_get", view=view["id"])["params"]
                drawn = (params.get("structure") or {}).get(FOLLOWING[key][3])
                if (drawn or {}).get("level") == level:
                    self._window.open_project_view(("view", view["id"]))
                    return
        self._open(bim_link.BimCommand(lambda link, _s: link.run(
            "view_create", kind=key, level=level)["id"]))

    def phases(self, _key: str) -> None:
        if self._link() is not None:
            from views.phases_dialog import PhasesDialog
            PhasesDialog(self._window).show()

    def open_window(self, key: str) -> None:
        if self._link() is None:
            return
        from views import (building_dialogs, component_library,
                           graphics_dialog, project_dialogs)
        if key == "graphics":
            view = self._drawing()
            if view is not None:
                graphics_dialog.GraphicsDialog(self._window, view=view).show()
        elif key == "filters":
            graphics_dialog.FiltersDialog(self._window).show()
        elif key == "templates":
            graphics_dialog.TemplatesDialog(
                self._window, self._window._active_view().drawing_view
                or project_views.first_plan(
                    self._window.viewport.scene.bim)).show()
        else:
            {"options": project_dialogs.OptionsDialog,
             "clash": project_dialogs.ClashDialog,
             "revisions": project_dialogs.RevisionsDialog,
             "library": component_library.LibraryDialog,
             "info": building_dialogs.InfoDialog,
             "units": building_dialogs.UnitsDialog,
             "finishes": building_dialogs.FinishesDialog,
             "pipe_series": building_dialogs.PipeSeriesDialog,
             "pressure": building_dialogs.PressureDialog,
             "zones": project_dialogs.ZonesDialog,
             "parameters": project_dialogs.ParametersDialog,
             "systems": project_dialogs.SystemsDialog}[key](
                 self._window).show()

    def curtain(self, _key: str) -> None:
        link, scene = self._link(), self._window.viewport.scene
        if link is None:
            return
        walls = bim_types.selected(scene, "wall")

        def work(link, _scene):
            kind = next((t["id"] for t in link.types("wall")
                         if bim_types.read(link, t["id"])["params"].get(
                             "curtain")), None)
            if kind is None:
                kind = link.run("curtain_type_create",
                                name=tr("Curtain Wall"))["id"]
            if walls:
                link.run("elements_set_type", type=kind, ids=[
                    bim_link.number(bim_link.element_id(g)) for g in walls])
            link.next["wall"] = kind
        if self._window.run_bim(bim_link.BimCommand(work)) and not walls:
            self._window._activate_tool("wall")

    def in_drawing(self, key: str) -> None:
        """What is selected hidden in the open drawing, or alone in it; or
        all that was hidden there back."""
        view = self._drawing()
        if view is None:
            return
        scene = self._window.viewport.scene
        ids = [bim_link.number(bim_link.element_id(g))
               for g in bim_types.selected(scene)]
        if key == "view_show_all":
            ids = [n["id"] if isinstance(n, dict) else n
                   for n in scene.bim.query("view_graphics_get",
                                            view=view)["hidden"]]
        if not ids:
            self._window.viewport.flash_status(
                tr("There was nothing to do") if key == "view_show_all"
                else tr("Select first: {what}", what=tr("elements")), 8000)
            return

        def work(link, _scene):
            if key == "view_isolate":
                link.run("view_temporary", view=view, action="isolate",
                         ids=ids)
                link.run("view_temporary_apply", view=view)
            else:
                link.run("element_hide_in_view", view=view, ids=ids,
                         hidden=key == "view_hide")
        self._window.run_bim(bim_link.BimCommand(work))

    def panel_diagram(self, _key: str) -> None:
        link = self._link()
        if link is None:
            return
        sorts = {t["id"]: t["sort"] for t in link.project["types"]}
        rows = link.project["elements"]
        boards = [int(n) for n, row in rows.items()
                  if sorts.get(row["type"]) == "DevicePanel"]
        picked = [bim_link.number(bim_link.element_id(g))
                  for g in bim_types.selected(self._window.viewport.scene)]
        board = next((n for n in picked if n in boards),
                     boards[0] if len(boards) == 1 else None)
        if board is None:
            self._window.viewport.flash_status(tr(
                "Select first: {what}", what=tr("a distribution board")),
                8000)
            return
        self._open(bim_link.BimCommand(lambda link, _s: link.run(
            "view_create", kind="panel_diagram", panel=board)["id"]))

    def load_component(self, _key: str) -> None:
        if self._link() is not None:
            from views import component_library
            component_library.ask_file(self._window)

    def demolish(self, _key: str) -> None:
        link, viewport = self._link(), self._window.viewport
        if link is None:
            return
        groups = bim_types.selected(viewport.scene)
        if not groups:
            viewport.flash_status(tr("Select first: {what}",
                                     what=tr("elements")), 8000)
        elif self._window.run_bim(bim_phases.demolish(groups)):
            at = link.phase[0]
            phases = bim_phases.phases(link)
            viewport.flash_status(bim_phases.named(
                link, "msg-demolished", phase=next(
                    (p["name"] for p in phases if p["id"] == at),
                    phases[-1]["name"])), 8000)

    def blocks(self, _key: str) -> None:
        """The selected walls in blocks; all of them so already, finished."""
        link, viewport = self._link(), self._window.viewport
        if link is None:
            return
        walls = bim_types.selected(viewport.scene, "wall")
        if not walls:
            viewport.flash_status(tr("Select first: {what}",
                                     what=link.names_of("wall")), 8000)
            return
        fit = [g for g in walls if bim_blocks.frame(
            link, bim_link.element_id(g)) is not None]
        if not fit:
            viewport.flash_status(tr("Curved and curtain walls are not laid "
                                     "in blocks"), 8000)
            return
        show = not all(map(bim_blocks.bare, fit))
        if not self._window.run_bim(bim_blocks.set_blocks(fit, shown=show)):
            return
        ids = [bim_link.element_id(g) for g in fit]
        n = bim_blocks.takes(link, ids)
        texts = [tr("{a} whole, {b} half and {c} cut blocks",
                    a=n["whole"] + n["channel_whole"],
                    b=n["half"] + n["channel_half"],
                    c=n["cut"] + n["channel_cut"])] if n and show else []
        if show:
            texts += dict.fromkeys(t for i in ids
                                   for t in bim_blocks.notices(link, i))
        viewport.flash_status("  ·  ".join(texts) or tr("Done"), 12000)

    def _open(self, command) -> None:
        if self._window.run_bim(command):
            self._window.open_project_view(("view", command.result))

    def plan(self, key: str) -> None:
        """The plan of that discipline of the level worked on, made the first
        time it is asked for."""
        link, scene = self._link(), self._window.viewport.scene
        if link is None:
            return
        level = link.level_at(scene, self._z())["id"]
        # A plan says its discipline in its parameters.
        name = {"lightning_plan": "Lightning"}.get(
            key, key.removesuffix("_plan").capitalize())
        for view in link.query("views_list"):
            if view["category"] == "floor_plan":
                params = link.query("view_get", view=view["id"])["params"]
                if params["level"] == level and name == (
                        "Structural" if params.get("structural")
                        else params.get("mep")):
                    self._window.open_project_view(("view", view["id"]))
                    return
        self._open(bim_link.BimCommand(lambda link, _s: link.run(
            "view_create", kind=key, level=level)["id"]))

    def table(self, key: str) -> None:
        link = self._link()
        if link is None:
            return
        category = TABLES[key][2]
        for view in link.query("views_list"):
            if view["category"] == "schedule" and link.query(
                    "view_get", view=view["id"])["params"].get(
                        "category", "").lower() == category:
                self._window.open_project_view(("view", view["id"]))
                return
        self._open(bim_link.BimCommand(lambda link, _s: link.run(
            "view_create", kind="schedule", category=category)["id"]))

    def bending(self, _key: str) -> None:
        if self._link() is not None:
            self._open(bim_link.BimCommand(lambda link, _s: link.run(
                "bending_schedule_create")["id"]))

    def _drawing(self) -> int | None:
        """The view of the open drawing; None, and says so, without one."""
        view = self._window._active_view().drawing_view
        if self._link() is None:
            return None
        if view is None:
            self._window.viewport.flash_status(
                tr("Open a plan, an elevation or a section first"), 8000)
        return view

    def dimension_walls(self, _key: str) -> None:
        view = self._drawing()
        if view is None:
            return
        scene = self._window.viewport.scene
        link = scene.bim
        level = project_views.info(link, view)["params"].get("level")
        ids = [bim_link.number(bim_link.element_id(g))
               for g in bim_types.selected(scene, "wall")] or [
            int(n) for n, row in link.project["elements"].items()
            if row["category"] == "wall" and row["level"] == level]
        if ids:
            self._window.run_bim(bim_link.BimCommand(
                lambda link, _s: link.run("dimension_auto", ids=ids,
                                          segments=True, view=view)))

    def sheet(self, _key: str) -> None:
        if self._link() is not None:
            self._open(bim_link.BimCommand(lambda link, _s: link.run(
                "view_create", kind="sheet")["id"]))

    def area_plan(self, _key: str) -> None:
        link = self._link()
        if link is not None:
            level = link.level_at(self._window.viewport.scene,
                                  self._z())["id"]
            self._open(bim_link.BimCommand(lambda link, _s: link.run(
                "area_plan_create", level=level, from_walls=True)["id"]))

    def room_colors(self, _key: str) -> None:
        view = self._drawing()
        if view is None:
            return
        colored = self._window.viewport.scene.bim.query(
            "room_colors_get", view=view)["room_colors"]
        self._window.run_bim(bim_link.BimCommand(
            lambda link, _s: link.run("room_colors_set", view=view,
                                      remove=True) if colored
            else link.run("room_colors_set", view=view, by="name")))

    def rebar(self, _key: str) -> None:
        link, view = self._window.viewport.scene.bim, self._drawing()
        if view is None:
            return
        on = not project_views.info(link, view).get("rebar")
        self._window.run_bim(bim_link.BimCommand(lambda link, _s: link.run(
            "view_set", view=view, rebar=on)))

    def report(self, key: str) -> None:
        link = self._link()
        if link is not None:
            from views.engine_report import ReportDialog
            ReportDialog(self._window, tr(REPORTS[key][1]),
                         link.query(key)).show()
