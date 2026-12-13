//! Desktop viewport queries must preserve source identities without flattening arrays.
use layouttk::{
    Array, Element, Layer, Layout, PathEnds, Point, Repetition, Transform,
    hierarchy::scene::SceneIndex,
};
use std::collections::BTreeSet;

const CORE: Layer = Layer {
    number: 1,
    datatype: 0,
};
const PIN: Layer = Layer {
    number: 1,
    datatype: 10,
};

fn point(x: i64, y: i64) -> Point {
    Point { x, y }
}

fn chip() -> Layout {
    let mut layout = Layout::new("MASK", 1e-9).unwrap();
    layout.add_cell("TOP").unwrap();
    layout.add_cell("DEVICE").unwrap();
    layout
        .add_element(
            "DEVICE",
            Element::Polygon {
                layer: CORE,
                points: vec![point(0, 0), point(10, 0), point(10, 8), point(0, 8)],
            },
        )
        .unwrap();
    layout
}

fn reference(cell: &str, origin: Point, angle_deg: f64, array: Option<Repetition>) -> Element {
    Element::Reference {
        cell: cell.into(),
        origin,
        transform: Transform {
            angle_deg,
            ..Transform::default()
        },
        array,
    }
}

#[test]
fn nested_shapes_and_labels_keep_source_and_placed_coordinates() {
    let mut layout = chip();
    layout.add_cell("BLOCK").unwrap();
    layout
        .add_element(
            "DEVICE",
            Element::Text {
                layer: PIN,
                origin: point(3, 5),
                text: "opt1".into(),
                style: None,
                text_reference: None,
            },
        )
        .unwrap();
    layout
        .add_element("BLOCK", reference("DEVICE", point(11, -7), 0., None))
        .unwrap();
    layout
        .add_element("TOP", reference("BLOCK", point(100, 200), 90., None))
        .unwrap();
    let index = SceneIndex::new(layout).unwrap();
    let window = [90, 200, 120, 230];
    assert_eq!(index.bounds("TOP").unwrap(), Some([99, 211, 107, 221]));
    let scene = index.render("TOP", window, None, 0.1, 10).unwrap();
    assert!(!scene.truncated);
    assert_eq!(scene.items.len(), 2);
    let shape = scene.items.iter().find(|s| s.kind == "polygon").unwrap();
    assert_eq!(shape.cell, "DEVICE");
    assert_eq!(shape.element, 0);
    assert!(shape.path.contains("BLOCK"));
    assert_eq!(shape.local_bounds, Some([0, 0, 10, 8]));
    assert_eq!(shape.points, [[107, 211], [107, 221], [99, 221], [99, 211]]);
    let labels = BTreeSet::from([PIN]);
    let selected = index.render("TOP", window, Some(&labels), 0.1, 10).unwrap();
    let [label] = selected.items.as_slice() else {
        panic!("expected one pin")
    };
    assert_eq!(label.kind, "text");
    assert_eq!(label.layer, [1, 10]);
    assert_eq!(label.element, 1);
    assert_eq!(label.text.as_deref(), Some("opt1"));
    assert_eq!(label.points, [[102, 214]]);
    let limited = index.render("TOP", window, None, 0.1, 1).unwrap();
    assert_eq!(limited.items.len(), 1);
    assert!(limited.truncated);
}

#[test]
fn huge_array_shows_an_overview_then_resolves_individual_placements() {
    let mut layout = chip();
    let array = Repetition::Regular(Array {
        columns: 10_000,
        rows: 10_000,
        column_step: point(40, 0),
        row_step: point(0, 30),
    });
    layout
        .add_element("TOP", reference("DEVICE", point(0, 0), 0., Some(array)))
        .unwrap();
    let index = SceneIndex::new(layout).unwrap();
    let full = [0, 0, 399_970, 299_978];
    assert_eq!(index.bounds("TOP").unwrap(), Some(full));
    let overview = index.render("TOP", full, None, 500., 20).unwrap();
    assert!(overview.items.iter().any(|item| item.kind == "proxy"));
    let hidden = BTreeSet::from([PIN]);
    assert!(
        index
            .render("TOP", full, Some(&hidden), 500., 20)
            .unwrap()
            .items
            .is_empty()
    );
    let (x, y) = (9234 * 40, 5678 * 30);
    let detail = index
        .render("TOP", [x - 1, y - 1, x + 11, y + 9], None, 1., 20)
        .unwrap();
    assert!(!detail.truncated);
    let [shape] = detail.items.as_slice() else {
        panic!("expected one occurrence")
    };
    assert_eq!(shape.kind, "polygon");
    assert_eq!(shape.points[0], [x, y]);
    assert!(shape.path.contains("[9234,5678]"), "{}", shape.path);
}

#[test]
fn invalid_viewports_budgets_and_overflow_fail_cleanly() {
    let index = SceneIndex::new(chip()).unwrap();
    let window = [0, 0, 20, 20];
    assert!(index.render("UNKNOWN", window, None, 1., 10).is_err());
    assert!(index.render("DEVICE", [0, 0, 0, 5], None, 1., 10).is_err());
    for scale in [0., -1., f64::NAN, f64::INFINITY] {
        assert!(index.render("DEVICE", window, None, scale, 10).is_err());
    }
    for limit in [0, 100_001] {
        assert!(index.render("DEVICE", window, None, 1., limit).is_err());
    }
    let mut layout = chip();
    layout
        .add_element("TOP", reference("DEVICE", point(i64::MAX, 0), 0., None))
        .unwrap();
    assert!(
        SceneIndex::new(layout)
            .and_then(|index| index.bounds("TOP"))
            .is_err()
    );
}

#[test]
fn repeated_paths_use_local_stroke_bounds_and_original_offset_index() {
    let mut layout = chip();
    let mut line = Element::Path {
        layer: PIN,
        points: vec![point(0, 0), point(12, 0)],
        width: 4,
    };
    line.set_repetition(Some(Repetition::Offsets(vec![
        point(120, 20),
        point(-40, 30),
    ])))
    .unwrap();
    layout.add_element("DEVICE", line).unwrap();
    layout
        .add_element("TOP", reference("DEVICE", point(100, 200), 90., None))
        .unwrap();
    let index = SceneIndex::new(layout).unwrap();
    let frame = index
        .render("TOP", [68, 160, 72, 172], None, 0.5, 20)
        .unwrap();
    assert_eq!(frame.items.len(), 1);
    let path = &frame.items[0];
    assert!(path.path.ends_with("[2]"));
    assert_eq!(path.local_bounds, Some([0, -2, 12, 2]));
    assert_eq!(path.kind, "path");
    assert!(path.points.contains(&[68, 160]));
    assert!(path.points.contains(&[72, 172]));
    // The broad phase pads paths to guard joins. A nearby empty box must still be empty.
    assert!(
        index
            .render("TOP", [72, 160, 75, 172], None, 0.5, 20)
            .unwrap()
            .items
            .is_empty()
    );
}

#[test]
fn spatial_sort_preserves_record_ids_and_repeated_queries_are_independent() {
    let mut layout = chip();
    for i in (0..128).rev() {
        layout
            .add_element(
                "TOP",
                Element::Circle {
                    layer: CORE,
                    center: point(i * 100, 10),
                    radius: 10,
                },
            )
            .unwrap();
    }
    let index = SceneIndex::new(layout).unwrap();
    for n in [120, 1, 127, 0, 120] {
        let x = n * 100;
        let frame = index
            .render("TOP", [x - 10, 0, x + 10, 20], None, 1., 1)
            .unwrap();
        assert_eq!(frame.items.len(), 1);
        assert!(!frame.truncated);
        let item = &frame.items[0];
        assert_eq!(item.element, 127 - n as usize);
        assert_eq!(item.kind, "circle");
        assert_eq!(item.local_bounds, Some([x - 10, 0, x + 10, 20]));
    }
}

fn placed_device(layout: &mut Layout, magnification: f64, columns: u32, pitch: i64) {
    let array = (columns > 1).then(|| {
        Repetition::Regular(Array {
            columns,
            rows: 1,
            column_step: point(pitch, 0),
            row_step: point(0, 0),
        })
    });
    layout
        .add_element(
            "TOP",
            Element::Reference {
                cell: "DEVICE".into(),
                origin: point(0, 0),
                array,
                transform: Transform {
                    magnification,
                    ..Transform::default()
                },
            },
        )
        .unwrap();
}

#[test]
fn scaled_paths_coalesce_vertices_and_skip_only_fully_collapsed_spines() {
    for collapsed in [false, true] {
        let mut layout = chip();
        let path = |end| Element::Path {
            layer: PIN,
            points: vec![point(0, 0), point(1, 0), point(end, 0)],
            width: 10,
        };
        if collapsed {
            layout.add_element("DEVICE", path(2)).unwrap();
        }
        layout.add_element("DEVICE", path(100)).unwrap();
        placed_device(&mut layout, 0.1, 1, 0);
        let frame = SceneIndex::new(layout)
            .unwrap()
            .render(
                "TOP",
                [-1, -2, 12, 2],
                Some(&BTreeSet::from([PIN])),
                0.1,
                10,
            )
            .unwrap();
        assert_eq!(frame.truncated, collapsed);
        assert_eq!(frame.items.len(), 1);
        let line = &frame.items[0];
        assert_eq!(line.kind, "path");
        assert_eq!(line.local_bounds, Some([0, -5, 100, 5]));
        assert!(line.points.contains(&[10, 1]));
    }
}

#[test]
fn repeated_round_caps_share_local_extents_and_respect_each_frames_layers() {
    let mut layout = chip();
    layout
        .add_element(
            "DEVICE",
            Element::ExtendedPath {
                layer: PIN,
                points: vec![point(0, 0), point(20_000_000, 0)],
                width: 10_000_000,
                absolute_width: false,
                ends: PathEnds::Round,
            },
        )
        .unwrap();
    placed_device(&mut layout, 1., 500, 40_000_000);
    let index = SceneIndex::new(layout).unwrap();
    let window = [-6_000_000, -6_000_000, 20_000_000_000, 6_000_000];
    for layer in [PIN, CORE, PIN] {
        let frame = index
            .render(
                "TOP",
                window,
                Some(&BTreeSet::from([layer])),
                1_000_000.,
                501,
            )
            .unwrap();
        assert!(!frame.truncated);
        assert_eq!(frame.items.len(), 500);
        for item in frame.items {
            assert_eq!(item.layer, [layer.number, layer.datatype]);
            if layer == PIN {
                assert!(item.points.len() < 100);
                assert_eq!(
                    item.local_bounds,
                    Some([-5_000_000, -5_000_000, 25_000_000, 5_000_000])
                );
            }
        }
    }
}

#[test]
fn candidate_budget_counts_raw_vertices_before_grid_collapse() {
    let mut layout = chip();
    layout
        .add_element(
            "DEVICE",
            Element::Path {
                layer: PIN,
                points: (0..10_000).map(|x| point(x, 0)).collect(),
                width: 2_000,
            },
        )
        .unwrap();
    // 3 million input vertices, but only 11 distinct spine points per placement.
    placed_device(&mut layout, 0.001, 300, 40);
    let frame = SceneIndex::new(layout)
        .unwrap()
        .render(
            "TOP",
            [-1, -2, 12_000, 2],
            Some(&BTreeSet::from([PIN])),
            1.,
            301,
        )
        .unwrap();
    assert!(frame.truncated);
    assert!((1..=200).contains(&frame.items.len()));
    assert!(frame.items.iter().all(|item| item.points.len() <= 22));
}
