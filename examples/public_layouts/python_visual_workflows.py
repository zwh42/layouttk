"""Run Python examples on public layouts and capture the resulting KLayout viewports."""

import argparse
import gzip
import json
from pathlib import Path

import klayout.db as kdb
import klayout.lay as klay
from layouttk import (
    FlexPath,
    Layer,
    LayerSet,
    Layout,
    PolygonBatch,
    PolygonSet,
    Property,
    add_polygon_text,
    analysis,
    gds_tools,
    hierarchy,
    raster,
    shapes,
    svg_fragment,
    templates,
    write_svg,
    write_viewer,
)

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "public_layouts"
SKY130 = FIXTURES / "sky130-inv.gds"
SKY130_CELL = "sky130_fd_sc_hd__inv_1"
MZI = FIXTURES / "openebl-mzi.oas"
MZI_CELL = "EBeam_LukasChrostowski_MZI"
ASAP7_CELL = "INVx1_ASAP7_75t_R"
IHP_CELL = "sg13g2_inv_1"

TEAL = 0x55D8C8
ORANGE = 0xF4AE74
BLUE = 0x7EA8FA
WHITE = 0xC9D9EB


def unpack(name, output):
    source = FIXTURES / name
    path = output / source.stem
    path.write_bytes(gzip.decompress(source.read_bytes()))
    return path


def read_klayout(path):
    layout = kdb.Layout()
    layout.read(str(path))
    return layout


def placed(layout, cell, layer):
    index = layout.find_layer(*layer)
    assert index is not None, layer
    return kdb.Region(layout.cell(cell).begin_shapes_rec(index)).flatten()


def screenshot(path, image, cell, colors, *, window=None):
    view = klay.LayoutView()
    view.set_config("background-color", "#0a1526")
    view.load_layout(str(path))
    cv = view.cellview(0)
    layout = cv.layout()
    cv.cell = layout.cell(cell)
    view.max_hier()
    for node in view.each_layer():
        color = colors.get((node.source_layer, node.source_datatype))
        node.visible = color is not None
        if color is not None:
            node.fill_color = color
            node.frame_color = color
            node.dither_pattern = 0
    if window is None:
        view.zoom_fit()
    else:
        (x0, y0), (x1, y1) = window
        view.zoom_box(kdb.DBox(*(value * layout.dbu for value in (x0, y0, x1, y1))))
    view.save_image(str(image), 660, 450)


def cells(output):
    source = unpack("asap7-stdcell.gds.gz", output)
    metal = Layer(10, 0)
    layout = Layout.read(source, top=ASAP7_CELL, layers=LayerSet(metal))
    single = output / "asap7-inverter.oas"
    layout.write(single)

    top = layout.add_cell("INV_ROW")
    bounds = hierarchy.bounds(layout, ASAP7_CELL)
    assert bounds is not None
    pitch = bounds[1][0] - bounds[0][0] + 80  # 20 nm of separation.
    top.add_reference(ASAP7_CELL, columns=4, column_step=(pitch, 0))
    path = output / "asap7-row.oas"
    layout.write(path)
    reopened = Layout.read(path)
    assert hierarchy.dependencies(reopened, top.name) == [ASAP7_CELL]

    external = read_klayout(path)
    source_region = placed(read_klayout(source), ASAP7_CELL, metal)
    expected = kdb.Region()
    for column in range(4):
        expected += source_region.moved(column * pitch, 0)
    assert (placed(external, top.name, metal) ^ expected).is_empty()
    (instance,) = external.cell(top.name).each_inst()
    assert len(list(instance.cell_inst.each_trans())) == 4

    camera = ((-180, -200), (3000, 1300))
    screenshot(single, output / "before.png", ASAP7_CELL, {metal: TEAL}, window=camera)
    screenshot(path, output / "after.png", top.name, {metal: TEAL}, window=camera)
    return {
        "dbu_nm": reopened.dbu_nm,
        "pitch_dbu": pitch,
        "stored_arrays": 1,
        "instances": 4,
    }


def polygons(output):
    metal, added = Layer(67, 20), Layer(900)
    layout = Layout.read(SKY130, top=SKY130_CELL, layers=[metal])
    cell = layout.cell(SKY130_CELL)
    original = cell.region(metal)
    expanded = PolygonSet.from_layout(layout, cell.name).offset(100, join_first=True)
    for polygon in expanded:
        polygon.layer = added
    expanded.add_to(layout, cell.name)
    assert cell.region(added) == original.sized(100)

    added_material = cell.region(added) - original
    derived = Layout(dbu_meters=layout.dbu_meters)
    copy = derived.add_cell(cell.name)
    copy.add_region(original, layer=metal)
    copy.add_region(added_material, layer=added)
    path = output / "sky130-metal-bias.oas"
    derived.write(path)

    external = read_klayout(path)
    input_region = placed(read_klayout(SKY130), SKY130_CELL, metal)
    assert (placed(external, cell.name, metal) ^ input_region).is_empty()
    assert (
        placed(external, cell.name, added) ^ (input_region.sized(100) - input_region)
    ).is_empty()
    camera = ((-450, -520), (1830, 3240))
    screenshot(SKY130, output / "before.png", cell.name, {metal: TEAL}, window=camera)
    screenshot(
        path,
        output / "after.png",
        cell.name,
        {metal: TEAL, added: ORANGE},
        window=camera,
    )
    return {
        "bias_dbu": 100,
        "original_area_dbu2": str(original.area),
        "added_area_dbu2": str(added_material.area),
    }


def windows(output):
    source = unpack("caravel-wrapper.gds.gz", output)
    name = "user_project_wrapper"
    metal, frame = Layer(71, 20), Layer(900)
    window = ((-50_000, -50_000), (100_000, 100_000))
    original = Layout.read(source, top=name, layers=[metal])
    hits = analysis.query_window(original, name, window, layers=[metal])
    (clips,) = analysis.clip_windows(original, name, [window], layers=[metal])

    preview = Layout(dbu_meters=original.dbu_meters)
    flat = preview.add_cell("WINDOW")
    flat.add_region(shapes.box(*window, width=1_400), layer=frame)
    for layer, points in hits:
        flat.add_polygon(points, layer=layer)
    query_path = output / "caravel-query.oas"
    preview.write(query_path)
    hierarchy.remove_elements(preview, flat.name, lambda e: e.get("layer") == metal)
    flat.add_region(clips[metal], layer=metal)
    clip_path = output / "caravel-clip.oas"
    preview.write(clip_path)

    comparison = analysis.compare_layouts(
        Layout.read(query_path), Layout.read(clip_path), layers=[metal]
    )
    assert comparison.geometry_equal is False
    retained = placed(read_klayout(clip_path), flat.name, metal)
    expected = placed(read_klayout(source), name, metal) & kdb.Region(
        kdb.Box(-50_000, -50_000, 100_000, 100_000)
    )
    assert (retained ^ expected).is_empty()
    camera = ((-74_000, -74_000), (128_000, 128_000))
    screenshot(
        query_path,
        output / "before.png",
        flat.name,
        {metal: TEAL, frame: ORANGE},
        window=camera,
    )
    screenshot(
        clip_path,
        output / "after.png",
        flat.name,
        {metal: TEAL, frame: ORANGE},
        window=camera,
    )
    return {
        "query_hits": len(hits),
        "clip_contours": len(clips[metal].contours),
        "xor_area_dbu2": str(comparison.xor[flat.name][metal].area),
    }


def paths_and_text(output):
    core, ports, guide, captions = Layer(1), Layer(1, 10), Layer(900), Layer(901)
    layout = Layout.read(MZI, top=MZI_CELL, layers=[core, ports])
    label = next(
        e
        for e in hierarchy.labels(layout, MZI_CELL, layer=ports)
        if e["text"] == "opt1"
    )
    x, y = label["origin"]
    route = FlexPath([(x, y), (x + 46_000, y + 27_000)], 1_800, layer=guide.number)
    route.quadratic([(x + 66_000, y + 28_000), (x + 83_000, y + 47_000)])
    route.add_to(layout, MZI_CELL)
    position = (x + 50_000, y + 9_000)
    layout.add_text(MZI_CELL, ports, position, "REVIEW_NOTE")
    add_polygon_text(layout, MZI_CELL, captions, "PORT REVIEW", 8_000, position)
    path = output / "openebl-port-review.oas"
    layout.write(path)
    reopened = Layout.read(path)
    assert any(
        e["text"] == "REVIEW_NOTE"
        for e in hierarchy.labels(reopened, MZI_CELL, layer=ports)
    )
    external = read_klayout(path)
    assert (
        placed(external, MZI_CELL, core) ^ placed(read_klayout(MZI), MZI_CELL, core)
    ).is_empty()
    assert placed(external, MZI_CELL, guide).area() > 0
    assert placed(external, MZI_CELL, captions).area() > 0
    camera = ((37_000, 177_000), (209_000, 291_000))
    screenshot(MZI, output / "before.png", MZI_CELL, {core: TEAL}, window=camera)
    screenshot(
        path,
        output / "after.png",
        MZI_CELL,
        {core: TEAL, guide: ORANGE, captions: WHITE},
        window=camera,
    )
    return {
        "port": label["text"],
        "port_origin_dbu": [x, y],
        "overlay_layers": [list(guide), list(captions)],
        "source_layer_changed": False,
    }


def arrays(output, *, torch=False):
    source = unpack("ihp-stdcell.gds.gz", output)
    metal, translated = Layer(8), Layer(900)
    layout = Layout.read(source, top=IHP_CELL, layers=[metal])
    batch = PolygonBatch.from_layout(layout, IHP_CELL, metal)
    vertices, indptr = batch.to_numpy(copy=True)
    moved = PolygonBatch.from_numpy(vertices, indptr, copy=False)
    if torch:
        xy, _ = moved.to_torch(copy=False)
        xy[:, 0].add_(2_300)
    else:
        vertices[:, 0] += 2_300
    moved.add_to(layout, IHP_CELL, translated)

    path = output / "ihp-metal-array.oas"
    layout.write(path)
    external = read_klayout(path)
    original = placed(read_klayout(source), IHP_CELL, metal)
    assert (
        placed(external, IHP_CELL, translated) ^ original.moved(2_300, 0)
    ).is_empty()
    assert (placed(external, IHP_CELL, metal) ^ original).is_empty()
    screenshot(
        path,
        output / "after.png",
        IHP_CELL,
        {metal: TEAL, translated: ORANGE},
        window=((-550, -500), (4_250, 4_330)),
    )
    return {
        "vertices_shape": vertices.shape,
        "indptr_shape": indptr.shape,
        "dtype": str(vertices.dtype),
        "shift_x_dbu": 2_300,
        "backend": "torch" if torch else "numpy",
    }


def images(output):
    import numpy as np

    core = Layer(1)
    layout = Layout.read(MZI, top=MZI_CELL, layers=[core])
    full = ((0, 0), (605_000, 410_000))
    crop = ((115_000, 275_000), (193_000, 336_000))
    mask = raster.to_mask(layout, MZI_CELL, core, full, pixel_size=500)
    raster.write_png(
        layout, MZI_CELL, core, full, output / "mzi-mask.png", pixel_size=500
    )
    clipped = raster.to_mask(layout, MZI_CELL, core, crop, pixel_size=500)
    assert np.array_equal(clipped, mask[148:270, 230:386])

    rebuilt = Layout(dbu_meters=layout.dbu_meters)
    rebuilt.add_cell("PIXELS")
    raster.add_mask(rebuilt, "PIXELS", core, mask, pixel_size=500)
    path = output / "openebl-from-mask.oas"
    rebuilt.write(path)
    actual = raster.to_mask(Layout.read(path), "PIXELS", core, full, pixel_size=500)
    assert np.array_equal(actual, mask)
    count = int(mask.sum())
    assert placed(read_klayout(path), "PIXELS", core).area() == count * 500**2
    screenshot(MZI, output / "before.png", MZI_CELL, {core: TEAL}, window=crop)
    screenshot(path, output / "after.png", "PIXELS", {core: TEAL}, window=crop)
    return {
        "mask_shape": mask.shape,
        "filled_pixels": count,
        "pixel_size_dbu": 500,
        "round_trip_equal": True,
    }


def mask_templates(output):
    metal, outline, mark = Layer(68, 20), Layer(900), Layer(901)
    layout = Layout.read(SKY130, top=SKY130_CELL, layers=[metal])
    wafer = layout.add_cell("WAFER_DEMO")
    n = templates.add_wafer_grid(
        wafer, SKY130_CELL, (0, 0), 9_000, gap=(450, 550), edge_clearance=500
    )
    wafer.add_region(shapes.arc((0, 0), 9_000, width=120, tolerance=12), layer=outline)
    marks = layout.add_cell("ALIGN")
    marks.add_region(templates.alignment_mark((1_200, 1_200), width=240), layer=mark)
    wafer.add_reference(marks, (0, 10_000))
    path = output / "sky130-wafer-demo.oas"
    layout.write(path)

    external = read_klayout(path)
    die = external.cell(SKY130_CELL)
    die_instances = [
        i for i in external.cell(wafer.name).each_inst() if i.cell.name == die.name
    ]
    placements = [t for row in die_instances for t in row.cell_inst.each_trans()]
    assert n == len(placements)
    for transform in placements:
        box = die.bbox().transformed(transform)
        assert (
            max(
                x * x + y * y
                for x in (box.left, box.right)
                for y in (box.bottom, box.top)
            )
            <= 8_500**2
        )
    assert (
        placed(external, wafer.name, metal).area()
        == n * placed(external, die.name, metal).area()
    )
    screenshot(
        path,
        output / "after.png",
        wafer.name,
        {metal: TEAL, outline: BLUE, mark: ORANGE},
    )
    return {
        "placed_inverters": n,
        "stored_die_rows": len(die_instances),
        "usable_radius_dbu": 8_500,
    }


def gds_metadata(output):
    metal = Layer(67, 20)
    layout = Layout.read(SKY130)
    cell = layout.cell(SKY130_CELL)
    unit, dbu = gds_tools.get_gds_units(SKY130)
    raw = gds_tools.get_binary_cells(SKY130)
    raw_copy = output / "sky130-raw-copy.gds"
    with gds_tools.GdsWriter(
        raw_copy, name=layout.name, unit=unit, precision=dbu
    ) as writer:
        writer.write_binary_cells(raw.values())
    assert gds_tools.gdsii_hash(raw_copy) == gds_tools.gdsii_hash(SKY130)

    element = next(
        i
        for i, e in enumerate(cell.elements())
        if e.get("layer") == metal and e["kind"] == "polygon"
    )
    review = Property.gds(42, b"REVIEW")
    cell.set_properties(
        [*cell.get_properties(element=element), review], element=element
    )
    path = output / "sky130-reviewed.gds"
    with gds_tools.GdsWriter(
        path, name=layout.name, unit=unit, precision=dbu
    ) as writer:
        writer.write_cell(layout, name=cell.name)
    reopened = Layout.read(path)
    assert review in reopened.cell(cell.name).get_properties(element=element)
    external = read_klayout(path)
    target = external.cell(cell.name)
    assert any(
        s.property(42) == "REVIEW"
        for s in target.shapes(external.find_layer(*metal)).each()
    )
    assert (
        placed(external, cell.name, metal)
        ^ placed(read_klayout(SKY130), cell.name, metal)
    ).is_empty()
    screenshot(
        path,
        output / "after.png",
        cell.name,
        {Layer(65, 20): BLUE, Layer(68, 20): ORANGE, metal: TEAL},
        window=((-450, -520), (1830, 3240)),
    )
    return {
        "property_id": 42,
        "property_value": "REVIEW",
        "element_index": element,
        "raw_cell_hash_matches": True,
        "metal_geometry_changed": False,
    }


def viewer(output):
    core, ports = Layer(1), Layer(1, 10)
    layout = Layout.read(MZI, top=MZI_CELL, layers=[core, ports])
    colors = {core: "#55d8c8", ports: "#f4ae74"}
    write_viewer(
        layout, output / "viewer.html", cell=MZI_CELL, colors=colors, label_size=4200
    )
    write_viewer(
        layout,
        output / "depth-zero.html",
        cell=MZI_CELL,
        depth=0,
        colors=colors,
        label_size=4200,
    )
    write_svg(layout, output / "mzi.svg", cell=MZI_CELL, label_size=4200, scaling=0.001)
    fragment = svg_fragment(layout, MZI_CELL, element=0, id_prefix="mzi-reference")
    assert fragment.startswith("<g") and "<use" in fragment
    (output / "mzi-reference.svg-fragment").write_text(fragment, encoding="utf-8")
    return {
        "top": MZI_CELL,
        "definitions": len(layout.cell_names),
        "root_references": sum(
            e["kind"] == "reference" for e in layout.elements(MZI_CELL)
        ),
    }


CASES = {
    "cells": cells,
    "polygons": polygons,
    "windows": windows,
    "paths-text": paths_and_text,
    "arrays": arrays,
    "raster": images,
    "templates": mask_templates,
    "gds-metadata": gds_metadata,
    "viewer": viewer,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=[*CASES, "all"])
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--torch", action="store_true", help="use CPU PyTorch for the array edit"
    )
    args = parser.parse_args()
    if args.torch and args.case not in ("all", "arrays"):
        parser.error("--torch applies to arrays or all")
    names = CASES if args.case == "all" else [args.case]
    for name in names:
        folder = args.output / name
        folder.mkdir(parents=True, exist_ok=True)
        options = {"torch": args.torch} if name == "arrays" else {}
        stats = CASES[name](folder, **options)
        report = json.dumps(stats, indent=2)
        (folder / "report.json").write_text(report + "\n", encoding="utf-8")
        print(f"{name}: {json.dumps(stats)}")


if __name__ == "__main__":
    main()
