//! Local edits must neither materialize whole arrays nor touch other occurrences.
use layouttk::{
    Array, Element, Layer, Layout, Point, Property, Repetition, Transform,
    hierarchy::{scene::SceneIndex, select::Filter},
    polygon_edit::{PolygonEdit, PolygonPath},
};

const WINDOW: [i64; 4] = [-5000, -5000, 5000, 5000];
fn at(x: i64, y: i64) -> Point {
    Point { x, y }
}
fn regular(cols: u32, rows: u32) -> Repetition {
    Repetition::Regular(Array {
        columns: cols,
        rows,
        column_step: at(1000, 100),
        row_step: at(-50, 1000),
    })
}
fn fixture(outer: Option<Repetition>, inner: Option<Repetition>) -> Layout {
    let mut db = Layout::new("VARIANT", 1e-9).unwrap();
    for name in ["TOP", "MID", "D", "MID_U1"] {
        db.add_cell(name).unwrap();
    }
    let prop = vec![Property::gds(7, b"keep".to_vec())];
    db.add_element(
        "TOP",
        Element::Reference {
            cell: "MID".into(),
            origin: at(-150, -100),
            array: outer,
            transform: Transform {
                angle_deg: 90.,
                reflect_x: true,
                ..Transform::default()
            },
        }
        .with_properties(prop.clone()),
    )
    .unwrap();
    db.add_element(
        "MID",
        Element::Reference {
            cell: "D".into(),
            origin: at(7, 22),
            array: None,
            transform: Transform::default(),
        },
    )
    .unwrap();
    let mut shape = Element::Polygon {
        layer: Layer {
            number: 7,
            datatype: 2,
        },
        points: vec![at(0, 0), at(15, 0), at(15, 6), at(0, 6)],
    }
    .with_properties(prop.clone());
    shape.set_repetition(inner).unwrap();
    db.add_element("D", shape).unwrap();
    db.cells[1].properties = prop.clone();
    db.cells[2].name_properties = prop;
    db
}

fn change(delete: bool) -> PolygonEdit {
    let expected = vec![[0, 0], [15, 0], [15, 6], [0, 6]];
    if delete {
        PolygonEdit::Delete {
            cell: "D".into(),
            element: 0,
            layer: [7, 2],
            expected,
        }
    } else {
        PolygonEdit::Replace {
            cell: "D".into(),
            element: 0,
            layer: [7, 2],
            expected,
            points: vec![[0, 0], [15, 0], [18, 6], [0, 6]],
        }
    }
}
fn path(i: u64, j: u64) -> PolygonPath {
    vec![
        ("TOP".into(), 0, i),
        ("MID".into(), 0, 0),
        ("D".into(), 0, j),
    ]
}

fn geometry(index: &SceneIndex) -> Vec<Vec<[i64; 2]>> {
    let view = index.render("TOP", WINDOW, None, 0.1, 1000).unwrap();
    assert!(!view.truncated);
    let mut polygons: Vec<_> = view.items.into_iter().map(|item| item.points).collect();
    polygons.sort();
    polygons
}

#[test]
fn single_occurrence_partitions_nested_arrays_and_undo_restores_every_record() {
    let db = fixture(
        Some(regular(3, 3)),
        Some(Repetition::Offsets(vec![at(40, 0), at(-40, 0)])),
    );
    let mut index = SceneIndex::new(db.clone()).unwrap();
    let source = index.render("TOP", WINDOW, None, 0.1, 1000).unwrap();
    let source_paths: std::collections::BTreeSet<_> = source
        .items
        .iter()
        .map(|s| s.occurrence.clone().unwrap())
        .collect();
    assert_eq!(source_paths.len(), 27);
    assert_eq!(
        source_paths,
        db.select("TOP", &Filter::default(), 1000, 100)
            .unwrap()
            .records
            .into_iter()
            .map(|hit| hit.path)
            .collect()
    );
    assert!(
        index
            .render("MID", WINDOW, None, 0.1, 1000)
            .unwrap()
            .items
            .iter()
            .all(|i| i.occurrence.is_none())
    );
    for ordinal in 0..9 {
        for member in 0..3 {
            for delete in [false, true] {
                let key = path(ordinal, member);
                let mut expected: Vec<_> = source
                    .items
                    .iter()
                    .filter_map(|hit| {
                        let mut points = hit.points.clone();
                        if hit.occurrence.as_ref() == Some(&key) {
                            if delete {
                                return None;
                            }
                            // Mirror X, then rotate 90 degrees. Local +3 X becomes +3 Y.
                            points[2][1] += 3;
                        }
                        Some(points)
                    })
                    .collect();
                expected.sort();
                let draft = index.stage_polygon_at(&change(delete), &key).unwrap();
                let outcome = draft.delta().instance().unwrap();
                assert_eq!(outcome.created_cells, ["MID_U2", "D_U3"]);
                assert_eq!(outcome.split_groups, 2);
                assert_eq!(outcome.path.is_none(), delete);
                let after = draft.scene().layout().clone();
                assert_eq!(geometry(draft.scene()), expected);
                assert_eq!(after.cells.len(), 6);
                assert_eq!(after.cells[1..4], db.cells[1..4]);
                assert_eq!(after.cells[4].properties, db.cells[1].properties);
                assert_eq!(after.cells[5].name_properties, db.cells[2].name_properties);
                assert!(after.cells[0].elements.len() <= 5);
                assert!(
                    after.cells[0]
                        .elements
                        .iter()
                        .all(|e| e.properties() == db.cells[0].elements[0].properties())
                );
                assert!(
                    after.cells[5]
                        .elements
                        .iter()
                        .all(|e| e.properties() == db.cells[2].elements[0].properties())
                );
                if let Some(p) = &outcome.path {
                    assert_eq!(p[0], ("TOP".into(), 0, 0));
                    assert_eq!(p[2], ("D_U3".into(), 0, 0));
                    assert!(
                        draft
                            .scene()
                            .render("TOP", WINDOW, None, 0.1, 1000)
                            .unwrap()
                            .items
                            .iter()
                            .any(|s| s.occurrence.as_ref() == Some(p))
                    );
                }
                let delta = draft.commit();
                assert!(index.stage_replay(&delta, false).is_err());
                drop(index.stage_replay(&delta, true).unwrap());
                assert_eq!(index.layout(), &after);
                assert_eq!(geometry(&index), expected);
                index.stage_replay(&delta, true).unwrap().commit();
                assert_eq!(index.layout(), &db);
                assert!(index.bounds("D_U3").is_err());
                index.stage_replay(&delta, false).unwrap().commit();
                assert_eq!(geometry(&index), expected);
                index.stage_replay(&delta, true).unwrap().commit();
            }
        }
    }
}

#[test]
fn huge_regular_reference_stays_compact_and_rejects_ambiguous_or_stale_paths() {
    let mut db = fixture(Some(regular(10_000, 10_000)), None);
    let original = db.clone();
    for bad in [
        vec![],
        path(100_000_000, 0),
        path(0, 1),
        path(0, 0)[1..].to_vec(),
        vec![("TOP".into(), 0, 0), ("D".into(), 0, 0)],
    ] {
        assert!(db.edit_polygon_at(&change(false), &bad).is_err());
        assert_eq!(db, original);
    }
    let hit = path(50_005_000, 0);
    let outcome = db.edit_polygon_at(&change(false), &hit).unwrap();
    assert_eq!(outcome.split_groups, 1);
    assert_eq!(db.cells[0].elements.len(), 5);
    let count: u64 = db.cells[0]
        .elements
        .iter()
        .map(|e| match e.unadorned() {
            Element::Reference { array, .. } => array.as_ref().map_or(1, Repetition::count),
            _ => panic!(),
        })
        .sum();
    assert_eq!(count, 100_000_000);
    assert!(db.edit_polygon_at(&change(false), &hit).is_err());
    db.validate().unwrap();
}
#[test]
fn offset_zero_rebases_survivors_and_unique_ancestors_keep_names() {
    let mut db = fixture(None, Some(Repetition::Offsets(vec![at(-40, 1), at(30, 9)])));
    let hit = path(0, 0);
    let outcome = db.edit_polygon_at(&change(true), &hit).unwrap();
    assert!(outcome.created_cells.is_empty());
    assert_eq!(outcome.cell, "D");
    assert_eq!(outcome.split_groups, 1);
    let shape = &db.cells[2].elements[0];
    let Element::Repeated { array, .. } = shape.unadorned() else {
        panic!()
    };
    assert_eq!(array, &Repetition::Offsets(vec![at(70, 8)]));
    assert_eq!(db.polygon_info("D", 0).unwrap().points[0], [-40, 1]);
    assert_eq!(shape.properties(), [Property::gds(7, b"keep".to_vec())]);
}

#[test]
fn overflow_or_uncommitted_edit_keeps_cell_names_and_previous_history() {
    let mut db = fixture(Some(Repetition::Offsets(vec![at(100, 30)])), None);
    let Element::Reference {
        origin, transform, ..
    } = db.cells[0].elements[0].unadorned_mut()
    else {
        panic!()
    };
    *origin = at(i64::MAX - 122, 0);
    *transform = Transform::default();
    let mut index = SceneIndex::new(db.clone()).unwrap();
    let add = PolygonEdit::Add {
        cell: "TOP".into(),
        layer: [5, 6],
        points: vec![[0, 0], [12, 0], [0, 5]],
    };
    let normal = index.stage_polygon(&add).unwrap().commit();
    let before = index.layout().clone();
    assert!(index.stage_polygon_at(&change(false), &path(1, 0)).is_err());
    assert_eq!(index.layout(), &before);
    assert!(!index.cell_is_referenced("D_U3"));
    drop(index.stage_polygon_at(&change(false), &path(0, 0)).unwrap());
    assert_eq!(index.layout(), &before);
    index.stage_replay(&normal, true).unwrap().commit();
    assert_eq!(index.layout(), &db);
    assert_eq!(index.bounds("TOP").unwrap().unwrap()[2], i64::MAX);
}

#[test]
fn occurrence_budget_and_offset_overflow_are_atomic() {
    let mut db = fixture(Some(regular(2, 2)), None);
    db.cells[1]
        .properties
        .push(Property::gds(1, vec![0; 16 * 1024 * 1024]));
    assert!(
        db.edit_polygon_at(&change(false), &path(0, 0))
            .unwrap_err()
            .to_string()
            .contains("copy budget")
    );
    assert_eq!(db.cells.len(), 4);
    assert_eq!(db.cells[0].elements.len(), 1);
    let mut db = fixture(
        None,
        Some(Repetition::Offsets(vec![at(i64::MIN, 0), at(i64::MAX, 0)])),
    );
    let before = db.clone();
    assert!(db.edit_polygon_at(&change(true), &path(0, 0)).is_err());
    assert_eq!(db, before);
}

#[test]
fn only_the_shared_suffix_of_two_separate_references_is_copied() {
    let mut db = fixture(None, None);
    let mut sibling = db.cells[1].elements[0].clone();
    let Element::Reference { origin, .. } = sibling.unadorned_mut() else {
        panic!()
    };
    *origin = at(77, 22);
    db.cells[1].elements.push(sibling);
    let original = db.clone();
    let mut key = path(0, 0);
    key[1].1 = 1;
    let outcome = db.edit_polygon_at(&change(false), &key).unwrap();
    assert_eq!(outcome.created_cells, ["D_U1"]);
    assert_eq!(original.cells[0], db.cells[0]);
    assert_eq!(original.cells[1].elements[0], db.cells[1].elements[0]);
    assert_eq!(original.cells[2], db.cells[2]);
    assert_eq!(db.polygon_info("D_U1", 0).unwrap().points[2], [18, 6]);
}

#[test]
fn orphan_cell_names_and_metadata_survive_isolation_and_oasis_readback() {
    let mut db = fixture(Some(regular(2, 1)), None);
    db.table_properties.push(layouttk::TableProperties {
        entry: layouttk::TableEntry::CellName("MID_U2".into()),
        properties: vec![Property::gds(7, b"orphan".to_vec())],
        reference: Some(9),
    });
    let result = db.edit_polygon_at(&change(false), &path(1, 0)).unwrap();
    assert_eq!(result.created_cells, ["MID_U3", "D_U4"]);
    let folder = tempfile::tempdir().unwrap();
    let file = folder.path().join("variant.oas");
    layouttk::write(&db, &file).unwrap();
    let reopened = layouttk::read(file, None).unwrap();
    assert_eq!(reopened.table_properties, db.table_properties);
    assert_eq!(
        reopened.cells[5].name_properties,
        db.cells[2].name_properties
    );
    assert_eq!(reopened.cells[4].properties, db.cells[1].properties);
}

fn assert_current_index(scene: &SceneIndex) {
    let fresh = SceneIndex::new(scene.layout().clone()).unwrap();
    assert_eq!(geometry(scene), geometry(&fresh));
    for cell in &scene.layout().cells {
        let name = &cell.name;
        assert_eq!(scene.bounds(name).unwrap(), fresh.bounds(name).unwrap());
        assert_eq!(
            scene.cell_is_referenced(name),
            fresh.cell_is_referenced(name)
        );
        assert!(
            scene
                .dependencies(name)
                .unwrap()
                .eq(fresh.dependencies(name).unwrap())
        );
    }
}

#[test]
fn successive_splits_recount_incoming_edges_and_survive_replay() {
    let mut initial = fixture(None, None);
    let mut sibling = initial.cells[0].elements[0].clone();
    let Element::Reference { origin, .. } = sibling.unadorned_mut() else {
        unreachable!()
    };
    *origin = at(900, 500);
    initial.cells[0].elements.push(sibling);
    // Same target reached by two records from the same parent.
    let mut scene = SceneIndex::new(initial.clone()).unwrap();
    let first = scene
        .stage_polygon_at(&change(false), &path(0, 0))
        .unwrap()
        .commit();
    assert_eq!(first.instance().unwrap().created_cells, ["MID_U2", "D_U3"]);
    assert_current_index(&scene);
    let mut other = path(0, 0);
    other[0].1 = 1;
    let second = scene
        .stage_polygon_at(&change(false), &other)
        .unwrap()
        .commit();
    assert!(second.instance().unwrap().created_cells.is_empty());
    assert_current_index(&scene);
    for (delta, reverse) in [
        (&second, true),
        (&first, true),
        (&first, false),
        (&second, false),
        (&second, true),
        (&first, true),
    ] {
        scene.stage_replay(delta, reverse).unwrap().commit();
        assert_current_index(&scene);
    }
    assert_eq!(scene.layout(), &initial);
}

#[test]
fn a_repeated_shape_without_shared_cells_refreshes_all_survivor_indices() {
    for delete in [false, true] {
        let db = fixture(None, Some(regular(3, 3)));
        let mut scene = SceneIndex::new(db.clone()).unwrap();
        let edit = scene
            .stage_polygon_at(&change(delete), &path(0, 4))
            .unwrap()
            .commit();
        let result = edit.instance().unwrap();
        assert_eq!(result.split_groups, 1);
        assert!(result.created_cells.is_empty());
        assert_current_index(&scene);
        scene.stage_replay(&edit, true).unwrap().commit();
        assert_current_index(&scene);
        assert_eq!(scene.layout(), &db);
    }
}
