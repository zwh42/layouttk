use layouttk::Layout;

const REPORT: &str = r#"<report-database><top-cell>TOP</top-cell><items>
<item><cell>PAD</cell><category>A.B</category><values>
<value>edge-pair: (-.0001,0;1.0001,0)/(1.0001,2.1;-1e-05,2.1)</value>
<value>text: 'message'</value></values></item>
<item><cell>MISSING</cell><values><value>box: (1,2;3,4)</value></values></item>
<item><cell>TOP</cell><values><value>text: info</value></values></item>
<item><cell>TOP</cell><values><value>box: (1,2;3,4)</value><value>path: (0,0;1,2) w=0.1</value></values></item>
<item><cell>TOP</cell><values><value>polygon: (0,0;2,0;2,2;0,2/0.5,0.5;1,1;0.5,1)</value>
<value>edge: (0,1;1,3)</value></values></item></items></report-database>"#;

fn chip(dbu: f64) -> Layout {
    let mut db = Layout::new("SAMPLE", dbu).unwrap();
    db.add_cell("TOP").unwrap();
    db.add_cell("PAD").unwrap();
    db
}

#[test]
fn local_geometry_outward_rounding_and_pagination() {
    for dbu in [1e-9, 1e-6 / 1000.0] {
        let db = chip(dbu);
        let first = db.review_marker_bytes(REPORT.as_bytes(), 0, 1).unwrap();
        assert_eq!((first.items, first.located, first.unlocated), (5, 2, 3));
        assert_eq!((first.unmatched_cells, first.unsupported_values), (1, 1));
        assert_eq!(first.next_offset, Some(1));
        let a = &first.locations[0];
        assert_eq!(a.cell, "PAD");
        assert_eq!(a.item, 1);
        assert_eq!(a.bounds, [-1, 0, 1001, 2100]);
        assert_eq!(a.window, [-263, -262, 1263, 2362]);
        let last = db.review_marker_bytes(REPORT.as_bytes(), 1, 1).unwrap();
        assert_eq!(last.next_offset, None);
        assert_eq!(last.locations[0].item, 5);
        assert_eq!(last.locations[0].bounds, [0, 0, 2000, 3000]);
        assert!(
            db.review_marker_bytes(REPORT.as_bytes(), usize::MAX, 1)
                .unwrap()
                .locations
                .is_empty()
        );
    }
    let db = chip(2.5e-12);
    assert_eq!(db.dbu_picometres(), None);
    let first = db.review_marker_bytes(REPORT.as_bytes(), 0, 1).unwrap();
    assert_eq!(first.locations[0].bounds, [-40, 0, 400040, 840000]);
}

#[test]
fn rejects_missing_tops_invalid_numbers_dtd_and_unbounded_requests() {
    let db = chip(1e-9);
    for xml in [
        REPORT.replace(">TOP</top-cell>", ">OTHER</top-cell>"),
        REPORT.replace("-1e-05", "0.1.2"),
        REPORT.replace("-1e-05", "1e999"),
        REPORT.replace("-1e-05", "1000000000000000000"),
        REPORT.replace("2.1", "NaN"),
        REPORT.replace("edge-pair:", "edge:"),
        "<wrong/>".into(),
        "<report-database/>".into(),
        format!("<!DOCTYPE report-database [<!ENTITY a 'foo'>]>{REPORT}"),
    ] {
        assert!(db.review_marker_bytes(xml.as_bytes(), 0, 2).is_err());
    }
    assert!(db.review_marker_bytes(REPORT.as_bytes(), 0, 513).is_err());
    assert!(db.review_marker_bytes(REPORT.as_bytes(), 0, 0).is_err());
    assert!(
        db.review_marker_bytes(&vec![0; layouttk::markers::MAX_BYTES + 1], 0, 128)
            .is_err()
    );
}
