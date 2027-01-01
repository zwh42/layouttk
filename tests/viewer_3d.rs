#![cfg(feature = "viewer")]

use layouttk::{
    Array, Element, Layer, Layout, Point, Transform,
    file_workflows::Window,
    hierarchy::scene::{LayerHeight, SceneIndex, Viewer3dOptions},
};
use serde_json::{Value, json};

fn point(x: i64, y: i64) -> Point {
    Point { x, y }
}

fn tiles(columns: u32) -> Layout {
    let mut mask = Layout::new("STACK", 1e-9).unwrap();
    let tile = mask.add_cell("TILE").unwrap();
    tile.elements.push(Element::Polygon {
        layer: Layer {
            number: 21,
            datatype: 2,
        },
        points: vec![point(0, 0), point(0, 8), point(12, 8), point(12, 0)],
    });
    let top = mask.add_cell("TOP").unwrap();
    top.elements.push(Element::Reference {
        cell: "TILE".into(),
        origin: point(-20, -5),
        transform: Transform::default(),
        array: Some(layouttk::Repetition::Regular(Array {
            columns,
            rows: 2,
            column_step: point(20, 0),
            row_step: point(0, 20),
        })),
    });
    mask
}

fn model(data: &[u8]) -> Value {
    let html = std::str::from_utf8(data).unwrap();
    let (_, rest) = html.split_once("id=\"model\">").unwrap();
    serde_json::from_str(rest.split_once("</script>").unwrap().0).unwrap()
}

#[test]
fn compact_array_clips_real_members_or_reports_a_limit() {
    let index = SceneIndex::new(tiles(1_000_000)).unwrap();
    let x = 20 * 999_999 - 20;
    let window = Window::new(point(x + 4, -2), point(x + 20, 14)).unwrap();
    let options = Viewer3dOptions {
        limit: 1,
        ..Default::default()
    };
    let solids = index.solids_3d(None, Some(window), options).unwrap();
    assert!(solids.stack.is_none());
    assert_eq!(solids.layers.len(), 1);
    let layer = &solids.layers[0];
    assert!(layer.only_boxes());
    assert_eq!(layer.twice_area(), 80);
    assert_eq!(layer.triangles().unwrap().len(), 2);
    assert!(layer.contours()[0].contains(&point(x + 4, -2)));
    let scene = index.viewer_3d(None, Some(window), options).unwrap();
    assert_eq!(scene.report.window, solids.window);
    assert_eq!(scene.report.cell, "TOP");
    assert_eq!(scene.report.shapes, 1);
    assert_eq!(scene.report.vertices, 4);
    assert_eq!(scene.report.triangles, 12);
    assert_eq!(scene.report.window, [x + 4, -2, x + 20, 14]);
    let data = model(scene.as_bytes());
    assert_eq!(data["origin"], json!([(x + 4).to_string(), "-2"]));
    assert_eq!(data["size"], json!([16, 16]));
    let mut vertices: Vec<[i64; 2]> =
        serde_json::from_value(data["layers"][0]["points"].clone()).unwrap();
    vertices.sort();
    assert_eq!(vertices, [[0, 0], [0, 5], [8, 0], [8, 5]]);
    let error = index.viewer_3d(None, None, options).err().unwrap();
    assert!(error.to_string().contains("resource limits"));
    assert_eq!(
        index
            .viewer_3d(Some("TILE"), None, options)
            .unwrap()
            .report
            .window,
        [0, 0, 12, 8]
    );
}

#[test]
fn reject_unrepresentable_stacks_and_never_publish_partial_html() {
    let index = SceneIndex::new(tiles(2)).unwrap();
    let height = LayerHeight {
        layer: [21, 2],
        bottom_nm: -10.,
        thickness_nm: 4.,
    };
    for stack in [
        vec![],
        vec![height, height],
        vec![LayerHeight {
            layer: [21, 0],
            ..height
        }],
        vec![LayerHeight {
            bottom_nm: f64::INFINITY,
            ..height
        }],
        vec![LayerHeight {
            thickness_nm: f64::NAN,
            ..height
        }],
        vec![LayerHeight {
            thickness_nm: 0.,
            ..height
        }],
        vec![LayerHeight {
            bottom_nm: f64::MAX,
            ..height
        }],
    ] {
        assert!(
            index
                .viewer_3d(
                    None,
                    None,
                    Viewer3dOptions {
                        stack: Some(&stack),
                        ..Default::default()
                    }
                )
                .is_err()
        );
    }
    let viewer = index
        .viewer_3d(None, None, Viewer3dOptions::default())
        .unwrap();
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("review.html");
    assert!(viewer.save_new(dir.path().join("review.svg")).is_err());
    assert_eq!(std::fs::read_dir(dir.path()).unwrap().count(), 0);
    viewer.save_new(&path).unwrap();
    assert!(viewer.save_new(&path).is_err());
    assert_eq!(std::fs::read(&path).unwrap(), viewer.as_bytes());
    assert_eq!(viewer.report.size_bytes, viewer.as_bytes().len());
}

#[test]
fn extreme_triangles_fail_cleanly_before_mesh_construction() {
    let lo = i64::MIN + 1;
    let hi = i64::MAX - 1;
    let triangle = vec![point(lo, lo), point(hi, lo), point(lo, hi)];
    assert_eq!(
        layouttk::geometry::normalize_ring(triangle.clone()).unwrap(),
        std::slice::from_ref(&triangle)
    );
    let mut mask = Layout::new("WIDE", 1e-9).unwrap();
    mask.add_cell("TOP")
        .unwrap()
        .elements
        .push(Element::Polygon {
            layer: Layer {
                number: 1,
                datatype: 0,
            },
            points: triangle,
        });
    if let Ok(index) = SceneIndex::new(mask) {
        assert!(index.viewer_3d(None, None, Default::default()).is_err());
    }
}

#[test]
#[cfg(feature = "cli")]
fn selected_cli_mesh_and_report_match_the_rust_api() {
    let dir = tempfile::tempdir().unwrap();
    let file = |name: &str| dir.path().join(name);
    let layout = tiles(4);
    layouttk::write(&layout, file("tiles.oas")).unwrap();
    let stack = [LayerHeight {
        layer: [21, 2],
        bottom_nm: -3.5,
        thickness_nm: 8.25,
    }];
    std::fs::write(file("stack.json"), serde_json::to_vec(&stack).unwrap()).unwrap();
    let index = SceneIndex::new(layout).unwrap();
    let window = Window::new(point(-10, -2), point(5, 18)).unwrap();
    let expected = index
        .viewer_3d(
            None,
            Some(window),
            Viewer3dOptions {
                stack: Some(&stack),
                ..Default::default()
            },
        )
        .unwrap();
    let run = |args: &[&str]| {
        std::process::Command::new(env!("CARGO_BIN_EXE_layouttk"))
            .current_dir(dir.path())
            .args(["view", "3d", "tiles.oas"])
            .args(args)
            .output()
            .unwrap()
    };
    let args = [
        "tiles.html",
        "--window=-10,-2,5,18",
        "--read-layers",
        "--layer",
        "21/2",
        "--stack",
        "stack.json",
        "--format",
        "json",
    ];
    let output = run(&args);
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let data: Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(data["report"]["view3d"], json!(expected.report));
    assert_eq!(
        std::fs::read(file("tiles.html")).unwrap(),
        expected.as_bytes()
    );
    assert!(!run(&args).status.success());
    std::fs::write(file("stack.json"), vec![b' '; 1024 * 1024 + 1]).unwrap();
    for args in [
        &["bad.html", "--stack", "stack.json"][..],
        &["bad.html", "--read-layers"],
        &["bad.html", "--layer", "40/1"],
        &["bad.html", "--limit", "1"],
        &["bad.html", "--cell", "absent"],
        &["bad.html", "--window=10,0,10,1"],
    ] {
        assert!(!run(args).status.success(), "{args:?}");
        assert!(!file("bad.html").exists());
    }
    assert_eq!(
        std::fs::read(file("tiles.html")).unwrap(),
        expected.as_bytes()
    );
}

#[test]
fn contact_arrays_merge_touching_and_overlapping_boxes() {
    for (step, count, width) in [
        (20, 2048, 12 * 1024),
        (12, 2, 12 * 1024),
        (8, 2, 8 * 1023 + 12),
    ] {
        let mut layout = tiles(1024);
        if let Element::Reference {
            array: Some(layouttk::Repetition::Regular(array)),
            ..
        } = &mut layout.cells[1].elements[0]
        {
            array.column_step = point(step, 0);
        } else {
            unreachable!()
        }
        let index = SceneIndex::new(layout).unwrap();
        let solids = index
            .solids_3d(None, None, Viewer3dOptions::default())
            .unwrap();
        let layer = &solids.layers[0];
        assert_eq!(layer.shapes, 2048);
        assert_eq!(layer.contours().len(), count);
        assert_eq!(layer.twice_area(), 2 * 2 * 8 * width);
        assert!(layer.only_boxes());
        assert_eq!(layer.triangles().unwrap().len(), 2 * count);
        let scene = index
            .viewer_3d(None, None, Viewer3dOptions::default())
            .unwrap();
        assert_eq!(scene.report.triangles, 12 * count);
    }
}
