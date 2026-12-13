//! Exercise the same long-lived, line-oriented process used by native clients.
use layouttk::{
    Array, Element, Interval, Layer, LayerName, Layout, PathEnds, Point, Property, Repetition,
    Transform,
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

    fn rejected(&mut self, request: Value) -> Value {
        let reply = self.exchange(&request.to_string());
        assert_eq!(reply["id"], request["id"], "{reply}");
        assert_eq!(reply["ok"], false, "{reply}");
        assert!(reply["code"].is_string(), "{reply}");
        assert!(reply["error"].is_string(), "{reply}");
        reply
    }

    fn failure(&mut self, request: Value, code: &str) {
        let reply = self.rejected(request);
        assert_eq!(reply["code"], code, "{reply}");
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
    layouttk::write(&mask(label, shift), path).unwrap();
}

fn mask(label: &str, shift: i64) -> Layout {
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
    chip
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

fn history(report: &Value, dirty: bool, undo: bool, redo: bool) {
    assert_eq!(report["revision"].as_u64().unwrap() != 0, dirty, "{report}");
    assert_eq!(report["dirty"], dirty, "{report}");
    assert_eq!(report["can_undo"], undo, "{report}");
    assert_eq!(report["can_redo"], redo, "{report}");
}

#[test]
fn edits_target_one_instance_or_a_shared_definition_and_save_both_formats() {
    let dir = tempfile::tempdir().unwrap();
    let folder = dir.path().canonicalize().unwrap();
    let path = folder.join("source.gds");
    let mut chip = mask("IN", 0);
    chip.cells[1].elements[1].set_properties(vec![Property::gds(7, b"PIN")]);
    let die = chip.add_cell("DIE").unwrap();
    for x in [0, 200] {
        die.elements.push(Element::Reference {
            cell: "TOP".into(),
            origin: Point { x, y: 0 },
            transform: Transform::default(),
            array: None,
        });
    }
    die.elements[1].set_properties(vec![Property::gds(8, b"KEEP")]);
    layouttk::write(&chip, &path).unwrap();
    let original = std::fs::read(&path).unwrap();
    let mut engine = Engine::start();
    let initial = engine.report(json!({"id":1,"op":"open","path":path}));
    history(&initial, false, false, false);

    // Both instances lead to PAD#1 via TOP#0. Only DIE#1 should move.
    let labels = |id, cell| {
        json!({
            "id":id, "op":"frame", "cell":cell, "window":[-100,-200,800,100],
            "layers":[[1,10]], "dbu_per_pixel":0.25
        })
    };
    let local = engine.report(labels(2, "PAD"));
    assert_eq!(
        local["items"][0].get("instance_element"),
        Some(&Value::Null)
    );
    let moved = engine.report(json!({"id":3,"op":"move","cell":"DIE","element":1,"dx":37,"dy":-5}));
    history(&moved, true, true, false);
    assert_ne!(initial["cells"], moved["cells"]);
    let changed =
        engine.report(json!({"id":4,"op":"set_text","cell":"PAD","element":1,"text":"OUT"}));
    history(&changed, true, true, false);
    let edited = engine.report(labels(5, "DIE"));
    let placed = edited["items"].as_array().unwrap();
    assert_eq!(placed.len(), 2);
    for (i, point) in [[320, -90], [557, -95]].into_iter().enumerate() {
        let item = placed.iter().find(|p| p["instance_element"] == i).unwrap();
        assert_eq!(item["points"], json!([point]));
        assert_eq!(item["cell"], "PAD");
        assert_eq!(item["element"], 1);
        assert_eq!(item["text"], "OUT");
    }

    let compare = |id, file: &Path| json!({"id":id,"op":"compare","path":file,"cell":"DIE"});
    assert_eq!(engine.report(compare(6, &path))["geometry_equal"], false);
    for (id, name) in [(7, "副本.gds"), (9, "copy.oas")] {
        let copy = folder.join(name);
        let saved = engine.report(json!({"id":id,"op":"save_as","path":copy}));
        assert_eq!(saved, changed);
        let restored = layouttk::read(&copy, None).unwrap();
        let elements = |name| {
            &restored
                .cells
                .iter()
                .find(|c| c.name == name)
                .unwrap()
                .elements
        };
        assert_eq!(elements("PAD")[1].properties(), &[Property::gds(7, b"PIN")]);
        assert_eq!(
            elements("DIE")[1].properties(),
            &[Property::gds(8, b"KEEP")]
        );
        let same = engine.report(compare(id + 1, &copy));
        assert_eq!(same["stored_equal"], true, "{same}");
        assert_eq!(same["geometry_equal"], true, "{same}");
    }
    assert_eq!(std::fs::read(&path).unwrap(), original);

    history(
        &engine.report(json!({"id":11,"op":"undo"})),
        true,
        true,
        true,
    );
    let undone = engine.report(json!({"id":12,"op":"undo"}));
    history(&undone, false, false, true);
    assert_eq!(undone["cells"], initial["cells"]);
    let same = engine.report(compare(13, &path));
    assert_eq!(same["stored_equal"], true);
    assert_eq!(same["geometry_equal"], true);
    engine.failure(json!({"id":14,"op":"undo"}), "history_empty");
    let redone = engine.report(json!({"id":15,"op":"redo"}));
    history(&redone, true, true, true);
    assert_eq!(redone["revision"], moved["revision"]);
    assert_eq!(engine.report(json!({"id":16,"op":"redo"})), changed);
    assert_eq!(engine.report(labels(17, "DIE")), edited);
    let reverted = engine.report(json!({"id":18,"op":"undo"}));
    // No-op edits must not discard the redo branch or allocate revisions.
    for noop in [
        json!({"id":19,"op":"set_text","cell":"PAD","element":1,"text":"IN"}),
        json!({"id":20,"op":"move","cell":"DIE","element":1,"dx":0,"dy":0}),
    ] {
        assert_eq!(engine.report(noop), reverted);
    }
    let branch =
        engine.report(json!({"id":21,"op":"set_text","cell":"PAD","element":1,"text":"PIN2"}));
    history(&branch, true, true, false);
    assert_ne!(branch["revision"], changed["revision"]);
    engine.failure(json!({"id":22,"op":"redo"}), "history_empty");
    assert_eq!(
        engine.report(json!({"id":23,"op":"open","path":path})),
        initial
    );
}

#[test]
fn failed_edits_and_saves_preserve_files_edits_and_redo() {
    let dir = tempfile::tempdir().unwrap();
    let folder = dir.path().canonicalize().unwrap();
    let path = folder.join("source.oas");
    let mut chip = mask("IN", 0);
    chip.cells[0].elements[0]
        .set_repetition(Some(array(2)))
        .unwrap();
    chip.cells[1].elements[1]
        .set_repetition(Some(array(3)))
        .unwrap();
    chip.cells[1].elements[1].set_properties(vec![Property::gds(3, b"PORT")]);
    layouttk::write(&chip, &path).unwrap();
    let original = std::fs::read(&path).unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":path}));
    let rename = |id, text| json!({"id":id,"op":"set_text","cell":"PAD","element":1,"text":text});
    engine.report(rename(2, "BUS"));
    engine.report(rename(3, "DATA"));
    history(
        &engine.report(json!({"id":4,"op":"undo"})),
        true,
        true,
        true,
    );
    for bad in [
        json!({"id":5,"op":"move","cell":"TOP","element":0,"dx":1,"dy":0}),
        json!({"id":6,"op":"move","cell":"PAD","element":1,"dx":1,"dy":0}),
        json!({"id":7,"op":"set_text","cell":"PAD","element":0,"text":"NO"}),
        json!({"id":8,"op":"set_text","cell":"PAD","element":2,"text":"NO"}),
        json!({"id":9,"op":"move","cell":"ABSENT","element":0,"dx":1,"dy":0}),
        json!({"id":10,"op":"open","path":folder.join("missing.oas")}),
    ] {
        engine.rejected(bad);
    }

    let other = folder.join("other.oas");
    std::fs::write(&other, b"keep").unwrap();
    let alias = folder.join("alias.oas");
    std::fs::hard_link(&path, &alias).unwrap();
    let impossible = folder.join("repeated.gds");
    let save = |id, target: &Path| json!({"id":id,"op":"save_as","path":target});
    for (i, target) in [&path, &other, &alias, &impossible, &folder.join("copy.xyz")]
        .into_iter()
        .enumerate()
    {
        engine.rejected(save(11 + i, target));
    }
    #[cfg(unix)]
    {
        let link = folder.join("dangling.oas");
        let target = folder.join("absent.oas");
        std::os::unix::fs::symlink(&target, &link).unwrap();
        engine.rejected(save(16, &link));
        assert!(link.is_symlink());
        assert!(!target.exists());
    }
    assert_eq!(std::fs::read(&path).unwrap(), original);
    assert_eq!(std::fs::read(&alias).unwrap(), original);
    assert_eq!(std::fs::read(&other).unwrap(), b"keep");
    assert!(!impossible.exists());
    let copy = folder.join("copy.oas");
    history(&engine.report(save(17, &copy)), true, true, true);
    let saved = layouttk::read(&copy, None).unwrap();
    let label = &saved
        .cells
        .iter()
        .find(|c| c.name == "PAD")
        .unwrap()
        .elements[1];
    assert_eq!(label.properties(), &[Property::gds(3, b"PORT")]);
    let Element::Repeated { element, array } = label.unadorned() else {
        panic!("Expected a compact TEXT repetition");
    };
    assert_eq!(array.count(), 3);
    assert!(matches!(element.as_ref(), Element::Text { text, .. } if text == "BUS"));
    history(
        &engine.report(json!({"id":18,"op":"redo"})),
        true,
        true,
        false,
    );
    let frame = engine.report(json!({
        "id":19, "op":"frame", "cell":"TOP", "window":[0,-200,31000,0],
        "layers":[[1,10]], "dbu_per_pixel":1
    }));
    let items = frame["items"].as_array().unwrap();
    assert_eq!(items.len(), 6);
    assert!(items.iter().all(|item| item["text"] == "DATA"));
    // Preserve the original path even if a different process removed its entry.
    std::fs::remove_file(&path).unwrap();
    engine.failure(save(20, &path), "target_exists");
    assert!(!path.exists());
    engine.failure(save(21, Path::new("relative.oas")), "invalid_request");
    engine.failure(rename(22, "bad\0label"), "invalid_edit");
}

#[test]
fn history_eviction_and_overflow_cannot_falsely_reset_dirty_state() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().canonicalize().unwrap().join("mask.gds");
    write_mask(&path, "IN", 0);
    let mut engine = Engine::start();
    let movement = |id, dx| json!({"id":id,"op":"move","cell":"TOP","element":0,"dx":dx,"dy":0});
    engine.report(json!({"id":1,"op":"open","path":path}));
    engine.rejected(movement(2, i64::MAX));
    for i in 0..101 {
        engine.report(movement(i + 3, 1));
    }
    for i in 0..100 {
        let state = engine.report(json!({"id":104+i,"op":"undo"}));
        history(&state, true, i != 99, true);
    }
    engine.rejected(json!({"id":204,"op":"undo"}));
    let frame = engine.report(json!({
        "id":205, "op":"frame", "cell":"TOP", "window":[300,-100,405,-50],
        "layers":[[1,10]], "dbu_per_pixel":1
    }));
    assert_eq!(frame["items"][0]["points"], json!([[321, -90]]));
}

#[test]
fn rename_detaches_one_oasis_text_alias_and_undo_restores_its_binding() {
    use layouttk::{TableEntry, TableProperties};

    let dir = tempfile::tempdir().unwrap();
    let folder = dir.path().canonicalize().unwrap();
    let source = folder.join("aliases.oas");
    let mut chip = Layout::new("ALIASES", 1e-9).unwrap();
    chip.add_cell("TOP").unwrap();
    for id in [2_u16, 9] {
        chip.table_properties.push(TableProperties {
            entry: TableEntry::Text("IN".into()),
            reference: Some(id.into()),
            properties: vec![Property::gds(id, b"OWNER")],
        });
        chip.add_element(
            "TOP",
            Element::Text {
                layer: Layer {
                    number: 1,
                    datatype: 10,
                },
                origin: Point { x: id.into(), y: 0 },
                text: "IN".into(),
                text_reference: Some(id.into()),
                style: None,
            },
        )
        .unwrap();
    }
    layouttk::write(&chip, &source).unwrap();
    let before = layouttk::read(&source, None).unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":source}));
    engine.report(json!({"id":2,"op":"set_text","cell":"TOP","element":1,"text":"OUT"}));
    let copy = folder.join("changed.oas");
    engine.report(json!({"id":3,"op":"save_as","path":copy}));
    let edited = layouttk::read(&copy, None).unwrap();
    assert_eq!(edited.table_properties, before.table_properties);
    assert_eq!(edited.cells[0].elements[0], before.cells[0].elements[0]);
    assert!(matches!(
        &edited.cells[0].elements[1],
        Element::Text { text, text_reference: None, .. } if text == "OUT"
    ));

    let restored = folder.join("restored.oas");
    let undone = engine.report(json!({"id":4,"op":"undo"}));
    history(&undone, false, false, true);
    engine.report(json!({"id":5,"op":"save_as","path":restored}));
    assert_eq!(layouttk::read(&restored, None).unwrap(), before);
}

fn blank(engine: &mut Engine) -> Value {
    let state = engine.report(json!({"id":1,"op":"new","cell":"TOP","dbu_nm":0.5}));
    history(&state, false, false, false);
    assert_eq!(state["dbu_nm"], 0.5);
    assert_eq!(state["top_cells"], json!(["TOP"]));
    assert_eq!(state["cells"][0].get("bounds"), Some(&Value::Null));
    assert_eq!(state["layers"], json!([]));
    state
}

fn rectangle(id: i64, corners: [[i64; 2]; 2]) -> Value {
    json!({"id":id,"op":"draw","cell":"TOP","layer":[1,0],"kind":"rectangle","points":corners})
}

fn shapes(engine: &mut Engine, id: i64, cell: &str) -> Vec<Value> {
    let frame = engine.report(json!({
        "id":id, "op":"frame", "cell":cell, "window":[-1000,-1000,12000,1000],
        "dbu_per_pixel":0.25
    }));
    assert_eq!(frame["truncated"], false);
    let mut items = frame["items"].as_array().unwrap().clone();
    items.sort_by_key(|v| v["element"].as_u64().unwrap());
    items
}

#[test]
fn new_shapes_translate_and_delete_as_one_edit_with_exact_record_order() {
    let mut engine = Engine::start();
    let initial = blank(&mut engine);
    engine.report(rectangle(2, [[100, 60], [0, 0]]));
    history(
        &engine.report(json!({"id":3,"op":"undo"})),
        false,
        false,
        true,
    );
    let one = engine.report(json!({"id":4,"op":"redo"}));
    history(&one, true, true, false);
    engine.report(json!({
        "id":5,"op":"draw","cell":"TOP","kind":"polygon","layer":[3,7],
        "points":[[140,0],[190,0],[170,20]]
    }));
    let drawn = engine.report(json!({
        "id":6,"op":"draw","cell":"TOP","kind":"path","layer":[2,1],
        "points":[[200,10],[300,10],[300,50]],"width":10
    }));
    let items = shapes(&mut engine, 7, "TOP");
    assert_eq!(items.len(), 3);
    assert_eq!(items[0]["local_bounds"], json!([0, 0, 100, 60]));
    assert_eq!(items[1]["layer"], json!([3, 7]));
    assert_eq!(items[2]["kind"], "path");
    for (index, item) in items.iter().enumerate() {
        assert_eq!(item["element"], index);
        assert_eq!(item["editable"], true);
        assert_eq!(item["boolean_eligible"], index < 2);
    }

    let moved = engine.report(json!({
        "id":8,"op":"translate","cell":"TOP","elements":[2,0],"dx":-15,"dy":70
    }));
    let shifted = shapes(&mut engine, 9, "TOP");
    assert_eq!(shifted[1], items[1]);
    for i in [0, 2] {
        let before = items[i]["points"].as_array().unwrap();
        let after = shifted[i]["points"].as_array().unwrap();
        assert_eq!(before.len(), after.len());
        for (a, b) in before.iter().zip(after) {
            assert_eq!(
                *b,
                json!([a[0].as_i64().unwrap() - 15, a[1].as_i64().unwrap() + 70])
            );
        }
    }
    let dir = tempfile::tempdir().unwrap();
    let copy = dir.path().canonicalize().unwrap().join("drawn.oas");
    engine.report(json!({"id":10,"op":"save_as","path":copy}));
    let exported = layouttk::read(&copy, None).unwrap();
    // The actual path centerline and width must survive the rendered outline.
    let path = &exported.cells[0].elements[2];
    let (Element::Path { points, width, .. } | Element::ExtendedPath { points, width, .. }) = path
    else {
        panic!("expected native path, got {path:?}");
    };
    assert_eq!(*width, 10);
    assert_eq!(
        points,
        &[
            Point { x: 185, y: 80 },
            Point { x: 285, y: 80 },
            Point { x: 285, y: 120 }
        ]
    );

    let removed = engine.report(json!({"id":11,"op":"delete","cell":"TOP","elements":[2,0]}));
    assert_eq!(removed["layers"].as_array().unwrap().len(), 1);
    let remaining = shapes(&mut engine, 12, "TOP");
    assert_eq!(remaining.len(), 1);
    assert_eq!(remaining[0]["layer"], json!([3, 7]));
    assert_eq!(remaining[0]["element"], 0);
    let undo = |id| json!({"id":id,"op":"undo"});
    let redo = |id| json!({"id":id,"op":"redo"});
    let restored = engine.report(undo(13));
    assert_eq!(restored["revision"], moved["revision"]);
    assert_eq!(shapes(&mut engine, 14, "TOP"), shifted);
    let restored = engine.report(undo(15));
    assert_eq!(restored["revision"], drawn["revision"]);
    assert_eq!(shapes(&mut engine, 16, "TOP"), items);
    engine.report(redo(17));
    assert_eq!(engine.report(redo(18)), removed);
    assert_eq!(shapes(&mut engine, 19, "TOP"), remaining);
    assert_eq!(
        engine.report(json!({"id":20,"op":"new","cell":"TOP","dbu_nm":0.5})),
        initial
    );
    engine.failure(undo(21), "history_empty");
}

fn boolean(id: i64, operation: &str, elements: [usize; 2], keep: bool) -> Value {
    json!({
        "id":id,"op":"boolean","cell":"TOP","operation":operation,
        "elements":elements,"layer":[20,8],"keep_originals":keep
    })
}

#[test]
fn boolean_results_are_independent_filled_polygons_with_a_hole_or_disjoint_parts() {
    let dir = tempfile::tempdir().unwrap();
    for (name, other, area, keep) in [
        ("difference", [[25, 25], [75, 75]], 7500., false),
        ("union", [[50, 0], [150, 100]], 15000., false),
        ("intersection", [[50, 0], [150, 100]], 5000., true),
        ("xor", [[50, 0], [150, 100]], 10000., false),
    ] {
        let mut engine = Engine::start();
        blank(&mut engine);
        // Draw B first. Difference must follow the user's selection order A, B.
        engine.report(rectangle(2, other));
        let before = engine.report(rectangle(3, [[0, 0], [100, 100]]));
        let input = shapes(&mut engine, 4, "TOP");
        let result = engine.report(boolean(5, name, [1, 0], keep));
        history(&result, true, true, false);
        let output = shapes(&mut engine, 6, "TOP");
        let copy = dir
            .path()
            .canonicalize()
            .unwrap()
            .join(format!("{name}.gds"));
        engine.report(json!({"id":7,"op":"save_as","path":copy}));
        let saved = layouttk::read(&copy, None).unwrap();
        let areas = saved.area_by_layer("TOP", None, 100, 0.25).unwrap();
        let layer = Layer {
            number: 20,
            datatype: 8,
        };
        assert_eq!(areas[&layer], area, "{name}");
        assert_eq!(areas.len(), if keep { 2 } else { 1 });
        if keep {
            assert_eq!(
                areas[&Layer {
                    number: 1,
                    datatype: 0
                }],
                20000.
            );
        }
        if name == "difference" {
            let rings = saved.cells[0]
                .elements
                .iter()
                .map(|e| match e {
                    Element::Polygon { points, .. } => points.clone(),
                    _ => panic!("unexpected {e:?}"),
                })
                .collect::<Vec<_>>();
            let occupied = layouttk::geometry::inside(
                &[Point { x: 10, y: 10 }, Point { x: 50, y: 50 }],
                &rings,
                true,
            )
            .unwrap();
            assert_eq!(occupied, [true, false]);
        }
        let restored = engine.report(json!({"id":8,"op":"undo"}));
        assert_eq!(restored["revision"], before["revision"]);
        assert_eq!(shapes(&mut engine, 9, "TOP"), input);
        assert_eq!(engine.report(json!({"id":10,"op":"redo"})), result);
        assert_eq!(shapes(&mut engine, 11, "TOP"), output);
    }
}

#[test]
fn empty_intersection_respects_preservation_and_previous_redo() {
    let mut engine = Engine::start();
    blank(&mut engine);
    engine.report(rectangle(2, [[0, 0], [100, 100]]));
    engine.report(rectangle(3, [[200, 0], [300, 100]]));
    let input = shapes(&mut engine, 4, "TOP");
    let cleared = engine.report(boolean(5, "intersection", [0, 1], false));
    assert!(cleared["cells"][0]["bounds"].is_null());
    assert_eq!(cleared["layers"], json!([]));
    history(&cleared, true, true, false);
    let restored = engine.report(json!({"id":6,"op":"undo"}));
    history(&restored, true, true, true);
    let kept = engine.report(boolean(7, "intersection", [0, 1], true));
    assert_eq!(kept, restored);
    assert_eq!(shapes(&mut engine, 8, "TOP"), input);
    assert_eq!(engine.report(json!({"id":9,"op":"redo"})), cleared);
    assert!(shapes(&mut engine, 10, "TOP").is_empty());
}

#[test]
fn invalid_drafts_and_partial_selections_leave_document_and_history_unchanged() {
    let mut engine = Engine::start();
    blank(&mut engine);
    engine.report(rectangle(2, [[0, 0], [50, 50]]));
    let second = engine.report(rectangle(3, [[25, 25], [75, 75]]));
    engine.report(json!({"id":4,"op":"undo"}));
    let before = shapes(&mut engine, 5, "TOP");
    for bad in [
        json!({"id":6,"op":"new","cell":"TOP","dbu_nm":0}),
        rectangle(7, [[1, 0], [1, 8]]),
        json!({"id":8,"op":"draw","cell":"TOP","layer":[1,0],"kind":"polygon","points":[[1,2],[3,4]]}),
        json!({"id":9,"op":"draw","cell":"TOP","layer":[1,0],"kind":"polygon","points":[[1,2],[3,4],[5,6]]}),
        json!({"id":10,"op":"draw","cell":"TOP","layer":[1,0],"kind":"path","points":[[1,2],[3,4]]}),
        json!({"id":11,"op":"draw","cell":"TOP","layer":[1,0],"kind":"path","points":[[1,2],[3,4]],"width":0}),
        json!({"id":12,"op":"draw","cell":"TOP","layer":[1,0],"kind":"path","points":[[1,2]],"width":4}),
        json!({"id":13,"op":"translate","cell":"TOP","elements":[0,1],"dx":1,"dy":0}),
        json!({"id":14,"op":"translate","cell":"TOP","elements":[0],"dx":i64::MAX,"dy":0}),
        json!({"id":15,"op":"delete","cell":"TOP","elements":[0,0]}),
        json!({"id":16,"op":"delete","cell":"TOP","elements":[]}),
        json!({"id":17,"op":"delete","cell":"TOP","elements":[0,8]}),
        boolean(18, "union", [0, 0], false),
        boolean(19, "xor", [0, 1], true),
        json!({"id":20, "op":"draw", "cell":"TOP", "layer":[1,0], "kind":"polygon",
               "points":[[0,0],[5,6],[0,5],[7,0]]}),
        json!({"id":21, "op":"draw", "cell":"TOP", "layer":[1,0], "kind":"path",
               "points":(0..4097).map(|x| [x, 0]).collect::<Vec<_>>(), "width":10}),
        rectangle(22, [[i64::MIN, 0], [i64::MAX, 1]]),
    ] {
        engine.rejected(bad);
    }
    assert_eq!(shapes(&mut engine, 23, "TOP"), before);
    assert_eq!(engine.report(json!({"id":24,"op":"redo"})), second);
}

#[test]
fn protected_records_and_placed_children_are_not_boolean_inputs() {
    let dir = tempfile::tempdir().unwrap();
    let folder = dir.path().canonicalize().unwrap();
    let source = folder.join("properties.oas");
    let mut layout = mask("A", 0);
    let pad = &mut layout.cells[1].elements;
    let mut repeat = pad[0].clone();
    repeat.set_repetition(Some(array(2))).unwrap();
    pad.push(pad[0].clone());
    pad.push(repeat);
    pad[0].set_properties(vec![Property::gds(9, b"OWNED")]);
    layouttk::write(&layout, &source).unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":source}));
    let nested = shapes(&mut engine, 2, "TOP");
    assert_eq!(nested.len(), 5);
    for item in nested {
        assert_eq!(item["editable"], false);
        assert_eq!(item["boolean_eligible"], false);
    }
    let local = shapes(&mut engine, 3, "PAD");
    assert_eq!(local.len(), 5);
    for item in &local {
        let id = item["element"].as_u64().unwrap();
        assert_eq!(item["editable"], matches!(id, 0 | 2));
        assert_eq!(item["boolean_eligible"], id == 2);
    }
    for i in [0, 1, 3] {
        let mut bad = boolean(4 + i as i64, "union", [2, i], false);
        bad["cell"] = json!("PAD");
        engine.rejected(bad);
    }
    for bad in [
        json!({"id":8,"op":"delete","cell":"PAD","elements":[0,1]}),
        json!({"id":9,"op":"translate","cell":"PAD","elements":[2,3],"dx":2,"dy":1}),
        json!({"id":10,"op":"delete","cell":"TOP","elements":[0]}),
    ] {
        engine.rejected(bad);
    }
    assert_eq!(shapes(&mut engine, 11, "PAD"), local);
    let moved = engine.report(json!({
        "id":12, "op":"translate", "cell":"PAD", "elements":[0], "dx":5, "dy":0
    }));
    let copy = folder.join("moved.oas");
    engine.report(json!({"id":13,"op":"save_as","path":copy}));
    let saved = layouttk::read(&copy, None).unwrap();
    let changed = &saved
        .cells
        .iter()
        .find(|c| c.name == "PAD")
        .unwrap()
        .elements;
    assert_eq!(changed[0].properties(), &[Property::gds(9, b"OWNED")]);
    // A label's index changes when the preceding record is deleted.
    engine.report(json!({"id":14,"op":"delete","cell":"PAD","elements":[0]}));
    engine.report(json!({"id":15,"op":"set_text","cell":"PAD","element":0,"text":"B"}));
    engine.report(json!({"id":16,"op":"undo"}));
    let restored = engine.report(json!({"id":17,"op":"undo"}));
    assert_eq!(restored["revision"], moved["revision"]);
    history(
        &engine.report(json!({"id":18,"op":"undo"})),
        false,
        false,
        true,
    );
    let compare = engine.report(json!({"id":19,"op":"compare","cell":"TOP","path":source}));
    assert_eq!(compare["stored_equal"], true);
    assert_eq!(compare["geometry_equal"], true);
}

fn geometry(engine: &mut Engine, id: i64, cell: &str, element: usize) -> Value {
    engine.report(json!({"id":id,"op":"geometry","cell":cell,"element":element}))
}

#[test]
fn reshape_uses_local_polygon_vertices_and_preserves_properties_and_redo() {
    let dir = tempfile::tempdir().unwrap();
    let folder = dir.path().canonicalize().unwrap();
    let source = folder.join("labelled.gds");
    let mut chip = mask("A", 0);
    chip.cells[1].elements[0].set_properties(vec![Property::gds(9, b"OWNED")]);
    layouttk::write(&chip, &source).unwrap();
    let mut engine = Engine::start();
    let clean = engine.report(json!({"id":1,"op":"open","path":source}));
    let before = geometry(&mut engine, 2, "PAD", 0);
    assert_eq!(before["kind"], "polygon");
    assert_eq!(before["layer"], json!([1, 0]));
    assert_eq!(before.get("width"), Some(&Value::Null));
    assert_eq!(
        before["points"],
        json!([[0, 0], [100, 0], [100, 40], [0, 40]])
    );
    let reshape = |id: i64, points: &Value| {
        json!({
            "id":id,"op":"reshape","cell":"PAD","element":0,"points":points
        })
    };
    assert_eq!(engine.report(reshape(3, &before["points"])), clean);
    let triangle = json!([[0, 0], [120, 0], [0, 60]]);
    let edited = engine.report(reshape(4, &triangle));
    history(&edited, true, true, false);
    assert_eq!(geometry(&mut engine, 5, "PAD", 0)["points"], triangle);
    let placed = shapes(&mut engine, 6, "TOP");
    assert_eq!(placed[0]["local_bounds"], json!([0, 0, 120, 60]));
    assert_eq!(
        placed[0]["points"],
        json!([[300, -100], [420, -100], [300, -40]])
    );

    let undone = engine.report(json!({"id":7,"op":"undo"}));
    history(&undone, false, false, true);
    assert_eq!(geometry(&mut engine, 8, "PAD", 0), before);
    let mut bad_width = reshape(9, &triangle);
    bad_width["width"] = json!(7);
    for invalid in [
        bad_width,
        reshape(10, &json!([[0, 0], [1, 1]])),
        reshape(11, &json!([[0, 0], [10, 10], [10, 0], [0, 10]])),
        reshape(12, &json!([[0, 0], [1, 1], [2, 2]])),
        reshape(13, &json!([[0, 0], [3, 0], [0, 3], [0, 0]])),
    ] {
        engine.failure(invalid, "invalid_edit");
    }
    assert_eq!(engine.report(reshape(14, &before["points"])), undone);
    assert_eq!(engine.report(json!({"id":15,"op":"redo"})), edited);
    let copy = folder.join("triangle.gds");
    engine.report(json!({"id":16,"op":"save_as","path":copy}));
    let saved = layouttk::read(&copy, None).unwrap();
    let Element::Polygon { points, .. } = chip.cells[1].elements[0].unadorned_mut() else {
        unreachable!();
    };
    *points = vec![
        Point { x: 0, y: 0 },
        Point { x: 120, y: 0 },
        Point { x: 0, y: 60 },
    ];
    assert_eq!(saved.cells, chip.cells);
}

fn routed_path(layer: Layer, points: [Point; 2]) -> Element {
    Element::ExtendedPath {
        layer,
        points: points.to_vec(),
        width: 12,
        absolute_width: true,
        ends: PathEnds::Explicit { begin: 5, end: 10 },
    }
    .with_properties(vec![Property::gds(12, b"ROUTE")])
}

#[test]
fn reshape_edits_path_centerline_and_width_without_replacing_the_record() {
    let dir = tempfile::tempdir().unwrap();
    let folder = dir.path().canonicalize().unwrap();
    let source = folder.join("extended.gds");
    let mut chip = Layout::new("TEST", 1e-9).unwrap();
    let path = routed_path(
        Layer {
            number: 2,
            datatype: 7,
        },
        [Point { x: 0, y: 0 }, Point { x: 100, y: 0 }],
    );
    chip.add_cell("TOP").unwrap().elements.push(path);
    layouttk::write(&chip, &source).unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":source}));
    let original = geometry(&mut engine, 2, "TOP", 0);
    assert_eq!(original["kind"], "path");
    assert_eq!(original["layer"], json!([2, 7]));
    assert_eq!(original["width"], 12);
    assert_eq!(original["points"], json!([[0, 0], [100, 0]]));
    assert_ne!(
        original["points"],
        shapes(&mut engine, 3, "TOP")[0]["points"]
    );

    let route = [[1, 2], [80, 2], [80, 55]];
    let bent = engine.report(json!({
        "id":4,"op":"reshape","cell":"TOP","element":0,"points":route
    }));
    let modified = geometry(&mut engine, 5, "TOP", 0);
    assert_eq!(modified["points"], json!(route));
    assert_eq!(modified["width"], 12);
    let wider = engine.report(json!({
        "id":6,"op":"reshape","cell":"TOP","element":0,"points":route,"width":18
    }));
    assert_ne!(wider["revision"], bent["revision"]);
    assert_eq!(geometry(&mut engine, 7, "TOP", 0)["width"], 18);
    let undo = engine.report(json!({"id":8,"op":"undo"}));
    assert_eq!(undo["revision"], bent["revision"]);
    assert_eq!(geometry(&mut engine, 9, "TOP", 0), modified);
    history(
        &engine.report(json!({"id":10,"op":"undo"})),
        false,
        false,
        true,
    );
    assert_eq!(geometry(&mut engine, 11, "TOP", 0), original);
    engine.report(json!({"id":12,"op":"redo"}));
    assert_eq!(engine.report(json!({"id":13,"op":"redo"})), wider);
    let copy = folder.join("route.gds");
    engine.report(json!({"id":14,"op":"save_as","path":copy}));
    let saved = layouttk::read(&copy, None).unwrap();
    let Element::ExtendedPath { points, width, .. } = chip.cells[0].elements[0].unadorned_mut()
    else {
        unreachable!();
    };
    *points = route.map(|[x, y]| Point { x, y }).to_vec();
    *width = 18;
    assert_eq!(saved.cells, chip.cells);
}

#[test]
fn geometry_and_reshape_reject_references_repetitions_and_non_shapes() {
    let dir = tempfile::tempdir().unwrap();
    let source = dir.path().canonicalize().unwrap().join("array.oas");
    let mut chip = mask("A", 0);
    chip.cells[1].elements[0]
        .set_repetition(Some(array(2)))
        .unwrap();
    layouttk::write(&chip, &source).unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":source}));
    for (id, cell, element) in [(2, "TOP", 0), (4, "PAD", 0), (6, "PAD", 1), (8, "PAD", 2)] {
        engine.failure(
            json!({"id":id,"op":"geometry","cell":cell,"element":element}),
            "invalid_edit",
        );
        engine.failure(
            json!({
                "id":id+1,"op":"reshape","cell":cell,"element":element,
                "points":[[0,0],[10,0],[0,10]]
            }),
            "invalid_edit",
        );
    }
    engine.failure(json!({"id":10,"op":"undo"}), "history_empty");
}

#[test]
fn reshape_limits_both_source_and_replacement_vertices_and_rejects_legacy_hairlines() {
    let dir = tempfile::tempdir().unwrap();
    let source = dir.path().canonicalize().unwrap().join("paths.gds");
    let mut chip = Layout::new("TEST", 1e-9).unwrap();
    let cell = chip.add_cell("TOP").unwrap();
    let line: Vec<_> = (0..4097).map(|x| [x * 10, 0]).collect();
    for (width, n) in [(0, 2), (4, 4097), (4, 2)] {
        cell.elements.push(Element::Path {
            layer: Layer {
                number: 1,
                datatype: 0,
            },
            width,
            points: line[..n].iter().map(|&[x, y]| Point { x, y }).collect(),
        });
    }
    layouttk::write(&chip, &source).unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":source}));
    for (id, element) in [(2, 0), (4, 1)] {
        engine.failure(
            json!({"id":id,"op":"geometry","cell":"TOP","element":element}),
            "invalid_edit",
        );
        engine.failure(
            json!({
                "id":id+1,"op":"reshape","cell":"TOP","element":element,"width":2,
                "points":[[0,0],[10,10]]
            }),
            "invalid_edit",
        );
    }
    for (id, points, width) in [
        (6, &line[..], 4),
        (7, &line[..1], 4),
        (8, &line[..2], 0),
        (9, &line[..2], -2),
        (10, &[[0, 0], [0, 0]], 4),
        (11, &[[0, 0], [10, 0], [3, 0]], 4),
    ] {
        engine.failure(
            json!({
                "id":id,"op":"reshape","cell":"TOP","element":2,"points":points,"width":width
            }),
            "invalid_edit",
        );
    }
    engine.failure(json!({"id":12,"op":"undo"}), "history_empty");
    engine.report(json!({
        "id":13,"op":"reshape","cell":"TOP","element":2,"points":line[..4096]
    }));
    assert_eq!(
        geometry(&mut engine, 14, "TOP", 2)["points"],
        json!(line[..4096])
    );
}

#[test]
fn selection_edits_share_a_half_dbu_pivot_and_copy_records_in_grid_order() {
    let dir = tempfile::tempdir().unwrap();
    let folder = dir.path().canonicalize().unwrap();
    let source = folder.join("routes.gds");
    let mut chip = mask("A", -151);
    let pad = &mut chip.cells[1].elements;
    pad[0].set_properties(vec![Property::gds(9, b"PAD")]);
    pad.push(routed_path(
        Layer {
            number: 2,
            datatype: 7,
        },
        [Point { x: 0, y: -51 }, Point { x: 100, y: -51 }],
    ));
    layouttk::write(&chip, &source).unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":source}));
    let before = shapes(&mut engine, 2, "PAD");
    // Joint vertex bounds are [-151,-51,100,40]. Ignore the path caps and width.
    // The exact midpoint (-25.5,-5.5) gives (x,y) -> (-31-y,x+20).
    let turned = engine.report(json!({
        "id":3,"op":"transform","cell":"PAD","elements":[2,0],"operation":"rotate_ccw"
    }));
    history(&turned, true, true, false);
    assert_eq!(
        geometry(&mut engine, 4, "PAD", 2)["points"],
        json!([[20, 20], [20, 120]])
    );
    let rotated = shapes(&mut engine, 5, "PAD");
    assert_eq!(rotated[0]["local_bounds"], json!([-71, -131, -31, -31]));
    assert_eq!(rotated[1], before[1]);
    let changed = engine.report(json!({
        "id":6,"op":"relayer","cell":"PAD","elements":[0,2],"layer":[7,1]
    }));
    assert_eq!(changed["layers"].as_array().unwrap().len(), 2);
    let grid = engine.report(json!({
        "id":7,"op":"duplicate","cell":"PAD","elements":[2,0],
        "columns":2,"rows":2,"dx":-200,"dy":300
    }));
    let copy = folder.join("grid.gds");
    engine.report(json!({"id":8,"op":"save_as","path":copy}));
    let saved = layouttk::read(&copy, None).unwrap();
    let mut expected = Vec::new();
    let layer = Layer {
        number: 7,
        datatype: 1,
    };
    for (dx, dy) in [(0, 0), (-200, 0), (0, 300), (-200, 300)] {
        expected.push(
            Element::Polygon {
                layer,
                points: [(-31, -131), (-31, -31), (-71, -31), (-71, -131)]
                    .map(|(x, y)| Point {
                        x: x + dx,
                        y: y + dy,
                    })
                    .to_vec(),
            }
            .with_properties(vec![Property::gds(9, b"PAD")]),
        );
        if (dx, dy) == (0, 0) {
            expected.push(chip.cells[1].elements[1].clone());
        }
        expected.push(routed_path(
            layer,
            [20, 120].map(|y| Point {
                x: 20 + dx,
                y: y + dy,
            }),
        ));
    }
    assert_eq!(saved.cells[1].elements, expected);

    let single = engine.report(json!({"id":9,"op":"undo"}));
    assert_eq!(single["revision"], changed["revision"]);
    assert_eq!(shapes(&mut engine, 10, "PAD").len(), 3);
    let old_layers = engine.report(json!({"id":11,"op":"undo"}));
    assert_eq!(old_layers["revision"], turned["revision"]);
    assert_eq!(shapes(&mut engine, 12, "PAD"), rotated);
    history(
        &engine.report(json!({"id":13,"op":"undo"})),
        false,
        false,
        true,
    );
    assert_eq!(shapes(&mut engine, 14, "PAD"), before);
    for id in [15, 16] {
        engine.report(json!({"id":id,"op":"redo"}));
    }
    assert_eq!(engine.report(json!({"id":17,"op":"redo"})), grid);
    let comparison = engine.report(json!({"id":18,"op":"compare","cell":"TOP","path":copy}));
    assert_eq!(comparison["stored_equal"], true);
    // A duplicate is an independent shape. Changing one leaves the source untouched.
    engine.report(json!({"id":19,"op":"relayer","cell":"PAD","elements":[4],"layer":[8,0]}));
    assert_eq!(geometry(&mut engine, 20, "PAD", 4)["layer"], json!([8, 0]));
    assert_eq!(geometry(&mut engine, 21, "PAD", 2)["layer"], json!([7, 1]));
}

#[test]
fn explicit_transform_pivot_controls_both_mirrors_and_clockwise_rotation() {
    let mut engine = Engine::start();
    blank(&mut engine);
    let initial = engine.report(json!({
        "id":2,"op":"draw","cell":"TOP","layer":[1,0],"kind":"polygon",
        "points":[[1,-1],[8,-1],[4,5]]
    }));
    for (id, operation, expected) in [
        (3, "rotate_cw", [[-2, 4], [-2, -3], [4, 1]]),
        (6, "flip_x", [[3, -1], [-4, -1], [0, 5]]),
        (9, "flip_y", [[1, 7], [8, 7], [4, 1]]),
    ] {
        engine.report(json!({
            "id":id,"op":"transform","cell":"TOP","elements":[0],
            "operation":operation,"pivot":[2,3]
        }));
        assert_eq!(
            geometry(&mut engine, id + 1, "TOP", 0)["points"],
            json!(expected)
        );
        let restored = engine.report(json!({"id":id+2,"op":"undo"}));
        assert_eq!(restored["revision"], initial["revision"]);
    }
    // Reapplying a layer must not discard redo.
    let no_change = engine.report(json!({
        "id":12,"op":"relayer","cell":"TOP","elements":[0],"layer":[1,0]
    }));
    history(&no_change, true, true, true);
    assert_eq!(no_change["revision"], initial["revision"]);
}

#[test]
fn invalid_selection_edits_are_atomic_and_preserve_redo() {
    let dir = tempfile::tempdir().unwrap();
    let source = dir.path().canonicalize().unwrap().join("selection.oas");
    let mut chip = mask("A", 0);
    let pad = &mut chip.cells[1].elements;
    let mut repeated = pad[0].clone();
    repeated.set_repetition(Some(array(2))).unwrap();
    pad.push(repeated);
    layouttk::write(&chip, &source).unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":source}));
    let initial = shapes(&mut engine, 2, "PAD");
    let after = engine.report(json!({
        "id":3,"op":"duplicate","cell":"PAD","elements":[0],"columns":1,"rows":2,"dx":0,"dy":-100
    }));
    engine.report(json!({"id":4,"op":"undo"}));
    let mut id = 5;
    for mut op in [
        json!({"op":"transform","operation":"flip_x"}),
        json!({"op":"relayer","layer":[7,1]}),
        json!({"op":"duplicate","columns":2,"rows":1,"dx":500,"dy":0}),
    ] {
        for (cell, indices) in [
            ("PAD", vec![]),
            ("PAD", vec![0, 0]),
            ("PAD", vec![0, 1]),
            ("PAD", vec![0, 2]),
            ("PAD", vec![0, 3]),
            ("TOP", vec![0]),
        ] {
            op["id"] = json!(id);
            op["cell"] = json!(cell);
            op["elements"] = json!(indices);
            engine.failure(op.clone(), "invalid_edit");
            id += 1;
        }
    }
    assert_eq!(shapes(&mut engine, id, "PAD"), initial);
    assert_eq!(engine.report(json!({"id":id+1,"op":"redo"})), after);
    assert_eq!(
        geometry(&mut engine, id + 2, "PAD", 3)["points"][0],
        json!([0, -100])
    );
}

fn duplicate(id: i64, elements: &[usize], columns: u32, rows: u32, dx: i64, dy: i64) -> Value {
    json!({"id":id,"op":"duplicate","cell":"TOP","elements":elements,
        "columns":columns,"rows":rows,"dx":dx,"dy":dy})
}

#[test]
fn out_of_range_coordinates_or_grid_sizes_cannot_partially_edit_a_selection() {
    let mut engine = Engine::start();
    blank(&mut engine);
    engine.report(rectangle(2, [[0, 0], [4, 4]]));
    engine.report(rectangle(3, [[20, 0], [24, 4]]));
    let grid = engine.report(duplicate(4, &[0, 1], 2, 1, 20, 0));
    engine.report(json!({"id":5,"op":"undo"}));
    let original = shapes(&mut engine, 6, "TOP");
    for bad in [
        json!({"id":7,"op":"transform","cell":"TOP","elements":[0],"operation":"rotate_45"}),
        // The first rectangle fits. The second would move below i64::MIN.
        json!({"id":8,"op":"transform","cell":"TOP","elements":[0,1],
            "operation":"flip_x","pivot":[i64::MIN/2+5,0]}),
        duplicate(9, &[0, 1], 2, 1, i64::MAX - 10, 0),
        duplicate(10, &[0], 3, 1, 1_i64 << 62, 0),
        duplicate(11, &[0], 1, 1, 1, 1),
        duplicate(12, &[0], 0, 2, 0, 1),
        duplicate(13, &[0], 2, 1, 0, 1),
        duplicate(14, &[0], 2, 2, 1, 0),
        duplicate(15, &[0], 4097, 1, 1, 0),
        duplicate(16, &[0, 1], 2050, 1, 1, 0),
        duplicate(17, &[0], u32::MAX, u32::MAX, 1, 1),
    ] {
        engine.failure(bad, "invalid_edit");
    }
    assert_eq!(shapes(&mut engine, 18, "TOP"), original);
    assert_eq!(engine.report(json!({"id":19,"op":"redo"})), grid);
}

#[test]
fn transform_and_duplicate_only_narrow_final_coordinates_to_signed_dbu() {
    let mut engine = Engine::start();
    blank(&mut engine);
    let x = 1_i64 << 62;
    let original = engine.report(rectangle(2, [[x, 0], [x + 4, 2]]));
    // The sum of the endpoints and twice the pivot both exceed i64::MAX.
    engine
        .report(json!({"id":3,"op":"transform","cell":"TOP","elements":[0],"operation":"flip_x"}));
    assert_eq!(
        geometry(&mut engine, 4, "TOP", 0)["points"][0],
        json!([x + 4, 0])
    );
    let undo = engine.report(json!({"id":5,"op":"undo"}));
    assert_eq!(undo["revision"], original["revision"]);
    // The second displacement is i64::MIN - 2, yet the final point is in range.
    engine.report(duplicate(6, &[0], 3, 1, -x - 1, 0));
    assert_eq!(
        geometry(&mut engine, 7, "TOP", 2)["points"][0],
        json!([-x - 2, 0])
    );
}

#[test]
fn grid_positions_new_records_and_history_bytes_have_independent_limits() {
    let mut engine = Engine::start();
    blank(&mut engine);
    engine.report(rectangle(2, [[0, 0], [4, 4]]));
    engine.report(rectangle(3, [[10, 0], [14, 4]]));
    let positions = engine.report(duplicate(4, &[0], 64, 64, 20, 20));
    assert_eq!(positions["cells"][0]["bounds"], json!([0, 0, 1264, 1264]));
    engine.report(json!({"id":5,"op":"undo"}));
    let records = engine.report(duplicate(6, &[0, 1], 2049, 1, 20, 0));
    assert_eq!(records["cells"][0]["bounds"], json!([0, 0, 40974, 4]));
    assert_eq!(
        geometry(&mut engine, 7, "TOP", 4097)["points"][0],
        json!([40970, 0])
    );
    engine.failure(json!({
        "id":8,"op":"relayer","cell":"TOP","elements":(0..4097).collect::<Vec<_>>(),"layer":[4,2]
    }),"invalid_edit");
    engine.report(json!({
        "id":9,"op":"relayer","cell":"TOP","elements":(0..4096).collect::<Vec<_>>(),"layer":[4,2]
    }));
    assert_eq!(
        geometry(&mut engine, 10, "TOP", 4095)["layer"],
        json!([4, 2])
    );
    assert_eq!(
        geometry(&mut engine, 11, "TOP", 4096)["layer"],
        json!([1, 0])
    );
    engine.report(json!({"id":12,"op":"undo"}));
    engine.report(json!({"id":13,"op":"undo"}));
    let path = engine.report(json!({
        "id":14,"op":"draw","kind":"path","width":2,"cell":"TOP","layer":[1,0],
        "points":(0..4096).map(|x| [x,0]).collect::<Vec<_>>()
    }));
    // Mirroring a horizontal path across its centerline changes no vertices.
    let unchanged = engine.report(json!({
        "id":15,"op":"transform","cell":"TOP","elements":[2],"operation":"flip_y"
    }));
    assert_eq!(unchanged, path);
    // 129 paths need over 8 MiB for centerlines alone.
    engine.failure(duplicate(16, &[2], 1, 130, 0, 4), "history_limit");
    engine.report(json!({"id":17,"op":"undo"}));
    assert_eq!(shapes(&mut engine, 18, "TOP").len(), 2);
}

#[test]
fn repeated_auto_transforms_do_not_drift_on_odd_sized_bounds() {
    let mut engine = Engine::start();
    blank(&mut engine);
    engine.report(rectangle(2, [[0, 0], [3, 2]]));
    let original = geometry(&mut engine, 3, "TOP", 0);
    let transform = |id, operation| {
        json!({
            "id":id,"op":"transform","cell":"TOP","elements":[0],"operation":operation
        })
    };
    // The mirror axis is 1.5 DBU. Two reflections must recover the original.
    let mirror = engine.report(transform(4, "flip_x"));
    assert_eq!(mirror["cells"][0]["bounds"], json!([0, 0, 3, 2]));
    engine.report(transform(5, "flip_x"));
    assert_eq!(geometry(&mut engine, 6, "TOP", 0), original);
    // A 90-degree turn needs the same coordinate parity on both axes.
    // At center (1.5,1), the chosen pivot (1,1) stays fixed for all four turns.
    let quarter_turn = engine.report(transform(7, "rotate_ccw"));
    assert_eq!(quarter_turn["cells"][0]["bounds"], json!([0, 0, 2, 3]));
    for id in 8..=10 {
        engine.report(transform(id, "rotate_ccw"));
    }
    assert_eq!(geometry(&mut engine, 11, "TOP", 0), original);
}

#[test]
fn build_hierarchy_from_blank_and_reverse_every_step() {
    let mut engine = Engine::start();
    let mut top = blank(&mut engine);
    for name in ["", "TOP", "bad name", "bad\n", "×"] {
        engine.failure(json!({"id":2,"op":"add_cell","name":name}), "invalid_edit");
    }
    let mut added = engine.report(json!({"id":3,"op":"add_cell","name":"PAD"}));
    assert_eq!(added["revision"], 1);
    assert_eq!(added["top_cells"], json!(["PAD", "TOP"]));
    let mut drawn = engine.report(json!({
        "id":4,"op":"draw","cell":"PAD","layer":[4,1],"kind":"rectangle","points":[[0,0],[60,30]]
    }));
    let place = |cell, target| {
        json!({
            "id":5,"op":"place","cell":cell,"target":target,"origin":[100,200],"angle":90,"mirror":true
        })
    };
    let placed = engine.report(place("TOP", "PAD"));
    assert_eq!(placed["cells"][0]["bounds"], json!([100, 200, 130, 260]));
    assert_eq!(placed["top_cells"], json!(["TOP"]));
    engine.failure(place("PAD", "TOP"), "invalid_edit");
    let query = json!({"id":6,"op":"instance","cell":"TOP","element":0});
    let info = engine.report(query.clone());
    assert_eq!(info["target"], "PAD");
    assert_eq!(info["mirror"], true);
    assert_eq!(info["pcell"], Value::Null);
    let report = engine.report(json!({"id":7,"op":"drc","cell":"TOP","layer":[4,1],
        "grid":0,"min_width":0,"min_space":0,"min_area":2000}));
    assert_eq!(report["issues"][0]["bounds"], placed["cells"][0]["bounds"]);
    assert_eq!(report["issues"][0]["actual"], 1800);
    assert_eq!(report["issues"][0]["sources"], json!(["PAD#0 @0"]));
    for before in [&mut drawn, &mut added, &mut top] {
        before["can_redo"] = Value::Bool(true);
        assert_eq!(engine.report(json!({"id":8,"op":"undo"})), *before);
    }
    // A failed edit must not discard the future, even across a cell creation.
    engine.failure(place("TOP", "PAD"), "invalid_edit");
    for after in [added, drawn, placed] {
        assert_eq!(engine.report(json!({"id":9,"op":"redo"})), after);
    }
    assert_eq!(engine.report(query), info);
    let removed = engine.report(json!({"id":10,"op":"remove_instance","cell":"TOP","element":0}));
    assert_eq!(removed["top_cells"], json!(["PAD", "TOP"]));
    assert_eq!(removed["cells"][1]["bounds"], json!([0, 0, 60, 30]));
}

#[test]
fn creating_a_cell_does_not_capture_an_orphan_oasis_name() {
    let dir = tempfile::tempdir().unwrap();
    let file = dir.path().canonicalize().unwrap().join("orphan.oas");
    let mut layout = Layout::new("LIB", 1e-9).unwrap();
    layout.add_cell("TOP").unwrap();
    layout.table_properties.push(layouttk::TableProperties {
        entry: layouttk::TableEntry::CellName("RESERVED".into()),
        reference: None,
        properties: vec![Property::gds(4, b"reserved".to_vec())],
    });
    layouttk::write(&layout, &file).unwrap();
    let mut engine = Engine::start();
    let original = engine.report(json!({"id":1,"op":"open","path":file}));
    engine.failure(
        json!({"id":2,"op":"add_cell","name":"RESERVED"}),
        "invalid_edit",
    );
    let copy = file.with_file_name("untouched.oas");
    assert_eq!(
        engine.report(json!({"id":3,"op":"save_as","path":copy})),
        original
    );
    assert_eq!(
        layouttk::read(&file, None).unwrap(),
        layouttk::read(&copy, None).unwrap()
    );
}

#[test]
fn snap_points_follow_reshape_hide_and_undo() {
    let mut engine = Engine::start();
    blank(&mut engine);
    let a = engine.report(rectangle(2, [[0, 0], [20, 40]]));
    let frame = |layers: Value| json!({"id":3,"op":"frame","cell":"TOP","window":[-1,-1,44,44],"dbu_per_pixel":1,"layers":layers});
    let first = engine.report(frame(json!([[1, 0]])));
    assert_eq!(first["snap_points"].as_array().unwrap().len(), 8);
    assert_eq!(engine.report(frame(json!([])))["snap_points"], json!([]));
    // Drag one corner onto an exact point and attempt an invalid second drag.
    let reshape = |x, y| json!({"id":4,"op":"reshape","cell":"TOP","element":0,"points":[[0,0],[20,0],[x,y],[0,40]]});
    let b = engine.report(reshape(32, 34));
    assert_eq!(b["revision"], 2);
    engine.failure(reshape(20, 0), "invalid_edit");
    let second = engine.report(frame(json!([[1, 0]])));
    let points = second["snap_points"].as_array().unwrap();
    assert!(points.contains(&json!([32, 34, 0, 0])));
    assert!(points.contains(&json!([26, 17, 0, 1])));
    assert!(!points.contains(&json!([20, 40, 0, 0])));
    assert_eq!(
        engine.report(json!({"id":5,"op":"undo"}))["revision"],
        a["revision"]
    );
    assert_eq!(engine.report(frame(json!([[1, 0]]))), first);
    assert_eq!(engine.report(json!({"id":6,"op":"redo"})), b);
    assert_eq!(engine.report(frame(json!([[1, 0]]))), second);
}
