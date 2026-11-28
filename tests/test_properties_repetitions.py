"""Cross-check property ownership and explicit OASIS repetitions with independent tools."""

from math import pi

import gdstk
import klayout.db as kdb
import pytest

from layouttk import Layout, UnsupportedFeatureError


DBU = 1e-9
KEEP = (3, 2)
DROP = (3, 5)
ORIGIN = (-17, 23)


def read_klayout(path):
    options = kdb.LoadLayoutOptions()
    options.properties_enabled = True
    options.oasis_read_all_properties = True
    layout = kdb.Layout()
    layout.read(str(path), options)
    return layout


def write_gdstk(path):
    oasis = path.suffix == ".oas"
    layout = gdstk.Library("MASK", unit=DBU, precision=DBU)
    leaf = layout.new_cell("LEAF")
    top = layout.new_cell("TOP")
    if oasis:
        layout.set_property("ROLE", "library")
        leaf.set_property("ROLE", "leaf-cell")
    for tag, note in [(DROP, "rejected"), (KEEP, "selected")]:
        shape = gdstk.rectangle((1, 2), (4, 7), layer=tag[0], datatype=tag[1])
        leaf.add(shape)
        if oasis:
            shape.set_property("ROLE", note)
        else:
            shape.set_gds_property(17, note)
    ref = gdstk.Reference(leaf, ORIGIN)
    top.add(ref)
    if oasis:
        ref.set_property("ROLE", "instance")
        layout.write_oas(path)
    else:
        ref.set_gds_property(17, "instance")
        layout.write_gds(path)


def write_klayout(path):
    oasis = path.suffix == ".oas"
    layout = kdb.Layout()
    layout.dbu = DBU * 1e6
    leaf = layout.create_cell("LEAF")
    top = layout.create_cell("TOP")
    key = "ROLE" if oasis else 17
    if oasis:
        layout.set_property(key, "library")
        leaf.set_property(key, "leaf-cell")
    for tag, note in [(DROP, "rejected"), (KEEP, "selected")]:
        shape = leaf.shapes(layout.layer(*tag)).insert(kdb.Box(1, 2, 4, 7))
        shape.set_property(key, note)
    ref = top.insert(kdb.CellInstArray(leaf, kdb.Trans(*ORIGIN)))
    ref.set_property(key, "instance")
    options = kdb.SaveLayoutOptions()
    options.set_format_from_filename(str(path))
    options.oasis_write_std_properties = False
    layout.write(str(path), options)


def check_with_gdstk(path, selected):
    oasis = path.suffix == ".oas"
    layout = (gdstk.read_oas if oasis else gdstk.read_gds)(path, unit=DBU)
    leaf = layout["LEAF"]
    (ref,) = layout["TOP"].references
    if oasis:
        assert layout.get_property("ROLE") == [b"library"]
        assert leaf.get_property("ROLE") == [b"leaf-cell"]
        assert ref.get_property("ROLE") == [b"instance"]
    else:
        assert ref.get_gds_property(17).rstrip("\0") == "instance"
    got = {}
    for shape in leaf.polygons:
        tag = (shape.layer, shape.datatype)
        got[tag] = (
            shape.get_property("ROLE")[0].decode()
            if oasis
            else shape.get_gds_property(17).rstrip("\0")
        )
    assert got == selected
    assert len(leaf.polygons) == len(selected)


def check_with_klayout(path, selected):
    oasis = path.suffix == ".oas"
    key = "ROLE" if oasis else 17
    layout = read_klayout(path)
    leaf = layout.cell("LEAF")
    (ref,) = layout.cell("TOP").each_inst()
    assert ref.property(key) == "instance"
    if oasis:
        assert layout.property(key) == "library"
        assert leaf.property(key) == "leaf-cell"
    for tag in [KEEP, DROP]:
        shapes = list(leaf.shapes(layout.layer(*tag)).each())
        if tag in selected:
            assert len(shapes) == 1
            assert shapes[0].property(key) == selected[tag]
        else:
            assert shapes == []


@pytest.mark.parametrize(
    "writer", [write_gdstk, write_klayout], ids=["gdstk", "klayout"]
)
@pytest.mark.parametrize("extension", [".gds", ".oas"])
def test_external_property_owners_survive_roundtrip_and_filter(
    tmp_path, writer, extension
):
    source = tmp_path / ("external" + extension)
    writer(source)
    for stem, layers, expected in [
        ("all", None, {KEEP: "selected", DROP: "rejected"}),
        ("filtered", [KEEP], {KEEP: "selected"}),
    ]:
        result = tmp_path / (stem + extension)
        restored = Layout.read(source, layers=layers)
        restored.write(result)
        check_with_gdstk(result, expected)
        check_with_klayout(result, expected)


@pytest.mark.parametrize(
    "writer", [write_gdstk, write_klayout], ids=["gdstk", "klayout"]
)
def test_gds_properties_cross_oasis_and_return_to_gds(tmp_path, writer):
    source = tmp_path / "external.gds"
    writer(source)
    oasis = tmp_path / "carrier.oas"
    Layout.read(source).write(oasis)
    intermediate = gdstk.read_oas(oasis)
    (ref,) = intermediate["TOP"].references
    assert ref.get_gds_property(17).rstrip("\0") == "instance"
    assert {
        shape.datatype: shape.get_gds_property(17).rstrip("\0")
        for shape in intermediate["LEAF"].polygons
    } == {KEEP[1]: "selected", DROP[1]: "rejected"}
    result = tmp_path / "returned.gds"
    Layout.read(oasis).write(result)
    check_with_gdstk(result, {KEEP: "selected", DROP: "rejected"})
    check_with_klayout(result, {KEEP: "selected", DROP: "rejected"})


def test_typed_properties_and_distinct_cell_scopes(tmp_path):
    layout = Layout("MASK")
    layout.add_cell("LEAF")
    layout.add_text("LEAF", KEEP, ORIGIN, "PIN")
    typed = [
        (
            "MEASURE",
            False,
            [
                ("unsigned", 5),
                ("signed", -3),
                ("real", 5.0),
                ("ratio", (False, 1, 3)),
                ("ascii", "two words"),
                ("binary", b"\x00\xff"),
                ("name", "PIN_NAME"),
            ],
        )
    ]
    cell = [("ON_CELL", False, [("signed", -3)])]
    cell_name = [("ON_NAME", False, [("unsigned", 7)])]
    feature = [("PIN_ROLE", False, [("name", "INPUT")])]
    layout.set_properties(typed)
    layout.set_properties(cell, cell="LEAF")
    layout.set_properties(cell_name, cell="LEAF", cell_name=True)
    layout.set_properties(feature, cell="LEAF", element=0)
    result = tmp_path / "typed.oas"
    layout.write(result)
    restored = Layout.read(result)
    assert restored.get_properties() == typed
    assert restored.get_properties(cell="LEAF") == cell
    assert restored.get_properties(cell="LEAF", cell_name=True) == cell_name
    assert restored.get_properties(cell="LEAF", element=0) == feature
    external = gdstk.read_oas(result)
    assert external.get_property("MEASURE") == [
        5,
        -3,
        5.0,
        pytest.approx(1 / 3),
        b"two words",
        b"\x00\xff",
        b"PIN_NAME",
    ]
    assert external["LEAF"].get_property("ON_CELL") == [-3]
    assert external["LEAF"].get_property("ON_NAME") == [7]
    assert external["LEAF"].labels[0].get_property("PIN_ROLE") == [b"INPUT"]
    with pytest.raises(UnsupportedFeatureError):
        restored.check_write("gds")


def test_locates_unconvertible_element_property(tmp_path):
    layout = Layout("MASK")
    layout.add_cell("LEAF")
    layout.add_text("LEAF", KEEP, ORIGIN, "PIN")
    layout.set_properties(
        [("PROCESS", False, [("unsigned", 12)])], cell="LEAF", element=0
    )
    destination = tmp_path / "original.gds"
    destination.write_bytes(b"existing artifact")
    with pytest.raises(UnsupportedFeatureError) as exc:
        layout.write(destination)
    assert "LEAF" in str(exc.value)
    assert "3/2" in str(exc.value)
    assert destination.read_bytes() == b"existing artifact"


REF_OFFSETS = [(-3, 5), (4, -11), (13, 9)]
SHAPE_ORIGIN = (11, 7)


def check_gdstk_offsets(record, expected):
    # gdstk converts database units to floating-point coordinates on import.
    actual = sorted(map(tuple, record.repetition.get_offsets()))
    assert len(actual) == 1 + len(expected)
    for got, want in zip(actual, sorted([(0, 0), *expected]), strict=True):
        assert got == pytest.approx(want, rel=0, abs=1e-12)


def test_authored_irregular_repetitions_are_not_expanded(tmp_path):
    layout = Layout()
    layout.add_cell("LEAF")
    layout.add_cell("TOP")
    layout.add_text("LEAF", KEEP, SHAPE_ORIGIN, "PIN")
    layout.add_reference("TOP", "LEAF", ORIGIN, angle_deg=90, reflect_x=True)
    tags = [("LABEL", False, [("unsigned", 17)])]
    for cell in ["LEAF", "TOP"]:
        layout.set_properties(tags, cell=cell, element=0)
        layout.set_repetition(cell, 0, REF_OFFSETS)
        assert layout.get_properties(cell=cell, element=0) == tags
    result = tmp_path / "authored.oas"
    layout.write(result)
    native = Layout.read(result)
    for cell in ["LEAF", "TOP"]:
        (record,) = native.elements(cell)
        assert record["array"] == {"offsets": REF_OFFSETS}
        assert native.get_properties(cell=cell, element=0) == tags
    external = gdstk.read_oas(result, unit=DBU)
    (label,) = external["LEAF"].labels
    (ref,) = external["TOP"].references
    for record in [label, ref]:
        check_gdstk_offsets(record, REF_OFFSETS)
    for cell in ["LEAF", "TOP"]:
        native.set_properties([], cell=cell, element=0)
    with pytest.raises(UnsupportedFeatureError):
        native.check_write("gds")
    native.set_repetition("LEAF", 0)
    with pytest.raises(UnsupportedFeatureError):
        native.check_write("gds")
    native.set_repetition("TOP", 0)
    native.check_write("gds")


@pytest.mark.parametrize(
    ("kind", "offsets"),
    [
        ("x_offsets", [(4, 0), (16, 0), (24, 0)]),
        ("y_offsets", [(0, 3), (0, 10), (0, 19)]),
        ("offsets", [(4, -7), (-2, 9), (5, 11)]),
    ],
)
def test_external_explicit_repetitions_preserve_offsets_and_properties(
    tmp_path, kind, offsets
):
    library = gdstk.Library(unit=DBU, precision=DBU)
    leaf = library.new_cell("LEAF")
    top = library.new_cell("TOP")
    shape = gdstk.rectangle(SHAPE_ORIGIN, (15, 13), layer=KEEP[0], datatype=KEEP[1])
    components = {
        "x_offsets": [x for x, _ in offsets],
        "y_offsets": [y for _, y in offsets],
        "offsets": offsets,
    }
    shape.repetition = gdstk.Repetition(**{kind: components[kind]})
    shape.set_property("ROLE", "repeated-shape")
    leaf.add(shape)
    ref = gdstk.Reference(leaf, ORIGIN, rotation=pi / 2, x_reflection=True)
    ref.repetition = gdstk.Repetition(offsets=REF_OFFSETS)
    ref.set_property("ROLE", "repeated-ref")
    top.add(ref)
    source = tmp_path / "external.oas"
    library.write_oas(source)
    native = Layout.read(source, layers=[KEEP])
    for cell, expected in [("LEAF", offsets), ("TOP", REF_OFFSETS)]:
        (record,) = native.elements(cell)
        assert record["array"]["offsets"] == expected
    result = tmp_path / "restored.oas"
    native.write(result)
    external = gdstk.read_oas(result, unit=DBU)
    (shape,) = external["LEAF"].polygons
    (ref,) = external["TOP"].references
    check_gdstk_offsets(shape, offsets)
    check_gdstk_offsets(ref, REF_OFFSETS)
    assert shape.get_property("ROLE") == [b"repeated-shape"]
    assert ref.get_property("ROLE") == [b"repeated-ref"]
    checked = read_klayout(result)
    shapes = list(checked.cell("LEAF").shapes(checked.layer(*KEEP)).each())
    assert len(shapes) == 1 + len(offsets)
    assert all(s.property("ROLE") == "repeated-shape" for s in shapes)
    assert {(s.bbox().left, s.bbox().bottom) for s in shapes} == {
        (SHAPE_ORIGIN[0] + x, SHAPE_ORIGIN[1] + y) for x, y in [(0, 0), *offsets]
    }
    refs = list(checked.cell("TOP").each_inst())
    assert all(r.property("ROLE") == "repeated-ref" for r in refs)
    transforms = [tr for r in refs for tr in r.cell_inst.each_cplx_trans()]
    assert len(transforms) == 1 + len(REF_OFFSETS)
    assert all(tr.is_mirror() and tr.angle == pytest.approx(90) for tr in transforms)
    assert {(tr.disp.x, tr.disp.y) for tr in transforms} == {
        (ORIGIN[0] + x, ORIGIN[1] + y) for x, y in [(0, 0), *REF_OFFSETS]
    }


def test_gds_attribute_numbers_duplicate_values_and_binary_payloads_survive(tmp_path):
    properties = [
        ("S_GDS_PROPERTY", True, [("unsigned", 17), ("binary", b"abc")]),
        ("S_GDS_PROPERTY", True, [("unsigned", 17), ("binary", b"a\x00b")]),
        ("S_GDS_PROPERTY", True, [("unsigned", 24), ("binary", b"second")]),
    ]
    layout = Layout()
    layout.add_cell("LEAF")
    layout.add_text("LEAF", KEEP, ORIGIN, "PIN")
    layout.set_properties(properties, cell="LEAF", element=0)
    gds = tmp_path / "values.gds"
    oasis = tmp_path / "carrier.oas"
    layout.write(gds)
    decoded = Layout.read(gds)
    assert decoded.get_properties(cell="LEAF", element=0) == properties
    decoded.write(oasis)
    decoded = Layout.read(oasis)
    assert decoded.get_properties(cell="LEAF", element=0) == properties
    decoded.write(gds)
    assert Layout.read(gds).get_properties(cell="LEAF", element=0) == properties


@pytest.mark.parametrize(
    "scope", [{}, {"cell": "LEAF"}, {"cell": "LEAF", "cell_name": True}]
)
def test_gds_preflight_rejects_properties_without_gds_owner(scope):
    layout = Layout()
    layout.add_cell("LEAF")
    layout.set_properties([("NOTE", False, [("name", "DIE")])], **scope)
    layout.check_write("oas")
    with pytest.raises(UnsupportedFeatureError):
        layout.check_write("gds")


@pytest.mark.parametrize(
    "offsets",
    [
        [(0, 0), (12, -21), (-6, 27), (15, 33)],
        [(0, 0), (33, 0), (75, 0), (99, 0), (141, 0)],
        [(0, 0), (0, 33), (0, 75), (0, 99), (0, 141)],
    ],
    ids=["arbitrary-grid", "x-grid", "y-grid"],
)
def test_klayout_written_repetition_positions_survive(tmp_path, offsets):
    library = kdb.Layout()
    library.dbu = DBU * 1e6
    leaf = library.create_cell("LEAF")
    top = library.create_cell("TOP")
    for x, y in offsets:
        box = kdb.Box(11 + x, 7 + y, 15 + x, 13 + y)
        leaf.shapes(library.layer(*KEEP)).insert(box).set_property("ROLE", "shape")
        ref = kdb.CellInstArray(leaf, kdb.Trans(1, True, ORIGIN[0] + x, ORIGIN[1] + y))
        top.insert(ref).set_property("ROLE", "ref")
    source = tmp_path / "compressed.oas"
    options = kdb.SaveLayoutOptions()
    options.set_format_from_filename(str(source))
    options.oasis_compression_level = 2
    options.oasis_write_std_properties = False
    library.write(str(source), options)

    restored = Layout.read(source)
    for cell in ["LEAF", "TOP"]:
        (record,) = restored.elements(cell)
        assert len(record["array"]["offsets"]) == len(offsets) - 1
    result = tmp_path / "restored.oas"
    restored.write(result)
    external = gdstk.read_oas(result, unit=DBU)
    (shape,) = external["LEAF"].polygons
    (ref,) = external["TOP"].references
    assert shape.get_property("ROLE") == [b"shape"]
    assert ref.get_property("ROLE") == [b"ref"]
    assert ref.rotation == pytest.approx(pi / 2)
    assert ref.x_reflection
    # KLayout can choose any occurrence as the base when it packs individual shapes.
    for record, base, expected in [
        (shape, shape.points.min(axis=0), SHAPE_ORIGIN),
        (ref, ref.origin, ORIGIN),
    ]:
        actual = sorted(
            (base[0] + x, base[1] + y) for x, y in record.repetition.get_offsets()
        )
        wanted = sorted((expected[0] + x, expected[1] + y) for x, y in offsets)
        for got, want in zip(actual, wanted, strict=True):
            assert got == pytest.approx(want, rel=0, abs=1e-12)
