from math import pi

import pytest

from layouttk import Layout, LayoutError
from layouttk import hierarchy as h


def trio():
    layout = Layout()
    for cell in ("BASE", "MID", "TOP"):
        layout.add_cell(cell)
    layout.add_polygon("BASE", (1, 0), [(0, 0), (4, 0), (0, 2)])
    layout.add_text("BASE", (1, 5), (2, 1), "PIN")
    layout.add_reference(
        "MID", "BASE", (3, 1), angle_deg=90, columns=2, column_step=(8, 1)
    )
    layout.add_reference("TOP", "MID", (50, 10), reflect_x=True)
    return layout


def test_transforms_arrays_queries_and_partial_flatten():
    layout = trio()
    assert h.tags(layout, "TOP", depth=1) == set()
    assert h.tags(layout, "TOP", text=True) == {(1, 5)}
    assert h.tags(layout, "TOP", text=False) == {(1, 0)}
    assert h.polygons(layout, "TOP", depth=1) == []
    assert h.bounds(layout, "TOP") == ((51, 4), (61, 9))
    assert h.area_by_layer(layout, "TOP") == {(1, 0): 8}
    assert h.dependencies(layout, "TOP") == ["BASE", "MID"]
    labels = h.labels(layout, "TOP")
    assert [label["origin"] for label in labels] == [(52, 7), (60, 6)]
    assert all(label["style"]["angle_deg"] == 270 for label in labels)
    assert all(label["style"]["reflect_x"] for label in labels)
    before = h.polygons(layout, "TOP")
    h.flatten(layout, "TOP", depth=1)
    (reference,) = layout.elements("TOP")
    assert reference["origin"] == (53, 9)
    assert reference["array"]["column_step"] == (8, -1)
    assert h.polygons(layout, "TOP") == before
    h.flatten(layout, "TOP")
    assert not h.dependencies(layout, "TOP")
    assert h.polygons(layout, "TOP") == before
    assert len(layout.elements("MID")) == 1


def test_copy_import_and_rename_keep_both_subtrees():
    source = trio()
    target = Layout()
    for name in ("BASE", "TOP", "TOP_1"):
        target.add_cell(name)
    state = target.cell_names
    with pytest.raises(LayoutError, match="conflict"):
        h.import_cells(target, source, ["TOP"])
    assert target.cell_names == state
    names = h.import_cells(target, source, ["TOP", "MID"], rename_conflicts=True)
    assert names == {"BASE": "BASE_1", "MID": "MID", "TOP": "TOP_2"}
    assert h.dependencies(target, "TOP_2") == ["BASE_1", "MID"]
    h.rename_cell(target, "MID", "P")
    h.copy_cell(target, "TOP_2", "COPY", origin=(5, -3))
    assert h.bounds(target, "COPY") == ((56, 1), (66, 6))
    with pytest.raises(LayoutError, match="cyclic"):
        h.replace_references(target, "P", "COPY")
    with pytest.raises(LayoutError, match="referenced"):
        h.remove_cell(target, "P")
    assert h.dependencies(target, "COPY", recursive=False) == ["P"]
    assert h.replace_references(target, "P", "BASE") == 2
    h.remove_cell(target, "P")
    assert h.area(target, "COPY") == 0
    assert h.area(source, "TOP") == 8


def test_transform_selected_elements_and_simultaneous_remap():
    layout = trio()
    assert h.remap_layers(layout, {(1, 0): (1, 5), (1, 5): (1, 0)}) == 2
    h.transform_elements(layout, "BASE", [0], origin=(-4, 0), copy_to="TOP")
    assert h.polygons(layout, "TOP", depth=0) == [((1, 5), [(-4, 0), (0, 0), (-4, 2)])]
    h.transform_elements(layout, "TOP", [1], angle_deg=180)
    assert h.polygons(layout, "TOP", depth=0) == [((1, 5), [(4, 0), (0, 0), (4, -2)])]
    assert h.remove_elements(layout, "BASE", lambda e: e["kind"] == "text") == 1
    assert not h.labels(layout, "TOP")
    h.remove_cell(layout, "BASE", remove_references=True)
    assert layout.elements("MID") == []


def test_cardinal_precision_and_single_final_rounding():
    layout = Layout()
    for name in ("L", "M", "T", "H"):
        layout.add_cell(name)
    layout.add_text("L", (1, 2), (1, -1), "PIN")
    layout.add_reference("M", "L", magnification=0.5)
    layout.add_reference("T", "M", magnification=0.5)
    # Final coordinates are (+0.25, -0.25). Intermediate rounding would instead give (+1, -1).
    assert h.labels(layout, "T")[0]["origin"] == (0, 0)
    assert h.labels(layout, "M")[0]["origin"] == (1, -1)
    layout.add_reference("H", "L", (2**53 + 7, -(2**53) + 3), angle_deg=90)
    assert h.labels(layout, "H")[0]["origin"] == (2**53 + 8, -(2**53) + 4)


def test_area_bounds_paths_circles_and_expansion_budget():
    layout = Layout()
    layout.add_cell("LEAF")
    layout.add_cell("TOP")
    layout.add_path("LEAF", (1, 1), [(0, 0), (10, 0)], 4)
    layout.add_circle("LEAF", (1, 2), (20, 30), 5)
    layout.add_reference("TOP", "LEAF", columns=1_000_000, column_step=(3, 2))
    assert h.bounds(layout, "LEAF") == ((0, -2), (25, 35))
    assert h.area_by_layer(layout, "LEAF") == pytest.approx(
        {(1, 1): 40, (1, 2): pi * 25}
    )
    assert h.paths(layout, "LEAF", layer=(1, 1))[0]["width"] == 4
    assert h.tags(layout, "TOP") == {(1, 1), (1, 2)}
    with pytest.raises(LayoutError, match="limit"):
        h.flatten(layout, "TOP", limit=100)
    assert layout.elements("TOP")[0]["array"]["columns"] == 1_000_000


def test_compact_metrics_for_huge_array():
    layout = Layout()
    layout.add_cell("T")
    layout.add_cell("L")
    layout.add_polygon("L", (0, 0), [(0, 0), (3, 0), (0, 4)])
    layout.add_reference(
        "T",
        "L",
        (0, 2),
        angle_deg=90,
        columns=1_000_000_000,
        rows=2,
        column_step=(-6, 3),
        row_step=(1, -2),
    )
    assert h.area(layout, "T", limit=1) == 12_000_000_000
    assert h.bounds(layout, "T", limit=1) == (
        (-4 - 6 * 999_999_999, 0),
        (1, 5 + 3 * 999_999_999),
    )


def test_flatten_handles_geometry_and_reference_properties_explicitly():
    layout = trio()
    prop = [("tag", False, [("unsigned", 1)])]
    layout.set_properties(prop, cell="TOP", element=0)
    layout.set_properties(prop, cell="BASE", element=0)
    with pytest.raises(LayoutError, match="properties"):
        h.flatten(layout, "TOP")
    assert layout.elements("TOP")[0]["kind"] == "reference"
    h.flatten(layout, "TOP", discard_reference_properties=True)
    assert layout.get_properties(cell="TOP", element=0) == prop


def test_arbitrary_rotation_rotates_actual_vertices_for_bounds():
    layout = Layout()
    for n in ("T", "L"):
        layout.add_cell(n)
    layout.add_polygon("L", (1, 2), [(0, 0), (10, 0), (0, 10)])
    layout.add_reference("T", "L", angle_deg=45)
    # Rotating the bounding box would incorrectly give ymax=14.
    assert h.bounds(layout, "T") == ((-7, 0), (7, 7))


def test_depth_boxes_reference_selection_and_multiroot_extract():
    layout = trio()
    layout.add_cell("SPARE")
    assert set(h.extract_cells(layout, ["TOP", "SPARE"]).cell_names) == set(
        layout.cell_names
    )
    selected = h.reference_layout(layout, "MID", 0)
    assert set(selected.cell_names) == {"BASE", "MID"}
    assert len(h.polygons(selected, "MID")) == 2
    boxes = h.reference_boxes(layout, "TOP", depth=1)
    assert [name for name, _ in boxes] == ["BASE", "BASE"]
    assert set(boxes[0][1]) == {(53, 9), (51, 9), (53, 5), (51, 5)}
    with pytest.raises(LayoutError, match="not a reference"):
        h.reference_layout(layout, "BASE", 0)


def test_flatten_compared_to_independent_klayout(tmp_path):
    import klayout.db as kdb

    layout = trio()
    before = tmp_path / "before.gds"
    after = tmp_path / "after.gds"
    layout.write(before)
    h.flatten(layout, "TOP")
    layout.write(after)
    regions = []
    for file in [before, after]:
        check = kdb.Layout()
        check.read(str(file))
        shapes = check.cell("TOP").begin_shapes_rec(check.layer(1, 0))
        region = kdb.Region(shapes)
        region.flatten()  # Make the polygons independent of the source layout.
        regions.append(region)
    assert (regions[0] ^ regions[1]).is_empty()


def test_import_replace_mapping_grid_and_single_object_io():
    dst = Layout(dbu_meters=0.5e-9)
    for n in ("MASTER", "IP"):
        dst.add_cell(n)
    dst.add_reference("MASTER", "IP")
    src = Layout(dbu_meters=1e-9)
    src.add_cell("LEAF")
    src.add_path("LEAF", (9, 1), [(2, 3), (2, 5)], 2)
    with pytest.raises(LayoutError, match="database units"):
        h.import_cells(dst, src, ["LEAF"])
    before = dst.elements("IP")
    with pytest.raises(LayoutError, match="conflict"):
        h.import_cells(dst, src, ["LEAF"], names={"LEAF": "IP"}, regrid_factor=2)
    assert dst.elements("IP") == before
    m = h.import_cells(
        dst,
        src,
        ["LEAF"],
        names={"LEAF": "IP"},
        layers={(9, 1): (7, 2)},
        regrid_factor=2,
        conflict="replace",
    )
    assert m == {"LEAF": "IP"}
    (path,) = h.paths(dst, "MASTER")
    assert (path["points"], path["width"], path["layer"]) == (
        [(4, 6), (4, 10)],
        4,
        (7, 2),
    )
    dst.add_text("IP", (1, 0), (0, 0), "omit")
    single = h.extract_elements(dst, "IP", [0])
    assert Layout.from_bytes(single.to_bytes("gds")).elements("IP") == [path]
    assert h.import_cells(dst, dst, ["IP"], names={"IP": "SIBLING"}) == {
        "IP": "SIBLING"
    }


def test_fractional_array_pitch_fails_before_editing():
    layout = trio()
    with pytest.raises(LayoutError, match="off-grid"):
        h.copy_cell(layout, "MID", "SCALED", magnification=0.5)
    assert "SCALED" not in layout.cell_names


def test_unit_mismatch_import_requires_rounding_policy():
    from math import ldexp

    source = Layout(dbu_meters=ldexp(1.0, -30))
    source.add_cell("A")
    source.add_text("A", (1, 0), (-3, 3), "TAG")
    dest = Layout(dbu_meters=2 * source.dbu_meters)
    with pytest.raises(LayoutError):
        h.import_cells(dest, source, ["A"], rounding="exact")
    assert dest.cell_names == []
    h.import_cells(dest, source, ["A"], rounding="nearest")
    assert dest.elements("A")[0]["origin"] == (-2, 2)
    assert source.elements("A")[0]["origin"] == (-3, 3)


@pytest.mark.parametrize("width,expected", [(6, 12), (-6, -6)])
def test_text_path_width_follows_parent_magnification(width, expected):
    layout = Layout()
    layout.add_cell("L")
    layout.add_cell("T")
    layout.add_text("L", (0, 2), (4, 6), "PIN", path_type=2, width=width)
    layout.add_reference("T", "L", magnification=2)
    (label,) = h.labels(layout, "T")
    assert label["style"]["width"] == expected
    assert label["style"]["path_type"] == 2


def test_import_rebinds_table_ids_and_keeps_inline_and_nested_owners_separate():
    from layouttk import Property, TableRef

    dest = Layout()
    dest.add_cell("EXISTING")
    dest.set_table_properties("text", "PIN", [Property.named("origin", "destination")])
    dest.add_text("EXISTING", (2, 0), (0, 0), "PIN")
    dest.set_table_properties(
        "property_string", b"payload", [Property.named("origin", "local")], reference=0
    )
    src = Layout()
    src.add_cell("IMPORTED")
    src.set_table_properties(
        "text",
        "PIN",
        [Property.named(TableRef("kind", 0), TableRef(b"payload", 0))],
        reference=0,
    )
    src.set_table_properties(
        "property_name", "kind", [Property.named("family", 42)], reference=0
    )
    src.set_table_properties(
        "property_string", b"payload", [Property.named("origin", "source")], reference=0
    )
    src.set_table_properties("text", "UNUSED", [Property.named("unrelated", 1)])
    src.add_text("IMPORTED", (2, 0), (2, 0), "PIN", text_reference=0)
    src.set_repetition("IMPORTED", 0, [(3, 4)])
    src.add_text("IMPORTED", (2, 0), (6, 0), "PIN")

    h.import_cells(dest, src, ["IMPORTED"])
    for imported in (dest, Layout.from_bytes(dest.to_bytes("oas"))):
        here = imported.elements("EXISTING")[0]["text_reference"]
        repeated, inline = imported.elements("IMPORTED")
        there = repeated["element"]["text_reference"]
        assert here != there and "text_reference" not in inline
        assert not any(t["value"] == "UNUSED" for t in imported.table_properties)
        assert imported.lookup_table_properties("text", "PIN", reference=here) == [
            Property.named("origin", "destination")
        ]
        (p,) = imported.lookup_table_properties("text", "PIN", reference=there)
        # A unique byte string with no inline uses can become a by-value table
        # record when read back. Either representation must resolve to its owner.
        if isinstance(p.name, TableRef):
            name, number = p.name
        else:
            name, number = p.name, None
        assert name == "kind"
        assert imported.lookup_table_properties(
            "property_name", name, reference=number
        ) == [Property.named("family", 42)]
        string = p.values[0].value
        assert string.value == b"payload" and string.reference != 0
        assert imported.lookup_table_properties(
            "property_string", b"payload", reference=string.reference
        ) == [Property.named("origin", "source")]


def test_import_rejects_incompatible_unique_property_name_atomically():
    from layouttk import Property, TableRef

    dest = Layout()
    dest.add_cell("OLD")
    dest.set_table_properties("property_name", "META", [Property.named("owner", 1)])
    dest.set_properties([Property.named("META", 4)], cell="OLD")
    before = dest.to_bytes("oas")
    src = Layout()
    src.add_cell("NEW")
    src.set_table_properties(
        "property_name", "META", [Property.named("owner", 2)], reference=8
    )
    src.set_properties([Property.named(TableRef("META", 8), 5)], cell="NEW")
    with pytest.raises(LayoutError, match="PROPNAME"):
        h.import_cells(dest, src, ["NEW"])
    assert dest.to_bytes("oas") == before
    src.set_table_properties(
        "property_name", "META", [Property.named("owner", 1)], reference=8
    )
    h.import_cells(dest, src, ["NEW"])
    assert (
        dest.get_properties(cell="OLD")[0].name
        == dest.get_properties(cell="NEW")[0].name
    )
    assert len(dest.table_properties) == 1


def test_selective_import_links_against_destination_across_database_units():
    src = Layout(dbu_meters=2e-9)
    src.add_cell("IP")
    src.add_reference("IP", "LEAF", (8, -3))
    dst = Layout(dbu_meters=1e-9)
    dst.add_cell("LEAF")
    dst.add_text("LEAF", (3, 4), (2, 1), "resolved")
    h.import_cells(dst, src, ["IP"], include_dependencies=False, rounding="exact")
    assert h.labels(dst, "IP")[0]["origin"] == (18, -5)
    assert dst.external_references == []
    with pytest.raises(LayoutError, match="missing cell"):
        h.import_cells(Layout(dbu_meters=2e-9), src, ["IP"], include_dependencies=False)
    with pytest.raises(LayoutError, match="missing cell"):
        src.regrid(2)
    fragment = h.extract_cells(
        dst, ["IP"], include_dependencies=False, allow_external_references=True
    )
    assert fragment.external_references == ["LEAF"]
    h.import_cells(fragment, dst, ["LEAF"])
    assert h.labels(fragment, "IP") == h.labels(dst, "IP")


def test_partial_import_detects_mixed_cycle_and_reference_edits_are_explicit():
    a = Layout()
    a.add_cell("A")
    a.add_reference("A", "B")
    b = Layout()
    b.add_cell("B")
    b.add_reference("B", "A")
    with pytest.raises(LayoutError, match="cyclic"):
        h.import_cells(a, b, ["B"], include_dependencies=False)
    assert a.cell_names == ["A"] and a.external_references == ["B"]
    with pytest.raises(LayoutError, match="cyclic"):
        h.copy_cell(a, "A", "B")
    with pytest.raises(LayoutError, match="cyclic"):
        h.rename_cell(a, "A", "B", update_references=False)
    assert a.cell_names == ["A"]
    a.add_cell("B")
    h.rename_cell(a, "B", "C", update_references=False)
    assert a.external_references == ["B"]
    assert h.replace_references(a, "B", "C") == 1
    h.remove_cell(a, "C", allow_external_references=True)
    assert a.external_references == ["C"]
    assert h.replace_references(a, "C", "D", allow_external_references=True) == 1
    assert a.external_references == ["D"]


def test_independent_label_mapping_and_anchor_only_query():
    src = Layout()
    src.add_cell("LEAF")
    src.add_cell("TOP")
    src.add_polygon("LEAF", (1, 0), [(0, 0), (3, 0), (0, 3)])
    src.add_text("LEAF", (1, 0), (2, 1), "pin", angle_deg=30, magnification=2)
    src.add_reference("TOP", "LEAF", (10, 0), angle_deg=90, magnification=3)
    dst = Layout()
    h.import_cells(
        dst, src, ["TOP"], layers={(1, 0): (5, 1)}, text_layers={(1, 0): (5, 9)}
    )
    assert h.tags(dst, "TOP", text=False) == {(5, 1)}
    (anchor,) = h.labels(dst, "TOP", transform_style=False)
    assert anchor["origin"] == (7, 6) and anchor["layer"] == (5, 9)
    assert anchor["style"]["angle_deg"] == 30 and anchor["style"]["magnification"] == 2
    (composed,) = h.labels(dst, "TOP")
    assert (
        composed["style"]["angle_deg"] == 120
        and composed["style"]["magnification"] == 6
    )
    h.remap_layers(dst, {(5, 1): (3, 0)}, text_mapping={(5, 9): (3, 7)})
    assert h.tags(dst, "TOP") == {(3, 0), (3, 7)}


def test_external_cellname_annotations_follow_the_imported_reference_and_its_definition():
    from layouttk import Property

    source = Layout()
    source.add_cell("PARENT")
    source.add_reference("PARENT", "EXT")
    note = Property.named("vendor", "fab")
    source.set_table_properties("cell_name", "EXT", [note], reference=17)
    source.set_table_properties("cell_name", "UNRELATED", [Property.named("unused", 9)])
    target = Layout()
    h.import_cells(target, source, ["PARENT"], allow_external_references=True)
    assert len(target.table_properties) == 1
    assert target.lookup_table_properties("cell_name", "EXT", reference=17) == [note]
    definition = Layout()
    definition.add_cell("EXT")
    h.import_cells(target, definition, ["EXT"])
    assert target.table_properties == []
    assert Layout.from_bytes(target.to_bytes("oas")).get_properties(
        cell="EXT", cell_name=True
    ) == [note]

    linked = Layout()
    linked.add_cell("EXT")
    h.import_cells(linked, source, ["PARENT"], include_dependencies=False)
    assert linked.get_properties(cell="EXT", cell_name=True) == [note]


@pytest.mark.parametrize("action", ["copy", "rename"])
def test_local_definition_can_resolve_annotated_external_name(action):
    from layouttk import Property

    layout = Layout()
    layout.add_cell("SOURCE")
    note = Property.named("external", 45)
    layout.set_table_properties("cell_name", "EXTERNAL", [note], reference=4)
    if action == "copy":
        h.copy_cell(layout, "SOURCE", "EXTERNAL")
    else:
        h.rename_cell(layout, "SOURCE", "EXTERNAL")
    assert layout.table_properties == []
    assert Layout.from_bytes(layout.to_bytes("oas")).get_properties(
        cell="EXTERNAL", cell_name=True
    ) == [note]
