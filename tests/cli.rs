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
