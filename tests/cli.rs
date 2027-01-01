#![cfg(feature = "cli")]

use std::io::Write;
use std::path::Path;
use std::process::{Command, Output, Stdio};

use layouttk::{Element, Layer, Layout, Point, Transform};
use serde_json::{Value, json};

fn run(directory: &Path, args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_layouttk"))
        .current_dir(directory)
        .args(args)
        .output()
        .unwrap()
}

fn success(directory: &Path, args: &[&str]) -> Output {
    let output = run(directory, args);
    assert!(
        output.status.success(),
        "layouttk {args:?}: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    output
}

#[test]
fn create_reads_a_spec_from_file_and_stdin() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let spec = json!({
        "version": 1, "name": "MASK", "dbu_nm": 1,
        "cells": [
            {"name": "TOP", "elements": [{
                "kind": "reference", "target": "LEAF", "origin": [-20, 3], "angle_deg": 90,
                "array": {"columns": 2, "rows": 1, "column_step": [-40, 0], "row_step": [0, 0]}
            }]},
            {"name": "LEAF", "elements": [
                {"kind": "rectangle", "layer": [12, 2], "corner1": [-5, 3], "corner2": [15, 23]},
                {"kind": "polygon", "layer": [12, 2], "points": [[0, 0], [3, 0], [0, 3]]},
                {"kind": "path", "layer": [12, 2], "points": [[0, 0], [5, 0]], "width": 2},
                {"kind": "text", "layer": [12, 7], "origin": [-2, 3], "text": "port"}
            ]}
        ]
    });
    let input = serde_json::to_vec(&spec).unwrap();
    std::fs::write(root.join("spec.json"), &input).unwrap();
    success(root, &["create", "spec.json", "result.gds"]);
    let mut process = Command::new(env!("CARGO_BIN_EXE_layouttk"))
        .current_dir(root)
        .args(["create", "-", "result.oas"])
        .stdin(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    process.stdin.take().unwrap().write_all(&input).unwrap();
    let output = process.wait_with_output().unwrap();
    assert!(output.status.success(), "{:?}", output.stderr);

    for output in ["result.gds", "result.oas"] {
        let layout = layouttk::read(root.join(output), None).unwrap();
        assert_eq!(layout.dbu_meters, 1e-9);
        assert_eq!(layout.summary().top_cells, ["TOP"]);
        let reference = layout.cells[0].elements[0].unadorned();
        let Element::Reference {
            cell,
            origin,
            transform,
            array: Some(layouttk::Repetition::Regular(array)),
        } = reference
        else {
            panic!("expected a compact regular placement, got {reference:?}");
        };
        assert_eq!(cell, "LEAF");
        assert_eq!(*origin, Point { x: -20, y: 3 });
        assert_eq!(transform.angle_deg, 90.0);
        assert_eq!(array.columns, 2);
        assert_eq!(array.column_step, Point { x: -40, y: 0 });
        assert_eq!(layout.cells[1].elements.len(), 4);
        assert!(matches!(
            &layout.cells[1].elements[3],
            Element::Text { text, origin: Point { x: -2, y: 3 }, .. } if text == "port"
        ));
    }
}

#[test]
fn create_rejects_invalid_input_and_refines_only_on_request() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let original = b"existing destination";
    std::fs::write(root.join("result.oas"), original).unwrap();
    let spec = json!({
        "version": 1, "name": "MASK", "dbu_meters": 1e-9,
        "cells": [{"name": "TOP", "elements": [{
            "kind": "path", "layer": [12, 2], "points": [[-1, 0], [3, 0]], "width": 3
        }]}]
    });
    let rejected = |value: &Value, message: &str| {
        std::fs::write(root.join("spec.json"), serde_json::to_vec(value).unwrap()).unwrap();
        let output = run(root, &["create", "spec.json", "result.oas"]);
        assert!(!output.status.success());
        let error = String::from_utf8_lossy(&output.stderr);
        assert!(error.contains(message), "{error}");
        assert_eq!(std::fs::read(root.join("result.oas")).unwrap(), original);
    };
    let mut invalid = spec.clone();
    invalid["version"] = json!(2);
    rejected(&invalid, "unsupported layout specification version 2");
    invalid = spec.clone();
    invalid["dbu_nm"] = json!(1);
    rejected(&invalid, "either dbu_nm or dbu_meters");
    invalid = spec.clone();
    invalid.as_object_mut().unwrap().remove("dbu_meters");
    rejected(&invalid, "either dbu_nm or dbu_meters");
    invalid = spec.clone();
    invalid["cells"][0]["elements"][0]["widht"] = json!(3);
    rejected(&invalid, "unknown field `widht`");
    invalid = spec.clone();
    invalid["cells"][0]["elements"][0]["points"][0][0] = json!(0.5);
    rejected(&invalid, "expected i64");
    invalid = spec.clone();
    invalid["cells"][0]["elements"][0] = json!({
        "kind": "reference", "target": "MISSING", "origin": [0, 0]
    });
    rejected(&invalid, "references missing cell");
    rejected(&spec, "cell \"TOP\", element 0, layer 12/2");

    success(
        root,
        &["create", "spec.json", "result.oas", "--regrid-factor", "2"],
    );
    let layout = layouttk::read(root.join("result.oas"), None).unwrap();
    assert_eq!(layout.dbu_meters, 5e-10);
    assert!(matches!(
        &layout.cells[0].elements[0],
        Element::Path { points, width: 6, .. } | Element::ExtendedPath { points, width: 6, .. }
            if points == &[Point { x: -2, y: 0 }, Point { x: 6, y: 0 }]
    ));
}

#[test]
fn inspect_convert_and_extract_follow_references() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let mut layout = Layout::new("MASK", 2e-9).unwrap();
    for name in ["TOP", "MID", "LEAF", "OTHER"] {
        layout.add_cell(name).unwrap();
    }
    for (cell, target) in [("TOP", "MID"), ("MID", "LEAF")] {
        layout
            .add_element(
                cell,
                Element::Reference {
                    cell: target.into(),
                    origin: Point { x: -9, y: 3 },
                    transform: Transform::default(),
                    array: None,
                },
            )
            .unwrap();
    }
    for datatype in [2, 7] {
        layout
            .add_element(
                "LEAF",
                Element::Text {
                    layer: Layer {
                        number: 12,
                        datatype,
                    },
                    origin: Point { x: -7, y: 13 },
                    text: format!("pin{datatype}"),
                    text_reference: None,
                    style: None,
                },
            )
            .unwrap();
    }
    layouttk::write(&layout, root.join("input.gds")).unwrap();

    let info = success(root, &["inspect", "input.gds"]);
    let info: Value = serde_json::from_slice(&info.stdout).unwrap();
    assert_eq!(info["cell_count"], 4);
    assert_eq!(info["top_cells"], json!(["OTHER", "TOP"]));
    assert_eq!(info["dbu_meters"], json!(2e-9));
    assert_eq!(info["element_counts"], json!({"reference": 2, "text": 2}));

    success(root, &["convert", "input.gds", "intermediate.oas"]);
    success(
        root,
        &[
            "extract",
            "intermediate.oas",
            "subtree.gds",
            "--layer",
            "12/7",
            "--top",
            "TOP",
        ],
    );
    let extracted = layouttk::read(root.join("subtree.gds"), None).unwrap();
    let summary = extracted.summary();
    assert_eq!(summary.cell_count, 3);
    assert_eq!(summary.top_cells, ["TOP"]);
    assert_eq!(summary.element_counts["reference"], 2);
    assert_eq!(summary.element_counts["text"], 1);
    assert_eq!(
        summary.layers,
        [Layer {
            number: 12,
            datatype: 7
        }]
    );
    assert_eq!(
        extracted
            .cells
            .iter()
            .find(|c| c.name == "LEAF")
            .unwrap()
            .elements,
        [Element::Text {
            layer: Layer {
                number: 12,
                datatype: 7
            },
            origin: Point { x: -7, y: 13 },
            text: "pin7".into(),
            text_reference: None,
            style: None,
        }]
    );

    let original = std::fs::read(root.join("subtree.gds")).unwrap();
    let failed = run(
        root,
        &["extract", "input.gds", "subtree.gds", "--top", "MISSING"],
    );
    assert!(!failed.status.success());
    assert!(String::from_utf8_lossy(&failed.stderr).contains("MISSING"));
    assert_eq!(std::fs::read(root.join("subtree.gds")).unwrap(), original);
}

#[test]
fn check_reports_lossy_conversion_without_creating_output() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let mut layout = Layout::new("MASK", 1e-9).unwrap();
    layout.add_cell("WIRE").unwrap();
    layout
        .add_element(
            "WIRE",
            Element::Path {
                layer: Layer {
                    number: 7,
                    datatype: 11,
                },
                points: vec![Point { x: -5, y: 0 }, Point { x: 5, y: 0 }],
                width: 5,
            },
        )
        .unwrap();
    layouttk::write(&layout, root.join("input.gds")).unwrap();

    success(root, &["check", "input.gds", "--to", "gds"]);
    let failed = run(root, &["check", "input.gds", "--to", "oas"]);
    assert!(!failed.status.success());
    let diagnostic = String::from_utf8_lossy(&failed.stderr);
    assert!(diagnostic.contains("WIRE"), "{diagnostic}");
    assert!(diagnostic.contains("7/11"), "{diagnostic}");
    assert_eq!(root.read_dir().unwrap().count(), 1);
}

#[test]
fn json_check_reports_each_field_and_refinement_preserves_output_atomically() {
    let temp = tempfile::tempdir().unwrap();
    let dir = temp.path();
    let mut layout = Layout::new("MASK", 1e-9).unwrap();
    layout.add_cell("TOP").unwrap();
    layout
        .add_element(
            "TOP",
            Element::Path {
                layer: Layer {
                    number: 1,
                    datatype: 3,
                },
                points: vec![Point { x: 0, y: 0 }, Point { x: 4, y: 0 }],
                width: 3,
            },
        )
        .unwrap();
    layouttk::write(&layout, dir.join("odd.gds")).unwrap();
    let check = run(dir, &["check", "odd.gds", "--to", "oas", "--json"]);
    assert!(!check.status.success());
    let report: Value = serde_json::from_slice(&check.stdout).unwrap();
    assert_eq!(report["file"], "odd.gds");
    assert_eq!(report["can_write"], false);
    let rows = report["diagnostics"].as_array().unwrap();
    assert!(rows.iter().any(|r| r["severity"] == "error"
        && r["field"] == "path.width"
        && r["cell"] == "TOP"
        && r["element"] == 0
        && r["layer"] == json!({"number":1,"datatype":3})));
    let good = success(
        dir,
        &[
            "check",
            "odd.gds",
            "--to",
            "oas",
            "--json",
            "--regrid-factor",
            "2",
        ],
    );
    assert_eq!(
        serde_json::from_slice::<Value>(&good.stdout).unwrap()["can_write"],
        true
    );
    let dst = dir.join("output.oas");
    std::fs::write(&dst, b"untouched").unwrap();
    assert!(
        !run(dir, &["convert", "odd.gds", "output.oas"])
            .status
            .success()
    );
    assert_eq!(std::fs::read(&dst).unwrap(), b"untouched");
    success(
        dir,
        &["convert", "odd.gds", "output.oas", "--regrid-factor", "2"],
    );
    let result = layouttk::read(dst, None).unwrap();
    assert_eq!(result.dbu_meters, 0.5e-9);
    assert!(matches!(
        result.cells[0].elements[0],
        Element::Path { width: 6, .. }
    ));
}

#[test]
fn file_inventory_verification_and_clip_reports() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let layer = Layer {
        number: 7,
        datatype: 2,
    };
    let mut layout = Layout::new("DEVICE", 0.5e-9).unwrap();
    layout.add_cell("TOP").unwrap();
    layout.add_cell("DEVICE").unwrap();
    layout
        .add_element(
            "TOP",
            Element::Reference {
                cell: "DEVICE".into(),
                origin: Point { x: 0, y: 10 },
                transform: Transform::default(),
                array: Some(layouttk::Repetition::Regular(layouttk::Array {
                    columns: 3,
                    rows: 1,
                    column_step: Point { x: 20, y: 0 },
                    row_step: Point { x: 0, y: 0 },
                })),
            },
        )
        .unwrap();
    let shape = Element::Polygon {
        layer,
        points: layouttk::geometry::rectangle(Point { x: 0, y: 0 }, Point { x: 10, y: 10 })
            .unwrap(),
    };
    layout.add_element("DEVICE", shape).unwrap();
    layout
        .add_element(
            "DEVICE",
            Element::Text {
                layer,
                origin: Point { x: 0, y: 0 },
                text: "PORT1".into(),
                text_reference: None,
                style: None,
            },
        )
        .unwrap();
    layouttk::write(&layout, root.join("input.oas")).unwrap();

    let inventory = success(
        root,
        &[
            "--oas-budget-bytes",
            "4096",
            "inventory",
            "input.oas",
            "--top",
            "TOP",
        ],
    );
    let json: Value = serde_json::from_slice(&inventory.stdout).unwrap();
    assert_eq!(json["report"]["dbu_nm"], 0.5);
    assert_eq!(json["report"]["cells"][0]["local_reference_placements"], 3);
    assert_eq!(json["report"]["cells"][1]["stored_shapes"], 1);
    assert_eq!(json["report"]["cells"][1]["stored_texts"], 1);
    assert_eq!(
        json["report"]["shape_layers"][0],
        json!({"number":7,"datatype":2})
    );

    let verified = success(root, &["verify", "input.oas", "input.oas"]);
    let json: Value = serde_json::from_slice(&verified.stdout).unwrap();
    assert_eq!(json["status"], "equal");

    let e = layout.cells[1].elements[1].unadorned_mut();
    if let Element::Text { text, .. } = e {
        *text = "PORT2".into();
    }
    layouttk::write(&layout, root.join("modified.oas")).unwrap();
    let difference = run(root, &["verify", "input.oas", "modified.oas"]);
    assert!(!difference.status.success());
    let json: Value = serde_json::from_slice(&difference.stdout).unwrap();
    assert_eq!(json["status"], "different");
    assert_eq!(json["report"]["geometry_equal"], true);
    assert_eq!(json["report"]["cell_differences"][0]["texts"], true);
    layout.dbu_meters = 1e-9;
    layouttk::write(&layout, root.join("other-grid.oas")).unwrap();
    let different_grid = run(root, &["verify", "input.oas", "other-grid.oas"]);
    assert!(!different_grid.status.success());
    let json: Value = serde_json::from_slice(&different_grid.stdout).unwrap();
    assert_eq!(json["status"], "error");

    let cut = success(
        root,
        &[
            "clip",
            "input.oas",
            "clip.gds",
            "--top",
            "TOP",
            "--window",
            "-2,12,25,16",
            "--window",
            "-20,0,-10,5",
            "--layer",
            "7/2",
        ],
    );
    let json: Value = serde_json::from_slice(&cut.stdout).unwrap();
    assert_eq!(json["report"]["windows"][0]["polygons"], 2);
    assert_eq!(json["report"]["windows"][1]["polygons"], 0);
    let valid = std::fs::read(root.join("clip.gds")).unwrap();
    let failed = run(
        root,
        &[
            "clip",
            "input.oas",
            "clip.gds",
            "--top",
            "TOP",
            "--window",
            "-2,12,25,16",
            "--output-vertex-limit",
            "3",
        ],
    );
    assert!(!failed.status.success());
    let json: Value = serde_json::from_slice(&failed.stdout).unwrap();
    assert_eq!(json["status"], "error");
    assert_eq!(valid, std::fs::read(root.join("clip.gds")).unwrap());
}

#[test]
fn inventory_summary_reports_named_and_unnamed_layer_pairs() {
    use layouttk::{Interval, LayerName};

    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let mut layout = Layout::new("MASK", 0.5e-9).unwrap();
    layout.add_cell("TOP").unwrap();
    layout.add_cell("LABELS").unwrap();
    let layer = Layer {
        number: 7,
        datatype: 2,
    };
    layout
        .add_element(
            "TOP",
            Element::Polygon {
                layer,
                points: layouttk::geometry::rectangle(Point { x: 0, y: 0 }, Point { x: 10, y: 10 })
                    .unwrap(),
            },
        )
        .unwrap();
    for number in [7, 8] {
        layout
            .add_element(
                "LABELS",
                Element::Text {
                    layer: Layer { number, ..layer },
                    origin: Point::default(),
                    text: "PORT".into(),
                    text_reference: None,
                    style: None,
                },
            )
            .unwrap();
    }
    layouttk::write(&layout, root.join("chip.gds")).unwrap();
    for (name, text, layers, datatypes) in [
        ("METAL", false, Interval::Exactly(7), Interval::Exactly(2)),
        ("DRAWING", false, Interval::Range(6, 7), Interval::AtMost(2)),
        ("PORTS", true, Interval::All, Interval::AtLeast(2)),
        ("UNUSED", false, Interval::Exactly(20), Interval::Exactly(0)),
    ] {
        layout.layer_names.push(LayerName {
            name: name.into(),
            text,
            layers,
            datatypes,
            properties: vec![],
        });
    }
    layouttk::write(&layout, root.join("chip.oas")).unwrap();

    let args = ["inventory", "chip.oas", "--summary", "--format", "json"];
    let output = parsed(success(root, &args));
    assert_eq!(output["schema_version"], 1);
    assert_eq!(output["status"], "ok");
    let report = &output["report"];
    assert_eq!(report["dbu_nm"], 0.5);
    assert_eq!(report["top_cells"], json!(["LABELS", "TOP"]));
    assert!(report.get("cells").is_none());
    assert_eq!(
        report["layers"],
        json!([
            {"number": 7, "datatype": 2, "has_shapes": true, "has_text": true,
             "shape_names": ["DRAWING", "METAL"], "text_names": ["PORTS"]},
            {"number": 8, "datatype": 2, "has_shapes": false, "has_text": true,
             "shape_names": [], "text_names": ["PORTS"]}
        ])
    );
    assert!(
        report["layer_names"]
            .as_array()
            .unwrap()
            .contains(&json!({"name":"UNUSED", "text":false, "layers":[20,20], "datatypes":[0,0]}))
    );
    let full = parsed(success(root, &["inventory", "chip.oas"]));
    assert_eq!(full["report"]["layers"], report["layers"]);
    assert_eq!(full["report"]["cells"].as_array().unwrap().len(), 2);

    let batch = parsed(json_stdin(
        root,
        &["batch"],
        &json!({"id": "metadata", "args": args}),
    ));
    assert_eq!(batch["id"], "metadata");
    assert_eq!(batch["line"], 1);
    assert_eq!(batch["report"], *report);

    let filtered = parsed(success(
        root,
        &[
            "inventory",
            "chip.oas",
            "--summary",
            "--top",
            "LABELS",
            "--layer",
            "7/2",
        ],
    ));
    assert_eq!(filtered["report"]["selected_top"], "LABELS");
    assert_eq!(
        filtered["report"]["layers"],
        json!([
            {"number": 7, "datatype": 2, "has_shapes": false, "has_text": true,
             "shape_names": [], "text_names": ["PORTS"]}
        ])
    );
    assert_eq!(filtered["report"]["layer_names"], report["layer_names"]);

    let gds = parsed(success(root, &["inventory", "chip.gds", "--summary"]));
    assert_eq!(gds["report"]["dbu_nm"], 0.5);
    assert_eq!(gds["report"]["layer_names"], json!([]));
    assert_eq!(gds["report"]["layers"][0]["shape_names"], json!([]));
    assert_eq!(gds["report"]["layers"][0]["text_names"], json!([]));
}

fn json_stdin(dir: &Path, args: &[&str], request: &Value) -> Output {
    let mut process = Command::new(env!("CARGO_BIN_EXE_layouttk"))
        .current_dir(dir)
        .args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    serde_json::to_writer(process.stdin.take().unwrap(), request).unwrap();
    process.wait_with_output().unwrap()
}

fn parsed(output: Output) -> Value {
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    serde_json::from_slice(&output.stdout).unwrap()
}

fn split_layout(dir: &Path) {
    let output = json_stdin(
        dir,
        &["create", "-", "chip.oas"],
        &json!({
            "version": 1, "name": "CHIP", "dbu_nm": 1,
            "cells": [
                {"name": "TOP", "elements": [
                    {"kind": "reference", "target": "LEAF", "origin": [0,0]},
                    {"kind": "rectangle", "layer": [8,0], "corner1": [2,2], "corner2": [8,8]},
                    {"kind": "text", "layer": [7,3], "origin": [0,0], "text": "<tag>&"}
                ]},
                {"name": "LEAF", "elements": [
                    {"kind": "rectangle", "layer": [7,0], "corner1": [0,0], "corner2": [10,10]}
                ]}
            ]
        }),
    );
    assert!(output.status.success(), "{:?}", output.stderr);
}

#[test]
fn geometry_commands_are_discoverable_and_accept_typed_stdin() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let box_ring = json!([[0, 0], [10, 0], [10, 10], [0, 10]]);
    let cases = [
        (
            "boolean",
            json!({"op": "xor", "subject": [box_ring], "clip": [box_ring]}),
        ),
        (
            "offset",
            json!({"polygons":[box_ring],"distance":2,"join":"round"}),
        ),
        (
            "slice",
            json!({"polygons":[box_ring],"positions":[4,6],"axis":"x"}),
        ),
        (
            "inside",
            json!({"points":[[0,5],[20,20]],"polygons":[box_ring],"include_boundary":false}),
        ),
        ("fracture", json!({"polygons":[box_ring],"max_points":3})),
        ("rectangle", json!({"corner1":[0,0],"corner2":[10,10]})),
        ("ellipse", json!({"center":[0,0],"radii":[10,5]})),
        (
            "elliptic-sector",
            json!({"center":[0,0],"outer":[20,30],"inner":[10,15],"start_deg":0,"sweep_deg":90}),
        ),
        (
            "regular-polygon",
            json!({"center":[0,0],"radius":10,"sides":5}),
        ),
        ("fillet", json!({"points":box_ring,"radius":[2,2,2,2]})),
        (
            "transform",
            json!({"points":[[10,20]],"translation":[5,0],"angle_deg":90}),
        ),
        ("scale", json!({"points":[[10,20]],"sx":2,"sy":3})),
        ("mirror", json!({"points":[[10,20]],"a":[0,0],"b":[0,45]})),
        ("polygon-text", json!({"text":"A\tB","size":90})),
        ("bezier", json!({"controls":[[0,0],[20,30],[40,0]]})),
        (
            "curve",
            json!({"start":[0,0],"segments":[{"kind":"line","end":[40,0]},{"kind":"turn","radius":20,"angle_deg":90}]}),
        ),
        ("hobby", json!({"points":[[0,0],[20,30],[40,0]]})),
        (
            "build-path",
            json!({"start":[0,0],"tracks":[{"layer":"7/0","width":2}],"sections":[{"samples":[[0,[0,0]],[1,[50,0]]],"ends":[[4,0]]}]}),
        ),
        (
            "arc",
            json!({"start":[10,0],"radii":[10,10],"initial_deg":0,"final_deg":90}),
        ),
        (
            "path-fillet",
            json!({"a":[0,0],"b":[20,0],"c":[20,20],"radius":5}),
        ),
        (
            "offset-spine",
            json!({"points":[[0,0],[10,0]],"offsets":[2,2]}),
        ),
        ("snap", json!({"points":[[0.3,0.6],[10.1,20.5]]})),
        (
            "stroke",
            json!({"points":[[0,0],[20,20]],"widths":[4,6],"offsets":[0,0],"cap":{"custom":[1,2]}}),
        ),
        (
            "robust-stroke",
            json!({"sections":[{"points":[[0,0],[20,20]],"widths":[4,6],"offsets":[0,0]}]}),
        ),
    ];
    let list = parsed(success(root, &["describe", "--json"]));
    let declared = list["report"]["cli"]["commands"].as_array().unwrap();
    let geometry = declared
        .iter()
        .find(|cmd| cmd["name"] == "geometry")
        .unwrap();
    let methods = geometry["commands"].as_array().unwrap();
    assert_eq!(methods.len(), cases.len());
    for (name, spec) in cases {
        let help = methods
            .iter()
            .find(|method| method["name"] == name)
            .unwrap();
        let example = help["details"]
            .as_str()
            .unwrap()
            .lines()
            .find_map(|line| line.strip_prefix("JSON: "))
            .unwrap_or_else(|| panic!("missing JSON example for {name}"));
        let example: Value =
            serde_json::from_str(example).unwrap_or_else(|err| panic!("{name} example: {err}"));
        let reused = parsed(json_stdin(root, &["geometry", name, "-"], &example));
        assert!(
            reused["report"].get("result").is_some(),
            "missing {name} example result"
        );
        let output = json_stdin(root, &["geometry", name, "-"], &spec);
        assert!(
            output.status.success(),
            "{name}: {}",
            String::from_utf8_lossy(&output.stderr)
        );
        let data = parsed(output);
        assert_eq!(data["schema_version"], 1);
        let result = &data["report"]["result"];
        assert!(!result.is_null(), "{name}");
        match name {
            "boolean" => assert_eq!(result, &json!([])),
            "inside" => assert_eq!(result, &json!([false, false])),
            "transform" => assert_eq!(result, &json!([[-15, 10]])),
            "snap" => assert_eq!(result, &json!([[0, 1], [10, 21]])),
            _ => {}
        }
    }
    let invalid = json_stdin(
        root,
        &["geometry", "rectangle", "-"],
        &json!({"corner1":[0,0],"typo":true}),
    );
    assert!(!invalid.status.success());
    let error: Value = serde_json::from_slice(&invalid.stdout).unwrap();
    assert_eq!(error["status"], "error");
}

#[test]
fn file_geometry_queries_and_edits_preserve_layout_semantics() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    split_layout(root);
    let common = ["chip.oas", "--cell", "TOP"];
    let query = |method| {
        let mut args = vec!["query", method];
        args.extend(common);
        parsed(success(root, &args))
    };
    assert_eq!(query("dependencies")["report"]["result"], json!(["LEAF"]));
    assert_eq!(
        query("bounds")["report"]["result"],
        json!([[0, 0], [10, 10]])
    );
    assert_eq!(query("area")["report"]["result"][0]["area_dbu2"], 100.0);
    assert_eq!(
        query("layers")["report"]["result"]
            .as_array()
            .unwrap()
            .len(),
        3
    );
    assert_eq!(
        query("reference-boxes")["report"]["result"]
            .as_array()
            .unwrap()
            .len(),
        1
    );
    let text = parsed(success(
        root,
        &[
            "query", "elements", "chip.oas", "--cell", "TOP", "--kind", "label",
        ],
    ));
    assert_eq!(text["report"]["result"]["records"][0]["index"], 2);
    let window = parsed(success(
        root,
        &[
            "query",
            "window",
            "chip.oas",
            "--cell",
            "TOP",
            "--layer",
            "7/0",
            "--window=3,3,4,4",
        ],
    ));
    assert_eq!(window["report"]["result"][0].as_array().unwrap().len(), 4);

    success(
        root,
        &[
            "boolean",
            "chip.oas",
            "chip.oas",
            "ring.gds",
            "--op",
            "difference",
            "--left-top",
            "TOP",
            "--right-top",
            "TOP",
            "--left-layer",
            "7/0",
            "--right-layer",
            "8/0",
            "--output-layer",
            "9/0",
        ],
    );
    let ring = layouttk::read(root.join("ring.gds"), None).unwrap();
    let area = ring.area_by_layer("TOP", None, 100, 0.25).unwrap();
    assert_eq!(
        area[&Layer {
            number: 9,
            datatype: 0
        }],
        64.0
    );

    let pack = parsed(success(
        root,
        &[
            "query", "polygons", "ring.gds", "--cell", "TOP", "--layer", "9/0", "--placed",
        ],
    ));
    let patch = json!({"version":1,"operations":[
        {"op":"rename_cell","old":"LEAF","new":"RENAMED"},
        {"op":"remap_layers","layers":{"7/0":"5/0"}},
        {"op":"add_packed_polygons","cell":"TOP","layer":"9/0","vertices":pack["report"]["vertices"],"indptr":pack["report"]["indptr"]},
        {"op":"set_element_properties","cell":"RENAMED","index":0,"properties":[
            {"name":"dose","name_reference":null,"standard":false,"values":[{"Unsigned":5}]}
        ]}
    ]});
    let report = parsed(json_stdin(
        root,
        &["edit", "chip.oas", "-", "changed.oas"],
        &patch,
    ));
    assert_eq!(report["report"]["operations"][1]["elements"], 1);
    let edited = layouttk::read(root.join("changed.oas"), None).unwrap();
    assert_eq!(edited.dependencies("TOP", true).unwrap(), ["RENAMED"]);
    assert_eq!(
        edited.area_by_layer("TOP", None, 100, 0.25).unwrap()[&Layer {
            number: 9,
            datatype: 0
        }],
        64.0
    );
    let record = edited
        .cells
        .iter()
        .find(|c| c.name == "RENAMED")
        .unwrap()
        .elements
        .first()
        .unwrap();
    assert_eq!(
        record.properties()[0].values,
        [layouttk::PropertyValue::Unsigned(5)]
    );

    success(
        root,
        &["model", "export", "changed.oas", "--output", "model.json"],
    );
    success(root, &["model", "import", "model.json", "restored.oas"]);
    assert_eq!(
        edited,
        layouttk::read(root.join("restored.oas"), None).unwrap()
    );

    let before = std::fs::read(root.join("changed.oas")).unwrap();
    let failure = json_stdin(
        root,
        &["edit", "changed.oas", "-", "changed.oas"],
        &json!({"version":1,"operations":[
            {"op":"rename_cell","old":"TOP","new":"DIE"},
            {"op":"remove_elements","cell":"DIE","indices":[100000]}
        ]}),
    );
    assert!(!failure.status.success());
    assert!(String::from_utf8_lossy(&failure.stderr).contains("operations[1]"));
    assert_eq!(std::fs::read(root.join("changed.oas")).unwrap(), before);

    success(
        root,
        &["resample", "chip.oas", "fine.oas", "--dbu-nm", "0.5"],
    );
    let fine = layouttk::read(root.join("fine.oas"), None).unwrap();
    assert_eq!(fine.dbu_meters, 0.5e-9);
    assert_eq!(
        fine.bounds_in("TOP", None, 100, 0.25).unwrap().unwrap().1.x,
        20
    );
    success(
        root,
        &["reinterpret-dbu", "chip.oas", "larger.oas", "--dbu-nm", "2"],
    );
    let larger = layouttk::read(root.join("larger.oas"), None).unwrap();
    assert_eq!(larger.dbu_meters, 2e-9);
    assert_eq!(
        larger
            .bounds_in("TOP", None, 100, 0.25)
            .unwrap()
            .unwrap()
            .1
            .x,
        10
    );
}

#[test]
fn gds_records_keep_original_cell_bytes_and_content_hash() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    split_layout(root);
    success(root, &["convert", "chip.oas", "chip.gds"]);
    let units = parsed(success(root, &["gds", "units", "chip.gds"]));
    assert!((units["report"]["dbu_nm"].as_f64().unwrap() - 1.).abs() < 1e-12);
    let index = parsed(success(root, &["gds", "index", "chip.gds"]));
    assert_eq!(index["report"]["cells"][1]["dependencies"], json!(["LEAF"]));
    success(
        root,
        &["gds", "raw-cell", "chip.gds", "leaf.bin", "--cell", "LEAF"],
    );
    let encoded = std::fs::read(root.join("leaf.bin")).unwrap();
    let file = std::fs::File::open(root.join("chip.gds")).unwrap();
    let original = layouttk::gds_tools::get_binary_cells(file).unwrap();
    assert_eq!(encoded, original["LEAF"]);
    success(root, &["gds", "canonical", "chip.gds", "canonical.bin"]);
    success(
        root,
        &["gds", "cell", "chip.oas", "top.bin", "--cell", "TOP"],
    );
    success(
        root,
        &[
            "gds",
            "element",
            "chip.oas",
            "first.bin",
            "--cell",
            "TOP",
            "--index",
            "0",
        ],
    );
    success(
        root,
        &[
            "gds",
            "timestamp",
            "chip.gds",
            "dated.gds",
            "--timestamp",
            "2026,3,4,12,0,0",
        ],
    );
    let hash = |file| parsed(success(root, &["gds", "hash", file]))["report"]["sha1"].clone();
    assert_eq!(hash("chip.gds"), hash("dated.gds"));
    let packed = json_stdin(
        root,
        &["gds", "assemble", "-", "merged.gds"],
        &json!({
            "version":1, "name":"MERGED", "dbu_nm":1, "timestamp":[2026,3,4,12,0,0],
            "cells":[{"kind":"gds","file":"chip.gds","cell":"TOP"},{"kind":"raw","file":"leaf.bin"}]
        }),
    );
    assert!(packed.status.success(), "{:?}", packed.stderr);
    let merged = layouttk::gds_tools::get_binary_cells(
        std::fs::File::open(root.join("merged.gds")).unwrap(),
    )
    .unwrap();
    assert_eq!(original, merged);
}

#[test]
fn raster_and_preview_outputs_are_local_and_have_expected_orientation() {
    use std::io::Read;
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let pixels = json!([[true, false, true], [false, true, false]]);
    let added = json_stdin(
        root,
        &[
            "raster", "add-mask", "-", "mask.oas", "--cell", "TOP", "--layer", "7/0",
        ],
        &json!({"pixels": pixels, "dbu_nm":1, "origin":[-4,-2], "pixel_size":3}),
    );
    assert!(added.status.success(), "{:?}", added.stderr);
    let window = [
        "mask.oas",
        "--cell",
        "TOP",
        "--layer",
        "7/0",
        "--window=-4,-2,5,4",
        "--pixel-size",
        "3",
    ];
    let mut args = vec!["raster", "to-mask"];
    args.extend(window);
    assert_eq!(parsed(success(root, &args))["report"]["pixels"], pixels);
    let mut args = vec!["raster", "png", "mask.oas", "mask.png"];
    args.extend(&window[1..]);
    success(root, &args);
    let image = std::fs::read(root.join("mask.png")).unwrap();
    assert_eq!(&image[..8], b"\x89PNG\r\n\x1a\n");
    let length = u32::from_be_bytes(image[33..37].try_into().unwrap()) as usize;
    assert_eq!(&image[37..41], b"IDAT");
    let mut data = Vec::new();
    flate2::read::ZlibDecoder::new(&image[41..41 + length])
        .read_to_end(&mut data)
        .unwrap();
    assert_eq!(data, [0, 255, 0, 255, 0, 0, 255, 0]);

    split_layout(root);
    success(
        root,
        &["view", "svg", "chip.oas", "chip.svg", "--cell", "TOP"],
    );
    success(
        root,
        &["view", "html", "chip.oas", "chip.html", "--cell", "TOP"],
    );
    success(
        root,
        &[
            "view",
            "fragment",
            "chip.oas",
            "label.svg",
            "--cell",
            "TOP",
            "--element",
            "2",
        ],
    );
    for path in ["chip.svg", "chip.html", "label.svg"] {
        let text = std::fs::read_to_string(root.join(path)).unwrap();
        assert!(text.contains("&lt;tag&gt;&amp;"));
        assert!(!text.contains("<tag>"));
        if path == "chip.html" {
            assert_eq!(text.matches("</script>").count(), 1);
            assert!(text.contains("default-src 'none'") && !text.contains("script src="));
            assert!(!text.contains("<!--@") && !text.contains("/*@"));
            for id in ["language", "region", "agent", "drawing", "opacity", "ruler"] {
                assert!(text.contains(&format!("id=\"{id}\"")), "{id}");
            }
            for field in [
                "data-origin-x",
                "data-origin-y",
                "data-dbu-meters",
                "svg_window",
            ] {
                assert!(text.contains(field), "{field}");
            }
            assert!(text.contains("zh-CN"));
        } else {
            assert!(!text.contains("<script>") && !text.contains("data-origin-"));
        }
    }
}

#[test]
fn the_offline_help_index_covers_commands_and_arguments() {
    fn check(command: &Value, path: &str) {
        assert!(
            command["about"]
                .as_str()
                .is_some_and(|s| !s.trim().is_empty()),
            "{path}"
        );
        assert!(
            command["details"]
                .as_str()
                .is_some_and(|s| !s.trim().is_empty()),
            "{path}"
        );
        for arg in command["arguments"].as_array().unwrap() {
            assert!(
                arg["help"].as_str().is_some_and(|s| !s.trim().is_empty()),
                "{path} is missing help for {}",
                arg["id"],
            );
        }
        for child in command["commands"].as_array().unwrap() {
            check(
                child,
                &format!("{path} {}", child["name"].as_str().unwrap()),
            );
        }
    }

    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let full = parsed(success(root, &["describe", "--json"]));
    check(&full["report"]["cli"], "layouttk");
    let one = parsed(success(root, &["describe", "--json", "query", "bounds"]));
    let query = full["report"]["cli"]["commands"]
        .as_array()
        .unwrap()
        .iter()
        .find(|command| command["name"] == "query")
        .unwrap();
    let bounds = query["commands"]
        .as_array()
        .unwrap()
        .iter()
        .find(|command| command["name"] == "bounds")
        .unwrap();
    assert_eq!(&one["report"]["cli"], bounds);
    let human = success(root, &["describe", "query", "bounds"]);
    assert!(
        String::from_utf8(human.stdout)
            .unwrap()
            .contains("layouttk query bounds chip.oas")
    );

    let bad = run(root, &["describe", "--json", "query", "nonexistent"]);
    assert!(!bad.status.success());
    assert_eq!(
        serde_json::from_slice::<Value>(&bad.stdout).unwrap()["status"],
        "error"
    );

    for (language, expected) in [
        ("en", "Extract one layer from an existing layout"),
        ("zh-CN", "从已有版图提取一层"),
    ] {
        let guide = success(root, &["guide", "--lang", language]);
        let guide = String::from_utf8(guide.stdout).unwrap();
        assert!(guide.contains(expected));
        assert!(guide.contains("layouttk describe --json query bounds"));
    }
}

#[test]
fn examples_in_create_and_edit_help_can_be_used_as_input() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let request = |command| {
        let detailed = String::from_utf8(success(root, &[command, "--help"]).stdout).unwrap();
        let exemplar = detailed.lines().find(|line| line.starts_with('{')).unwrap();
        let short = String::from_utf8(success(root, &[command, "-h"]).stdout).unwrap();
        assert!(!short.contains(exemplar));
        serde_json::from_str::<Value>(exemplar).unwrap()
    };
    let created = json_stdin(root, &["create", "-", "chip.oas"], &request("create"));
    assert!(created.status.success(), "{:?}", created.stderr);
    parsed(json_stdin(
        root,
        &["edit", "chip.oas", "-", "edited.oas"],
        &request("edit"),
    ));
    let inventory = parsed(success(root, &["inventory", "edited.oas"]));
    assert_eq!(inventory["report"]["top_cells"], json!(["DIE"]));
    assert_eq!(
        inventory["report"]["shape_layers"],
        json!([{"number":17,"datatype":0}])
    );
}

#[test]
fn offline_agent_examples_run_in_both_languages() {
    fn commands(guide: &str) -> Vec<Vec<&str>> {
        let mut lines = guide.lines();
        let mut commands = Vec::new();
        while lines.by_ref().any(|line| line == "```sh") {
            let block = lines.by_ref().take_while(|line| *line != "```");
            for line in block.filter(|line| !line.trim().is_empty()) {
                let mut words = line.split_whitespace();
                assert_eq!(words.next(), Some("layouttk"), "{line}");
                commands.push(words.collect());
            }
        }
        assert!(
            !commands.is_empty(),
            "no shell commands in the offline guide"
        );
        commands
    }

    let chinese = include_str!("../.agents/skills/layouttk/references/workflows.zh-CN.md");
    let english = include_str!("../.agents/skills/layouttk/references/workflows.en.md");
    let steps = commands(chinese);
    assert_eq!(steps, commands(english));
    let english_crlf = english.lines().collect::<Vec<_>>().join("\r\n");
    assert_eq!(steps, commands(&english_crlf));
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    std::fs::write(
        root.join("sample.json"),
        include_bytes!("../.agents/skills/layouttk/assets/sample.json"),
    )
    .unwrap();
    std::fs::write(
        root.join("shift.json"),
        include_bytes!("../.agents/skills/layouttk/assets/shift.json"),
    )
    .unwrap();
    std::fs::write(
        root.join("vertex.json"),
        include_bytes!("../.agents/skills/layouttk/assets/vertex.json"),
    )
    .unwrap();
    std::fs::write(
        root.join("edge.lyrdb"),
        include_bytes!("../.agents/skills/layouttk/assets/edge.lyrdb"),
    )
    .unwrap();
    std::fs::write(
        root.join("pair.json"),
        include_bytes!("../.agents/skills/layouttk/assets/pair.json"),
    )
    .unwrap();
    std::fs::write(
        root.join("instance.json"),
        include_bytes!("../.agents/skills/layouttk/assets/instance.json"),
    )
    .unwrap();

    let mut original = None;
    for args in steps {
        match args.as_slice() {
            ["create", "sample.json", filename] => {
                success(root, &args);
                original = Some(std::fs::read(root.join(filename)).unwrap());
            }
            ["inventory", "chip.oas"] => {
                let output = parsed(success(root, &args));
                let report = &output["report"];
                assert_eq!(report["top_cells"], json!(["TOP"]));
                assert_eq!(report["dbu_nm"], 1.0);
                assert_eq!(
                    report["shape_layers"],
                    json!([{"number":20,"datatype":0},{"number":67,"datatype":20}])
                );
                assert_eq!(report["text_layers"], json!([{"number":67,"datatype":21}]));
            }
            ["inventory", "waveguide.gds"] => {
                let output = parsed(success(root, &args));
                let report = &output["report"];
                assert_eq!(report["shape_layers"], json!([{"number":67,"datatype":20}]));
                assert_eq!(report["text_layers"], json!([]));
                let cells: Vec<_> = report["cells"]
                    .as_array()
                    .unwrap()
                    .iter()
                    .map(|cell| cell["name"].as_str().unwrap())
                    .collect();
                assert_eq!(cells.len(), 2);
                assert!(cells.contains(&"TOP") && cells.contains(&"WG"));
            }
            ["clip", ..] => {
                let output = parsed(success(root, &args));
                assert_eq!(output["report"]["windows"][0]["cell"], "WIN_1");
                assert_eq!(output["report"]["windows"][0]["polygons"], 1);
            }
            ["query", "bounds", ..] => {
                let output = parsed(success(root, &args));
                assert_eq!(output["report"]["result"], json!([[260, 100], [340, 140]]));
            }
            ["query", "area", ..] => {
                let output = parsed(success(root, &args));
                assert_eq!(output["report"]["dbu_nm"], 1.0);
                assert_eq!(
                    output["report"]["result"],
                    json!([{
                        "layer":{"number":67,"datatype":20},"area_dbu2":3200.0
                    }])
                );
            }
            ["view", "scan", ..] => {
                let response = parsed(success(root, &args));
                let report = &response["report"];
                assert_eq!(report["cells"], 2);
                assert_eq!(report["references"], 1);
                assert_eq!(report["layers"].as_array().unwrap().len(), 3);
                assert_eq!(report["layers"][2]["texts"], 1);
            }
            [
                "view",
                "3d",
                "chip.oas",
                "chip.html",
                "--cell",
                "TOP",
                "--format",
                "json",
            ] => {
                let data = parsed(success(root, &args));
                let scene = &data["report"]["view3d"];
                assert_eq!(scene["layers"], json!([[20, 0], [67, 20]]));
                assert_eq!(scene["window"], json!([180, 60, 400, 180]));
                assert_eq!(scene["shapes"], 2);
                assert_eq!(scene["triangles"], 24);
                assert!(scene["stack"].is_null());
                assert_eq!(
                    scene["size_bytes"],
                    std::fs::metadata(root.join("chip.html")).unwrap().len()
                );
            }
            ["view", "svg", ..] => {
                let drawing = parsed(success(root, &args));
                let svg = &drawing["report"]["svg"];
                assert_eq!(svg["layers"], json!([[67, 20], [67, 21]]));
                assert_eq!(svg["paths"], 1);
                assert_eq!(svg["labels"], 1);
                assert_eq!(svg["window"], json!([190, 90, 350, 150]));
            }
            ["query", "select", "pair.oas", ..] => {
                let report = parsed(success(root, &args));
                let hits = &report["report"]["result"];
                assert_eq!(hits["count"], 1);
                assert_eq!(
                    hits["records"][0]["path"],
                    json!([["TOP", 1, 0], ["WG", 0, 0]])
                );
            }
            ["query", "polygon", file, ..] => {
                let polygon = parsed(success(root, &args));
                let shape = &polygon["report"]["result"];
                let x = if *file == "changed.oas" || shape["cell"] == "WG_U1" {
                    210
                } else {
                    200
                };
                assert_eq!(shape["points"][2], json!([x, 40]));
                assert_eq!(shape["referenced"], true);
            }
            ["query", "markers", ..] => {
                let markers = parsed(success(root, &args));
                let location = &markers["report"]["result"]["locations"][0];
                assert_eq!(location["cell"], "WG");
                assert_eq!(location["bounds"], json!([190, 30, 210, 50]));
            }
            ["verify", _, "shifted.oas", ..] => {
                let output = run(root, &args);
                assert_eq!(output.status.code(), Some(1));
                let output: Value = serde_json::from_slice(&output.stdout).unwrap();
                assert_eq!(output["status"], "different");
                assert_eq!(output["report"]["cell_differences"][0]["cell"], "TOP");
                assert_eq!(output["report"]["cell_differences"][0]["placements"], true);
                assert_eq!(
                    output["report"]["layer_differences"][0]["layer"],
                    json!({"number":67,"datatype":20})
                );
            }
            ["verify", ..] => {
                let output = parsed(success(root, &args));
                assert_eq!(output["status"], "equal");
                assert_eq!(output["report"]["stored_equal"], true);
                assert_eq!(output["report"]["geometry_equal"], true);
            }
            _ => {
                success(root, &args);
            }
        }
    }
    assert_eq!(
        std::fs::read(root.join("chip.oas")).unwrap(),
        original.unwrap()
    );

    let missing = run(root, &["verify", "chip.oas", "missing.oas"]);
    assert_eq!(missing.status.code(), Some(1));
    let report: Value = serde_json::from_slice(&missing.stdout).unwrap();
    assert_eq!(report["status"], "error");
}

#[test]
fn explicit_json_mode_preserves_existing_command_outputs() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    split_layout(root);

    let bare = parsed(success(root, &["inspect", "chip.oas"]));
    let inspect = parsed(success(root, &["--format=json", "inspect", "chip.oas"]));
    assert_eq!(
        inspect,
        json!({"schema_version": 1, "status": "ok", "report": bare})
    );

    let bare = parsed(success(
        root,
        &["check", "chip.oas", "--to", "gds", "--json"],
    ));
    let check = parsed(success(
        root,
        &["check", "chip.oas", "--to", "gds", "--format", "json"],
    ));
    assert_eq!(check["status"], "ok");
    assert_eq!(check["report"], bare);

    let default = parsed(success(root, &["model", "export", "chip.oas"]));
    let wrapped = parsed(success(
        root,
        &["--format", "json", "model", "export", "chip.oas"],
    ));
    assert_eq!(wrapped["report"], default);
    assert!(
        success(root, &["extract", "chip.oas", "legacy.oas"])
            .stdout
            .is_empty()
    );
    let extract = parsed(success(
        root,
        &[
            "extract",
            "chip.oas",
            "chosen.oas",
            "--format",
            "json",
            "--layer",
            "7/0",
        ],
    ));
    assert_eq!(extract["report"]["file"], "chosen.oas");
    let view = parsed(success(
        root,
        &[
            "view",
            "svg",
            "chosen.oas",
            "chosen.svg",
            "--cell",
            "TOP",
            "--format",
            "json",
        ],
    ));
    assert_eq!(view["report"]["file"], "chosen.svg");
    assert!(root.join("chosen.svg").is_file());

    let about = parsed(success(root, &["describe", "--json", "model", "import"]));
    assert_eq!(about["report"]["cli"]["path"], json!(["model", "import"]));
    assert_eq!(
        about["report"]["cli"]["stdin"],
        json!({"argument":"input", "value":"-", "format":"json"})
    );
    assert_eq!(about["report"]["cli"]["stdout"]["default"], "none");
    assert!(
        about["report"]["cli"]["arguments"]
            .as_array()
            .unwrap()
            .iter()
            .any(|arg| arg["long"] == "format"
                && arg["global"] == true
                && arg["choices"] == json!(["json"]))
    );

    for (args, code, expected_status) in [
        (
            &["--format", "json", "inspect", "missing.oas"][..],
            "operation_failed",
            1,
        ),
        (
            &["inventory", "chip.oas", "--layer", "bad", "--format=json"][..],
            "invalid_arguments",
            2,
        ),
        (
            &["--format=json", "check", "missing.oas", "--to", "gds"][..],
            "conversion_preflight_failed",
            1,
        ),
    ] {
        let output = run(root, args);
        assert_eq!(output.status.code(), Some(expected_status));
        assert!(!output.stderr.is_empty());
        let data: Value = serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(data["status"], "error");
        assert_eq!(data["report"]["code"], code);
        if code == "conversion_preflight_failed" {
            assert_eq!(data["report"]["can_write"], false);
            assert_eq!(data["report"]["diagnostics"][0]["field"], "input");
        }
    }

    let literal = run(root, &["inspect", "--", "--format=json"]);
    assert_eq!(literal.status.code(), Some(1));
    assert!(literal.stdout.is_empty());
    let help = success(root, &["--format", "json", "inventory", "--help"]);
    assert!(String::from_utf8_lossy(&help.stdout).contains("Usage:"));
}

#[test]
fn jsonl_batch_uses_one_report_per_request_with_independent_stdin() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let valid: Value = serde_json::from_str(include_str!(
        "../.agents/skills/layouttk/assets/sample.json"
    ))
    .unwrap();
    let request = [
        json!({"id":"create", "args":["create","-","with space.oas"],"input":valid}),
        json!({"args":["geometry","rectangle","-"],"input":{"corner1":[0,0],"corner2":[5,8]}}),
        json!({"id":"extract","args":["extract","with space.oas","metal.gds","--top","TOP","--layer","67/20"]}),
        json!({"id":"bad-edit","args":["create","-","with space.oas"],"input":{"version":0}}),
        json!({"id":"compare","args":["verify","with space.oas","metal.gds"]}),
        json!({"id":"nested","args":["batch"]}),
        json!({"id":"syntax","args":["query","area"]}),
    ].iter().map(Value::to_string).collect::<Vec<_>>().join("\n");
    let request = format!(
        "{request}\n\n{{malformed\n{}\n{}",
        " ".repeat(1024 * 1024),
        json!({"id":"readback","args":["inventory","with space.oas","--oas-budget-bytes","536870912"]})
    );
    std::fs::write(root.join("requests.jsonl"), request).unwrap();

    let rows = |output: &Output| {
        String::from_utf8_lossy(&output.stdout)
            .lines()
            .map(|line| serde_json::from_str::<Value>(line).unwrap())
            .collect::<Vec<_>>()
    };
    let fail_fast = run(root, &["batch", "requests.jsonl"]);
    assert_eq!(fail_fast.status.code(), Some(1));
    let first = rows(&fail_fast);
    assert_eq!(first.len(), 4);
    assert_eq!(first[3]["report"]["code"], "operation_failed");

    let full = run(
        root,
        &[
            "--format",
            "json",
            "batch",
            "requests.jsonl",
            "--keep-going",
        ],
    );
    assert_eq!(full.status.code(), Some(1));
    let full = rows(&full);
    assert_eq!(full.len(), 10);
    assert_eq!(full[0]["id"], "create");
    assert_eq!(full[0]["report"]["file"], "with space.oas");
    assert_eq!(full[1]["report"]["result"].as_array().unwrap().len(), 4);
    assert_eq!(full[2]["status"], "ok");
    assert_eq!(full[4]["status"], "different");
    assert_eq!(full[5]["report"]["code"], "invalid_arguments");
    assert_eq!(full[6]["report"]["code"], "invalid_arguments");
    assert_eq!(full[7]["line"], 9);
    assert_eq!(full[7]["report"]["code"], "invalid_request");
    assert_eq!(full[8]["report"]["message"], "request line exceeds 1 MiB");
    assert_eq!(full[9]["line"], 11);
    assert_eq!(full[9]["report"]["top_cells"], json!(["TOP"]));
    assert_eq!(
        full[9]["report"]["shape_layers"].as_array().unwrap().len(),
        2
    );

    std::fs::write(
        root.join("budget.jsonl"),
        concat!(
            r#"{"args":["inspect","with space.oas"]}"#, "\n",
            r#"{"args":["inspect","with space.oas","--oas-budget-bytes","536870912"]}"#, "\n",
            r#"{"args":["create","-","duplicate.oas"],"input":{"version":1,"version":1,"name":"MASK","dbu_nm":1,"cells":[{"name":"TOP"}]}}"#,
        ),
    ).unwrap();
    let budget = run(
        root,
        &[
            "batch",
            "budget.jsonl",
            "--oas-budget-bytes",
            "1",
            "--keep-going",
        ],
    );
    assert_eq!(budget.status.code(), Some(1));
    let budget = rows(&budget);
    assert_eq!(budget[0]["report"]["code"], "operation_failed");
    assert_eq!(budget[1]["status"], "ok");
    assert!(
        budget[2]["report"]["message"]
            .as_str()
            .unwrap()
            .contains("duplicate field")
    );
    assert!(!root.join("duplicate.oas").exists());

    let stdin = json_stdin(root, &["batch"], &json!({"args":["inventory","metal.gds"]}));
    assert!(stdin.status.success());
    assert_eq!(
        rows(&stdin)[0]["report"]["shape_layers"]
            .as_array()
            .unwrap()
            .len(),
        1
    );
}

#[test]
fn hierarchical_clip_window_query_and_raster_prune_large_arrays_and_offscreen_shapes() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();

    // 1. Huge 10,000 x 10,000 compact array + offscreen tall bar (raster crossing regression)
    //    + sub-grid diagonal triangle crossing a window corner (query window regression).
    let spec = json!({
        "version": 1,
        "name": "HUGE",
        "dbu_nm": 0.3,
        "cells": [
            {
                "name": "UNIT",
                "elements": [
                    {"kind": "rectangle", "layer": [7, 0], "corner1": [0, 0], "corner2": [10, 10]}
                ]
            },
            {
                "name": "TOP",
                "elements": [
                    {
                        "kind": "reference",
                        "target": "UNIT",
                        "origin": [0, 0],
                        "array": {
                            "columns": 10000,
                            "rows": 10000,
                            "column_step": [20, 0],
                            "row_step": [0, 20]
                        }
                    },
                    {
                        "kind": "rectangle",
                        "layer": [8, 0],
                        "corner1": [1000000, 0],
                        "corner2": [1000010, 50000]
                    },
                    {
                        "kind": "polygon",
                        "layer": [9, 0],
                        "points": [[0, 0], [10, 0], [0, 10]]
                    }
                ]
            }
        ]
    });
    assert!(
        json_stdin(root, &["create", "-", "huge.oas"], &spec)
            .status
            .success()
    );
    assert!(
        json_stdin(root, &["create", "-", "huge.gds"], &spec)
            .status
            .success()
    );

    // Hierarchical clip vs flat clip on huge 10^8-instance array with tight placement limit.
    let flat_out = run(
        root,
        &[
            "clip",
            "huge.oas",
            "flat.oas",
            "--top",
            "TOP",
            "--layer",
            "7/0",
            "--window=5,5,115,115",
            "--placement-limit",
            "500",
        ],
    );
    assert!(
        flat_out.status.success(),
        "{}",
        String::from_utf8_lossy(&flat_out.stderr)
    );
    let flat_json: Value = serde_json::from_slice(&flat_out.stdout).unwrap();
    assert_eq!(flat_json["report"]["output_kind"], "flat_polygons");

    let hier_out = run(
        root,
        &[
            "clip",
            "huge.oas",
            "hier.oas",
            "--top",
            "TOP",
            "--layer",
            "7/0",
            "--window=5,5,115,115",
            "--placement-limit",
            "500",
            "--keep-hierarchy",
        ],
    );
    assert!(
        hier_out.status.success(),
        "{}",
        String::from_utf8_lossy(&hier_out.stderr)
    );
    let hier_json: Value = serde_json::from_slice(&hier_out.stdout).unwrap();
    assert_eq!(hier_json["report"]["output_kind"], "hierarchical");
    assert_eq!(hier_json["report"]["retained_cells"], 1);
    assert!(
        hier_json["report"]["windows"][0]["references"]
            .as_u64()
            .unwrap()
            >= 1
    );

    // Exact geometry equality between flat and hierarchical clips.
    let verified = run(
        root,
        &[
            "verify",
            "flat.oas",
            "hier.oas",
            "--left-top",
            "WIN_1",
            "--right-top",
            "WIN_1",
        ],
    );
    let verify_json: Value = serde_json::from_slice(&verified.stdout).unwrap();
    assert_eq!(verify_json["report"]["geometry_equal"], true);

    // query window prunes 10^8-instance array AND detects sub-grid positive overlap on layer 9/0.
    let q_arr = run(
        root,
        &[
            "query",
            "window",
            "huge.oas",
            "--cell",
            "TOP",
            "--layer",
            "7/0",
            "--window=0,0,25,25",
            "--limit",
            "100",
        ],
    );
    assert!(
        q_arr.status.success(),
        "{}",
        String::from_utf8_lossy(&q_arr.stderr)
    );
    let q_arr_json: Value = serde_json::from_slice(&q_arr.stdout).unwrap();
    assert_eq!(q_arr_json["report"]["result"].as_array().unwrap().len(), 4);

    // Triangle (0,0)-(10,0)-(0,10) intersects open box (4,5)-(6,7) with positive sub-grid area
    // (corner (4,5) has x+y=9 < 10 -> strictly inside triangle!).
    let q_sub = run(
        root,
        &[
            "query",
            "window",
            "huge.oas",
            "--cell",
            "TOP",
            "--layer",
            "9/0",
            "--window=4,5,6,7",
        ],
    );
    assert!(q_sub.status.success());
    let q_sub_json: Value = serde_json::from_slice(&q_sub.stdout).unwrap();
    assert_eq!(q_sub_json["report"]["result"].as_array().unwrap().len(), 1);

    // Raster to-mask skips out-of-window shapes and prunes huge arrays.
    let mask_out = run(
        root,
        &[
            "raster",
            "to-mask",
            "huge.oas",
            "--cell",
            "TOP",
            "--layer",
            "7/0",
            "--window=0,0,20,20",
            "--pixel-size",
            "5",
            "--limit",
            "100",
        ],
    );
    assert!(
        mask_out.status.success(),
        "{}",
        String::from_utf8_lossy(&mask_out.stderr)
    );
    let mask_json: Value = serde_json::from_slice(&mask_out.stdout).unwrap();
    assert_eq!(mask_json["report"]["pixels"].as_array().unwrap().len(), 4);

    // Boolean across GDS and OASIS at 0.3 nm DBU tolerates format REAL8 representation rounding.
    let bool_out = run(
        root,
        &[
            "boolean",
            "huge.gds",
            "huge.oas",
            "diff.oas",
            "--op",
            "xor",
            "--left-top",
            "TOP",
            "--right-top",
            "TOP",
            "--left-layer",
            "9/0",
            "--right-layer",
            "9/0",
            "--output-layer",
            "9/0",
        ],
    );
    assert!(
        bool_out.status.success(),
        "{}",
        String::from_utf8_lossy(&bool_out.stderr)
    );
    let bool_json: Value = serde_json::from_slice(&bool_out.stdout).unwrap();
    assert_eq!(bool_json["report"]["polygons"], 0);
}

#[test]
fn audit_reports_findings_and_rejects_partial_results() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let args = [
        "query",
        "audit",
        "tests/fixtures/public_layouts/sky130-inv.gds",
        "--cell",
        "sky130_fd_sc_hd__inv_1",
        "--require-layer",
        "68/20",
        "--require-layer",
        "999/0",
        "--format",
        "json",
    ];
    let result = parsed(success(root, &args));
    assert_eq!(result["status"], "ok");
    let audit = &result["report"]["result"];
    assert_eq!(
        audit["missing_layers"],
        json!([{"number":999,"datatype":0}])
    );
    assert_eq!(audit["passes"], false);
    assert!(audit["grid"].is_null());
    let mut limited = args.to_vec();
    limited.extend(["--grid-dbu", "5", "--limit", "1"]);
    let failure = run(root, &limited);
    assert!(!failure.status.success());
    let response: Value = serde_json::from_slice(&failure.stdout).unwrap();
    assert_eq!(response["status"], "error");
    assert!(response["report"]["result"].is_null());
}

#[test]
fn select_doctor_repair_optimize_and_output_preservation() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let mut records: Vec<_> = (0..8)
        .map(
            |i| json!({"kind":"rectangle","layer":[1,0],"corner1":[i*20,0],"corner2":[i*20+10,10]}),
        )
        .collect();
    records.push(records[0].clone());
    let spec =
        json!({"version":1,"name":"TEST","dbu_nm":1,"cells":[{"name":"TOP","elements":records}]});
    std::fs::write(root.join("spec.json"), spec.to_string()).unwrap();
    success(root, &["create", "spec.json", "mask.gds"]);
    let query = parsed(success(
        root,
        &[
            "query",
            "select",
            "mask.gds",
            "--cell",
            "TOP",
            "--kind",
            "polygon",
            "--window=20,0,30,10",
            "--min-area",
            "100",
        ],
    ));
    assert_eq!(query["report"]["result"]["count"], 1);
    let doctor = parsed(success(root, &["doctor", "mask.gds"]));
    assert_eq!(doctor["report"]["findings"]["duplicate_record"], 1);
    let plan = parsed(success(root, &["repair", "mask.gds", "--deduplicate"]));
    assert_eq!(plan["report"]["records_after"], 8);
    success(root, &["repair", "mask.gds", "clean.gds", "--deduplicate"]);
    let compact = parsed(success(root, &["optimize", "clean.gds", "packed.oas"]));
    assert_eq!(compact["report"]["records_after"], 1);
    let before = std::fs::read(root.join("packed.oas")).unwrap();
    assert!(
        !run(root, &["optimize", "packed.oas", "packed.oas"])
            .status
            .success()
    );
    assert_eq!(std::fs::read(root.join("packed.oas")).unwrap(), before);
    let audit = parsed(success(
        root,
        &["query", "audit", "packed.oas", "--cell", "TOP"],
    ));
    assert_eq!(audit["report"]["result"]["layers"][0]["placed_shapes"], 8);
}

#[test]
fn indexed_clip_reuses_blocks_and_protects_both_files() {
    use layouttk::file_workflows::{ClipIndex, ClipOptions, Window, clip_file};
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let path = root.join("mask.oas");
    let cache = root.join("mask.lti");
    let mut layout = Layout::new("MASK", 1e-9).unwrap();
    layout.add_cell("TOP").unwrap();
    for i in 0..3000 {
        layout
            .add_element(
                "TOP",
                Element::Circle {
                    layer: Layer {
                        number: 1,
                        datatype: 0,
                    },
                    center: Point { x: i * 30, y: 0 },
                    radius: 7,
                },
            )
            .unwrap();
    }
    layouttk::write_compressed_oasis(&layout, &path).unwrap();
    let args = [
        "clip",
        "mask.oas",
        "cut.oas",
        "--top",
        "TOP",
        "--window=-10,-10,10,10",
        "--index",
        "mask.lti",
        "--format",
        "json",
    ];
    for warm in [false, true] {
        let report = parsed(success(root, &args));
        let stats = &report["report"]["index"];
        assert_eq!(stats["reused"], warm);
        assert_eq!(stats["blocks_read"], 1);
        assert!(stats["blocks"].as_u64().unwrap() > 1);
        assert_eq!(report["report"]["windows"][0]["polygons"], 1);
    }
    let index = ClipIndex::open(&path, &cache, Default::default()).unwrap();
    let windows = [Window::new(Point { x: 59990, y: -10 }, Point { x: 60010, y: 10 }).unwrap()];
    let (result, count) = index.clip("TOP", &windows, ClipOptions::default()).unwrap();
    assert_eq!(count, 1);
    assert_eq!(
        result,
        clip_file(&path, "TOP", &windows, ClipOptions::default()).unwrap()
    );
    let original = std::fs::read(root.join("cut.oas")).unwrap();
    let saved = std::fs::read(&cache).unwrap();
    for extra in [["--layer", "1/0"], ["--output-vertex-limit", "2"]] {
        let failed = run(root, &[args.as_slice(), &extra].concat());
        assert!(!failed.status.success());
        assert_eq!(
            serde_json::from_slice::<Value>(&failed.stdout).unwrap()["status"],
            "error"
        );
    }
    layout.add_cell("NEW").unwrap();
    layouttk::write(&layout, &path).unwrap();
    let stale = run(root, &args);
    assert!(!stale.status.success());
    assert!(
        serde_json::from_slice::<Value>(&stale.stdout).unwrap()["report"]["message"]
            .as_str()
            .unwrap()
            .contains("fingerprint")
    );
    assert_eq!(std::fs::read(&cache).unwrap(), saved);
    assert_eq!(std::fs::read(root.join("cut.oas")).unwrap(), original);
    let mut same = args;
    same[2] = "mask.oas";
    assert!(!run(root, &same).status.success());
}

#[test]
fn cli_clips_multilayer_svg_and_expands_gds_only_on_request() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let mut layout = Layout::new("MASK", 1e-9).unwrap();
    let cell = layout.add_cell("TOP").unwrap();
    for n in 1..4 {
        let mut polygon = Element::Polygon {
            layer: Layer {
                number: n,
                datatype: 0,
            },
            points: vec![
                Point { x: 0, y: 0 },
                Point { x: 20, y: 0 },
                Point { x: 20, y: 20 },
                Point { x: 0, y: 20 },
            ],
        };
        polygon
            .set_repetition(Some(layouttk::Repetition::Offsets(vec![Point {
                x: 30,
                y: 0,
            }])))
            .unwrap();
        cell.elements.push(polygon);
    }
    layouttk::write(&layout, root.join("mask.oas.gz")).unwrap();
    let args = [
        "view",
        "svg",
        "mask.oas.gz",
        "clip.svg",
        "--cell",
        "TOP",
        "--layer",
        "2/0",
        "--layer",
        "3/0",
        "--window=10,0,40,10",
        "--transparent",
        "--format",
        "json",
    ];
    let output = success(root, &args);
    let obj: Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(obj["report"]["svg"]["paths"], 4);
    let svg = std::fs::read_to_string(root.join("clip.svg")).unwrap();
    let scan: Value = serde_json::from_slice(
        &success(root, &["view", "scan", "mask.oas.gz", "--format", "json"]).stdout,
    )
    .unwrap();
    assert_eq!(scan["report"]["layers"].as_array().unwrap().len(), 3);
    assert_eq!(scan["report"]["layers"][1]["shapes"], 1);
    let mut read = args.to_vec();
    read[3] = "filtered.svg";
    read.push("--read-layers");
    let filtered: Value = serde_json::from_slice(&success(root, &read).stdout).unwrap();
    assert_eq!(filtered["report"]["svg"], obj["report"]["svg"]);
    assert_eq!(
        std::fs::read_to_string(root.join("filtered.svg")).unwrap(),
        svg
    );
    read[7] = "33/1";
    assert!(!run(root, &read).status.success());
    assert_eq!(
        std::fs::read_to_string(root.join("filtered.svg")).unwrap(),
        svg
    );
    assert!(
        !run(
            root,
            &[
                "view",
                "svg",
                "mask.oas.gz",
                "missing.svg",
                "--cell",
                "TOP",
                "--window=0,0,40,40",
                "--read-layers"
            ]
        )
        .status
        .success()
    );
    assert!(
        !run(
            root,
            &["view", "scan", "mask.oas.gz", "--oas-budget-bytes", "1"]
        )
        .status
        .success()
    );
    assert!(!root.join("missing.svg").exists());
    assert!(svg.contains("viewBox=\"0 0 30 10\""));
    assert!(!svg.contains("layer-1-0") && !svg.contains("background"));
    assert!(svg.contains("layer-2-0") && svg.contains("layer-3-0"));
    assert!(!run(root, &args).status.success());
    assert_eq!(std::fs::read_to_string(root.join("clip.svg")).unwrap(), svg);
    let check = [
        "check",
        "mask.oas.gz",
        "--to",
        "gds",
        "--json",
        "--expand-repetitions",
        "6",
    ];
    assert!(!run(root, &check[..5]).status.success());
    let report: Value = serde_json::from_slice(&success(root, &check).stdout).unwrap();
    assert_eq!(report["expansion"]["emitted_records"], 6);
    let out = root.join("out.gds.gz");
    std::fs::write(&out, b"keep").unwrap();
    assert!(
        !run(
            root,
            &[
                "convert",
                "mask.oas.gz",
                "out.gds.gz",
                "--expand-repetitions",
                "5"
            ]
        )
        .status
        .success()
    );
    assert_eq!(std::fs::read(&out).unwrap(), b"keep");
    let cmd = [
        "convert",
        "mask.oas.gz",
        "out.gds.gz",
        "--expand-repetitions",
        "6",
        "--format",
        "json",
    ];
    let converted: Value = serde_json::from_slice(&success(root, &cmd).stdout).unwrap();
    assert_eq!(report["expansion"], converted["report"]["expansion"]);
    assert_eq!(
        layouttk::read(out, None).unwrap().cells[0].elements.len(),
        6
    );
    assert!(
        !run(
            root,
            &[
                "convert",
                "mask.oas.gz",
                "out.oas",
                "--expand-repetitions",
                "6"
            ]
        )
        .status
        .success()
    );
}

#[test]
fn label_edits_check_the_prior_value_and_fail_without_replacing_files() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let mut mask = Layout::new("DIE", 1e-9).unwrap();
    mask.add_cell("PAD").unwrap().elements.push(Element::Text {
        layer: Layer {
            number: 1,
            datatype: 10,
        },
        text: "IN".into(),
        origin: Point { x: 20, y: 10 },
        text_reference: None,
        style: None,
    });
    layouttk::write(&mask, root.join("pad.oas.gz")).unwrap();
    let spec = json!({"version":1,"operations":[{"op":"replace_label","cell":"PAD","element":0,"expected":"IN","text":"OUT"}]});
    std::fs::write(root.join("change.json"), spec.to_string()).unwrap();
    success(
        root,
        &["edit", "pad.oas.gz", "change.json", "changed.gds.gz"],
    );
    let saved = root.join("changed.gds.gz");
    let copy = layouttk::read(&saved, None).unwrap();
    assert!(matches!(&copy.cells[0].elements[0],Element::Text{text,..} if text=="OUT"));
    let prev = std::fs::read(&saved).unwrap();
    let failed = run(
        root,
        &["edit", "changed.gds.gz", "change.json", "changed.gds.gz"],
    );
    assert!(!failed.status.success());
    assert!(String::from_utf8_lossy(&failed.stderr).contains("label mismatch"));
    assert_eq!(std::fs::read(&saved).unwrap(), prev);
}

#[test]
fn klayout_profile_drives_svg_visibility_and_explicit_layers_override_it() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    std::fs::write(
        root.join("example.json"),
        include_bytes!("../.agents/skills/layouttk/assets/sample.json"),
    )
    .unwrap();
    success(root, &["create", "example.json", "layout.oas.gz"]);
    std::fs::write(
        root.join("input.lyp"),
        r##"<layer-properties><properties>
        <source>67/20@1</source><fill-color>#1555bf</fill-color><name>A &amp; B</name>
        </properties></layer-properties>"##,
    )
    .unwrap();
    let args = [
        "view",
        "layers",
        "layout.oas.gz",
        "visible.lyp",
        "--lyp",
        "input.lyp",
        "--layer",
        "67/20",
        "--format",
        "json",
    ];
    let report: Value = serde_json::from_slice(&success(root, &args).stdout).unwrap();
    assert_eq!(report["report"]["layer_view"]["matched"], 1);
    assert!(!run(root, &args).status.success());
    let args = [
        "view",
        "svg",
        "layout.oas.gz",
        "clip.svg",
        "--cell",
        "TOP",
        "--lyp",
        "visible.lyp",
        "--window=195,70,350,160",
    ];
    success(root, &args);
    let data = std::fs::read_to_string(root.join("clip.svg")).unwrap();
    assert!(data.contains("#1555BF") && data.contains("A &amp; B"));
    assert!(!data.contains("layer-20-0") && !data.contains("layer-67-21"));
    let mut override_args = args.to_vec();
    override_args[3] = "override.svg";
    override_args.extend(["--layer", "67/21"]);
    success(root, &override_args);
    let explicit = std::fs::read_to_string(root.join("override.svg")).unwrap();
    assert!(explicit.contains(">IN</text>") && !explicit.contains("layer-67-20"));
}
#[test]
fn query_source_polygon_and_apply_guarded_edits_to_gds_and_oasis() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let mut mask = Layout::new("MASK", 1e-9).unwrap();
    mask.add_cell("TOP").unwrap();
    layouttk::write(&mask, root.join("mask.gds")).unwrap();
    let write_request = |change| {
        let spec = json!({"version":1,"operations":[{"op":"edit_polygon","change":change}]});
        std::fs::write(root.join("op.json"), spec.to_string()).unwrap();
    };
    let inspect = |file: &str| {
        parsed(success(
            root,
            &["query", "polygon", file, "--cell", "TOP", "--element", "0"],
        ))["report"]["result"]
            .clone()
    };
    write_request(
        json!({"action":"add","cell":"TOP","layer":[7,0],"points":[[-7,1],[10,1],[2,16]]}),
    );
    success(root, &["edit", "mask.gds", "op.json", "drawn.oas.gz"]);
    let info = inspect("drawn.oas.gz");
    assert_eq!(info["points"].as_array().unwrap().len(), 3);
    assert_eq!(info["layer"], json!([7, 0]));
    assert_eq!(info["referenced"], false);
    write_request(json!({"action":"replace","cell":"TOP","element":0,
        "layer":info["layer"],"expected":info["points"],"points":[[-7,1],[10,1],[2,18]]}));
    success(root, &["edit", "drawn.oas.gz", "op.json", "edited.gds"]);
    let new = inspect("edited.gds");
    assert!(new["points"].as_array().unwrap().contains(&json!([2, 18])));
    let before = std::fs::read(root.join("edited.gds")).unwrap();
    let err = run(root, &["edit", "edited.gds", "op.json", "edited.gds"]);
    assert!(!err.status.success());
    assert!(String::from_utf8_lossy(&err.stderr).contains("stale polygon"));
    assert_eq!(std::fs::read(root.join("edited.gds")).unwrap(), before);
    write_request(json!({"action":"delete","cell":"TOP","element":0,
        "layer":new["layer"],"expected":new["points"]}));
    success(root, &["edit", "edited.gds", "op.json", "empty.oas"]);
    let empty = layouttk::read(root.join("empty.oas"), None).unwrap();
    assert!(empty.cells[0].elements.is_empty());
}
#[test]
fn gds_text_anchors_are_opt_in_bounded_and_reported_for_oasis_only() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let path =
        Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/public_layouts/sky130-inv.gds");
    let source = std::fs::read(&path).unwrap();
    std::fs::write(root.join("sky.gds"), &source).unwrap();
    let strict = run(root, &["check", "sky.gds", "--to", "oas", "--json"]);
    assert!(!strict.status.success());
    let plan = parsed(success(
        root,
        &[
            "check",
            "sky.gds",
            "--to",
            "oas",
            "--oas-text-anchors",
            "--format",
            "json",
        ],
    ));
    let report = &plan["report"];
    assert_eq!(report["can_write"], true);
    assert_eq!(report["text_changes"]["changed_labels"], 8);
    assert_eq!(report["text_changes"]["presentations"], 7);
    let out = parsed(success(
        root,
        &[
            "convert",
            "sky.gds",
            "copy.oas.gz",
            "--oas-text-anchors",
            "--format",
            "json",
        ],
    ));
    assert_eq!(out["report"]["text_changes"], report["text_changes"]);
    let before = std::fs::read(root.join("copy.oas.gz")).unwrap();
    assert!(
        !run(root, &["convert", "sky.gds", "copy.oas.gz"])
            .status
            .success()
    );
    assert_eq!(std::fs::read(root.join("copy.oas.gz")).unwrap(), before);
    assert!(
        !run(
            root,
            &["convert", "sky.gds", "out.gds", "--oas-text-anchors"]
        )
        .status
        .success()
    );
    assert!(!root.join("out.gds").exists());
    std::fs::write(root.join("source.oas"), &source).unwrap();
    assert!(
        !run(
            root,
            &["convert", "source.oas", "source.oas", "--oas-text-anchors"]
        )
        .status
        .success()
    );
    assert_eq!(std::fs::read(root.join("source.oas")).unwrap(), source);
}
#[test]
fn locate_report_markers_before_exporting_a_review_window() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let mut db = Layout::new("SAMPLE", 1e-9).unwrap();
    db.add_cell("TOP").unwrap();
    layouttk::write(&db, root.join("sample.oas")).unwrap();
    std::fs::write(root.join("check.lyrdb"),"<report-database><top-cell>TOP</top-cell><items><item><cell>TOP</cell><values><value>box: (1,2;3,4)</value></values></item></items></report-database>").unwrap();
    let args = ["query", "markers", "sample.oas", "--lyrdb", "check.lyrdb"];
    let row = parsed(success(root, &args))["report"]["result"].clone();
    assert_eq!(row["located"], 1);
    assert_eq!(
        row["locations"][0]["bounds"],
        json!([1000, 2000, 3000, 4000])
    );
    for limit in ["0", "513"] {
        let mut command = args.to_vec();
        command.extend(["--limit", limit]);
        assert!(!run(root, &command).status.success());
    }
}

#[test]
fn edit_one_mzi_splitter_guards_the_entire_occurrence() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    std::fs::copy(
        "tests/fixtures/public_layouts/openebl-mzi.oas",
        root.join("chip.oas"),
    )
    .unwrap();
    let top = "EBeam_LukasChrostowski_MZI";
    let device = "ebeam_y_1550";
    let hits = parsed(success(
        root,
        &[
            "query",
            "select",
            "chip.oas",
            "--cell",
            top,
            "--kind",
            "polygon",
            "--source",
            device,
            "--window=80000,128500,94800,135500",
            "--layer",
            "68/0",
        ],
    ));
    let path = &hits["report"]["result"]["records"][0]["path"];
    assert_eq!(path, &json!([[top, 4, 1], [device, 5, 0]]));
    let info = parsed(success(
        root,
        &[
            "query",
            "polygon",
            "chip.oas",
            "--cell",
            device,
            "--element",
            "5",
        ],
    ));
    let before = &info["report"]["result"]["points"];
    let mut after = before.clone();
    after[2][1] = 3600.into();
    let spec = json!({"version":1,"operations":[{"op":"edit_polygon_at","occurrence":path,
        "change":{"action":"replace","cell":device,"layer":[68,0],"element":5,
            "expected":before,"points":after}}]});
    let op = root.join("edit.json");
    std::fs::write(&op, spec.to_string()).unwrap();
    let args = ["edit", "chip.oas", "edit.json", "out.oas"];
    success(root, &args);
    let saved = std::fs::read(root.join("out.oas")).unwrap();
    let db = layouttk::read(root.join("out.oas"), None).unwrap();
    assert_eq!(json!(db.polygon_info(device, 5).unwrap().points), *before);
    assert_eq!(
        json!(db.polygon_info("ebeam_y_1550_U1", 5).unwrap().points),
        after
    );
    for broken in [
        json!([[device, 5, 0]]),
        json!([[top, 4, 2], [device, 5, 0]]),
        json!([[top, 4, 1], [device, 5, 1]]),
        json!([[top, 4, true], [device, 5, 0]]),
    ] {
        let mut bad = spec.clone();
        bad["operations"][0]["occurrence"] = broken;
        std::fs::write(&op, bad.to_string()).unwrap();
        assert!(!run(root, &args).status.success());
        assert_eq!(std::fs::read(root.join("out.oas")).unwrap(), saved);
    }
}

#[test]
fn offline_skill_is_bundled_and_never_replaces_existing_files() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let cmd = ["skill", "practice.zip", "--format", "json"];
    let response = parsed(success(root, &cmd));
    assert_eq!(response["status"], "ok");
    assert_eq!(
        std::fs::read(root.join("practice.zip")).unwrap(),
        layouttk::skill::archive()
    );
    std::fs::write(root.join("practice.zip"), b"original").unwrap();
    assert!(!run(root, &cmd).status.success());
    assert_eq!(
        std::fs::read(root.join("practice.zip")).unwrap(),
        b"original"
    );
    assert!(!run(root, &["skill", "layout.gds"]).status.success());
    assert!(!root.join("layout.gds").exists());
}

#[test]
fn generate_previews_pins_and_replays_designs_without_replacement() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let prompt = "在 7/0 层生成 3 列 2 行的矩形阵列，尺寸 80×40 nm，周期 200×120 nm";
    let info = parsed(success(root, &["describe", "--json", "generate"]));
    assert_eq!(info["report"]["cli"]["stdin"]["format"], "json");
    assert_eq!(
        info["report"]["cli"]["limits"],
        json!(layouttk::generation::limits())
    );
    let plan = parsed(success(root, &["generate", "--prompt", prompt]));
    let report = &plan["report"];
    assert_eq!(report["bounds"], json!([[0, 0], [480, 160]]));
    assert_eq!(root.read_dir().unwrap().count(), 0);
    let spec = &report["resolved_spec"];
    let digest = report["input_sha256"].as_str().unwrap();
    let args = [
        "generate",
        "-",
        "-o",
        "pads.oas",
        "--input-sha256",
        digest,
        "--format",
        "json",
    ];
    let saved = parsed(json_stdin(root, &args, spec));
    assert_eq!(saved["report"]["file"], "pads.oas");
    assert_eq!(saved["report"]["sha256"], report["sha256"]);
    let before = std::fs::read(root.join("pads.oas")).unwrap();
    for output in [
        json_stdin(root, &args, spec),
        run(
            root,
            &[
                "generate",
                "--prompt",
                prompt,
                "--input-sha256",
                "stale",
                "-o",
                "other.oas",
            ],
        ),
        run(
            root,
            &[
                "generate",
                "--prompt",
                prompt,
                "--limit",
                "5",
                "-o",
                "other.oas",
            ],
        ),
        run(
            root,
            &["generate", "--prompt", "missing units", "-o", "other.oas"],
        ),
        run(root, &["generate", "--prompt", prompt, "-o", "other.gds"]),
    ] {
        assert!(!output.status.success());
        assert_eq!(
            serde_json::from_slice::<Value>(&output.stdout).unwrap()["status"],
            "error"
        );
    }
    assert_eq!(std::fs::read(root.join("pads.oas")).unwrap(), before);
    assert_eq!(root.read_dir().unwrap().count(), 1);
    let job = json!({"id":"array","args":["generate","-","-o","copy.oas"],"input":spec});
    let replay = parsed(json_stdin(root, &["batch"], &job));
    assert_eq!(replay["report"]["input_sha256"], digest);
    assert_eq!(std::fs::read(root.join("copy.oas")).unwrap(), before);
}

#[test]
fn generate_and_existing_mask_commands_share_pixel_geometry() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let pixels = json!([
        [true, true, false],
        [true, true, false],
        [false, true, true]
    ]);
    let mask = json!({"pixels":pixels,"pixel_size":5,"dbu_nm":1});
    parsed(json_stdin(
        root,
        &[
            "raster", "add-mask", "-", "ref.oas", "--cell", "TOP", "--layer", "2/1", "--format",
            "json",
        ],
        &mask,
    ));
    success(
        root,
        &[
            "raster",
            "png",
            "ref.oas",
            "input.png",
            "--cell",
            "TOP",
            "--layer",
            "2/1",
            "--window=0,0,15,15",
            "--pixel-size",
            "5",
        ],
    );
    let prompt = "在 2/1 层生成图片，像素 5 nm，灰度阈值 128，保留亮部";
    let generated = parsed(success(
        root,
        &[
            "generate",
            "--image",
            "input.png",
            "--prompt",
            prompt,
            "--output",
            "result.oas",
        ],
    ));
    assert_eq!(generated["report"]["image"]["rectangles"], 2);
    let comparison = parsed(success(
        root,
        &[
            "raster",
            "to-mask",
            "result.oas",
            "--cell",
            "TOP",
            "--layer",
            "2/1",
            "--window=0,0,15,15",
            "--pixel-size",
            "5",
        ],
    ));
    assert_eq!(comparison["report"]["pixels"], pixels);
    std::fs::write(
        root.join("spec.json"),
        include_bytes!("../.agents/skills/layouttk/assets/pattern-array.json"),
    )
    .unwrap();
    let from_file = parsed(success(
        root,
        &["generate", "spec.json", "-o", "layers.oas"],
    ));
    assert_eq!(
        from_file["report"]["audit"]["layers"][1]["placed_shapes"],
        6
    );
}
