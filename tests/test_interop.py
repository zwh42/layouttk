"""Exercise the installed Python package against independently produced layout files."""

from math import pi

import gdstk
import klayout.db as kdb
import pytest

from layouttk import Layout, UnsupportedFeatureError


DBU_METERS = 2e-9
# The odd X coordinates also exceed the consecutive-integer range of a float32.
POLYGON = [
    (16_777_217, -13),
    (16_777_239, -7),
    (16_777_231, 13),
    (16_777_221, 7),
    (16_777_225, 3),
]
SPINE = [(-23, 5), (-23, 29), (31, 29)]
WIDTH = 6
LABEL_AT = (-17, 23)
PLACEMENT = (73, -59)
POLYGON_LAYER = (7, 3)
PATH_LAYER = (7, 11)
TEXT_LAYER = (13, 3)


def write_gdstk(path):
    library = gdstk.Library("MASK", unit=DBU_METERS, precision=DBU_METERS)
    top = library.new_cell("TOP")
    leaf = library.new_cell("LEAF")
    library.new_cell("OTHER")
    leaf.add(
        gdstk.Polygon(POLYGON, layer=7, datatype=3),
        gdstk.FlexPath(SPINE, WIDTH, simple_path=True, layer=7, datatype=11),
        # GDSII PRESENTATION = 0 is the plain-text subset.
        gdstk.Label("PIN", LABEL_AT, anchor="nw", layer=13, texttype=3),
    )
    top.add(
        gdstk.Reference(
            leaf, PLACEMENT, rotation=pi / 2, magnification=1.5, x_reflection=True
        )
    )
    if path.suffix == ".gds":
        library.write_gds(path)
    else:
        library.write_oas(path)


def write_klayout(path):
    layout = kdb.Layout()
    layout.dbu = DBU_METERS * 1e6  # KLayout measures its DBU in micrometers.
    top = layout.create_cell("TOP")
    leaf = layout.create_cell("LEAF")
    layout.create_cell("OTHER")
    leaf.shapes(layout.layer(*POLYGON_LAYER)).insert(
        kdb.Polygon([kdb.Point(*p) for p in POLYGON])
    )
    leaf.shapes(layout.layer(*PATH_LAYER)).insert(
        kdb.Path([kdb.Point(*p) for p in SPINE], WIDTH)
    )
    leaf.shapes(layout.layer(*TEXT_LAYER)).insert(kdb.Text("PIN", kdb.Trans(*LABEL_AT)))
    top.insert(kdb.CellInstArray(leaf, kdb.ICplxTrans(1.5, 90, True, *PLACEMENT)))
    options = kdb.SaveLayoutOptions()
    options.set_format_from_filename(str(path))
    options.oasis_write_std_properties = False
    layout.write(str(path), options)


def polygon_ring(points):
    """Canonicalize the choice of first vertex and orientation while preserving edges."""
    ring = tuple(map(tuple, points))
    return min(
        seq[i:] + seq[:i] for seq in (ring, ring[::-1]) for i in range(len(ring))
    )


@pytest.mark.parametrize(
    "writer", [write_gdstk, write_klayout], ids=["gdstk", "klayout"]
)
@pytest.mark.parametrize("extension", [".gds", ".oas"])
def test_read_external_layout_and_extract(tmp_path, writer, extension):
    path = tmp_path / ("external" + extension)
    writer(path)
    layout = Layout.read(path)
    assert layout.dbu_meters == pytest.approx(DBU_METERS, rel=1e-12, abs=0)
    assert set(layout.cell_names) == {"TOP", "LEAF", "OTHER"}
    assert set(layout.top_cells) == {"TOP", "OTHER"}
    assert set(layout.layers) == {POLYGON_LAYER, PATH_LAYER, TEXT_LAYER}
    elements = layout.elements("LEAF")
    assert len(elements) == 3
    by_kind = {e["kind"]: e for e in elements}
    assert by_kind["polygon"]["layer"] == POLYGON_LAYER
    assert polygon_ring(by_kind["polygon"]["points"]) == polygon_ring(POLYGON)
    assert by_kind["path"]["layer"] == PATH_LAYER
    assert by_kind["path"]["points"] == SPINE
    assert by_kind["path"]["width"] == WIDTH
    assert by_kind["text"]["layer"] == TEXT_LAYER
    assert by_kind["text"]["origin"] == LABEL_AT
    assert by_kind["text"]["text"] == "PIN"
    (ref,) = layout.elements("TOP")
    assert ref["target"] == "LEAF"
    assert ref["origin"] == PLACEMENT
    assert ref["angle_deg"] == pytest.approx(90)
    assert ref["magnification"] == pytest.approx(1.5)
    assert ref["reflect_x"] is True

    filtered = Layout.read(path, layers=[PATH_LAYER])
    assert set(filtered.cell_names) == set(layout.cell_names)
    assert filtered.layers == [PATH_LAYER]
    assert filtered.elements("LEAF") == [by_kind["path"]]
    assert filtered.elements("TOP") == [ref]
    branch = filtered.extract("TOP")
    assert set(branch.cell_names) == {"TOP", "LEAF"}
    selected = Layout.read(path, top="TOP", layers=[PATH_LAYER])
    assert set(selected.cell_names) == set(branch.cell_names)
    assert selected.elements("LEAF") == branch.elements("LEAF")
    branch.add_text("LEAF", TEXT_LAYER, LABEL_AT, "EXTRACTED")
    assert filtered.elements("LEAF") == [by_kind["path"]]

    empty = Layout.read(path, layers=[])
    assert empty.elements("LEAF") == []
    assert empty.elements("TOP") == [ref]


def write_layouttk(path):
    layout = Layout("MASK", dbu_meters=DBU_METERS)
    layout.add_cell("TOP")
    layout.add_cell("LEAF")
    layout.add_polygon("LEAF", POLYGON_LAYER, POLYGON)
    layout.add_path("LEAF", PATH_LAYER, SPINE, WIDTH)
    layout.add_text("LEAF", TEXT_LAYER, LABEL_AT, "PIN")
    layout.add_reference(
        "TOP", "LEAF", PLACEMENT, angle_deg=90, magnification=1.5, reflect_x=True
    )
    layout.write(path)


@pytest.mark.parametrize("extension", [".gds", ".oas"])
def test_klayout_reads_wheel_output(tmp_path, extension):
    path = tmp_path / ("generated" + extension)
    write_layouttk(path)
    layout = kdb.Layout()
    layout.read(str(path))
    assert layout.dbu * 1e-6 == pytest.approx(DBU_METERS, rel=1e-12, abs=0)
    assert [cell.name for cell in layout.top_cells()] == ["TOP"]
    assert {cell.name for cell in layout.each_cell()} == {"TOP", "LEAF"}
    leaf = layout.cell("LEAF")
    (polygon,) = leaf.shapes(layout.layer(*POLYGON_LAYER)).each()
    assert polygon.is_polygon()
    assert polygon_ring(
        (p.x, p.y) for p in polygon.polygon.each_point_hull()
    ) == polygon_ring(POLYGON)
    (path_shape,) = leaf.shapes(layout.layer(*PATH_LAYER)).each()
    assert path_shape.is_path()
    assert [(p.x, p.y) for p in path_shape.path.each_point()] == SPINE
    assert path_shape.path.width == WIDTH
    assert path_shape.path.bgn_ext == path_shape.path.end_ext == 0
    (label,) = leaf.shapes(layout.layer(*TEXT_LAYER)).each()
    assert label.is_text()
    assert (label.text.x, label.text.y) == LABEL_AT
    assert label.text.string == "PIN"
    (inst,) = layout.cell("TOP").each_inst()
    assert inst.cell.name == "LEAF"
    transform = inst.cplx_trans
    assert (transform.disp.x, transform.disp.y) == PLACEMENT
    assert transform.angle == pytest.approx(90)
    assert transform.mag == pytest.approx(1.5)
    assert transform.is_mirror()


def integer_point(point):
    # gdstk exposes floating-point coordinates in the caller's requested unit.
    rounded = tuple(round(float(value)) for value in point)
    assert point == pytest.approx(rounded, rel=0, abs=1e-6)
    return rounded


@pytest.mark.parametrize("extension", [".gds", ".oas"])
def test_gdstk_reads_wheel_output(tmp_path, extension):
    path = tmp_path / ("generated" + extension)
    write_layouttk(path)
    read = gdstk.read_gds if extension == ".gds" else gdstk.read_oas
    library = read(path, unit=DBU_METERS)
    assert library.precision == pytest.approx(DBU_METERS, rel=1e-12, abs=0)
    assert [cell.name for cell in library.top_level()] == ["TOP"]
    leaf = library["LEAF"]
    (polygon,) = leaf.polygons
    assert (polygon.layer, polygon.datatype) == POLYGON_LAYER
    assert polygon_ring(integer_point(p) for p in polygon.points) == polygon_ring(
        POLYGON
    )
    (wire,) = leaf.paths
    assert list(zip(wire.layers, wire.datatypes)) == [PATH_LAYER]
    assert list(map(integer_point, wire.spine())) == SPINE
    assert all(row[0] == pytest.approx(WIDTH) for row in wire.widths())
    (label,) = leaf.labels
    assert (label.layer, label.texttype) == TEXT_LAYER
    assert integer_point(label.origin) == LABEL_AT
    assert label.text == "PIN"
    (ref,) = library["TOP"].references
    assert ref.cell_name == "LEAF"
    assert integer_point(ref.origin) == PLACEMENT
    assert ref.rotation == pytest.approx(pi / 2)
    assert ref.magnification == pytest.approx(1.5)
    assert ref.x_reflection


@pytest.mark.parametrize("extension", [".gds", ".oas"])
def test_write_failure_preserves_destination(tmp_path, extension):
    path = tmp_path / ("existing" + extension)
    write_layouttk(path)
    original = path.read_bytes()
    layout = Layout("BAD_WIDTH_OR_COORDINATE")
    layout.add_cell("TOP")
    if extension == ".gds":
        layout.add_polygon("TOP", POLYGON_LAYER, [(2**31, 0), (1, 1), (0, 0)])
    else:
        # OASIS stores an integer half-width.
        layout.add_path("TOP", PATH_LAYER, SPINE, 5)
    with pytest.raises(UnsupportedFeatureError):
        layout.write(path)
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    ("source_ext", "target_ext"), [(".gds", ".oas"), (".oas", ".gds")]
)
def test_conversion_preserves_rotated_reflected_array(tmp_path, source_ext, target_ext):
    source = tmp_path / ("external" + source_ext)
    result = tmp_path / ("converted" + target_ext)
    library = gdstk.Library("ARRAY", unit=DBU_METERS, precision=DBU_METERS)
    top = library.new_cell("TOP")
    leaf = library.new_cell("LEAF")
    leaf.add(gdstk.rectangle((0, 0), (10, 7)))
    top.add(
        gdstk.Reference(
            leaf,
            PLACEMENT,
            rotation=pi / 2,
            x_reflection=True,
            columns=3,
            rows=2,
            spacing=(17, 23),
        )
    )
    if source_ext == ".gds":
        library.write_gds(source)
    else:
        library.write_oas(source)
    Layout.read(source).write(result)
    decoded = kdb.Layout()
    decoded.read(str(result))
    (ref,) = decoded.cell("TOP").each_inst()
    assert ref.cell.name == "LEAF"
    transforms = list(ref.cell_inst.each_cplx_trans())
    assert len(transforms) == 6
    assert all(t.is_mirror() and t.angle == pytest.approx(90) for t in transforms)
    assert {(t.disp.x, t.disp.y) for t in transforms} == {
        (PLACEMENT[0] + row * 23, PLACEMENT[1] + col * 17)
        for row in range(2)
        for col in range(3)
    }


def test_styled_gds_text_roundtrip_and_oasis_conversion_error(tmp_path):
    source = tmp_path / "styled.gds"
    library = gdstk.Library(unit=DBU_METERS, precision=DBU_METERS)
    cell = library.new_cell("TOP")
    cell.add(
        gdstk.Label(
            "PIN",
            LABEL_AT,
            anchor="e",
            rotation=pi / 2,
            magnification=1.5,
            x_reflection=True,
        )
    )
    library.write_gds(source)
    layout = Layout.read(source)
    destination = tmp_path / "copy.gds"
    layout.write(destination)
    (label,) = gdstk.read_gds(destination, unit=DBU_METERS)["TOP"].labels
    assert (label.anchor, label.x_reflection) == ("e", True)
    assert label.magnification == pytest.approx(1.5)
    assert label.rotation == pytest.approx(pi / 2)
    assert integer_point(label.origin) == LABEL_AT
    with pytest.raises(UnsupportedFeatureError):
        layout.write(tmp_path / "styled.oas")


def test_oasis_preserves_coordinates_beyond_double_integer_precision(tmp_path):
    layout = Layout()
    layout.add_cell("TOP")
    origin = (2**53 + 1, -(2**53 + 3))
    layout.add_text("TOP", TEXT_LAYER, origin, "PIN")
    source = tmp_path / "large.oas"
    layout.write(source)
    (label,) = Layout.read(source).elements("TOP")
    assert label["origin"] == origin

    with pytest.raises(TypeError):
        layout.add_text("TOP", TEXT_LAYER, (0.5, 3), "OFF GRID")


def test_oasis_retained_data_budget_is_configurable(tmp_path):
    path = tmp_path / "external.oas"
    write_klayout(path)
    with pytest.raises(UnsupportedFeatureError):
        Layout.read(path, oas_budget_bytes=16)
    assert set(Layout.read(path, oas_budget_bytes=1_000_000).cell_names) == {
        "TOP",
        "LEAF",
        "OTHER",
    }


@pytest.mark.parametrize(
    ("format", "header"), [("gds", b"\x00\x06\x00\x02"), ("oas", b"%SEMI-OASIS\r\n")]
)
def test_bytes_roundtrip_and_filtered_read(format, header):
    layout = Layout("MEMORY", dbu_meters=DBU_METERS)
    layout.add_cell("LEAF")
    layout.add_path("LEAF", PATH_LAYER, SPINE, WIDTH)
    layout.add_text("LEAF", TEXT_LAYER, LABEL_AT, "PIN")
    layout.check_write(format)
    data = layout.to_bytes(format)
    assert isinstance(data, bytes)
    assert data.startswith(header)
    restored = Layout.from_bytes(data)
    assert restored.dbu_meters == pytest.approx(DBU_METERS, rel=1e-12, abs=0)
    assert restored.elements("LEAF") == layout.elements("LEAF")
    assert restored.to_bytes(format) == data
    selected = Layout.from_bytes(data, layers=[TEXT_LAYER])
    assert selected.layers == [TEXT_LAYER]
    assert selected.elements("LEAF") == [layout.elements("LEAF")[1]]
    if format == "oas":
        with pytest.raises(UnsupportedFeatureError, match="budget"):
            Layout.from_bytes(data, oas_budget_bytes=16)


def test_preflight_error_locates_cell_and_layer_without_output(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    layout = Layout("MEMORY")
    layout.add_cell("WIRE")
    layout.add_path("WIRE", PATH_LAYER, SPINE, 5)
    layout.check_write("gds")
    with pytest.raises(UnsupportedFeatureError) as error:
        layout.check_write("oas")
    assert "WIRE" in str(error.value)
    assert "7/11" in str(error.value)
    assert list(tmp_path.iterdir()) == []


def test_native_circle_preserves_parameters_and_layers_without_flattening(tmp_path):
    layout = Layout("MASK", dbu_meters=DBU_METERS)
    layout.add_cell("LEAF")
    layout.add_cell("TOP")
    layout.add_circle("LEAF", POLYGON_LAYER, (-21, 50), 100)
    layout.add_reference("TOP", "LEAF", columns=1_000_000, column_step=(211, 0))
    path = tmp_path / "circle.oas"
    layout.write(path)
    loaded = Layout.read(path)
    assert loaded.layers_in("TOP") == [POLYGON_LAYER]
    assert loaded.layers_in("TOP", recursive=False) == []
    assert loaded.elements("LEAF") == [
        {"kind": "circle", "layer": POLYGON_LAYER, "center": (-21, 50), "radius": 100}
    ]
    assert loaded.elements("TOP")[0]["array"]["columns"] == 1_000_000
    # gdstk samples CIRCLE into a polygon at the requested tolerance.
    (circle,) = gdstk.read_oas(path, unit=DBU_METERS, tolerance=0.01)["LEAF"].polygons
    assert circle.area() == pytest.approx(pi * 100**2, rel=5e-4)
    with pytest.raises(UnsupportedFeatureError, match="CIRCLE"):
        loaded.check_write("gds")
