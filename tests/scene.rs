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

#[test]
fn svg_uses_exact_array_members_even_when_the_view_has_only_proxies() {
    use layouttk::{file_workflows::Window, hierarchy::scene::SvgOptions};
    let mut layout = chip();
    let array = Array {
        columns: 10_000,
        rows: 10_000,
        column_step: point(20, 0),
        row_step: point(0, 20),
    };
    layout
        .add_element(
            "TOP",
            reference("DEVICE", point(0, 0), 0., Some(Repetition::Regular(array))),
        )
        .unwrap();
    let index = SceneIndex::new(layout).unwrap();
    let scene = index.render("TOP", [1, 1, 43, 28], None, 50., 100).unwrap();
    assert!(scene.items.iter().any(|item| item.kind == "proxy"));
    let window = Window::new(point(1, 1), point(43, 28)).unwrap();
    let svg = index
        .svg_clip("TOP", window, SvgOptions::default())
        .unwrap();
    assert_eq!(svg.report.paths, 6);
    assert_eq!(svg.report.vertices, 24);
    let xml = std::str::from_utf8(svg.as_bytes()).unwrap();
    assert!(xml.contains("viewBox=\"0 0 42 27\""));
    assert!(!xml.contains("proxy"));
    assert!(
        index
            .svg_clip(
                "TOP",
                window,
                SvgOptions {
                    limit: 5,
                    ..Default::default()
                }
            )
            .is_err()
    );
    let empty = BTreeSet::new();
    assert!(
        index
            .svg_clip(
                "TOP",
                window,
                SvgOptions {
                    layers: Some(&empty),
                    ..Default::default()
                }
            )
            .is_err()
    );
    let blank = Window::new(point(11, 11), point(19, 19)).unwrap();
    assert!(index.svg_clip("TOP", blank, SvgOptions::default()).is_err());
}

#[test]
fn svg_preserves_local_precision_and_escapes_display_text() {
    use layouttk::{file_workflows::Window, hierarchy::scene::SvgOptions};
    let mut layout = chip();
    let base = 1_i64 << 60;
    layout
        .add_element("TOP", reference("DEVICE", point(base, -base), 0., None))
        .unwrap();
    layout
        .add_element(
            "TOP",
            Element::Text {
                layer: PIN,
                origin: point(base + 7, -base + 4),
                text: "<script>&".into(),
                style: None,
                text_reference: None,
            },
        )
        .unwrap();
    let index = SceneIndex::new(layout).unwrap();
    let window = Window::new(point(base, -base), point(base + 20, -base + 30)).unwrap();
    let svg = index
        .svg_clip(
            "TOP",
            window,
            SvgOptions {
                transparent: true,
                ..Default::default()
            },
        )
        .unwrap();
    let xml = std::str::from_utf8(svg.as_bytes()).unwrap();
    assert!(xml.contains("x=\"7\" y=\"26\""));
    assert!(!xml.contains("<script>") && xml.contains("&lt;script&gt;&amp;"));
    assert!(!xml.contains("background"));
    let svg = index
        .svg_clip(
            "TOP",
            window,
            SvgOptions {
                labels: false,
                ..Default::default()
            },
        )
        .unwrap();
    assert_eq!(svg.report.labels, 0);
    assert!(
        std::str::from_utf8(svg.as_bytes())
            .unwrap()
            .contains("M0,30L10,30L10,22L0,22Z")
    );
}
/// Re-opened and incrementally updated views must agree even when their
/// spatial trees split at different coordinates.
fn matches_rebuild(scene: &SceneIndex) {
    use layouttk::{file_workflows::Window, hierarchy::scene::SvgOptions};
    let rebuilt = SceneIndex::new(scene.layout().clone()).unwrap();
    let window = Window::new(point(-4000, -4000), point(4000, 4000)).unwrap();
    for cell in &scene.layout().cells {
        assert_eq!(
            scene.bounds(&cell.name).unwrap(),
            rebuilt.bounds(&cell.name).unwrap()
        );
        assert_eq!(
            scene.cell_is_referenced(&cell.name),
            scene.layout().cell_is_referenced(&cell.name)
        );
        for area in [
            [-4000, -4000, 4000, 4000],
            [0, 0, 200, 20],
            [-110, 10, 0, 300],
        ] {
            let shapes = |index: &SceneIndex| {
                let frame = index.render(&cell.name, area, None, 0.1, 10000).unwrap();
                assert!(!frame.truncated);
                let mut items = frame
                    .items
                    .into_iter()
                    .map(|i| (i.path, i.cell, i.element, i.points, i.local_bounds))
                    .collect::<Vec<_>>();
                items.sort();
                items
            };
            assert_eq!(shapes(scene), shapes(&rebuilt));
        }
        if scene.bounds(&cell.name).unwrap().is_some() {
            let svg = |index: &SceneIndex| {
                index
                    .svg_clip(&cell.name, window, SvgOptions::default())
                    .unwrap()
                    .as_bytes()
                    .to_vec()
            };
            assert!(svg(scene) == svg(&rebuilt), "SVG changed for {}", cell.name);
        }
    }
}

#[test]
fn indexed_vertex_edits_move_repeated_polygons_across_branches_and_undo_exactly() {
    use layouttk::polygon_edit::PolygonEdit;
    let mut db = chip();
    let record = db.cells[1].elements[0].clone();
    db.cells[1].elements[0] = Element::Repeated {
        element: Box::new(record),
        array: Repetition::Offsets(vec![point(-30, 8), point(63, 39)]),
    };
    for i in 0..61 {
        let x = i * 10 - 300;
        db.add_element(
            "DEVICE",
            Element::Polygon {
                layer: PIN,
                points: vec![point(x, 10), point(x + 8, 10), point(x + 5, 25)],
            },
        )
        .unwrap();
    }
    db.add_cell("PAIR").unwrap();
    db.add_element("PAIR", reference("DEVICE", point(1, 7), 90.0, None))
        .unwrap();
    db.add_element("PAIR", reference("DEVICE", point(8, 0), 180.0, None))
        .unwrap();
    db.add_element("TOP", reference("PAIR", point(0, 10), 270.0, None))
        .unwrap();
    db.add_element("TOP", reference("DEVICE", point(9, 8), 0.0, None))
        .unwrap();
    let mut scene = SceneIndex::new(db.clone()).unwrap();
    assert_eq!(
        scene.dependencies("PAIR").unwrap().collect::<Vec<_>>(),
        ["DEVICE"]
    );
    let mut history = Vec::new();
    for x in [-980, 1171, -350, -80, 90, 10] {
        let info = scene.polygon_info("DEVICE", 0).unwrap();
        assert!(info.repeated && info.referenced);
        let change = PolygonEdit::Replace {
            cell: info.cell,
            element: 0,
            layer: info.layer,
            expected: info.points,
            points: vec![[x, -30], [x + 10, -30], [x + 15, 40], [x, 40]],
        };
        let guard = scene.stage_polygon(&change).unwrap();
        matches_rebuild(guard.scene());
        history.push(guard.commit());
        assert!(scene.stage_polygon(&change).is_err());
    }
    let edited = scene.layout().clone();
    assert!(scene.stage_replay(&history[0], true).is_err());
    for delta in history.iter().rev() {
        scene.stage_replay(delta, true).unwrap().commit();
        matches_rebuild(&scene);
    }
    assert_eq!(scene.layout(), &db);
    let mut other = SceneIndex::new(db).unwrap();
    assert!(other.stage_replay(&history[0], false).is_err());
    for delta in &history {
        scene.stage_replay(delta, false).unwrap().commit();
    }
    assert_eq!(scene.layout(), &edited);
    matches_rebuild(&scene);
}

#[test]
fn rollback_reinstates_empty_ancestors_layer_memberships_and_deleted_record_numbers() {
    use layouttk::{
        file_workflows::Window, hierarchy::scene::SvgOptions, polygon_edit::PolygonEdit,
    };
    let mut db = chip();
    db.add_element("TOP", reference("DEVICE", point(1, 2), 0.0, None))
        .unwrap();
    let mut scene = SceneIndex::new(db.clone()).unwrap();
    let erase = PolygonEdit::Delete {
        cell: "DEVICE".into(),
        layer: [1, 0],
        element: 0,
        expected: scene.polygon_info("DEVICE", 0).unwrap().points,
    };
    let insert = PolygonEdit::Add {
        cell: "DEVICE".into(),
        layer: [1, 10],
        points: vec![[10, 0], [12, 0], [11, 1]],
    };
    let has_pin = |scene: &SceneIndex| {
        let window = Window::new(point(-10, -10), point(100, 100)).unwrap();
        scene
            .svg_clip(
                "TOP",
                window,
                SvgOptions {
                    layers: Some(&BTreeSet::from([PIN])),
                    ..Default::default()
                },
            )
            .is_ok()
    };
    {
        let pending = scene.stage_polygon(&insert).unwrap();
        assert!(has_pin(pending.scene()));
    }
    assert!(!has_pin(&scene));
    let removal = scene.stage_polygon(&erase).unwrap().commit();
    assert_eq!(scene.bounds("TOP").unwrap(), None);
    let added = scene.stage_polygon(&insert).unwrap().commit();
    assert_eq!(scene.bounds("TOP").unwrap(), Some([11, 2, 13, 3]));
    drop(scene.stage_replay(&added, true).unwrap());
    assert!(has_pin(&scene));
    scene.stage_replay(&added, true).unwrap().commit();
    scene.stage_replay(&removal, true).unwrap().commit();
    assert_eq!(scene.layout(), &db);
    let first = scene.stage_polygon(&insert).unwrap().commit();
    let second = scene.stage_polygon(&erase).unwrap().commit();
    assert_eq!(scene.polygon_info("DEVICE", 0).unwrap().layer, [1, 10]);
    matches_rebuild(&scene);
    scene.stage_replay(&second, true).unwrap().commit();
    assert_eq!(scene.polygon_info("DEVICE", 1).unwrap().layer, [1, 10]);
    scene.stage_replay(&first, true).unwrap().commit();
    assert_eq!(scene.layout(), &db);
    matches_rebuild(&scene);
}

#[test]
fn overflow_in_a_grandparent_leaves_the_old_index_and_history_usable() {
    use layouttk::polygon_edit::PolygonEdit;
    let mut db = chip();
    db.add_cell("MID").unwrap();
    db.add_element("MID", reference("DEVICE", point(10, 0), 0.0, None))
        .unwrap();
    db.add_element("TOP", reference("MID", point(i64::MAX - 20, 0), 0.0, None))
        .unwrap();
    let mut scene = SceneIndex::new(db.clone()).unwrap();
    let old = scene.bounds("TOP").unwrap();
    let replace = |expected, width| PolygonEdit::Replace {
        cell: "DEVICE".into(),
        layer: [1, 0],
        element: 0,
        expected,
        points: vec![[0, 0], [width, 0], [width, 8], [0, 8]],
    };
    let ring = scene.polygon_info("DEVICE", 0).unwrap().points;
    let saved = scene.stage_polygon(&replace(ring, 9)).unwrap().commit();
    let short = scene.polygon_info("DEVICE", 0).unwrap().points;
    assert!(scene.stage_polygon(&replace(short.clone(), 11)).is_err());
    assert_eq!(scene.polygon_info("DEVICE", 0).unwrap().points, short);
    assert_eq!(scene.bounds("MID").unwrap(), Some([10, 0, 19, 8]));
    assert_eq!(scene.bounds("TOP").unwrap().unwrap()[2], i64::MAX - 1);
    scene.stage_replay(&saved, true).unwrap().commit();
    assert_eq!(scene.layout(), &db);
    assert_eq!(scene.bounds("TOP").unwrap(), old);
}

#[test]
fn selected_layer_reviews_keep_references_palette_and_counts_without_permitting_edits() {
    use layouttk::{Format, layer_scan::LayerScan, polygon_edit::PolygonEdit};
    let mut source = chip();
    source
        .add_element("TOP", reference("DEVICE", point(12, 0), 90.0, None))
        .unwrap();
    source
        .add_element(
            "DEVICE",
            Element::Polygon {
                layer: PIN,
                points: vec![point(3, 4), point(4, 6), point(3, 7)],
            },
        )
        .unwrap();
    let all = SceneIndex::new(source.clone()).unwrap();
    for format in [Format::Gdsii, Format::Oasis] {
        let mut data = Vec::new();
        layouttk::write_to(&source, &mut data, format).unwrap();
        let read = |layers: &[Layer], budget| {
            SceneIndex::read_layers(data.as_slice(), &layers.iter().copied().collect(), budget)
        };
        let budget = 16 * 1024;
        assert!(LayerScan::read_from(data.as_slice(), 0).is_err());
        assert!(LayerScan::read_from(&data[..data.len() - 3], budget).is_err());
        assert!(read(&[PIN], 1).is_err());
        assert!(read(&[], budget).is_err());
        assert!(
            read(
                &[
                    PIN,
                    Layer {
                        number: 2,
                        datatype: 0
                    }
                ],
                budget
            )
            .is_err()
        );
        let mut subset = read(&[PIN], budget).unwrap();
        let counts = LayerScan::read_from(data.as_slice(), budget).unwrap();
        assert_eq!(Some(&counts), subset.layer_scan());
        assert_eq!(counts.layers.len(), 2);
        assert_eq!(counts.layers[1].layer, PIN);
        assert_eq!(counts.layers[1].shapes, 1);
        assert_eq!(counts.references, 1);
        assert_eq!(counts.top_cells, ["TOP"]);
        assert_eq!(
            subset
                .layout()
                .cells
                .iter()
                .map(|cell| cell.elements.len())
                .sum::<usize>(),
            2
        );
        assert_eq!(
            subset.layer_view(None).unwrap().layers()[0].color(),
            all.layer_view(None).unwrap().layers()[1].color()
        );
        let add = PolygonEdit::Add {
            cell: "DEVICE".into(),
            layer: [1, 0],
            points: vec![[0, 0], [2, 0], [2, 3]],
        };
        assert!(subset.stage_polygon(&add).is_err());
    }
}

#[test]
fn scan_does_not_charge_omitted_gds_polygons_and_still_checks_them() {
    use layouttk::{Format, layer_scan::LayerScan};
    let mut source = chip();
    let poly = source.cells[1].elements[0].clone();
    source.cells[1].elements.resize(5000, poly);
    let mut data = Vec::new();
    layouttk::write_to(&source, &mut data, Format::Gdsii).unwrap();
    let scan = LayerScan::read_from(data.as_slice(), 4096).unwrap();
    assert_eq!(scan.layers[0].shapes, 5000);
    assert!(SceneIndex::read_layers(data.as_slice(), &BTreeSet::from([CORE]), 4096).is_err());
    // Change the last X in one BOUNDARY so its ring no longer closes.
    let start = data.windows(4).position(|r| r == [0, 44, 16, 3]).unwrap();
    data[start + 4 + 4 * 8 + 3] = 1;
    assert!(LayerScan::read_from(data.as_slice(), 4096).is_err());
}
