"""Cross-tool regressions for raw GDS utilities, properties and GDS extended paths."""

import datetime as dt
import hashlib
import io

import pytest
from layouttk import Layout, Property
from layouttk.gds_tools import (
    GdsWriter,
    cell_bytes,
    element_bytes,
    gdsii_hash,
    get_binary_cells,
    get_gds_units,
    set_gdsii_timestamp,
)


def test_raw_element_and_cell_records_match_gdspy_and_reassemble(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    kdb = pytest.importorskip("klayout.db")
    gdspy.library.use_current_library = False
    source = gdspy.GdsLibrary(unit=1e-6, precision=1e-9)
    leaf = source.new_cell("LEAF")
    leaf.add(gdspy.Rectangle((0, 0), (1, 1), layer=7))
    top = source.new_cell("TOP")
    elements = [
        gdspy.Rectangle((-2, -3), (4, 5), layer=6, datatype=2),
        gdspy.FlexPath(
            [(-1, 1), (5, 1)], 0.25, ends=(0.125, 0.5), layer=8, gdsii_path=True
        ),
        gdspy.Label("VDD", (1, 2), anchor="sw", rotation=90, layer=9),
        gdspy.CellReference(leaf, (2, 8), magnification=2),
        gdspy.CellArray(leaf, 2, 3, (4, 7), origin=(-5, 8)),
    ]
    for idx, elem in enumerate(elements):
        elem.properties[20 + idx] = f"pin-{idx}"
        top.add(elem)
    fixture = tmp_path / "source.gds"
    stamp = dt.datetime(2024, 2, 29, 22, 50, 41)
    source.write_gds(fixture, timestamp=stamp)
    layout = Layout.read(fixture)
    for idx, (elem, typecode) in enumerate(
        zip(elements, [8, 9, 12, 10, 11], strict=True)
    ):
        emitted = element_bytes(layout, "TOP", idx)
        gdspy_bytes = io.BytesIO()
        elem.to_gds(gdspy_bytes, 1000)
        assert emitted == gdspy_bytes.getvalue()
        assert emitted[:4] == bytes([0, 4, typecode, 0])
        assert emitted[-4:] == bytes.fromhex("00041100")  # ENDEL
    gdspy_cell = io.BytesIO()
    top.to_gds(gdspy_cell, 1000, timestamp=stamp)
    assert cell_bytes(layout, "TOP", timestamp=stamp) == gdspy_cell.getvalue()
    scaled = io.BytesIO()
    elements[0].to_gds(scaled, 2000)
    assert element_bytes(layout.regrid(2), "TOP", 0) == scaled.getvalue()
    destination = tmp_path / "rebuilt.gds"
    with GdsWriter(destination, precision=layout.dbu_meters) as stream:
        stream.write_binary_cells(
            [cell_bytes(layout, "TOP"), cell_bytes(layout, "LEAF")]
        )
    left, right = kdb.Layout(), kdb.Layout()
    left.read(str(fixture))
    right.read(str(destination))
    assert left.cell("TOP").bbox() == right.cell("TOP").bbox()
    assert sum(1 for _ in right.cell("TOP").each_inst()) == 2
    assert right.cell("TOP").shapes(right.layer(6, 2)).size() == 1


def test_fragment_encodes_only_selected_records_and_rejects_bound_metadata():
    layout = Layout("LIB")
    layout.add_cell("TOP")
    layout.add_reference("TOP", "EXTERNAL")
    layout.add_circle("TOP", (2, 0), (0, 0), 3)
    layout.add_text("TOP", (2, 4), (0, 0), "VDD")
    assert b"EXTERNAL" in element_bytes(layout, "TOP", 0)
    with pytest.raises(ValueError, match="element 1.*CIRCLE"):
        cell_bytes(layout, "TOP")
    with pytest.raises(ValueError, match="index 3"):
        element_bytes(layout, "TOP", 3)
    with pytest.raises(ValueError, match="unknown cell"):
        cell_bytes(layout, "MISSING")
    layout.set_table_properties("text", "VDD", [Property.named("note", "tag")])
    with pytest.raises(ValueError, match="bound OASIS TEXTSTRING"):
        element_bytes(layout, "TOP", 2)
    layout.set_properties([Property.gds(7, b"payload")], cell="TOP", element=0)
    layout.set_table_properties(
        "property_string", b"payload", [Property.named("id", 5)]
    )
    with pytest.raises(ValueError, match="bound OASIS PROPSTRING"):
        element_bytes(layout, "TOP", 0)
    layout.remove_table_properties("property_string", b"payload")
    layout.set_table_properties(
        "property_name", "S_GDS_PROPERTY", [Property.named("id", 7)]
    )
    with pytest.raises(ValueError, match="bound OASIS PROPNAME"):
        element_bytes(layout, "TOP", 0)
    output = io.BytesIO()
    with (
        pytest.raises(ValueError, match="bound OASIS PROPNAME"),
        GdsWriter(output, allow_external_references=True) as stream,
    ):
        stream.write_cell(layout, name="TOP")
    assert output.getvalue() == b""


def test_units_raw_hash_stream_and_timestamp(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    # Chosen names ensure sorting by STRNAME record size and sorting by name disagree.
    source = tmp_path / "source.gds"
    lib = gdspy.GdsLibrary(name="demo", unit=2e-6, precision=5e-9)
    gdspy.library.use_current_library = False
    child = lib.new_cell("Z")
    child.add(gdspy.Rectangle((-1, 0), (1, 2)))
    top = lib.new_cell("ALONGER")
    top.add(gdspy.CellReference(child))
    lib.write_gds(source, timestamp=dt.datetime(2024, 11, 26))
    assert get_gds_units(source) == gdspy.get_gds_units(source)
    assert get_binary_cells(source) == gdspy.get_binary_cells(source)
    assert gdsii_hash(source) == gdspy.gdsii_hash(source)
    assert gdsii_hash(source, hashlib.sha256()) == gdspy.gdsii_hash(
        source, hashlib.sha256()
    )
    stream = io.BytesIO(source.read_bytes())
    assert get_gds_units(stream) == gdspy.get_gds_units(source)
    assert stream.read(4) == bytes.fromhex("001c0502")

    target = tmp_path / "stream.gds"
    with GdsWriter(target, unit=2e-6, precision=5e-9) as writer:
        writer.write_cell(top)
        writer.write_cell(child)
    assert gdsii_hash(target) == gdsii_hash(source)
    cells = get_binary_cells(target)
    destination = io.BytesIO()
    with GdsWriter(destination, precision=5e-9) as writer:
        writer.write_binary_cells(reversed(list(cells.values())))
    destination.seek(0)
    assert gdsii_hash(destination) == gdsii_hash(source)

    changed = dt.datetime(2020, 2, 29, 23, 5, 9)
    reference = tmp_path / "gdspy.gds"
    reference.write_bytes(source.read_bytes())
    set_gdsii_timestamp(source, changed)
    gdspy.set_gdsii_timestamp(reference, changed)
    assert source.read_bytes() == reference.read_bytes()
    assert gdspy.gdsii_hash(source) == gdsii_hash(target)


def test_atomic_writer_and_native_layout(tmp_path):
    f = tmp_path / "out.gds"
    f.write_bytes(b"original")
    layout = Layout("example", dbu_meters=1e-9)
    layout.add_cell("CHILD")
    layout.add_cell("TOP")
    layout.add_reference("TOP", "CHILD")
    with pytest.raises(ValueError, match="missing"), GdsWriter(f) as out:
        out.write_cell(layout, name="TOP")
    assert f.read_bytes() == b"original"
    with GdsWriter(f) as out:
        out.write_cell(layout, name="TOP")
        out.write_cell(layout, name="CHILD")
    assert Layout.read(f).top_cells == ["TOP"]
    with (
        pytest.raises(ValueError, match="database units"),
        GdsWriter(f, precision=1e-8) as out,
    ):
        out.write_cell(layout, name="TOP")
    assert Layout.read(f).top_cells == ["TOP"]


def test_extended_polygon_paths_and_properties_against_gdspy(tmp_path):
    import warnings

    gdspy = pytest.importorskip("gdspy")
    np = pytest.importorskip("numpy")
    gdspy.library.use_current_library = False
    lib = gdspy.GdsLibrary(unit=1e-6, precision=1e-9)
    cell = lib.new_cell("LONG")
    original = gdspy.Polygon([(i, i % 2) for i in range(10_000)] + [(5000, 100)])
    original.properties = {77: "trace"}
    cell.add(original)
    for index, cap in enumerate(["round", "extended", (-2, 4)]):
        p = gdspy.FlexPath(
            [(0, 0), (10, 3)],
            2,
            ends=cap,
            gdsii_path=True,
            width_transform=False,
            layer=index + 1,
        )
        p.properties[25] = f"net-{index}"
        cell.add(p)
    src, dst = tmp_path / "long.gds", tmp_path / "copy.gds"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        lib.write_gds(src)
        Layout.read(src).write(dst)
        decoded = gdspy.GdsLibrary(infile=dst).cells["LONG"]
        baseline = gdspy.GdsLibrary(infile=src).cells["LONG"]
    assert np.array_equal(decoded.polygons[0].polygons[0], original.polygons[0])
    assert decoded.polygons[0].properties == {77: "trace"}
    for actual, expected in zip(decoded.paths, baseline.paths, strict=True):
        assert actual.width_transform is False
        assert actual.ends == expected.ends
        assert np.array_equal(actual.widths, expected.widths)
        assert actual.properties == expected.properties


def test_stream_writer_can_explicitly_preserve_external_reference(tmp_path):
    path = tmp_path / "external.gds"
    source = Layout("MASK")
    source.add_cell("TOP")
    source.add_reference("TOP", "EXTERNAL")
    with GdsWriter(path, allow_external_references=True) as stream:
        stream.write_cell(source, name="TOP")
    assert set(get_binary_cells(path)) == {"TOP"}
    with pytest.raises(ValueError, match="missing"):
        Layout.read(path)


def test_box_with_boxtype_and_properties_imports_as_rectangle(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    kdb = pytest.importorskip("klayout.db")
    gdspy.library.use_current_library = False
    library = gdspy.GdsLibrary(unit=1e-6, precision=1e-6)
    cell = library.new_cell("BOXCELL")
    rectangle = gdspy.Rectangle((-3, -4), (7, 11), layer=3, datatype=7)
    rectangle.properties[8] = "marker"
    cell.add(rectangle)
    path = tmp_path / "box.gds"
    library.write_gds(path)
    raw = bytearray(path.read_bytes())
    pos = 0
    while pos < len(raw):
        size = int.from_bytes(raw[pos : pos + 2], "big")
        if raw[pos + 2] == 8:  # BOUNDARY -> BOX
            raw[pos + 2] = 0x2D
        elif raw[pos + 2] == 14:  # DATATYPE -> BOXTYPE
            raw[pos + 2] = 0x2E
        pos += size
    path.write_bytes(raw)
    with pytest.warns(UserWarning, match="BOX"):
        original = gdspy.GdsLibrary(infile=path).cells["BOXCELL"].polygons[0]
    out = tmp_path / "boundary.gds"
    Layout.read(path).write(out)
    restored = gdspy.GdsLibrary(infile=out).cells["BOXCELL"].polygons[0]
    assert original.layers == restored.layers == [3]
    assert original.datatypes == restored.datatypes == [7]
    assert original.properties == restored.properties == {8: "marker"}
    assert original.polygons[0].tolist() == restored.polygons[0].tolist()
    for f in (path, out):
        independent = kdb.Layout()
        independent.read(str(f))
        assert (
            str(independent.cell("BOXCELL").bbox(independent.layer(3, 7)))
            == "(-3,-4;7,11)"
        )


def test_text_stroke_records_and_signed_width_survive_roundtrip(tmp_path):
    import struct

    gdspy = pytest.importorskip("gdspy")
    gdspy.library.use_current_library = False
    library = gdspy.GdsLibrary()
    library.new_cell("TEXT").add(gdspy.Label("PIN", (1, 2)))
    path = tmp_path / "styled.gds"
    library.write_gds(path)
    stream = bytearray(path.read_bytes())
    pos = 0
    # Stroke fields follow PRESENTATION and precede STRANS/XY.
    while stream[pos + 2] != 0x10:
        pos += int.from_bytes(stream[pos : pos + 2], "big")
    stroke = struct.pack(">HHhHHi", 6, 0x2102, 2, 8, 0x0F03, -3)
    stream[pos:pos] = stroke
    path.write_bytes(stream)
    assert gdspy.GdsLibrary(infile=path).cells["TEXT"].labels[0].text == "PIN"
    layout = Layout.read(path)
    assert stroke in layout.to_bytes("gds")
    assert {d["field"] for d in layout.diagnostics("oas")} >= {
        "text.stroke_width",
        "text.path_type",
    }
    assert struct.pack(">HHhHHi", 6, 0x2102, 2, 8, 0x0F03, -6) in layout.to_bytes(
        "gds", regrid_factor=2
    )
