from fractions import Fraction

import klayout.db as kdb
import pytest

from layouttk import (
    Layer,
    LayerSet,
    Layout,
    Property,
    Region,
    ValueType,
    elliptic_sector,
    fillet,
    mirror_points,
    rectangle,
    scale_points,
)


def test_layer_set_operators():
    metal, pin, via = Layer(7, 0), Layer(7, 1), Layer(8)
    pair = metal + pin
    assert isinstance(pair, LayerSet)
    assert pair == {metal, pin}
    assert tuple(metal) == (7, 0)
    assert metal + (8, 0) == (7, 0, 8, 0)
    assert metal | metal == LayerSet(metal)
    assert metal - pin == LayerSet(metal)
    assert metal & pin == LayerSet()
    assert metal ^ pin == pair
    assert pair + via == via + pair == {metal, pin, via}
    assert pair | via == via | pair == {metal, pin, via}
    assert pair & metal == metal & pair == {metal}
    assert pair - metal == {pin}
    assert metal - pair == LayerSet()
    assert pair ^ metal == metal ^ pair == {pin}
    assert (pair + via) ^ LayerSet([(7, 0), (7, 0), (8, 0)]) == {pin}
    with pytest.raises(TypeError):
        _ = pair + Region()


@pytest.mark.parametrize("extension", ["gds", "oas"])
def test_layer_set_file_filters(tmp_path, extension):
    metal, cut, label = Layer(7), Layer(7, 1), Layer(9)
    layout = Layout()
    top = layout.add_cell("TOP")
    leaf = layout.add_cell("LEAF")
    leaf.add_region(Region.box((0, 0), (10, 10)), layer=metal)
    leaf.add_region(Region.box((5, 0), (15, 10)), layer=cut)
    layout.add_text(leaf.name, label, (1, 1), "PIN")
    top.add_reference(leaf, (20, 10))
    path = tmp_path / f"layers.{extension}"
    layout.write(path)

    selected = LayerSet(top.layers()) - cut
    read = Layout.read(path, top=top.name, layers=selected)
    assert read.cell_names == layout.cell_names
    assert read.cell(top.name).layers() == (metal, label)
    assert read.cell(top.name).region(metal).bounds == ((20, 10), (30, 20))
    assert Layout.from_bytes(path.read_bytes(), layers=selected).layers == [
        metal,
        label,
    ]
    assert Layout.from_bytes(path.read_bytes(), layers=LayerSet()).layers == []
    assert Layout.from_bytes(path.read_bytes()).cell(top.name).layers() == (
        metal,
        cut,
        label,
    )
    clipped = Layout.clip_file(path, top.name, [((25, 0), (40, 30))], layers=selected)
    assert clipped.cell("WIN_1").layers() == (metal,)
    assert clipped.cell("WIN_1").region(metal).area == 50

    output = tmp_path / f"selected.{extension}"
    read.write(output)
    check = kdb.Layout()
    check.read(str(output))
    assert {(info.layer, info.datatype) for info in check.layer_infos()} == selected
    check_top = check.cell("TOP")
    assert len(list(check_top.each_inst())) == 1
    assert kdb.Region(check_top.begin_shapes_rec(check.layer(*metal))).bbox() == (
        kdb.Box(20, 10, 30, 20)
    )


def test_region_add_operator_is_geometric_union():
    left = Region.box((0, 0), (10, 10))
    right = Region.box((5, 0), (15, 10))
    assert left + right == left | right == Region.box((0, 0), (15, 10))
    assert (left + right).area == 150
    assert (left - right).area == 50
    assert (left & right).area == 50
    assert (left ^ right).area == 100


def test_cell_handles_region_and_metadata():
    layout = Layout("example")
    layer = Layer(7, 11)
    top = layout.add_cell("TOP")
    leaf = layout.add_cell("LEAF")
    leaf.add_polygon([(0, 0), (0, 10), (20, 10), (20, 0)], layer=layer)
    leaf.set_properties([Property.gds(7, b"PIN")], element=0)
    leaf.add_region(Region.box((5, 0), (15, 10)), layer=layer)
    top.add_reference(leaf, (7, -2))
    assert top.region(layer).area == kdb.Box(7, -2, 27, 8).area()
    assert top.layers() == (layer,)
    assert layout.cell("LEAF").get_properties(element=0)[0].name == "S_GDS_PROPERTY"
    with pytest.raises(ValueError, match="import"):
        top.add_reference(Layout("other").add_cell("LEAF"))
    ratio = Property.named("DOSE", Fraction(1, 7), b"end\x00", 7, 7.0)
    layout.set_properties([ratio])
    new = Layout.from_bytes(layout.to_bytes("oas"))
    assert new.get_properties()[0].values[0].kind is ValueType.RATIO
    assert new.get_properties() == [ratio]


def test_layer_and_name_table_metadata():
    layout = Layout()
    layer = Layer(42, 5)
    layout.add_cell("TOP")
    layout.add_text("TOP", layer, (0, 0), "PIN")
    layout.add_layer_name(
        "metal", (42, 42), (1, 5), properties=[Property.named("purpose", "routing")]
    )
    layout.set_table_properties("text", "PIN", [Property.named("class", "port")])
    new = Layout.from_bytes(layout.to_bytes("oas"))
    assert new.layer_names == layout.layer_names
    assert new.table_properties == layout.table_properties
    new.set_table_properties("text", "PIN", [])
    assert new.table_properties == []


def test_integer_affine_transforms_and_graded_fillet():
    pts = [(1, 3), (4, 1), (2, 2)]
    assert scale_points(pts, 2, -3, origin=(1, 1)) == [(1, -5), (7, 1), (3, -2)]
    assert mirror_points(pts, (1, 1), (2, 2)) == [(3, 1), (1, 4), (2, 2)]
    assert not Region([[(0, 0), (0, 2), (2, 1)]]) ^ Region([[(2, 1), (0, 2), (0, 0)]])
    square = rectangle((0, 0), (50, 50))
    rounded = fillet(square, [0, 6, 0, 0])
    assert (50, 0) not in rounded and all(square[i] in rounded for i in (0, 2, 3))


def test_annulus_and_radial_elliptic_sector():
    import math

    center = (1000, -500)
    annulus = Region(elliptic_sector(center, (100, 50), inner=(50, 25)))
    assert not annulus.contains(center)
    assert annulus.contains((1080, -500))
    assert float(annulus.area) == pytest.approx(math.pi * 3750, rel=0.02)
    sector = Region(elliptic_sector(center, (100, 50), inner=(50, 25), sweep_deg=90))
    assert float(sector.area) == pytest.approx(float(annulus.area) / 4, rel=0.02)
    assert not sector.contains((920, -500))
    assert not (
        sector
        ^ Region(
            elliptic_sector(
                center, (100, 50), inner=(50, 25), start_deg=90, sweep_deg=-90
            )
        )
    )


def test_resample_between_physical_grids_without_float_coordinate_roundtrip():
    layout = Layout(dbu_meters=3e-9)
    layout.add_cell("TOP")
    layout.add_path("TOP", (3, 4), [(-3, -5), (3, 9)], 4, ends=(2, -2))
    layout.set_repetition("TOP", 0, [(6, -8)])
    layout.set_properties([Property.named("id", 17)], cell="TOP", element=0)
    with pytest.raises(ValueError, match="off the requested"):
        layout.resample(2e-9)
    result = layout.resample(2e-9, rounding="nearest")
    assert result.dbu_meters == 2e-9
    record = result.elements("TOP")[0]
    assert record["array"]["offsets"] == [(9, -12)]
    assert record["element"]["points"] == [(-5, -8), (5, 14)]
    assert record["element"]["width"] == 6 and record["element"]["ends"] == (3, -3)
    assert record["properties"] == [Property.named("id", 17)]
    assert layout.elements("TOP")[0]["element"]["width"] == 4
    # The source grid is decimal; physical coordinates can exceed the exact integer range of f64.
    large = Layout(dbu_meters=1e-9)
    large.add_cell("L")
    large.add_text("L", (0, 0), (2**59 + 2, -(2**59) - 2), "P")
    assert large.resample(2e-9).elements("L")[0]["origin"] == (2**58 + 1, -(2**58) - 1)


def test_read_and_resolve_a_gds_fragment(tmp_path):
    from layouttk import GdsWriter

    library = Layout("split")
    parent = library.add_cell("PARENT")
    parent.add_reference("CHILD", (1, 2))
    file = tmp_path / "fragment.gds"
    with GdsWriter(file, allow_external_references=True) as writer:
        writer.write_cell(library, name="PARENT")
    with pytest.raises(ValueError, match="missing cell"):
        Layout.read(file)
    fragment = Layout.from_bytes(file.read_bytes(), allow_external_references=True)
    assert fragment.external_references == ["CHILD"]
    with pytest.raises(ValueError, match="missing cell"):
        fragment.check_write("gds")
    child = fragment.add_cell("CHILD")
    child.add_polygon([(0, 0), (1, 0), (0, 1)], layer=Layer(2))
    assert fragment.external_references == []
    assert Layout.from_bytes(fragment.to_bytes("gds")).cell("PARENT").region(
        Layer(2)
    ).area == Fraction(1, 2)


def test_gdspy_user_units_under_explicit_grid_policies(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    from layouttk import get_gds_units

    gdspy.library.use_current_library = False
    source = gdspy.GdsLibrary(name="source", unit=2e-6, precision=1e-9)
    source.new_cell("TOP").add(gdspy.Rectangle((0, 0), (3, 4)))
    path = tmp_path / "source.gds"
    source.write_gds(path)
    user_unit, precision = get_gds_units(path)
    loaded = Layout.read(path)
    dest_unit, dest_precision = 4e-6, 2e-9
    for mode in ("import", "convert", "skip"):
        ref = gdspy.GdsLibrary(unit=dest_unit, precision=dest_precision)
        ref.read_gds(path, units=mode)
        expected = ref.cells["TOP"].get_bounding_box()[1] * (ref.unit / ref.precision)
        if mode == "import":
            result = loaded
        elif mode == "convert":
            result = loaded.resample(dest_precision)
        else:
            effective = precision * (dest_unit / user_unit)
            result = loaded.reinterpret_dbu(effective).resample(dest_precision)
        xy = result.elements("TOP")[0]["points"]
        assert (max(x for x, _ in xy), max(y for _, y in xy)) == pytest.approx(
            tuple(expected)
        )


def test_iteration_and_region_value_semantics():
    layout = Layout()
    leaf = layout.add_cell("LEAF")
    layout.add_cell("TOP")
    leaf.add_region(Region.box((0, 0), (4, 7)), layer=Layer(0))
    assert [c.name for c in layout] == ["LEAF", "TOP"]
    assert list(leaf) == leaf.elements()
    region = leaf.region(Layer(0))
    assert region == Region([[(4, 7), (4, 0), (0, 0), (0, 7)]])
    assert region.bounds == ((0, 0), (4, 7))
    assert Region().bounds is None


@pytest.mark.parametrize(
    "sweep,inner,n",
    [(360, None, 17), (85, None, 16), (85, (70, 35), 21), (360, (70, 35), 24)],
)
def test_sector_vertex_budget_against_gdspy(sweep, inner, n):
    import math

    gdspy = pytest.importorskip("gdspy")
    rings = elliptic_sector(
        (7, -9), (150, 100), inner=inner, sweep_deg=sweep, vertices=n
    )
    assert sum(map(len, rings)) == n
    # gdspy represents a complete annulus as one bridged boundary, repeating each seam point.
    seam = 2 if inner and sweep == 360 else 0
    expected = gdspy.Round(
        (7, -9),
        (150, 100),
        inner_radius=inner or 0,
        final_angle=0 if sweep == 360 else math.radians(sweep),
        number_of_points=n + seam,
        max_points=0,
    )
    assert float(Region(rings).area) == pytest.approx(expected.area(), rel=0.012)
