//! A polygon edit must never round large DBUs or partially modify a rejected record.
use layouttk::{Layout, polygon_edit::PolygonEdit};

fn add(points: Vec<[i64; 2]>) -> PolygonEdit {
    PolygonEdit::Add {
        cell: "MASK".into(),
        layer: [7, 3],
        points,
    }
}

#[test]
fn simple_rings_use_exact_orientation_at_full_signed_range() {
    let mut layout = Layout::new("TEST", 1e-9).unwrap();
    layout.add_cell("MASK").unwrap();
    let (lo, hi) = (i64::MIN, i64::MAX);
    let extreme = vec![[lo, hi], [lo, lo], [hi, lo], [hi, hi]];
    assert_eq!(layout.edit_polygon(&add(extreme.clone())).unwrap(), 0);
    let p = layout.polygon_info("MASK", 0).unwrap();
    assert_eq!(p.points, extreme);
    assert_eq!(p.layer, [7, 3]);
    assert!(!p.referenced && !p.repeated);
    let notch = vec![[lo, hi], [lo, lo], [hi, lo], [hi, hi], [hi - 1, hi - 1]];
    assert_eq!(layout.edit_polygon(&add(notch)).unwrap(), 1);
    let before = layout.clone();
    for bad in [
        vec![[lo, hi], [hi, lo], [hi, hi], [lo, lo]], // bow tie
        vec![[0, 1], [0, 2], [0, 3]],                 // collinear
        vec![[1, 1], [2, 1], [1, 3], [1, 1]],         // explicit close
        vec![[0, 0], [0, 2], [0, 1], [4, 0]],         // backtracking
        vec![[0, 0], [6, 0], [6, 6], [3, 0], [0, 6]], // touching
        vec![[0, 0]; 8191],
        vec![[0, 0]; 2],
    ] {
        let rejected = PolygonEdit::Replace {
            cell: p.cell.clone(),
            element: p.element,
            layer: p.layer,
            expected: p.points.clone(),
            points: bad,
        };
        assert!(layout.edit_polygon(&rejected).is_err());
        assert_eq!(layout, before);
    }
}

#[test]
fn original_order_and_layer_are_guarded_and_collinear_points_are_preserved() {
    let mut layout = Layout::new("TEST", 1e-9).unwrap();
    layout.add_cell("MASK").unwrap();
    let ring = vec![[0, 0], [1, 0], [2, 0], [2, 9], [0, 9]];
    layout.edit_polygon(&add(ring.clone())).unwrap();
    let deletion = |expected, layer| PolygonEdit::Delete {
        cell: "MASK".into(),
        element: 0,
        layer,
        expected,
    };
    assert!(
        layout
            .edit_polygon(&deletion(ring.clone(), [7, 0]))
            .is_err()
    );
    let mut moved = ring.clone();
    moved.rotate_left(2);
    assert!(layout.edit_polygon(&deletion(moved, [7, 3])).is_err());
    assert_eq!(layout.polygon_info("MASK", 0).unwrap().points, ring);
    assert_eq!(layout.edit_polygon(&deletion(ring, [7, 3])).unwrap(), 0);
    assert!(layout.cells[0].elements.is_empty());
    assert!(layout.polygon_info("MASK", 0).is_err());
}
