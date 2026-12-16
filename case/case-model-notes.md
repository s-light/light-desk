# Case model notes (FreeCAD)

Working notes for `box/case_3mm.FCStd` (the case without joints),
`box/case_3mm_fingerjoints.FCStd` (the same case with finger joints - the current
state, a saveCopy of the former) and `light_desk_assembly.FCStd` (assembly with the
purchased parts). State as of 2026-12-12. The `.FCStd` files are
the source of truth; this file records the design intent and the non-obvious bits.

## Structure

- 3 mm poplar plywood (the laser-cut service only stocks this), every panel doubled:
  outer `_a` and inner `_b`.
- Top panel: `top_Body` (outer, `Body008`) and `top_b_Body` (inner), both built on
  `top_DatumPlane` (slope 15.124 deg). Outer face = datum plane z = 0, `_a` spans
  z 0..-3, `_b` spans z -3..-6.
- Every separate part has its own Part/Body. Parameters live in VarSets inside their
  Part (`buttons_params`, `label_params`). Sketches are attached, constraints are
  named, values come from expressions (no hard-coded numbers where avoidable).

## Buttons (ITT DT6R)

- The switch file `manufacture_models/ITT DT6R SPST Momentary Key Switches.FCStd`
  shows the stack: PCB top, then 6.5 mm to the underside of the inner panel (layer 1,
  13 mm recess), outer panel (layer 2) with a 10 mm hole. The button top ends 2 mm
  proud of the outer face.
- `buttons_Part` / `buttons_Body`:
  - `button_positions`: one points sketch with all button positions (2x4 grid under the
    display, 8 on the left, 2 next to the display). Positions come from
    `buttons_params` (`pos_*`, `left_pos_*`, `rotary_pos_*`, `pitch_*`).
  - `button_circle_cutout` (10 mm) and `button_circle_recess` (13 mm): one circle each.
  - Both panels get a Pocket plus a `PartDesign::PointPattern` over the vertices of
    `button_positions` (via SubShapeBinders). Construction points are not vertices, so
    switching a point to construction removes that hole and its test-fit switch.
    The 8 buttons on the left are currently construction (not cut yet).
- Mounting: `button_mount_points` (grid: N/S/E/W of the group; rotary group: one screw
  below the lower button, one above the encoder). Outer panel gets a 6 mm
  counterbore (M3 socket head sits flush on the inner panel), inner panel a 3.3 mm
  hole, then a 6.5 mm standoff (`standoff`), the board, a nut.
- Protoboards: `buttons_board_grid_Part` and `buttons_board_rotary_Part` (1.6 mm, one per
  group; the rotary board also carries the encoder and spans full height).
- Assembly: `buttons_PointArray` (Draft) over `buttons_positions_Binder`, base
  `Link005` (switch model, carries the slope rotation). `ExtraPlacement` is a numeric
  drop of `panel_t + standoff` along the panel normal - update it if either changes.

## Label window above the faders (`label_window_Part`, `label_params`)

- Front acrylic (4 mm, `label_params.thickness`) with a rounded ear around each screw, sits flush in a window in
  the outer panel and is screwed to the inner panel with one countersunk screw per
  side (countersink by hand). The same screws carry the levers.
- Smaller back acrylic sits in a window in the inner panel (room for backlighting,
  paper lies between the two acrylics). Held by two wooden levers (`lever_angle_left`
  / `lever_angle_right`: 0 deg locked, +-90 deg open, checked clear of the acrylic).
- Bodies: `label_front_acrylic_Part`, `label_back_acrylic_Part`,
  `label_lever_left_Part`, `label_lever_right_Part`. Suggested screws: M3x12
  countersunk + nut (not modelled).
- Front window has no `fit` clearance (outline = acrylic outline); the laser kerf has
  to provide the fit.

## Assembly

- `Link003` (Alps encoder) uses one cross-document `Placement` expression on
  `top_rotary`: shaft on the sketch origin, model dropped so its mounting lugs
  (model z = -3.6) sit on the board plane, 12.5 mm below the panel surface. The 3.6
  is the encoder model's own offset (hard-coded). Bushing top ends 1.5 mm below the
  outer face, shaft top 12 mm above it - check against the knob.

## Finger joints (`box/case_3mm_fingerjoints.FCStd`) - finished

- Native parametric PartDesign, not the "Interlocking laser cut" addon (that makes
  non-parametric snapshots; it was only used once to validate). All panels valid, no
  overlaps, total volume equals the case without joints.
- Driven by VarSet `fingerjoint_params` in `fingerjoint_Part` (`tab_width`, `pitch`,
  `count_a/b`, `back_count_a/b`, `corner_count_a/b`, `narrow_width`, `hinge_count`,
  `hinge_center_y` (numeric, datum-frame y), ...). Current values: tab_width 16,
  pitch 56, counts 3/2, 1/1, 5/4, narrow 5. Master sketches `fj_*` live in
  `fingerjoint_Body`; each panel body has SubShapeBinder -> Pad/Pocket -> LinearPattern.
  Odd count on `_a`, even on `_b` gives the stagger.
- Bottom and back <-> sides: tabs are 2*thickness and pass through the outer side
  layer too (slots cut once in `side_base_Body`, the `side_right/left_Body` clones
  inherit them).
- Front and topback <-> sides: one narrow finger (3 mm, through `side_b` only), same
  position on `_a` and `_b` (merged slot, no thin web).
- Horizontal corners (bottom-back, bottom-front, back-topback): the vertical panel's
  tabs go into the horizontal panel along x, visible on the outside (intended look).
- Hinge: tabs built on `top_hinge_base_Body` (Pad 2*thickness + LinearPattern, the 4
  hinge clones inherit them); pockets in `top_Body` / `top_b_Body` from
  `fj_hinge_slots`; tabs end flush with the outer top face.
- Also in this file: `top_a` has display-mounting head holes (Ø `mount_head_d`,
  `top_display_head_Binder` + `top_display_head_Pocket`); the old `Pocket003` is
  redundant but left in place.
- Design rule: keep `pitch/2 - tab_width >= ~5 mm`; thin webs between offset a/b
  fingers are brittle in soft poplar plywood. Prefer fewer, bigger fingers (easier
  to glue).
- Not done / dropped: front <-> `top_b` (front's sloped top edge meets the `top_b`
  underside); plain `_a` side/bottom layers unchanged; no fit/kerf compensation
  (nominal sizes) - check on the first cut.
- Every parameter change recomputes slowly (links/assembly): change all values, then
  recompute once (Ctrl+R).

## Mounting hole grid in the bottom panel (`bottom_grid_Part`)

- Purpose: stay flexible about what gets mounted on the bottom - a regular grid of
  M3 holes through both bottom layers (`bottom_Body` and `bottom_b_Body`), same
  positions on both.
- `bottom_grid_params` VarSet: `hole_d` 3.3, `pitch` 20 (was 10; 504 holes made recompute slow), `margin` 12 (hole centers to
  the panel edge), `center_x` 0, `center_y` (= `fingerjoint_params.center_y`),
  `count_x` / `count_y` derived from the b outline (`rect_width`/`rect_height`) as
  `floor((size - 2*margin)/pitch) + 1` (at 10 mm pitch: 28 x 18 = 504 holes; at 20 mm: 14 x 9 = 126).
- One circle sketch `bottom_grid_hole` (first hole, lower left, placed from the counts)
  in `bottom_grid_Body`; each panel has a SubShapeBinder -> Pocket (through all,
  midplane) -> two-direction LinearPattern (`bottom_grid_a_*`, `bottom_grid_b_*`).
  Same Binder/Pocket/Pattern structure as the button mount holes, but the grid is a
  LinearPattern with `Direction2` instead of a points sketch: a points sketch would
  need ~1000 constraints and a fixed hole count.
- The Part sits at document root, not inside `base_dimensions`: adding it there made
  every call time out (30 s) because the whole model recomputed.
- Recomputing the pattern took ~7 s per panel at 10 mm pitch.

## Panel export (`export_panels.py` -> `export/panels_<T>mm/*.svg`)

- Headless, independent of the GUI session (the MCP `execute_code` timed out on the
  935-object doc): `flatpak run --command=FreeCADCmd org.freecad.FreeCAD case/export_panels.py`.
  Reads `box/case_4mm_fingerjoints.FCStd` (saved state). Re-run after any model change.
  `export/panels/` holds the earlier 3 mm files and is no longer written.
- Files: `plywood_<T>mm_auto_sheetN.svg` (poplar panels, button spacers + levers,
  1200 x 600 sheets; copy before hand-nesting, the `auto` files are rewritten),
  `acrylic_<A>mm.svg`, `boards_1mm.svg`, `<name>_template.svg`, `panels_report.txt`.
  Nesting is shape-based, not bbox: each part's true outline (holes stay free, so small
  parts may sit inside big cutouts) is rasterised on a 1 mm grid, dilated by the gap
  (`GAP` 3 -> 3..4 mm real), and placed by FFT collision test in 4 orientations
  (0/90/180/270). `TRIALS` random part orders x 3 placement rules (default 1 = quick pass, sorted by hand;
  `LIGHTDESK_TRIALS=300` to search for tight nesting) - fewest sheets, then smallest used area on the
  emptiest sheet. Plywood true area is ~114 % of one sheet, so 2 sheets is the minimum.
  New files are written before stale ones are removed.
  Real SVG lines/circles/arcs, 1 unit = 1 mm, one `<g id=body label>` per part.
- Plywood/acrylic: largest planar face, outer side toward the viewer (no mirroring),
  X axis = case X where possible. Templates (`side_base_Body`, `top_hinge_base_Body`) are
  not in the list. No kerf compensation.
- Boards: component-side face. Pin holes are derived, not drawn: switches from the switch
  model's `Sketch_PinHoles` at every non-construction point of `button_positions`;
  encoder from a slice of the Alps model at model z = -6 (5 pins + 2 side tabs, +0.15 mm
  clearance) placed at the `top_rotary` origin. Board frame == `button_positions` frame
  shifted along the panel normal, so no extra transform is needed.
- Front markings (engraving): `export/panels/top_template.svg` has a locked outline layer
  and a `markings` layer. Draw there in Inkscape (text -> path), save as
  `case/markings/front_markings.svg`. The script merges that layer into the top panel
  (red stroke) on every export, anchored to the panel's corner - nothing to redo.
  If the outline/holes move, re-open the fresh template and adjust the marks.

## Modeling conventions

- Shape changes go into the master sketches themselves, not extra pocket/notch layers
  or booleans.
- Sketches are attached (FlatFace/ObjectXY to `top_DatumPlane`, other sketches, origin
  planes) with AttachmentOffset - not deactivated with a numeric Placement.
- Link values by expression to named constraints (`<<top_hinge_outline>>.Constraints.hinge_cutout`)
  and to `wall_thickness` / `material_thickness`; keep numbers out.
- Separate parts get their own Body/Part. A `_b` copy of a sketch (`top_b_outline`,
  `top_rotary_b`) beats binder-with-offset tricks.
- Workflow: describe the intent, expect the user to refine in the GUI.

## Open / ideas

- Cut the left column of 8 buttons (switch the points back to normal, add its board).
  Most button points are construction on purpose for now (only 6 live).
- Fit: the front acrylic window and the joints have no clearance; verify against the
  laser kerf with the first cut, then add a `fit` parameter if needed.
- Snap board mounting holes to the real protoboard hole grid once the board is chosen.

## FreeCAD MCP quirks

- Every `execute_code` call also runs a dry-run pass (objects may be missing: guard
  with `if x is not None`, keep it idempotent). Limit is 30 s including both passes; a
  timeout rolls everything back, so chunk the work. `doc.recompute()` is slow
  (~3.5 s/feature): recompute only touched objects (`obj.recompute()`,
  `body.recompute()`). Validation rejects null-shape objects. Look objects up by
  Label (Names are `Body004` etc.).
- SubShapeBinder across `App::Part`: `Support=(App::Part, 'Body.sketch.')`. A
  LinearPattern direction along a sloped sketch: use an edge of the binder
  (`(binder, ['Edge1'])`, set `Reversed` from the edge sign).
- Deleting objects was blocked once by the permission classifier; it worked after
  the user OK'd it.
- A failed `execute_code` (or one where FreeCAD logs an error) is rolled back; hidden
  output can be recovered by writing results to a file and reading it.
- Expressions on `AttachmentOffset` referencing freshly added VarSet properties
  failed once (the properties had to be recreated); Part-level `Placement`
  expressions were reliable.
- `App::Part` cannot be attached (drive its `Placement` by expression); `PropertyLength`
  cannot be negative (use `PropertyDistance`); `ExtraPlacement` of a Draft PointArray
  acts in the global frame; sketches in Parts report local, not global, shapes.
