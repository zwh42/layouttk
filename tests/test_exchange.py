"""Delivery workflows checked against an independent KLayout database."""

import gzip
import hashlib
import re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import klayout.db as kdb
import pytest

from layouttk import ClipIndex, Layer, Layout, LayoutError, Property, Region, flow, handoff, write_svg_clip

FIXTURES = Path(__file__).parent / "fixtures" / "public_layouts"
SVG = "{http://www.w3.org/2000/svg}"


def test_staged_publish_never_overwrites_or_drops_the_source(tmp_path):
    from layouttk._native import _publish_new

    dest, staged = tmp_path / "handoff.gds", tmp_path / "new.gds"
    dest.write_bytes(b"keep")
    staged.write_bytes(b"moved")
    with pytest.raises(FileExistsError):
        _publish_new(staged, dest)
    assert dest.read_bytes() == b"keep" and staged.read_bytes() == b"moved"
    _publish_new(staged, tmp_path / "new copy.gds")
    assert (tmp_path / "new copy.gds").read_bytes() == b"moved" and not staged.exists()


def database(path):
    db = kdb.Layout()
    db.read(str(path))
    return db


def compare_databases(a, b):
    assert a.dbu == pytest.approx(b.dbu)
    assert sorted(c.name for c in a.top_cells()) == sorted(c.name for c in b.top_cells())
    assert sorted(c.name for c in a.each_cell()) == sorted(c.name for c in b.each_cell())
    tags = lambda db: {(l.layer, l.datatype) for l in db.layer_infos()}
    assert tags(a) == tags(b)

    def placements(cell):
        return Counter(
            (item.cell.name, str(transform), str(item.properties()))
            for item in cell.each_inst()
            for transform in item.cell_inst.each_cplx_trans()
        )

    def labels(cell, index):
        return Counter(
            (str(s.text), str(s.properties())) for s in cell.shapes(index).each() if s.is_text()
        )

    for cell in a.each_cell():
        other = b.cell(cell.name)
        assert placements(cell) == placements(other)
        for tag in tags(a):
            i, j = a.layer(*tag), b.layer(*tag)
            assert labels(cell, i) == labels(other, j)
            lhs = kdb.Region(cell.begin_shapes_rec(i))
            rhs = kdb.Region(other.begin_shapes_rec(j))
            assert (lhs ^ rhs).is_empty(), (cell.name, tag)


def test_photonic_gds_expansion_respects_strict_mode_and_storage(tmp_path):
    path = FIXTURES / "openebl-mzi.oas"
    source = Layout.read(path)
    assert len(source.diagnostics("gds")) == 29
    with pytest.raises(LayoutError, match="limit"):
        source.expand_for_gds(limit=87)
    expanded, stats = source.expand_for_gds(limit=88)
    assert stats == dict(shape_groups=26, text_groups=0, reference_groups=3,
                         preserved_arrays=0, emitted_records=88)
    assert not expanded.diagnostics("gds")
    assert len(source.diagnostics("gds")) == 29
    out = tmp_path / "mzi.GDS.gz"
    job = dict(version=1, input=str(path), cell=source.top_cells[0], output=str(out),
               operations=[dict(op="convert", to="gds", expand_repetitions=88)])
    plan = flow.execute(job, plan=True)
    assert plan["passes"] and not out.exists()
    assert plan["results"][0]["expansion"] == stats
    report = flow.execute(dict(job, sha256=plan["input_sha256"]))
    assert report["artifact"]["sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    assert report["results"] == plan["results"]
    compare_databases(database(path), database(out))
    with pytest.raises(FileExistsError):
        flow.execute(job)
    with pytest.raises(ValueError, match="limit"):
        flow.validate(dict(job, limit=87))
    with pytest.raises(ValueError, match="extension"):
        flow.validate(dict(job, output=str(tmp_path / "bad.oas")))


def test_expansion_keeps_properties_text_style_transforms_and_regular_arrays(tmp_path):
    layout = Layout()
    layout.add_cell("TOP")
    layout.add_cell("CHILD")
    layout.add_text("CHILD", (1, 7), (-2, 9), "PORT", angle_deg=90)
    layout.set_repetition("CHILD", 0, [(6, -5)])
    layout.set_properties([Property.gds(9, b"label")], cell="CHILD", element=0)
    layout.add_polygon("CHILD", (1, 0), [(0, 0), (10, 0), (0, 10)])
    layout.set_repetition("CHILD", 1, columns=2, rows=2, column_step=(-7, 4), row_step=(23, 5))
    layout.set_properties([Property.gds(8, b"polygon")], cell="CHILD", element=1)
    layout.add_reference("TOP", "CHILD", (50, -35), angle_deg=90, reflect_x=True)
    layout.set_repetition("TOP", 0, [(-4, 8), (-4, 8)])
    layout.set_properties([Property.gds(6, b"placement")], cell="TOP", element=0)
    layout.add_reference("TOP", "CHILD", (0, 0), columns=3, column_step=(80, 0))
    expanded, stats = layout.expand_for_gds(limit=9)
    assert stats == dict(shape_groups=1, text_groups=1, reference_groups=1,
                         preserved_arrays=1, emitted_records=9)
    path = tmp_path / "test.gds"
    expanded.write(path)
    db = database(path)
    child = db.cell("CHILD")
    assert sorted((s.text.x, s.text.y, s.text.trans.angle, s.property(9))
                  for s in child.shapes(db.layer(1, 7)).each()) == [(-2, 9, 1, "label"), (4, 4, 1, "label")]
    shapes = list(child.shapes(db.layer(1, 0)).each())
    assert [s.property(8) for s in shapes] == ["polygon"] * 4
    assert sorted((s.bbox().left, s.bbox().bottom) for s in shapes) == [(-7, 4), (0, 0), (16, 9), (23, 5)]
    refs = list(db.top_cell().each_inst())
    assert sorted(i.size() for i in refs) == [1, 1, 1, 3]
    assert Counter((i.trans.disp.x, i.trans.disp.y, i.trans.angle, i.trans.is_mirror(), i.property(6))
                   for i in refs if i.size() == 1) == Counter({
                       (50, -35, 1, True, "placement"): 1,
                       (46, -27, 1, True, "placement"): 2,
                   })


@pytest.mark.parametrize("suffix", ["gds", "oas"])
def test_gzip_stream_validation_index_and_handoff(tmp_path, suffix):
    layout = Layout()
    layout.add_cell("TOP").add_region(Region.box((-20, -30), (20, 30)), layer=Layer(2, 7))
    path = tmp_path / f"source.{suffix}.gz"
    layout.write(path)
    encoded = path.read_bytes()
    raw = gzip.decompress(encoded)
    assert Layout.from_bytes(encoded).layers == layout.layers
    assert Layout.from_bytes(gzip.compress(raw[:3]) + gzip.compress(raw[3:])).top_cells == ["TOP"]
    for invalid in (encoded[:-1], encoded + b"garbage", encoded[:-5] + b"xxxxx", gzip.compress(encoded)):
        with pytest.raises((OSError, LayoutError)):
            Layout.from_bytes(invalid)
    assert database(path).top_cell().bbox() == kdb.Box(-20, -30, 20, 30)
    window = [((-10, -5), (10, 5))]
    cache = tmp_path / "data.lti"
    for reuse in (False, True):
        index = ClipIndex(path, cache)
        assert index.reused == reuse
        cut, _ = index.clip("TOP", window)
        assert cut.cell("WIN_1").region((2, 7)).area == 200
    assert Layout.clip_file(path, "TOP", window).cell("WIN_1").region((2, 7)).area == 200
    receipt = handoff.manifest(path, process="demo", pdk_revision="r1", top="TOP",
                               dbu_nm=1, allowed_layers=[(2, 7)], checks={"LVS": None})
    assert receipt["layout"]["format"] == suffix
    assert receipt["layout"]["sha256"] == hashlib.sha256(encoded).hexdigest()


@pytest.mark.parametrize("name", ["asap7-stdcell", "ihp-stdcell", "caravel-wrapper"])
def test_native_gzip_public_inputs(name):
    path = FIXTURES / (name + ".gds.gz")
    db = database(path)
    layout = Layout.read(path)
    assert layout.dbu_nm == pytest.approx(db.dbu * 1000)
    assert sorted(layout.top_cells) == sorted(c.name for c in db.top_cells())


@pytest.mark.parametrize("suffix", ["gds", "oas"])
def test_svg_export_clips_visible_shapes_in_one_coordinate_frame(tmp_path, suffix):
    source = Layout("CLIP", dbu_nm=0.5)
    pad = source.add_cell("PAD")
    pad.add_region(Region.box((0, 0), (40, 40)) - Region.box((9, 9), (30, 30)), layer=Layer(7, 0))
    source.add_text("PAD", (7, 1), (5, 7), "PIN<&>")
    source.add_text("PAD", (7, 1), (5, 7), "SECOND")
    source.add_text("PAD", (7, 2), (5, 7), "HIDDEN")
    source.add_cell("TOP").add_reference(
        pad, (-15, 40), angle_deg=90, reflect_x=True,
        columns=2, rows=1, column_step=(55, 5), row_step=(0, 0),
    )
    source.add_path("TOP", (8, 0), [(-30, 40), (200, 40)], 6)
    source.add_polygon("TOP", (9, 0), [(0, 0), (100, 0), (0, 100)])
    source.add_text("TOP", (7, 1), (200, 100), "OUTSIDE")
    path = tmp_path / f"chip.{suffix}.gz"
    source.write(path)
    layout = Layout.read(path)
    out = tmp_path / "figure.svg"
    window = ((-20, 36), (65, 73))
    args = dict(cell="TOP", window=window, layers=[(7, 0), (7, 1), (8, 0)], transparent=True)
    preview = write_svg_clip(layout, None, **args)
    assert not out.exists()
    report = write_svg_clip(layout, out, **args)
    assert preview == report
    assert report["window"] == [-20, 36, 65, 73] and report["dbu_nm"] == pytest.approx(0.5)
    assert report["labels"] == 4 and report["hidden_labels"] == 2
    raw = out.read_bytes()
    assert b"HIDDEN" not in raw and b"OUTSIDE" not in raw and b"background" not in raw
    svg = ET.fromstring(raw)
    assert svg.get("viewBox") == "0 0 85 37"
    groups = {g.get("id"): g for g in svg.findall(SVG + "g")}
    assert set(groups) == {"layer-7-0", "layer-7-1", "layer-8-0"}
    assert {t.text for t in svg.iter(SVG + "text")} == {"PIN<&>", "SECOND"}
    db = database(path)
    for tag in [(7, 0), (8, 0)]:
        seen = kdb.Region()
        for p in groups["layer-%d-%d" % tag].findall(SVG + "path"):
            for ring in p.attrib["d"].strip("Z").split("Z"):
                xy = [(int(x), int(y)) for x, y in re.findall(r"[ML](-?\d+),(-?\d+)", ring)]
                assert all(0 <= x <= 85 and 0 <= y <= 37 for x, y in xy)
                seen.insert(kdb.Polygon([kdb.Point(x - 20, 73 - y) for x, y in xy]))
        placed = kdb.Region(db.cell("TOP").begin_shapes_rec(db.layer(*tag)))
        assert (seen ^ (placed & kdb.Region(kdb.Box(-20, 36, 65, 73)))).is_empty()
    with pytest.raises(FileExistsError):
        write_svg_clip(layout, out, **args)
    assert out.read_bytes() == raw
    for invalid in [dict(layers=[]), dict(layers=[*args["layers"], (65535, 65535)]),
                    dict(limit=1), dict(window=((1, 1), (1, 2)))]:
        with pytest.raises(ValueError):
            write_svg_clip(layout, None, **(args | invalid))
    job = dict(version=1, input=str(path), cell="TOP", output=str(tmp_path / "job.svg"),
               operations=[dict(op="svg", window=window, layers=args["layers"], transparent=True)])
    assert flow.execute(job, plan=True)["results"] == [report]
    assert not Path(job["output"]).exists()
    assert flow.execute(job)["results"] == [report]
    assert Path(job["output"]).read_bytes() == raw
    with pytest.raises(FileExistsError):
        flow.execute(job, replace=True)


@pytest.mark.parametrize("target", ["gds", "oas"])
def test_label_edit_is_guarded_preserves_properties_and_repetitions(tmp_path, target):
    layout = Layout()
    layout.add_cell("PAD")
    layout.add_cell("TOP")
    layout.add_text("PAD", (7, 1), (-3, 9), "IN")
    layout.set_repetition("PAD", 0, [(10, 20)])
    layout.set_properties([Property.gds(9, b"pin")], cell="PAD", element=0)
    layout.add_reference("TOP", "PAD", (0, 0), columns=2, column_step=(50, 0))
    path = tmp_path / "src.oas"
    layout.write(path)
    change = dict(cell="PAD", element=0, expected="IN", text="OUT")
    params = dict(op="convert", to=target, label_edit=change)
    if target == "gds":
        params["expand_repetitions"] = 2
    out = tmp_path / f"result.{target}.gz"
    job = dict(version=1, cell="TOP", input=str(path), operations=[params], output=str(out))
    planned = flow.execute(job, plan=True)
    assert planned["results"][0]["label_edit"] == change and not out.exists()
    assert flow.execute(job)["results"] == planned["results"]
    db = database(out)
    labels = db.cell("PAD").shapes(db.layer(7, 1))
    assert sorted((s.text.string, s.text.x, s.text.y, s.property(9)) for s in labels.each()) == [
        ("OUT", -3, 9, "pin"), ("OUT", 7, 29, "pin")
    ]
    assert sum(i.size() for i in db.cell("TOP").each_inst()) == 2
    for wrong in (dict(expected="stale"), dict(cell="TOP"), dict(element=1), dict(text="")):
        with pytest.raises(LayoutError):
            layout.replace_label(**(change | wrong))
    layout.replace_label(**change)
    with pytest.raises(LayoutError, match="mismatch"):
        layout.replace_label(**change)
    alias = Layout()
    alias.add_cell("PAD")
    alias.add_text("PAD", (7, 1), (1, 1), "IN", text_reference=8)
    with pytest.raises(LayoutError, match="TEXTSTRING"):
        alias.replace_label(**change)
    before = out.read_bytes()
    change["expected"] = "stale"
    with pytest.raises(LayoutError):
        flow.execute(job, replace=True)
    assert out.read_bytes() == before


def test_klayout_layer_view_exchange_keeps_colors_visibility_and_unmatched_layers(tmp_path):
    from klayout import lay
    from layouttk import SvgClipIndex, write_layer_view

    source = FIXTURES / "sky130-inv.gds"
    layout = Layout.read(source)
    original = tmp_path / "original.lyp"
    external = lay.LayoutView()
    external.load_layout(str(source), 1)
    external.save_layer_props(str(original))
    selected = [(64, 5), (68, 20)]
    result = tmp_path / "selected.lyp"
    view = write_layer_view(layout, result, lyp=original, layers=selected)
    assert view["matched"] == len(layout.layers) == 22 and view["unused"] == 0
    external.load_layer_props(str(result))
    assert [s.source for s in external.each_layer() if s.visible] == ["64/5@1", "68/20@1"]
    assert [s.fill_color & 0xffffff for s in external.each_layer()] == [
        int(entry["color"][1:], 16) for entry in view["layers"]
    ]
    with pytest.raises(FileExistsError):
        write_layer_view(layout, result)

    profile = tmp_path / "pdk.lyp"
    profile.write_text("""<layer-properties>
      <properties><visible>false</visible><source>*/*@*</source>
        <group-members><source>64/5@1</source><name>Hide</name></group-members>
        <group-members><source>500/77@1</source></group-members>
      </properties>
      <properties><source>68/20@*</source><name>MET &amp; "pins"</name>
        <fill-color>#1367eb</fill-color></properties>
      </layer-properties>""")
    report = write_layer_view(layout, lyp=profile)
    assert report["matched"] == 2 and report["unused"] == 1
    assert [l["number"] for l in report["layers"] if not l["visible"]] == [64]
    out = tmp_path / "pin.svg"
    index = SvgClipIndex(layout)
    args = dict(cell=layout.top_cells[0], window=((-190, -240), (1570, 2960)), lyp=profile)
    styled = write_svg_clip(index, out, **args)
    assert styled["lyp_sha256"] == hashlib.sha256(profile.read_bytes()).hexdigest()
    assert [64, 5] not in styled["layers"] and len(styled["layers"]) == 21
    group = ET.parse(out).find(".//*[@id='layer-68-20']")
    assert group.get("fill") == "#1367EB" and 'MET & "pins"' in group.findtext(SVG + "title")
    layout.add_text(args["cell"], (68, 20), (0, 0), "NEW")
    assert write_svg_clip(index, None, **args) == styled
    assert write_svg_clip(layout, None, **args)["labels"] == styled["labels"] + 1
    job = dict(version=1, input=str(source), cell=args["cell"], output=str(tmp_path / "copy.lyp"),
               operations=[dict(op="layers", lyp=str(original), layers=selected)])
    assert flow.execute(job, plan=True)["results"] == [view]
    assert flow.execute(job)["results"] == [view]
    assert Path(job["output"]).read_bytes() == result.read_bytes()
    with pytest.raises(FileExistsError):
        flow.execute(job, replace=True)


@pytest.mark.parametrize("contents", [
    "<layer-properties-tabs/>",
    "<!DOCTYPE z [<!ENTITY s '1/0'>]><layer-properties/>",
    "<properties><source>1/0@2</source></properties>",
    "<properties><source>1/*</source></properties>",
    "<properties><source>1/0</source></properties>" * 2,
    "<properties><source>1/0</source><fill-color>red</fill-color></properties>",
    "<properties><source>2/0</source></properties>",
    "<properties><source>1/0</source><visible>bad</visible></properties>",
])
def test_bad_layer_views_do_not_write(tmp_path, contents):
    from layouttk import write_layer_view

    layout = Layout()
    layout.add_cell("C")
    layout.add_text("C", (1, 0), (0, 0), "PIN")
    output = tmp_path / "result.lyp"
    data = f"<layer-properties>{contents}</layer-properties>".encode()
    with pytest.raises(LayoutError):
        write_layer_view(layout, output, lyp=data)
    assert not output.exists()
@pytest.mark.parametrize("target", ["gds", "oas"])
def test_source_polygon_edits_keep_cell_array_property_and_repeat(tmp_path, target):
    layout = Layout()
    layout.add_cell("PAD")
    layout.add_cell("TOP")
    change = dict(action="add", cell="PAD", layer=[7, 1], points=[[-3, 9], [4, 9], [1, 16]])
    assert layout.edit_polygon(change) == 0
    layout.set_repetition("PAD", 0, [(10, 20)])
    layout.set_properties([Property.gds(9, b"pad")], cell="PAD", element=0)
    layout.add_reference("TOP", "PAD", (4, 7), columns=2, column_step=(50, 0))
    assert layout.cell_is_referenced("PAD") and not layout.cell_is_referenced("TOP")
    path = tmp_path / "src.oas"
    layout.write(path)
    raw = Layout.read(path)
    info = raw.polygon_info("PAD", 0)
    assert info["properties"] == 1 and info["repeated"] and info["referenced"]
    assert info["layer"] == [7, 1] and len(info["points"]) == 3
    query = dict(version=1, cell="PAD", input=str(path), operations=[dict(op="polygon", element=0)])
    checked = flow.execute(query, plan=True)
    assert checked["results"] == [info] == flow.execute(query)["results"]
    assert checked["dbu_nm"] == layout.dbu_nm
    guard = dict(cell="PAD", element=0, layer=info["layer"], expected=info["points"])
    edit = dict(action="replace", **guard, points=[[-3, 9], [5, 9], [1, 17]])
    params = dict(op="convert", to=target, polygon_edit=edit, regrid_factor=2)
    if target == "gds":
        params["expand_repetitions"] = 2
    out = tmp_path / f"result.{target}.gz"
    job = dict(version=1, cell="TOP", input=str(path), operations=[params],
               sha256=checked["input_sha256"], output=str(out))
    planned = flow.execute(job, plan=True)
    result = planned["results"][0]
    assert result["shared_polygon"] and result["polygon_element"] == 0
    assert result["polygon_edit"] == edit and not out.exists()
    assert flow.execute(job)["results"] == [result]
    db = database(out)
    assert db.dbu * 2000 == pytest.approx(layout.dbu_nm)
    li = db.layer(7, 1)
    assert sorted(s.property(9) for s in db.cell("PAD").shapes(li).each()) == ["pad", "pad"]
    assert sum(i.size() for i in db.cell("TOP").each_inst()) == 2
    expected = kdb.Region()
    for dx in (0, 50):
        for u, v in ((0, 0), (10, 20)):
            expected.insert(kdb.Polygon([kdb.Point(2 * (x + dx + u + 4), 2 * (y + v + 7))
                                         for x, y in edit["points"]]))
    placed = kdb.Region(db.cell("TOP").begin_shapes_rec(li))
    assert (placed ^ expected).is_empty()
    assert Layout.read(path).polygon_info("PAD", 0) == info
    previous = out.read_bytes()
    for bad in (dict(layer=[7, 2]), dict(expected=info["points"][::-1]),
                dict(points=[[0, 0], [1, 1], [1, 0], [0, 1]]), dict(points=[[True, 2], [1, 2], [1, 3]])):
        with pytest.raises((LayoutError, ValueError)):
            flow.execute(job | dict(operations=[params | dict(polygon_edit=edit | bad)]), replace=True)
        assert out.read_bytes() == previous
    assert raw.edit_polygon(edit) == 0
    with pytest.raises(LayoutError, match="stale polygon"):
        raw.edit_polygon(edit)
    current = raw.polygon_info("PAD", 0)
    assert current["points"] == edit["points"] and current["repeated"] and current["properties"] == 1
    assert raw.edit_polygon(guard | dict(action="delete", expected=current["points"])) == 0
    with pytest.raises(LayoutError):
        raw.polygon_info("PAD", 0)


def test_local_polygon_coordinates_are_exact_and_input_is_copied():
    layout = Layout()
    layout.add_cell("CELL")
    x = 2**62
    ring = [[x, 0], [x + 1, 0], [x, -2]]
    add = dict(action="add", layer=[2, 7], cell="CELL", points=ring)
    layout.edit_polygon(add)
    ring[1][0] = 2
    info = layout.polygon_info("CELL", 0)
    assert info["points"][1][0] == x + 1
    info["points"][2][0] = 0
    assert layout.polygon_info("CELL", 0)["points"][2][0] == x
    for wrong in (dict(points=[[x, 0], [x, 0], [1, 3]]),
                  dict(points=[[x + 1, 0], [x + 1, True], [1, 3]]),
                  dict(points=[[x + 1, 0], [x + 1, 2**63], [1, 3]]),
                  dict(unexpected=True)):
        with pytest.raises((LayoutError, ValueError)):
            layout.edit_polygon(add | wrong)
    with pytest.raises(LayoutError):
        layout.polygon_info("CELL", 1)
def test_anchor_only_oasis_conversion_keeps_every_label_location_and_shape(tmp_path):
    path = FIXTURES / "sky130-inv.gds"
    source = Layout.read(path)
    errors = [d for d in source.diagnostics("oas") if d["severity"] == "error"]
    assert Counter(d["field"] for d in errors) == {"text.presentation": 7, "text.transform": 8}
    version = hashlib.sha256(path.read_bytes()).hexdigest()
    out = tmp_path / "anchor.oas.gz"
    step = dict(op="convert", to="oas", oas_text_anchors=True)
    job = dict(version=1, input=str(path), output=str(out), cell=source.top_cells[0],
               sha256=version, operations=[step])
    for wrong in (dict(oas_text_anchors=1), dict(oas_text_anchors="yes"), dict(to="gds")):
        with pytest.raises(ValueError, match="oas_text_anchors"):
            flow.validate(job | dict(operations=[step | wrong]))
    assert not flow.execute(job | dict(operations=[dict(op="convert", to="oas")]))["passes"]
    projected, report = source.oas_text_anchors()
    assert len(report["examples"]) == report["changed_labels"] == report["transforms"] == 8
    assert report["presentations"] == 7
    assert all(e["cell"] == source.top_cells[0] for e in report["examples"])
    assert projected.oas_text_anchors()[1]["changed_labels"] == 0
    assert [d["field"] for d in projected.diagnostics("oas")] == ["library.name"]
    assert [d for d in source.diagnostics("oas") if d["severity"] == "error"] == errors
    plan = flow.execute(job, plan=True)
    assert plan["passes"] and plan["results"][0]["text_changes"] == report and not out.exists()
    assert flow.execute(job)["results"] == plan["results"]
    a, b = database(path), database(out)
    assert a.dbu == pytest.approx(b.dbu)

    def labels(cell, li):
        return Counter((s.text.string, s.text.x, s.text.y, str(s.properties()))
                       for s in cell.shapes(li).each() if s.is_text())

    assert sorted(c.name for c in a.top_cells()) == sorted(c.name for c in b.top_cells())
    assert len(b.layer_infos()) == len(a.layer_infos()) == 22
    n = 0
    for info in a.layer_infos():
        i, j = a.layer(info.layer, info.datatype), b.layer(info.layer, info.datatype)
        assert labels(a.top_cell(), i) == labels(b.top_cell(), j)
        n += sum(labels(a.top_cell(), i).values())
        assert (kdb.Region(a.top_cell().begin_shapes_rec(i))
                ^ kdb.Region(b.top_cell().begin_shapes_rec(j))).is_empty()
    assert n == 8 and hashlib.sha256(path.read_bytes()).hexdigest() == version


def test_text_projection_limits_examples_preserves_repetition_and_does_not_fix_paths(tmp_path):
    layout = Layout()
    layout.add_cell("PAD")
    for x in range(40):
        layout.add_text("PAD", (2, 3), (x, 3), "A", presentation=5,
                        magnification=1.3, angle_deg=45, reflect_x=True, width=-3, path_type=2)
    layout.set_repetition("PAD", 0, [(5, 8)])
    layout.set_properties([Property.gds(7, b"pin")], cell="PAD", element=0)
    copy, changes = layout.oas_text_anchors()
    assert len(changes["examples"]) == 32
    assert changes["stroke_widths"] == changes["path_types"] == changes["changed_labels"] == 40
    first = changes["examples"][0]
    assert first["style"]["width"] == -3 and first["style"]["transform"]["reflect_x"]
    out = tmp_path / "labels.oas"
    copy.write(out)
    db = database(out)
    shapes = list(db.top_cell().shapes(db.layer(2, 3)).each())
    assert len(shapes) == 41
    assert sorted((s.text.x, s.text.y) for s in shapes if s.property(7) == "pin") == [(0, 3), (5, 11)]
    layout.add_path("PAD", (3, 0), [(0, 0), (100, 0)], 3)
    assert any(d["field"] == "path.width" for d in layout.oas_text_anchors()[0].diagnostics("oas"))
def test_klayout_rdb_locations_to_clip_and_flow(tmp_path):
    import klayout.rdb as rdb
    from layouttk import review_markers

    path = FIXTURES / "sky130-inv.gds"
    cell = "sky130_fd_sc_hd__inv_1"
    db = Layout.read(path)
    report = rdb.ReportDatabase("Review")
    report.top_cell_name = cell
    root = report.create_cell(cell)
    category = report.create_category("width < 100 nm")
    left, right = kdb.DEdge(.34, 1.5, .34, 1.6), kdb.DEdge(.35, 1.5, .35, 1.6)
    for value in (kdb.DEdgePair(left, right), kdb.DBox(.3, 1.4, 1, 2.40001),
                  kdb.DPath([kdb.DPoint(0, 1), kdb.DPoint(1, 0)], .2)):
        item = report.create_item(root.rdb_id(), category.rdb_id())
        item.add_value(value)
        item.add_value("Detector output")
    markers = tmp_path / "width.lyrdb"
    report.save(str(markers))
    first = review_markers(db, markers, limit=1)
    assert first["next_offset"] == 1 and first["located"] == 2
    assert first["items"] == 3 and first["unlocated"] == 1 and first["unsupported_values"] == 1
    location = first["locations"][0]
    assert location["cell"] == cell and location["bounds"] == [340, 1500, 350, 1600]
    x0, y0, x1, y1 = location["window"]
    assert write_svg_clip(db, None, cell=cell, layers=[[65, 20]],
                          window=[[x0, y0], [x1, y1]])["paths"] == 1
    args = dict(lyrdb=str(markers), limit=1, lyrdb_sha256=first["lyrdb_sha256"], offset=1)
    last = review_markers(db, **args)
    assert last["locations"][0]["bounds"] == [300, 1400, 1000, 2401]
    job = dict(version=1, cell=cell, input=str(path), operations=[dict(op="markers", **args)])
    assert flow.execute(job)["results"] == [last] == flow.execute(job, plan=True)["results"]
    for bad in ({"limit": 513}, {"offset": True}, {"offset": -1}, {"limit": 0}):
        with pytest.raises(ValueError):
            review_markers(db, markers, **bad)
    with pytest.raises(ValueError):
        flow.execute(job | {"output": str(tmp_path / "unwanted.gds")})
    markers.write_bytes(b"<report-database><items/></report-database>")
    with pytest.raises(ValueError, match="fingerprint"):
        flow.execute(job)
    assert review_markers(db, markers.read_bytes())["locations"] == []
    with pytest.raises(ValueError, match="8 MiB"):
        review_markers(db, b"x" * (8 * 1024**2 + 1))


@pytest.mark.parametrize("target", ["gds", "oas"])
@pytest.mark.parametrize("action", ["replace", "delete"])
def test_one_member_of_an_array_of_repeated_polygons(tmp_path, target, action):
    db = Layout()
    db.add_cell("PAD")
    db.add_cell("TOP")
    triangle = [[-2, 1], [11, 0], [3, 9]]
    revised = [[-2, 1], [12, 0], [3, 9]]
    db.edit_polygon(dict(action="add", layer=[7, 0], cell="PAD", points=triangle))
    db.set_repetition("PAD", 0, [(30, -20), (60, 10)])
    db.set_properties([Property.gds(9, b"finger")], cell="PAD", element=0)
    db.add_reference("TOP", "PAD", (31, 12), columns=3, column_step=(100, 0))
    db.set_properties([Property.gds(8, b"array")], cell="TOP", element=0)
    src = tmp_path / "source.oas"
    db.write(src)
    initial = Layout.read(src)
    assert initial.dbu_nm == 1
    old = initial.polygon_info("PAD", 0)
    change = dict(action=action, layer=[7, 0], cell="PAD", element=0, expected=old["points"])
    if action == "replace":
        change["points"] = revised
    path = [["TOP", 0, 1], ["PAD", 0, 1]]
    op = dict(op="convert", to=target, polygon_edit=change, occurrence=path)
    dest = tmp_path / f"single.{target}"
    if target == "gds":
        op["expand_repetitions"] = 20
    job = dict(version=1, cell="TOP", input=str(src), operations=[op], output=str(dest))
    for bad in (path[1:], path + [path[1]], [["TOP", 0, 3], path[1]], [["TOP", 0, False], path[1]]):
        with pytest.raises((LayoutError, ValueError)):
            flow.execute(job | dict(operations=[op | dict(occurrence=bad)]))
        with pytest.raises((LayoutError, ValueError)):
            initial.edit_polygon_at(change, bad)
        assert initial.polygon_info("PAD", 0) == old and not dest.exists()
    report = initial.edit_polygon_at(change, path)
    assert report["created_cells"] == ["PAD_U1"] and report["split_groups"] == 2
    assert report["path"] == ([["TOP", 0, 0], ["PAD_U1", 0, 0]] if action == "replace" else None)
    assert initial.polygon_info("PAD", 0) == old
    assert flow.execute(job, plan=True)["results"][0]["instance"] == report
    assert not dest.exists()
    assert flow.execute(job)["results"][0]["instance"] == report
    raw = database(dest)
    layer = raw.layer(7, 0)
    assert raw.dbu == 0.001 and raw.cells() == 3
    assert [i.property(8) for i in raw.top_cell().each_inst()] == ["array"] * 3
    assert [s.property(9) for s in raw.cell("PAD").shapes(layer).each()] == ["finger"] * 3
    count = 3 if action == "replace" else 2
    assert [s.property(9) for s in raw.cell("PAD_U1").shapes(layer).each()] == ["finger"] * count
    expected = kdb.Region()
    for dx in (0, 100, 200):
        for u, v in ((0, 0), (30, -20), (60, 10)):
            selected = dx == 100 and u == 30
            if selected and action == "delete":
                continue
            points = revised if selected else triangle
            expected.insert(kdb.Polygon([kdb.Point(x + 31 + u + dx, y + 12 + v) for x, y in points]))
    placed = kdb.Region(raw.top_cell().begin_shapes_rec(layer))
    assert placed.count() == 6 + count and (placed ^ expected).is_empty()

def test_reproduce_public_vertex_and_svg_examples(tmp_path):
    import json
    import subprocess
    import sys
    demos = Path(__file__).resolve().parents[1] / "examples" / "public_layouts"
    for name in ("polygon_edit", "instance_edit", "svg_clip"):
        output = tmp_path / name
        subprocess.run([sys.executable, str(demos / f"{name}.py"), str(output)], check=True)
        report = json.loads((output / "review.json").read_text(encoding="utf-8"))
        if name == "polygon_edit":
            assert report["python"]["xor_dbu2"] == 5000
        elif name == "instance_edit":
            assert report["python"]["xor_dbu2"] == 740000
            assert report["python"]["sha256"] == hashlib.sha256((output / "python.oas").read_bytes()).hexdigest()
            assert report["instance"]["created_cells"] == ["ebeam_y_1550_U1"]
        else:
            assert report["layers"] == [[1, 0], [1, 10], [1, 99]]
            assert report["svg_sha256"] == hashlib.sha256((output / "splitter.svg").read_bytes()).hexdigest()


@pytest.mark.parametrize("suffix", ["gds", "oas", "gds.gz", "oas.gz"])
def test_review_only_selected_layers_from_file(tmp_path, suffix):
    from layouttk import SvgClipIndex, scan_layers, write_layer_view

    path = tmp_path / f"review.{suffix}"
    db = kdb.Layout()
    db.dbu = 0.0005
    top, leaf = db.create_cell("TOP"), db.create_cell("LEAF")
    leaf.shapes(db.layer(1, 0)).insert(kdb.Box(0, 0, 100, 100))
    leaf.shapes(db.layer(9, 0)).insert(kdb.Box(0, 1, 100, 10))
    leaf.shapes(db.layer(9, 1)).insert(kdb.Text("TEST", kdb.Trans(1, 2)))
    top.insert(kdb.CellInstArray(leaf.cell_index(), kdb.Trans(10, 10),
                                 kdb.Vector(110, 0), kdb.Vector(0, 20), 3, 2))
    db.write(str(path))

    counts = scan_layers(path)
    assert counts["dbu_nm"] == pytest.approx(0.5)
    assert counts["format"] == suffix.split(".")[0]
    assert counts["top_cells"] == ["TOP"] and counts["cells"] == 2
    assert counts["references"] == 1
    assert counts["layers"] == [
        dict(number=1, datatype=0, shapes=1, texts=0),
        dict(number=9, datatype=0, shapes=1, texts=0),
        dict(number=9, datatype=1, shapes=0, texts=1),
    ]
    job = dict(version=1, input=str(path), operations=[dict(op="scan")])
    inspected = flow.execute(job)
    assert inspected["results"] == [counts]
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    assert inspected["input_sha256"] == sha
    with pytest.raises(ValueError, match="fingerprint"):
        flow.execute(dict(job, sha256="0" * 64))
    for invalid in (dict(output="bad.gds"), dict(cell="TOP"),
                    dict(operations=[dict(op="scan", budget_bytes=True)])):
        with pytest.raises(ValueError):
            flow.validate(job | invalid)

    full = Layout.read(path)
    pairs = [[9, 0], [9, 1]]
    subset = SvgClipIndex.from_file(path, layers=pairs)
    assert set(subset.cell_names) == set(full.cell_names)
    assert subset.dbu_nm == full.dbu_nm
    # Skipping 1/0 must not renumber the palette, drop the array or change units.
    options = dict(cell="TOP", window=[[10, 10], [400, 50]])
    style = tmp_path / "file.lyp"
    write_layer_view(full, style, layers=[Layer(1, 0)])
    for i, lyp in enumerate([None, str(style)]):
        ref, out = tmp_path / f"full{i}.svg", tmp_path / f"subset{i}.svg"
        expected = write_svg_clip(full, ref, layers=pairs, **options, lyp=lyp)
        step = dict(op="svg", layers=pairs, read_layers=True, window=options["window"])
        if lyp:
            step.update(lyp=lyp)
        job = dict(version=1, input=str(path), sha256=sha, cell="TOP", output=str(out), operations=[step])
        assert flow.execute(job, plan=True)["results"] == [expected]
        assert not out.exists()
        assert flow.execute(job)["results"] == [expected]
        assert out.read_bytes() == ref.read_bytes()
        assert expected["paths"] == expected["labels"] == 6
        with pytest.raises(FileExistsError):
            flow.execute(job)
    assert write_svg_clip(subset, None, **options)["paths"] == 6
    for bad in ([], [[102, 0]], [(True, 0)], [[9, -1]], [(9, 0, 0)]):
        with pytest.raises(ValueError):
            SvgClipIndex.from_file(path, layers=bad)
    with pytest.raises(ValueError):
        scan_layers(path, budget_bytes=1)
    with pytest.raises(ValueError):
        SvgClipIndex.from_file(path, layers=pairs, budget_bytes=1)
    for invalid in (dict(layers=[]), dict(read_layers=False, budget_bytes=1024),
                    dict(read_layers=1)):
        with pytest.raises(ValueError):
            flow.validate(dict(job, operations=[step | invalid]))


def test_scan_counts_stored_arrays_and_rejects_truncated_stream(tmp_path):
    from layouttk import SvgClipIndex, scan_layers

    path = FIXTURES / "openebl-mzi.oas"
    report = scan_layers(path)
    assert report["references"] == 19
    assert report["layers"][1] == dict(number=1, datatype=10, shapes=27, texts=35)
    truncated = tmp_path / "truncated.oas"
    truncated.write_bytes(path.read_bytes()[:-16])
    with pytest.raises(LayoutError):
        scan_layers(truncated)
    with pytest.raises(LayoutError):
        SvgClipIndex.from_file(truncated, layers=frozenset({(1, 10)}))
