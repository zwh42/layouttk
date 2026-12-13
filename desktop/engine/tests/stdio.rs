//! Exercise the same long-lived, line-oriented process used by native clients.
use layouttk::{
    Array, Element, Interval, Layer, LayerName, Layout, PathEnds, Point, Repetition, Transform,
};
use serde_json::{Value, json};
use std::io::{BufRead, BufReader, Write};
use std::path::Path;
use std::process::{Child, ChildStdout, Command, Stdio};

struct Engine {
    child: Child,
    output: BufReader<ChildStdout>,
}

impl Engine {
    fn start() -> Self {
        let mut child = Command::new(env!("CARGO_BIN_EXE_layouttk-engine"))
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let output = BufReader::new(child.stdout.take().unwrap());
        Self { child, output }
    }

    fn exchange(&mut self, line: &str) -> Value {
        writeln!(self.child.stdin.as_mut().unwrap(), "{line}").unwrap();
        let mut response = String::new();
        self.output.read_line(&mut response).unwrap();
        assert!(response.ends_with('\n'), "{response:?}");
        serde_json::from_str(&response).unwrap()
    }

    fn report(&mut self, request: Value) -> Value {
        let reply = self.exchange(&request.to_string());
        assert_eq!(reply["id"], request["id"], "{reply}");
        assert_eq!(reply["ok"], true, "{reply}");
        assert!(reply["report"].is_object(), "{reply}");
        reply["report"].clone()
    }

    fn failure(&mut self, request: Value, code: &str) {
        let reply = self.exchange(&request.to_string());
        assert_eq!(reply["id"], request["id"], "{reply}");
        assert_eq!(reply["ok"], false, "{reply}");
        assert_eq!(reply["code"], code, "{reply}");
        assert!(reply["error"].is_string(), "{reply}");
    }
}

impl Drop for Engine {
    fn drop(&mut self) {
        drop(self.child.stdin.take());
        if std::thread::panicking() {
            let _ = self.child.kill();
            let _ = self.child.wait();
        } else {
            assert!(self.child.wait().unwrap().success());
        }
    }
}

fn write_mask(path: &Path, label: &str, shift: i64) {
    let mut chip = Layout::new("REVIEW", 1e-9).unwrap();
    chip.add_cell("TOP").unwrap();
    let leaf = chip.add_cell("PAD").unwrap();
    leaf.elements.push(Element::Polygon {
        layer: Layer {
            number: 1,
            datatype: 0,
        },
        points: [(0, 0), (100, 0), (100, 40), (0, 40)]
            .map(|(x, y)| Point { x: x + shift, y })
            .to_vec(),
    });
    leaf.elements.push(Element::Text {
        layer: Layer {
            number: 1,
            datatype: 10,
        },
        origin: Point { x: 20, y: 10 },
        text: label.into(),
        text_reference: None,
        style: None,
    });
    chip.add_element(
        "TOP",
        Element::Reference {
            cell: "PAD".into(),
            origin: Point { x: 300, y: -100 },
            transform: Transform::default(),
            array: None,
        },
    )
    .unwrap();
    layouttk::write(&chip, path).unwrap();
}

#[test]
fn rejects_bad_requests_then_opens_and_checks_photonic_layout() {
    let mut engine = Engine::start();
    let file = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/public_layouts/openebl-mzi.oas")
        .canonicalize()
        .unwrap();
    let open = json!({"id":9,"op":"open","path":file});
    // A syntactically valid request must still be rejected if its line is too large.
    let too_long = format!("{open}{}", " ".repeat(1024 * 1024));
    for input in ["{", &too_long] {
        let reply = engine.exchange(input);
        assert_eq!(reply["ok"], false, "{reply}");
        assert!(reply["error"].is_string());
    }
    let reply = engine.exchange(&json!({"id":7, "op":"光".repeat(8192)}).to_string());
    assert_eq!(reply["id"], 7);
    assert_eq!(reply["code"], "invalid_request");
    assert!(reply["error"].as_str().unwrap().len() <= 8192);
    let reply = engine
        .exchange(r#"{"id":8,"op":"frame","cell":"TOP","window":[0,0,100,100],"dbu_per_pixel":1}"#);
    assert_eq!(reply["id"], 8);
    assert_eq!(reply["ok"], false);
    let report = engine.report(open);
    assert_eq!(report["top_cells"], json!(["EBeam_LukasChrostowski_MZI"]));
    let preflight = engine.report(json!({"id":10,"op":"check","to":"gds"}));
    assert_eq!(preflight["can_write"], false);
    let issues = preflight["diagnostics"].as_array().unwrap();
    assert_eq!(issues.len(), 29);
    assert!(
        issues
            .iter()
            .any(|row| row["field"] == "repetition.offsets")
    );
    let native = engine.report(json!({"id":11,"op":"check","to":"oas"}));
    assert_eq!(native["can_write"], true);
    let scan = engine.report(json!({"id":12,"op":"doctor"}));
    assert!(scan["records_before"].as_u64().unwrap() > 0);
    for (id, op) in [(13, "repair"), (14, "optimize")] {
        let preview = engine.report(json!({"id":id,"op":op}));
        assert_eq!(preview["records_before"], scan["records_before"]);
    }
    assert_eq!(engine.report(json!({"id":15,"op":"doctor"})), scan);
}

#[test]
fn failed_open_preserves_scene_and_filters_include_text_layers() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().canonicalize().unwrap().join("测试 mask.gds");
    write_mask(&path, "IN", 0);
    let mut engine = Engine::start();
    let info = engine.report(json!({"id":1,"op":"open","path":path}));
    assert_eq!(info["top_cells"], json!(["TOP"]));
    let top = info["cells"]
        .as_array()
        .unwrap()
        .iter()
        .find(|row| row["name"] == "TOP")
        .unwrap();
    assert_eq!(top["dependencies"], json!(["PAD"]));
    assert_eq!(info["layers"].as_array().unwrap().len(), 2);

    std::fs::write(&path, b"invalid layout").unwrap();
    let failed = engine.exchange(&json!({"id":2,"op":"open","path":path}).to_string());
    assert_eq!(failed["id"], 2);
    assert_eq!(failed["ok"], false);
    let mut frame =
        json!({"id":3,"op":"frame","cell":"TOP","window":[250,-150,450,0],"dbu_per_pixel":0.25});
    let all = engine.report(frame.clone());
    assert_eq!(all["truncated"], false);
    assert_eq!(all["items"].as_array().unwrap().len(), 2);
    frame["id"] = json!(4);
    frame["layers"] = json!([[1, 10]]);
    let labels = engine.report(frame.clone());
    assert_eq!(labels["items"].as_array().unwrap().len(), 1);
    let text = &labels["items"][0];
    assert_eq!(text["kind"], "text");
    assert_eq!(text["cell"], "PAD");
    assert_eq!(text["text"], "IN");
    assert_eq!(text["points"], json!([[320, -90]]));
    frame["id"] = json!(5);
    frame["layers"] = json!([]);
    assert_eq!(engine.report(frame)["items"], json!([]));
}

#[test]
fn compares_against_open_snapshot_even_when_input_path_is_replaced() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().canonicalize().unwrap().join("review.gds");
    write_mask(&path, "IN", 0);
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":path}));
    let compare = |id| json!({"id":id,"op":"compare","path":path,"cell":"TOP"});
    let same = engine.report(compare(2));
    assert_eq!(same["geometry_equal"], true);
    assert_eq!(same["stored_equal"], true);
    write_mask(&path, "OUT", 0);
    let text = engine.report(compare(3));
    assert_eq!(text["geometry_equal"], true);
    assert_eq!(text["stored_equal"], false);
    assert_eq!(text["cell_differences"][0]["cell"], "PAD");
    assert_eq!(text["cell_differences"][0]["texts"], true);
    assert_eq!(text["locations"][0]["cell"], "PAD");
    assert_eq!(text["locations"][0]["bounds"], json!([19, 9, 21, 11]));
    write_mask(&path, "IN", 1);
    let moved = engine.report(compare(4));
    assert_eq!(moved["geometry_equal"], false);
    assert_eq!(moved["stored_equal"], false);
    assert_eq!(
        moved["layer_differences"][0]["layer"],
        json!({"number":1,"datatype":0})
    );
    assert!(
        moved["locations"]
            .as_array()
            .unwrap()
            .iter()
            .any(|location| {
                location["cell"] == "TOP"
                    && location["bounds"]
                        .as_array()
                        .is_some_and(|coords| coords.len() == 4)
            })
    );
}

#[test]
fn names_follow_layer_kind_and_unused_definitions_do_not_affect_selected_comparison() {
    let dir = tempfile::tempdir().unwrap();
    let folder = dir.path().canonicalize().unwrap();
    let path = folder.join("two roots.oas");
    write_mask(&path, "IN", 0);
    let mut layout = layouttk::read(&path, None).unwrap();
    layout.add_cell("EMPTY").unwrap();
    for (text, name) in [(true, "Pins"), (false, "Core")] {
        layout.layer_names.push(LayerName {
            text,
            name: name.into(),
            layers: Interval::Range(1, 5),
            datatypes: Interval::All,
            properties: vec![],
        });
    }
    layouttk::write(&layout, &path).unwrap();
    let mut engine = Engine::start();
    let info = engine.report(json!({"id":1,"op":"open","path":path}));
    assert_eq!(info["top_cells"], json!(["EMPTY", "TOP"]));
    assert_eq!(info["layers"][0]["name"], "Core");
    assert_eq!(info["layers"][1]["name"], "Pins");
    let rows = info["cells"].as_array().unwrap();
    assert!(
        rows.iter()
            .any(|c| c["name"] == "EMPTY" && c["bounds"].is_null())
    );
    let selected = folder.join("selected.oas");
    layouttk::write(&layout.subtree("TOP").unwrap(), &selected).unwrap();
    let report = engine.report(json!({"id":2,"op":"compare","path":selected,"cell":"TOP"}));
    assert_eq!(report["geometry_equal"], true);
    assert_eq!(report["stored_equal"], true);
    let fallback = engine.report(json!({"id":3,"op":"compare","path":selected,"cell":"EMPTY"}));
    assert_eq!(fallback["left_top"], "EMPTY");
    assert_eq!(fallback["right_top"], "TOP");
    assert_eq!(fallback["geometry_equal"], false);
    layout
        .cells
        .iter_mut()
        .find(|c| c.name == "EMPTY")
        .unwrap()
        .name = "OTHER".into();
    layouttk::write(&layout, &path).unwrap();
    engine.failure(
        json!({"id":4,"op":"compare","path":path,"cell":"EMPTY"}),
        "ambiguous_top",
    );
    layout.dbu_meters *= 2.;
    layouttk::write(&layout, &path).unwrap();
    engine.failure(
        json!({"id":5,"op":"compare","path":path,"cell":"TOP"}),
        "invalid_layout",
    );
}

#[test]
fn invalid_operations_and_file_errors_are_recoverable() {
    let dir = tempfile::tempdir().unwrap();
    let folder = dir.path().canonicalize().unwrap();
    let mut engine = Engine::start();
    engine.failure(
        json!({"id":1,"op":"open","path":"relative.gds"}),
        "invalid_request",
    );
    engine.failure(json!({"id":2,"op":"open","path":folder}), "not_file");
    engine.failure(
        json!({"id":3,"op":"check","to":"oas","unexpected":42}),
        "invalid_request",
    );
    engine.failure(
        json!({"id":4,"op":"frame","cell":"TOP","window":[1,2]}),
        "invalid_request",
    );
    engine.failure(
        json!({"id":5,"op":"open","path":folder.join("missing")}),
        "io",
    );
    let path = folder.join("mask.oas");
    write_mask(&path, "IN", 0);
    engine.report(json!({"id":6,"op":"open","path":path}));
    engine.failure(json!({"id":7,"op":"check","to":"error"}), "invalid_request");
    engine.failure(
        json!({"id":8,"op":"frame","cell":"TOP","window":[0,0,0,1],"dbu_per_pixel":1}),
        "invalid_layout",
    );
    engine.failure(
        json!({"id":9,"op":"frame","cell":"TOP","window":[0,0,1,1],"dbu_per_pixel":0}),
        "invalid_layout",
    );
    assert_eq!(
        engine.report(json!({"id":10,"op":"check","to":"oas"}))["can_write"],
        true
    );
}

fn array(columns: u32) -> Repetition {
    Repetition::Regular(Array {
        columns,
        rows: 1,
        column_step: Point { x: 10_000, y: 0 },
        row_step: Point::default(),
    })
}

#[test]
fn compare_checks_both_vertex_budgets_before_expanding_nested_arrays() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().canonicalize().unwrap().join("array.oas");
    let mut mask = Layout::new("BUDGET", 1e-9).unwrap();
    mask.add_cell("TOP").unwrap();
    let leaf = mask.add_cell("LEAF").unwrap();
    let points = (0..2500)
        .map(|x| Point { x, y: x % 2 })
        .chain((0..2500).rev().map(|x| Point { x, y: 10 + x % 2 }))
        .collect();
    leaf.elements.push(Element::Repeated {
        element: Box::new(Element::Polygon {
            layer: Layer {
                number: 1,
                datatype: 0,
            },
            points,
        }),
        array: array(20),
    });
    layouttk::write(&mask, &path).unwrap();
    let mut engine = Engine::start();
    let open = json!({"id":1,"op":"open","path":path});
    let compare = json!({"id":2,"op":"compare","path":path,"cell":"TOP"});
    engine.report(open.clone());
    // 15 * 20 * 5,000 = 1,500,000 vertices despite only 300 placed shapes.
    mask.add_element(
        "TOP",
        Element::Reference {
            cell: "LEAF".into(),
            origin: Point::default(),
            transform: Transform::default(),
            array: Some(array(15)),
        },
    )
    .unwrap();
    layouttk::write(&mask, &path).unwrap();
    let limit = |engine: &mut Engine| {
        let reply = engine.exchange(&compare.to_string());
        assert_eq!(reply["ok"], false, "{reply}");
        assert!(
            reply["error"]
                .as_str()
                .unwrap()
                .contains("vertex limit 1000000"),
            "{reply}"
        );
    };
    limit(&mut engine); // oversized reference
    engine.report(open);
    // Equality of identical stored trees requires no geometry expansion.
    assert_eq!(engine.report(compare.clone())["stored_equal"], true);
    mask.cells[0].elements.clear();
    layouttk::write(&mask, &path).unwrap();
    limit(&mut engine); // oversized current document
    assert_eq!(
        engine.report(json!({"id":3,"op":"check","to":"oas"}))["can_write"],
        true
    );
}

#[test]
fn compare_limits_magnified_circles_and_round_path_caps() {
    use layouttk::file_workflows::{VerificationOptions, verify_layouts};
    let mut empty = Layout::new("EMPTY", 1e-9).unwrap();
    empty.add_cell("TOP").unwrap();
    let layer = Layer {
        number: 1,
        datatype: 0,
    };
    for shape in [
        Element::Circle {
            layer,
            center: Point::default(),
            radius: 100,
        },
        Element::ExtendedPath {
            layer,
            width: 100,
            absolute_width: false,
            ends: PathEnds::Round,
            points: vec![Point::default(), Point { x: 500, y: 0 }],
        },
    ] {
        let mut layout = empty.clone();
        layout.add_cell("LEAF").unwrap().elements.push(shape);
        layout
            .add_element(
                "TOP",
                Element::Reference {
                    cell: "LEAF".into(),
                    origin: Point::default(),
                    transform: Transform {
                        magnification: 1000.,
                        ..Default::default()
                    },
                    array: Some(Repetition::Offsets(vec![Point { x: 1_000_000, y: 0 }])),
                },
            )
            .unwrap();
        // Deliberately small expansion limit. The vertex check must run first.
        let options = VerificationOptions {
            limit: 1,
            tolerance: 0.25,
            vertex_limit: Some(1000),
        };
        let error = verify_layouts(&layout, &empty, "TOP", "TOP", options, |_, _| panic!())
            .err()
            .unwrap();
        assert!(error.to_string().contains("vertex limit"), "{error}");
    }
}
