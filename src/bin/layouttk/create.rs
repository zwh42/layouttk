pub(super) const EXAMPLE: &str = "Example: layouttk create input.json chip.oas\nUse --help for the full JSON example and element fields.";

pub(super) const HELP: &str = r#"Example: layouttk create input.json chip.oas
Save this JSON as input.json, or pass - as the input filename and send it on stdin:
{"version":1,"name":"MASK","dbu_nm":1,"cells":[{"name":"TOP","elements":[{"kind":"rectangle","layer":[7,0],"corner1":[0,0],"corner2":[100,40]}]}]}

The file uses version 1, a library name and an array of named cells. Use a positive
dbu_nm (nanometres per integer grid step) or the legacy dbu_meters, one field only.
A cell may omit elements to stay empty. References can point to cells defined later.
Coordinates and dimensions below are integer DBU. A layer is [layer, datatype].

Element kind and required fields:
  rectangle: layer, corner1, corner2 (opposite [x,y] corners)
  polygon:   layer, points (at least 3 [x,y] vertices, closing edge is implicit)
  path:      layer, points, width (nonnegative, flush ends)
  circle:    layer, center, radius (requires OASIS output)
  text:      layer (second number is texttype), origin, text
  reference: target (cell name), origin. Optional angle_deg (counterclockwise,
             default 0), reflect_x (before rotation, default false), magnification
             (default 1) and array {columns, rows, column_step, row_step}.
             Array step vectors are [x,y] in the containing cell's coordinates.

Output is quiet on success. Inspect the result with layouttk inventory chip.oas.
Use model import for typed properties, styled text and other stored element forms.
If encoding fails, an existing output file stays intact."#;
