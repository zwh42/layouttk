//! Exercise the same long-lived, line-oriented process used by native clients.
use layouttk::{
    Array, Element, Interval, Layer, LayerName, Layout, PathEnds, Point, Repetition, Transform,
};
use serde_json::{Value, json};
use std::io::{BufRead, BufReader, Read, Write};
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

    fn mesh(&mut self, request: Value) -> (Value, Vec<f32>) {
        let report = self.report(request);
        assert_eq!(report["encoding"], "xy-f32le-v1");
        let mut bytes = vec![0; report["byte_length"].as_u64().unwrap() as usize];
        self.output.read_exact(&mut bytes).unwrap();
        let values = bytes
            .as_chunks::<4>()
            .0
            .iter()
            .map(|p| f32::from_le_bytes(*p))
            .collect();
        (report, values)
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
    assert_eq!(info["dbu_pm"], 1000);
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

#[test]
fn export_svg_clips_the_open_snapshot_and_never_replaces_a_file() {
    let dir = tempfile::tempdir().unwrap();
    let input = dir.path().join("a.gds.gz");
    let path = dir.path().join("layers.svg");
    write_mask(&input, "A&B", 0);
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":input}));
    // Never re-open an external path to prepare the export.
    write_mask(&input, "NEW", 50);
    let mut req = json!({"id":2,"op":"export_svg","path":path,"cell":"TOP",
                         "layers":[[1,0],[1,10]],"window":[310,-96,350,-78]});
    let report = engine.report(req.clone());
    assert_eq!(report["window"], req["window"]);
    assert_eq!(report["layers"], req["layers"]);
    assert_eq!(report["labels"], 1);
    assert_eq!(report["paths"], 1);
    let data = std::fs::read_to_string(&path).unwrap();
    assert!(data.contains("viewBox=\"0 0 40 18\""));
    assert!(data.contains("A&amp;B") && !data.contains("NEW"));
    engine.failure(req.clone(), "io");
    assert_eq!(std::fs::read_to_string(&path).unwrap(), data);
    req["path"] = json!(dir.path().join("next.svg"));
    req["layers"] = json!([]);
    engine.failure(req.clone(), "invalid_layout");
    req["layers"] = json!([[1, 0]]);
    req["window"] = json!([0, 0, 1, 1]);
    engine.failure(req, "invalid_layout");
    assert!(!dir.path().join("next.svg").exists());
}

#[test]
fn view_3d_uses_the_open_snapshot_and_explicit_z_without_overwriting() {
    let dir = tempfile::tempdir().unwrap();
    let input = dir.path().join("source.oas");
    let path = dir.path().join("model.html");
    write_mask(&input, "LABEL", 0);
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":input}));
    write_mask(&input, "REPLACED", 1000);
    let mut req = json!({"id":2,"op":"export_3d","path":path,"cell":"TOP",
                         "layers":[[1,0],[1,10]],"window":[310,-96,350,-78],
                         "stack":[{"layer":[1,0],"bottom_nm":-5.0,"thickness_nm":12.0}]});
    let mut mesh = req.clone();
    mesh.as_object_mut().unwrap().remove("path");
    mesh["op"] = json!("mesh_3d");
    let (preview, xy) = engine.mesh(mesh.clone());
    assert_eq!(preview["explicit_heights"], true);
    assert_eq!(preview["layers"][0]["bottom_nm"], -5.0);
    assert_eq!(preview["layers"][0]["thickness_nm"], 12.0);
    assert_eq!(xy, [0., 0., 1., 18. / 40.]);
    assert!(!path.exists());
    mesh["layers"] = json!([]);
    engine.failure(mesh, "invalid_layout");
    let scene = engine.report(req.clone());
    assert_eq!(scene["triangles"], preview["triangles"]);
    assert_eq!(scene["layers"], json!([[1, 0]]));
    assert_eq!(scene["window"], req["window"]);
    assert_eq!(scene["stack"], req["stack"]);
    assert_eq!(scene["shapes"], 1);
    assert_eq!(scene["triangles"], 12);
    let data = std::fs::read_to_string(&path).unwrap();
    assert_eq!(scene["size_bytes"], data.len());
    assert!(data.contains("id=\"model\"") && !data.contains("REPLACED"));
    engine.failure(req.clone(), "io");
    assert_eq!(std::fs::read_to_string(&path).unwrap(), data);
    req["path"] = json!("relative.html");
    engine.failure(req.clone(), "invalid_request");
    req["path"] = json!(dir.path().join("next.html"));
    req["stack"][0]["thickness_nm"] = json!(0);
    engine.failure(req.clone(), "invalid_layout");
    req["stack"] = Value::Null;
    for selection in [json!([]), json!([[1, 10]]), json!([[99, 0]])] {
        req["layers"] = selection;
        engine.failure(req.clone(), "invalid_layout");
    }
    assert!(!dir.path().join("next.html").exists());
}

#[test]
fn delivery_edits_one_definition_in_a_new_copy_and_keeps_the_snapshot() {
    let dir = tempfile::tempdir().unwrap();
    let source = dir.path().join("input.gds.gz");
    let dest = dir.path().join("saved.oas.gz");
    write_mask(&source, "PORT", 0);
    let mut engine = Engine::start();
    engine.report(json!({"id":1, "op":"open","path":source}));
    let edit = json!({"cell":"PAD","element":1,"expected":"PORT","text":"OUT"});
    let preflight = engine.report(json!({"id":2, "op":"check", "to":"oas","label_edit":edit}));
    assert_eq!(preflight["can_write"], true);
    assert_eq!(preflight["label_edit"], edit);
    let export = json!({"id":3,"op":"export_copy","path":dest,"label_edit":edit});
    let mut stale = export.clone();
    stale["label_edit"]["expected"] = json!("OLD");
    engine.failure(stale, "invalid_layout");
    assert!(!dest.exists());
    assert_eq!(engine.report(export.clone()), preflight);
    engine.failure(export, "io");
    engine.failure(json!({"id":4,"op":"export_copy","path":source}), "io");
    assert!(
        engine.report(json!({"id":5,"op":"compare","path":source,"cell":"TOP"}))["stored_equal"]
            .as_bool()
            .unwrap()
    );
    let diff = engine.report(json!({"id":6,"op":"compare","path":dest,"cell":"TOP"}));
    assert_eq!(diff["geometry_equal"], true);
    assert_eq!(diff["stored_equal"], false);
    let saved = layouttk::read(&dest, None).unwrap();
    let pad = saved.cells.iter().find(|c| c.name == "PAD").unwrap();
    assert!(matches!(&pad.elements[1],Element::Text{text,..} if text=="OUT"));
    engine.failure(
        json!({"id":7,"op":"check","to":"oas","expand_repetitions":1}),
        "invalid_request",
    );
    engine.failure(
        json!({"id":8,"op":"check","to":"gds","expand_repetitions":100001}),
        "invalid_request",
    );
}

#[test]
fn photonics_export_preserves_hierarchy_after_explicit_repetition_expansion() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("delivered.gds.gz");
    let fixture = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/public_layouts/openebl-mzi.oas")
        .canonicalize()
        .unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":fixture}));
    engine.failure(json!({"id":2,"op":"export_copy","path":path}), "preflight");
    engine.failure(
        json!({"id":3,"op":"export_copy","path":path,"expand_repetitions":87}),
        "invalid_layout",
    );
    assert!(!path.exists());
    let preview = engine.report(json!({"id":4,"op":"check","to":"gds","expand_repetitions":88}));
    assert_eq!(preview["expansion"]["emitted_records"], 88);
    assert_eq!(
        preview,
        engine.report(json!({"id":5,"op":"export_copy","path":path,"expand_repetitions":88}))
    );
    let comparison = engine
        .report(json!({"id":6,"op":"compare","path":path,"cell":"EBeam_LukasChrostowski_MZI"}));
    assert_eq!(comparison["geometry_equal"], true);
    assert_eq!(comparison["stored_equal"], false);
}

#[test]
fn klayout_layer_views_restyle_the_snapshot_and_svg_but_not_the_layout() {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    let source = root.join("input.gds");
    let view = root.join("in.lyp");
    let output = root.join("review.lyp");
    let svg = root.join("clip.svg");
    write_mask(&source, "PIN", 0);
    std::fs::write(&view,r#"<layer-properties><properties><source>1/10@1</source>
        <name>Pin &amp; IO</name><visible>false</visible><fill-color>#112233</fill-color></properties></layer-properties>"#).unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":source}));
    let settings = engine.report(json!({"id":2,"op":"layer_view","path":view}));
    assert_eq!(settings["matched"], 1);
    assert_eq!(settings["layers"][1]["visible"], false);
    assert_eq!(settings["layers"][1]["name"], "Pin & IO");
    // A failed style import must keep the last applied profile.
    engine.failure(
        json!({"id":3,"op":"layer_view","path":source}),
        "invalid_layout",
    );
    let save = json!({"id":4,"op":"export_layers","path":output,"layers":[[1,10]]});
    let new = engine.report(save.clone());
    assert_eq!(new["layers"][0]["visible"], false);
    assert_eq!(new["layers"][1]["visible"], true);
    engine.failure(save, "io");
    assert_eq!(
        engine.report(json!({"id":5,"op":"layer_view","path":output}))["layers"],
        new["layers"]
    );
    engine.report(json!({"id":6,"op":"export_svg","path":svg,"cell":"TOP","window":[300,-100,360,-70],"layers":[[1,10]]}));
    let drawing = std::fs::read_to_string(svg).unwrap();
    assert!(drawing.contains("#112233") && drawing.contains("Pin &amp; IO"));
    assert!(!drawing.contains("layer-1-0"));
    assert_eq!(
        engine.report(json!({"id":7,"op":"compare","path":source,"cell":"TOP"}))["stored_equal"],
        true
    );
    let reset = engine.report(json!({"id":8,"op":"layer_view"}));
    assert_eq!(reset["layers"][1]["visible"], true);
    assert!(reset["layers"][1]["name"].is_null());
}
#[test]
fn polygon_edits_use_local_vertices_stale_guards_and_reversible_snapshots() {
    let dir = tempfile::tempdir().unwrap();
    for ext in ["gds", "oas"] {
        let source = dir.path().join(format!("source.{ext}"));
        write_mask(&source, "PIN", 0);
        let mut engine = Engine::start();
        let open = json!({"id":1,"op":"open","path":source});
        engine.report(open.clone());
        let query = json!({"id":2,"op":"polygon_info","cell":"PAD","element":0});
        let original = engine.report(query.clone());
        assert_eq!(original["referenced"], true);
        let points = json!([[0, 0], [100, 0], [125, 60], [0, 40]]);
        let mut request = json!({"id":3,"op":"edit_polygon","revision":0,"change":{
            "action":"replace","cell":"PAD","element":0,"layer":[1,0],
            "expected":original["points"],"points":points}});
        engine.failure(request.clone(), "shared_definition");
        request["confirm_shared"] = true.into();
        let edit = engine.report(request.clone());
        assert_eq!(edit["revision"], 1);
        assert_eq!(edit["can_undo"], true);
        assert_eq!(edit["can_redo"], false);
        assert_eq!(edit["modified"], true);
        engine.failure(request.clone(), "stale_revision");
        request["revision"] = 1.into();
        engine.failure(request, "invalid_layout");
        engine.failure(open.clone(), "unsaved");
        assert_eq!(engine.report(query.clone())["points"], points);
        let frame = engine.report(json!({"id":4,"op":"frame","cell":"TOP",
                "window":[290,-110,440,0],"dbu_per_pixel":0.1,"layers":[[1,0]]}));
        assert_eq!(frame["items"][0]["points"][2], json!([425, -40]));
        let invalid = json!({"id":5,"op":"edit_polygon","revision":1,"change":{
            "action":"add","cell":"TOP","layer":[30,2],"points":[[0,0],[1,1],[0,1],[1,0]]}});
        engine.failure(invalid, "invalid_layout");
        let add = engine.report(json!({"id":6,"op":"edit_polygon","revision":1,"change":{
            "action":"add","cell":"TOP","layer":[30,2],"points":[[0,0],[10,0],[0,10]]}}));
        assert_eq!(add["focus_element"], 1);
        assert_eq!(add["layers"].as_array().unwrap().len(), 3);
        let delete=engine.report(json!({"id":7,"op":"edit_polygon","revision":2,"change":{
            "action":"delete","cell":"TOP","element":1,"layer":[30,2],"expected":[[0,0],[10,0],[0,10]]}}));
        assert_eq!(delete["layers"].as_array().unwrap().len(), 2);
        let undo = engine.report(json!({"id":8,"op":"undo","revision":3}));
        assert_eq!(undo["can_redo"], true);
        assert_eq!(undo["layers"].as_array().unwrap().len(), 3);
        let out = dir.path().join(format!("export.{ext}"));
        engine.report(json!({"id":9,"op":"export_copy","path":out}));
        let redo = engine.report(json!({"id":10,"op":"redo","revision":4}));
        assert_eq!(redo["modified"], true);
        let saved = engine.report(json!({"id":11,"op":"undo","revision":5}));
        assert_eq!(saved["modified"], false);
        engine.report(open.clone());
        assert_eq!(engine.report(query.clone()), original);
        engine.report(json!({"id":12,"op":"open","path":out}));
        let restored = engine.report(query.clone());
        assert!(
            restored["points"]
                .as_array()
                .unwrap()
                .contains(&json!([125, 60]))
        );
        engine.failure(json!({"id":13,"op":"undo","revision":0}), "history_empty");
    }
}
#[test]
fn anchor_only_oasis_copy_requires_explicit_consent_and_keeps_source_styles() {
    let dir = tempfile::tempdir().unwrap();
    let source = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/public_layouts/sky130-inv.gds")
        .canonicalize()
        .unwrap();
    let target = dir.path().join("anchor.oas");
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":source}));
    let strict = engine.report(json!({"id":2,"op":"check","to":"oas"}));
    assert_eq!(strict["can_write"], false);
    engine.failure(
        json!({"id":3,"op":"check","to":"gds","oas_text_anchors":true}),
        "invalid_request",
    );
    engine.failure(
        json!({"id":4,"op":"export_copy","path":target}),
        "preflight",
    );
    assert!(!target.exists());
    let plan = engine.report(json!({"id":5,"op":"check","to":"oas","oas_text_anchors":true}));
    assert_eq!(plan["can_write"], true);
    assert_eq!(plan["text_changes"]["changed_labels"], 8);
    assert_eq!(plan["text_changes"]["presentations"], 7);
    assert_eq!(plan["text_changes"]["transforms"], 8);
    let exported =
        engine.report(json!({"id":6,"op":"export_copy","path":target,"oas_text_anchors":true}));
    assert_eq!(plan, exported);
    assert_eq!(
        strict,
        engine.report(json!({"id":7,"op":"check","to":"oas"}))
    );
    let diff =
        engine.report(json!({"id":8,"op":"compare","path":target,"cell":"sky130_fd_sc_hd__inv_1"}));
    assert_eq!(diff["geometry_equal"], true);
    assert_eq!(diff["stored_equal"], false);
}
#[test]
fn blank_document_can_draw_save_undo_and_refuse_unconfirmed_discard() {
    let dir = tempfile::tempdir().unwrap();
    let mut engine = Engine::start();
    let open = engine.report(json!({"op":"new_layout","id":0}));
    assert_eq!(open["dbu_pm"], 1000);
    assert_eq!(open["top_cells"], json!(["TOP"]));
    assert_eq!(open["layers"], json!([]));
    let edit = engine.report(json!({"op":"edit_polygon","id":1,"revision":0,
        "change":{"action":"add","cell":"TOP","layer":[1,0],"points":[[0,0],[10,15],[0,30]]}}));
    assert_eq!(edit["cells"][0]["bounds"], json!([0, 0, 10, 30]));
    assert_eq!(edit["modified"], true);
    engine.failure(json!({"op":"new_layout","id":2}), "unsaved");
    let path = dir.path().join("first.oas");
    engine.report(json!({"op":"export_copy","path":path,"id":3}));
    let copy = layouttk::read(&path, None).unwrap();
    assert_eq!(
        copy.polygon_info("TOP", 0).unwrap().points,
        [[0, 0], [10, 15], [0, 30]]
    );
    let undo = engine.report(json!({"op":"undo","id":4,"revision":1}));
    assert_eq!(undo["modified"], true);
    assert_eq!(undo["layers"], json!([]));
    assert_eq!(
        engine.report(json!({"op":"new_layout","id":5,"discard_changes":true})),
        open
    );
    engine.failure(json!({"op":"undo","id":6,"revision":0}), "history_empty");
    let mut unusual = Layout::new("FRACTION", 2.5e-12).unwrap();
    unusual.add_cell("TOP").unwrap();
    let path = dir.path().join("fraction.gds");
    layouttk::write(&unusual, &path).unwrap();
    let doc = engine.report(json!({"op":"open","id":7,"path":path}));
    assert!(doc["dbu_pm"].is_null());
}
#[test]
fn marker_review_uses_open_snapshot_and_file_local_units() {
    let dir = tempfile::tempdir().unwrap();
    let source = dir.path().join("mask.gds");
    write_mask(&source, "IN", 0);
    let mut engine = Engine::start();
    engine.report(json!({"op":"open","path":source,"id":0}));
    std::fs::remove_file(&source).unwrap();
    let path = dir.path().join("review.lyrdb");
    std::fs::write(&path,"<report-database><top-cell>TOP</top-cell><items><item><cell>PAD</cell><values><value>edge: (0,0;0.04,0)</value></values></item></items></report-database>").unwrap();
    let review = engine.report(json!({"op":"markers","path":path,"id":1}));
    let hit = &review["locations"][0];
    assert_eq!(hit["cell"], "PAD");
    assert_eq!(hit["window"], json!([-5, -5, 45, 5]));
    engine.failure(
        json!({"op":"markers","path":"relative.lyrdb","id":2}),
        "invalid_request",
    );
    engine.failure(
        json!({"op":"markers","path":path,"id":3,"limit":513}),
        "invalid_layout",
    );
    let frame = engine.report(
        json!({"op":"frame","cell":hit["cell"],"window":hit["window"],"dbu_per_pixel":0.1,"id":4}),
    );
    assert!(!frame["items"].as_array().unwrap().is_empty());
}

#[test]
fn isolated_occurrence_delete_undo_and_redo_preserve_the_other_splitter() {
    let source = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../tests/fixtures/public_layouts/openebl-mzi.oas")
        .canonicalize()
        .unwrap();
    let top = "EBeam_LukasChrostowski_MZI";
    let device = "ebeam_y_1550";
    let mut engine = Engine::start();
    let opened = engine.report(json!({"id":1,"op":"open","path":source}));
    let view = json!({"id":2,"op":"frame","cell":top,"window":[80000,128500,94800,135500],
                      "layers":[[68,0]],"dbu_per_pixel":2});
    let items = engine.report(view.clone());
    let path = json!([[top, 4, 1], [device, 5, 0]]);
    assert!(
        items["items"]
            .as_array()
            .unwrap()
            .iter()
            .any(|x| x["occurrence"] == path)
    );
    let info = engine.report(json!({"id":3,"op":"polygon_info","cell":device,"element":5}));
    let delete = json!({"id":4,"op":"edit_polygon","revision":0,"occurrence":path,
                "change":{"action":"delete","cell":device,"element":5,"expected":info["points"],"layer":[68,0]}});
    let mut invalid = delete.clone();
    invalid["confirm_shared"] = true.into();
    engine.failure(invalid, "invalid_scope");
    for broken in [
        json!([[device, 5, 0]]),
        json!([[top, 4, 2], [device, 5, 0]]),
        json!([[top, 4, 1], [device, 5, 1]]),
    ] {
        let mut invalid = delete.clone();
        invalid["occurrence"] = broken;
        engine.failure(invalid, "invalid_layout");
    }
    let result = engine.report(delete.clone());
    let variant = "ebeam_y_1550_U1";
    assert_eq!(result["instance"]["created_cells"], json!([variant]));
    assert_eq!(result["instance"]["split_groups"], 1);
    assert!(result["focus_element"].is_null());
    assert_eq!(result["revision"], 1);
    assert_eq!(result["top_cells"], opened["top_cells"]);
    assert_eq!(result["cells"].as_array().unwrap().len(), 21);
    engine.failure(delete, "stale_revision");
    let original = engine.report(json!({"id":5,"op":"polygon_info","cell":device,"element":5}));
    assert_eq!(original["points"], info["points"]);
    let undo = engine.report(json!({"id":6,"op":"undo","revision":1}));
    assert_eq!(undo["focus_occurrence"], path);
    assert_eq!(undo["cells"], opened["cells"]);
    assert_eq!(undo["modified"], false);
    assert_eq!(engine.report(view)["items"], items["items"]);
    let redo = engine.report(json!({"id":7,"op":"redo","revision":2}));
    assert_eq!(redo["instance"], result["instance"]);
    assert_eq!(redo["cells"], result["cells"]);
    assert!(redo["focus_element"].is_null());
}

#[test]
fn scan_preserves_session_and_partial_reviews_never_masquerade_as_complete_layouts() {
    let dir = tempfile::tempdir().unwrap();
    let input = dir.path().join("review.gds");
    let copy = dir.path().join("partial.oas");
    let svg = dir.path().join("partial.svg");
    write_mask(&input, "PORT", 0);
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"new_layout"}));
    engine.report(json!({"id":2,"op":"edit_polygon","revision":0,
        "change":{"action":"add","cell":"TOP","layer":[1,1],"points":[[0,0],[0,15],[10,0]]}}));
    let scan = engine.report(json!({"id":3,"op":"scan_layers","path":input}));
    assert_eq!(scan["top_cells"], json!(["TOP"]));
    assert_eq!(scan["cells"], 2);
    assert_eq!(scan["references"], 1);
    assert_eq!(
        scan["layers"],
        json!([
            {"number":1,"datatype":0,"shapes":1,"texts":0},
            {"number":1,"datatype":10,"shapes":0,"texts":1}
        ])
    );
    let mut open = json!({"id":4,"op":"open_layers","path":input,
                          "stamp":scan["stamp"],"layers":[[1,0]]});
    engine.failure(open.clone(), "unsaved");
    open["discard_changes"] = json!(true);
    write_mask(&input, "PORT_CHANGED", 0);
    engine.failure(open.clone(), "stale_scan");
    open["stamp"] = engine.report(json!({"id":5,"op":"scan_layers","path":input}))["stamp"].clone();
    open["layers"] = json!([]);
    engine.failure(open.clone(), "invalid_request");
    open["layers"] = json!([[1, 9]]);
    engine.failure(open.clone(), "invalid_layout");
    // Even an open request with explicit permission to discard must only
    // replace the old document and edit history after successful decoding.
    assert_eq!(
        engine.report(json!({"id":6,"op":"undo","revision":1}))["layers"],
        json!([])
    );
    open["layers"] = json!([[1, 0]]);
    let meta = engine.report(open);
    assert_eq!(meta["read_only"], true);
    assert_eq!(meta["layers"].as_array().unwrap().len(), 1);
    assert_eq!(meta["top_cells"], json!(["TOP"]));
    for request in [
        json!({"id":7,"op":"undo","revision":0}),
        json!({"id":8,"op":"redo","revision":0}),
        json!({"id":9,"op":"doctor"}),
        json!({"id":10,"op":"repair"}),
        json!({"id":11,"op":"optimize"}),
        json!({"id":12,"op":"check","to":"gds"}),
        json!({"id":13,"op":"compare","path":input,"cell":"TOP"}),
        json!({"id":14,"op":"export_copy","path":copy}),
        json!({"id":15,"op":"polygon_info","cell":"PAD","element":0}),
        json!({"id":16,"op":"edit_polygon","revision":0,
               "change":{"action":"add","cell":"TOP","layer":[1,2],"points":[[0,0],[0,1],[1,1]]}}),
    ] {
        engine.failure(request, "partial_view");
    }
    assert!(!copy.exists());
    let view = engine.report(json!({"id":17,"op":"frame","cell":"TOP",
                                     "window":[299,-101,405,-55],"dbu_per_pixel":1.0}));
    assert_eq!(view["items"].as_array().unwrap().len(), 1);
    let result = engine.report(json!({"id":18,"op":"export_svg","path":svg,
                     "cell":"TOP","layers":[[1,0]],"window":[310,-96,350,-78]}));
    assert_eq!(result["paths"], 1);
    assert_eq!(result["labels"], 0);
    assert!(!std::fs::read_to_string(svg).unwrap().contains("PORT"));
    let scene = engine.report(
        json!({"id":181,"op":"export_3d","path":dir.path().join("partial.html"),
                      "cell":"TOP","layers":[[1,0]],"window":[310,-96,350,-78]}),
    );
    assert_eq!(scene["triangles"], 12);
    assert_eq!(scene["layers"], json!([[1, 0]]));
    let (preview, xy) = engine.mesh(json!({"id":182,"op":"mesh_3d","cell":"TOP",
                      "layers":[[1,0]],"window":[310,-96,350,-78]}));
    assert_eq!(preview["triangles"], 12);
    assert_eq!(xy.len(), 4);
    let complete = engine.report(json!({"id":19,"op":"open","path":input}));
    assert!(complete["read_only"].is_null());
    assert_eq!(complete["layers"].as_array().unwrap().len(), 2);
    engine.report(json!({"id":20,"op":"check","to":"gds"}));
}

#[test]
fn mesh_stream_preserves_holes_winding_and_frame_boundaries() {
    let dir = tempfile::tempdir().unwrap();
    let input = dir.path().join("ring.oas");
    let mut layout = Layout::new("RING", 1e-9).unwrap();
    let cell = layout.add_cell("TOP").unwrap();
    // Four strips enclose an 8 x 8 hole. A second layer spans the full clip.
    for (n, x0, y0, x1, y1) in [
        (1, 0, 0, 16, 4),
        (1, 0, 12, 16, 16),
        (1, 0, 4, 4, 12),
        (1, 12, 4, 16, 12),
        (2, 0, 0, 16, 16),
    ] {
        cell.elements.push(Element::Polygon {
            layer: Layer {
                number: n,
                datatype: 0,
            },
            points: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
                .map(|(x, y)| Point { x, y })
                .to_vec(),
        });
    }
    layouttk::write(&layout, &input).unwrap();
    let mut engine = Engine::start();
    engine.report(json!({"id":1,"op":"open","path":input}));
    let query =
        json!({"id":2,"op":"mesh_3d","cell":"TOP","layers":[[1,0],[2,0]],"window":[0,0,16,16]});
    let (report, data) = engine.mesh(query.clone());
    assert_eq!(report["explicit_heights"], false);
    assert_eq!(report["shapes"], 5);
    assert_eq!(report["vertices"], 12);
    assert_eq!(report["layers"][0]["boxes"], 0);
    assert_eq!(report["layers"][0]["edges"], 8);
    assert_eq!(report["layers"][1]["boxes"], 1);
    assert_eq!(report["layers"][1]["opacity"], 0.15);
    let caps = report["layers"][0]["caps"].as_u64().unwrap() as usize;
    assert_eq!(data.len(), caps * 6 + 8 * 4 + 4);
    let double_area: f32 = data[..caps * 6]
        .as_chunks::<6>()
        .0
        .iter()
        .map(|t| {
            let area = (t[2] - t[0]) * (t[5] - t[1]) - (t[3] - t[1]) * (t[4] - t[0]);
            assert!(area > 0.);
            area
        })
        .sum();
    assert_eq!(double_area, 1.5);
    let edges = &data[caps * 6..caps * 6 + 32];
    assert_eq!(
        edges
            .as_chunks::<4>()
            .0
            .iter()
            .map(|t| t[0] * t[3] - t[1] * t[2])
            .sum::<f32>(),
        double_area
    );
    assert_eq!(&data[data.len() - 4..], &[0., 0., 1., 1.]);
    assert_eq!(engine.mesh(query), (report, data));
    engine
        .report(json!({"id":3,"op":"frame","cell":"TOP","window":[0,0,16,16],"dbu_per_pixel":1.0}));
}
