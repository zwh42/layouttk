#![cfg(feature = "generation")]

use layouttk::generation::{DEFAULT_LIMIT, MAX_SPEC_BYTES, Request};
use layouttk::{DEFAULT_OAS_BUDGET, Element, Point, Repetition};
use serde_json::{Value, json};

fn from_text(text: &str) -> layouttk::Result<layouttk::generation::GeneratedOasis> {
    Request::from_prompt(text)?.generate(None, DEFAULT_LIMIT, DEFAULT_OAS_BUDGET)
}

fn from_spec(spec: &Value) -> layouttk::Result<layouttk::generation::GeneratedOasis> {
    Request::from_json(&serde_json::to_vec(spec).unwrap())?.generate(
        None,
        DEFAULT_LIMIT,
        DEFAULT_OAS_BUDGET,
    )
}

#[test]
fn bilingual_physical_descriptions_are_replayable_and_compact() {
    let english = from_text("Create a 3x2 array of rectangles on layer 7/0, size 0.08 µm by 40 nm, pitch 200x120 nm, origin (-20,10) nm").unwrap();
    let chinese = from_text("请在 7/0 层生成 2 行 3 列的矩形阵列，宽 80 纳米，高 40 nm，间隙 120×80 nm，原点（-0.02，0.01）微米。").unwrap();
    let info = english.report();
    assert_eq!(info.input_sha256, chinese.report().input_sha256);
    assert_eq!(info.bounds, Some([[-20, 10], [460, 170]]));
    assert_eq!(info.audit.layers[0].placed_polygons, 6);
    assert_eq!(info.audit.cells[0].reference_records, 1);
    assert_eq!(info.audit.cells[0].placements, 6);
    let replay = from_spec(info.resolved_spec.as_ref().unwrap()).unwrap();
    replay.check_input(&info.input_sha256).unwrap();
    assert_eq!(english.as_bytes(), replay.as_bytes());
    assert!(replay.report().resolved_spec.is_none());
    let restored = replay.into_layout();
    assert_eq!(restored.cells[0].elements.len(), 1);
    let Element::Reference {
        array: Some(Repetition::Regular(array)),
        origin,
        ..
    } = &restored.cells[0].elements[0]
    else {
        panic!("expected one compact array")
    };
    assert_eq!(*origin, Point { x: -20, y: 10 });
    assert_eq!((array.columns, array.rows), (3, 2));
    assert_eq!(array.column_step, Point { x: 200, y: 0 });
    assert_eq!(array.row_step, Point { x: 0, y: 120 });
}

#[test]
fn named_axes_square_and_disk_shorthand_are_unambiguous() {
    let zh = from_text(
        "请帮我在 7/0 层上创建一个 3 列 × 2 行的方块阵列，边长为 40 nm，周期：100×120 nm。",
    )
    .unwrap();
    let en = from_text(
        "2 rows by 3 columns of squares on layer 7/0, side length 40 nm, pitch=100x120 nm",
    )
    .unwrap();
    assert_eq!(zh.as_bytes(), en.as_bytes());
    assert_eq!(zh.report().bounds, Some([[0, 0], [240, 160]]));
    let disks = from_text("生成 3×2 个圆盘，图层为 7/0、直径为 40 nm、中心距为 100 nm").unwrap();
    assert_eq!(disks.report().bounds, Some([[-20, -20], [220, 120]]));
    assert!(
        Request::from_prompt(
            "将图片转换为 OASIS 文件，图层为 67/20，像素尺寸为 10 nm，灰度阈值为 128，保留亮部"
        )
        .unwrap()
        .validate(true)
        .is_ok()
    );
}

#[test]
fn axis_steps_and_english_postfix_lengths_match_exactly() {
    let zh = from_text("请在图层 7/0 上创建 3列2行、边长 .05 微米的正方形阵列，X 方向周期 100 nm，Y 方向周期 120 nm").unwrap();
    let en =
        from_text("Create a 3x2 array of 50 nm squares on layer 7/0 with a pitch of 100x120 nm")
            .unwrap();
    assert_eq!(zh.as_bytes(), en.as_bytes());
    for clause in [
        "50x50 nm, 100x120 nm pitch",
        "50x50 nm pitch 100x120 nm",
        "size 50x50 nm, x pitch 100 nm and y pitch 120 nm",
        "width 50 nm, height 50 nm, 50x70 nm edge gap",
    ] {
        let other = from_text(&format!("3x2 rectangles on layer 7/0, {clause}")).unwrap();
        assert_eq!(en.as_bytes(), other.as_bytes());
    }
    let touching = from_text("2x3 circles 1/0, 40 nm diameter, gap 0 nm").unwrap();
    assert_eq!(touching.report().bounds, Some([[-20, -20], [60, 100]]));
    assert!(
        Request::from_prompt("image 1/0 10 nm/px red threshold 120 dark")
            .unwrap()
            .validate(true)
            .is_ok()
    );
}

#[test]
fn readback_preserves_local_records_and_active_vectors_of_linear_arrays() {
    let spec = json!({"version":1,"name":"MASK","dbu_nm":1,"cells":[
        {"name":"TOP","elements":[{"kind":"reference","target":"MOTIF","origin":[-5,0],
          "reflect_x":true,"angle_deg":-90,"array":{"columns":1,"rows":3,
          "column_step":[99,0],"row_step":[-20,32]}}]},
        {"name":"MOTIF","elements":[
          {"kind":"circle","layer":[2,0],"center":[0,0],"radius":7},
          {"kind":"text","layer":[2,1],"origin":[9,12],"text":"A"},
          {"kind":"path","layer":[3,0],"points":[[0,0],[10,0],[10,10]],"width":4},
          {"kind":"polygon","layer":[3,0],"points":[[0,1],[1,0],[3,2]]}
        ]}
    ]});
    let result = from_spec(&spec).unwrap();
    assert_eq!(result.report().audit.layers[1].placed_texts, 3);
    let layout = result.into_layout();
    assert_eq!(layout.cells[1].elements.len(), 4);
    for radius in [0, u64::MAX] {
        let mut invalid = spec.clone();
        invalid["cells"][1]["elements"][0]["radius"] = json!(radius);
        assert!(from_spec(&invalid).is_err());
    }
}

#[test]
fn exact_subnanometre_grid_and_bounded_large_circle_arrays() {
    let result =
        from_text("在 12/3 层生成 1000x1000 圆形阵列，直径 7 nm，周期 0.01 μm，网格 0.5 nm")
            .unwrap();
    let report = result.report();
    assert_eq!(report.audit.dbu_nm, 0.5);
    assert_eq!(report.audit.layers[0].placed_circles, 1_000_000);
    assert_eq!(report.bounds, Some([[-7, -7], [19987, 19987]]));
    assert!(result.as_bytes().len() < 512);
    let single = from_text("1x1 circle on layer 5/3, radius 10 nm").unwrap();
    assert_eq!(single.report().bounds, Some([[-10, -10], [10, 10]]));
    assert!(
        !single.report().resolved_spec.as_ref().unwrap()["cells"][0]["elements"][0]
            .as_object()
            .unwrap()
            .contains_key("array")
    );
}

#[test]
fn ambiguous_inconsistent_or_out_of_budget_requests_fail_closed() {
    for prompt in [
        "rectangles 7/0 size 1x2 nm array",
        "circles 7/0 diameter 3 nm",
        "circle 7/0 radius 0.5000000000001 nm",
        "circle 7/0 radius 0.5 nm",
        "circle 7/0 radius 0 nm",
        "circle 7/0 radius 10 nm origin (-1,0) nm grid 2 nm",
        "circles 7/0 radius 10 nm 2x2",
        "circles 7/0 radius 10 nm 0x2 pitch 40 nm",
        "circles 7/0 radius 10 nm 2x2 pitch 0 nm",
        "circle 7/0 radius 20 nm radius 20 nm",
        "circle 7/0 radius 20 nm diameter 40 nm",
        "circle 7/0 radius 20 nm layer 8/0",
        "circle 7/0 radius 20 nm 3x2 gap 20 nm pitch 65 nm",
        "2x2 圆阵列 7/0 半径 10 nm 间距 50 nm",
        "3列2 圆阵列 7/0 半径 10 nm 周期 50 nm",
        "2x3 矩形阵列 7/0 尺寸 5x5 nm 横向周期 20 nm",
        "2x3 矩形阵列 7/0 尺寸 5x5 nm 横向周期 20 nm 纵向周期 20 nm 周期 10 nm",
        "2x3 方块阵列 7/0 边长 10 nm 周期 50 nm 宽 12 nm",
        "circle 7/0 radius 10 nm; save as outside.oas",
        "1001x1000 rectangles on layer 1/0, size 1x1 nm, pitch 5 nm",
        "2x1 rectangles on layer 1/0, size 1x1 nm, pitch 9223372036854775807 nm",
        "circle 7/0 radius 10",
        "image on layer 7/0 pixel 2 nm threshold 120 dark",
    ] {
        assert!(from_text(prompt).is_err(), "accepted {prompt:?}");
    }
    assert!(Request::from_prompt(&"a".repeat(4097)).is_err());
    assert!(Request::from_json(&vec![b' '; MAX_SPEC_BYTES + 1]).is_err());
    assert!(
        Request::from_json(br#"{"version":1,"version":1,"name":"M","dbu_nm":1,"cells":[]}"#)
            .is_err()
    );
}

#[test]
fn multi_layer_cell_counts_and_errors_precede_publication() {
    let design: Value = serde_json::from_str(include_str!(
        "../.agents/skills/layouttk/assets/pattern-array.json"
    ))
    .unwrap();
    let result = from_spec(&design).unwrap();
    assert_eq!(result.report().audit.layers.len(), 2);
    assert!(
        result
            .report()
            .audit
            .layers
            .iter()
            .all(|layer| layer.placed_shapes == 6)
    );
    let request = || Request::from_json(&serde_json::to_vec(&design).unwrap()).unwrap();
    assert!(request().generate(None, 11, DEFAULT_OAS_BUDGET).is_err());
    assert!(request().generate(None, 12, 1).is_err());
    assert!(
        request()
            .generate(Some(b"unused"), 12, DEFAULT_OAS_BUDGET)
            .is_err()
    );
    for update in [
        json!({"angle_deg": 45}),
        json!({"magnification":2}),
        json!({"origin":[0.1,0]}),
        json!({"target":"TOP"}),
        json!({"array":{"columns":2,"rows":1,"column_step":[0,0],"row_step":[0,0]}}),
    ] {
        let mut invalid = design.clone();
        invalid["cells"][0]["elements"][0]
            .as_object_mut()
            .unwrap()
            .extend(update.as_object().unwrap().clone());
        assert!(from_spec(&invalid).is_err());
    }
    let mut invalid = design.clone();
    invalid["cells"]
        .as_array_mut()
        .unwrap()
        .push(json!({"name":"OTHER"}));
    assert!(from_spec(&invalid).is_err());
    let dir = tempfile::tempdir().unwrap();
    let target = dir.path().join("design.oasis");
    assert!(result.save_new(dir.path().join("wrong.gds")).is_err());
    result.save_new(&target).unwrap();
    assert!(result.save_new(&target).is_err());
    assert_eq!(std::fs::read(target).unwrap(), result.as_bytes());
    assert_eq!(dir.path().read_dir().unwrap().count(), 1);
}

#[test]
fn alpha_and_color_thresholds_use_top_down_runs_and_bounded_decode() {
    let mut png = Vec::new();
    let pixels = [
        [128, 0, 0, 255],
        [127, 0, 0, 255],
        [255, 255, 255, 0],
        [128, 0, 0, 255],
        [127, 0, 0, 255],
        [128, 0, 0, 128],
    ]
    .concat();
    let mut encoder = png::Encoder::new(&mut png, 3, 2);
    encoder.set_color(png::ColorType::Rgba);
    encoder
        .write_header()
        .unwrap()
        .write_image_data(&pixels)
        .unwrap();
    let make = |channel, foreground, image: &[u8], limit| {
        Request::from_prompt(&format!(
            "image on layer 1/0, pixel 3 nm, {channel} threshold 128, {foreground}"
        ))?
        .generate(Some(image), limit, DEFAULT_OAS_BUDGET)
    };
    let red = make("red", "light", &png, 2).unwrap();
    let same_red =
        Request::from_prompt("将图片转换为 OASIS 文件，图层 1/0，3 nm/像素，只保留红色通道 ≥ 128")
            .unwrap()
            .generate(Some(&png), 2, DEFAULT_OAS_BUDGET)
            .unwrap();
    assert_eq!(same_red.report().input_sha256, red.report().input_sha256);
    let image = red.report().image.as_ref().unwrap();
    assert_eq!(
        (
            image.columns,
            image.rows,
            image.filled_pixels,
            image.rectangles
        ),
        (3, 2, 3, 2)
    );
    assert_eq!(red.report().bounds, Some([[0, 0], [9, 6]]));
    let alpha = make("alpha", "dark", &png, 1).unwrap();
    let same_alpha = Request::from_prompt("image on layer 1/0, 3 nm/px, alpha < 128")
        .unwrap()
        .generate(Some(&png), 1, DEFAULT_OAS_BUDGET)
        .unwrap();
    assert_eq!(same_alpha.as_bytes(), alpha.as_bytes());
    for (expression, expected) in [("red > 127", &red), ("alpha ≤ 127", &alpha)] {
        let sample = Request::from_prompt(&format!("image 1/0 3 nm/px {expression}"))
            .unwrap()
            .generate(Some(&png), 2, DEFAULT_OAS_BUDGET)
            .unwrap();
        assert_eq!(sample.report().input_sha256, expected.report().input_sha256);
    }
    for ambiguous in [
        "luma = 128",
        "red > 127 < 255",
        "red >= 128 dark",
        "alpha < 256",
    ] {
        assert!(Request::from_prompt(&format!("image 1/0 3 nm/px {ambiguous}")).is_err());
    }
    assert_eq!(alpha.report().bounds, Some([[6, 3], [9, 6]]));
    assert!(make("luma", "light", &png, 10).is_err());
    assert!(make("red", "light", &png, 1).is_err());
    assert!(make("red", "light", &png[..20], 10).is_err());
    assert!(make("red", "light", b"GIF89a", 10).is_err());
}
