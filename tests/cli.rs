#![cfg(feature = "cli")]

use std::path::Path;
use std::process::{Command, Output};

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
