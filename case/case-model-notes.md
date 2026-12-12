# Case model notes (FreeCAD)

Working notes for `box/case_3mm.FCStd` (the case) and `light_desk_assembly.FCStd`
(assembly with the purchased parts). State as of 2026-12-12. The `.FCStd` files are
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

- Front acrylic (3 mm) with a rounded ear around each screw, sits flush in a window in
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

## Open / ideas

- Cut the left column of 8 buttons (switch the points back to normal, add its board).
- Finger joints (addon "Interlocking laser cut workbench").
- Snap board mounting holes to the real protoboard hole grid once the board is chosen.

## FreeCAD MCP quirks

- A failed `execute_code` (or one where FreeCAD logs an error) is rolled back; hidden
  output can be recovered by writing results to a file and reading it.
- Expressions on `AttachmentOffset` referencing freshly added VarSet properties
  failed once (the properties had to be recreated); Part-level `Placement`
  expressions were reliable.
- `App::Part` cannot be attached (drive its `Placement` by expression); `PropertyLength`
  cannot be negative (use `PropertyDistance`); `ExtraPlacement` of a Draft PointArray
  acts in the global frame; sketches in Parts report local, not global, shapes.
