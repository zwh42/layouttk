"""Keep annotated OASIS table aliases and equal inline strings distinct."""

import pytest

from layouttk import Layout, LayoutError, Property
from layouttk.metadata import TableRef


def string(value):
    data = value.encode("ascii")
    assert len(data) < 128
    return bytes([len(data)]) + data


def owner(value):
    # PROPERTY with an inline name and one unsigned integer.
    return b"\x1c\x14" + string("OWNER") + bytes([8, value])


def texts_and_properties():
    result = []
    for x, text_id, name_id, value_id in [
        (1, 2, 4, 7),
        (2, 9, 4, 14),
        (3, None, None, None),
    ]:
        # TEXT and one property, all positions absolute and in integer DBU.
        text = (
            b"\x13\x7b" + bytes([text_id])
            if text_id is not None
            else b"\x13\x5b" + string("PIN")
        )
        text += bytes([1, 0, x * 2, 0])
        prop = (
            b"\x1c\x16" + bytes([name_id, 13, value_id])
            if name_id is not None
            else b"\x1c\x14" + string("KEY") + bytes([10]) + string("same")
        )
        result.append(text + prop)
    return result


def fixture_bytes():
    # The six indices are intentionally sparse and independent between tables.
    tables = [
        (6, "PIN", 2, 1),
        (6, "PIN", 9, 2),
        (8, "KEY", 4, 3),
        (10, "same", 7, 5),
        (10, "same", 14, 6),
        (4, "UNUSED", 20, 7),
    ]
    start = b"%SEMI-OASIS\r\n\x01\x031.0\x00\xe8\x07" + bytes(13)
    names = b"".join(
        bytes([record]) + string(value) + bytes([index]) + owner(note)
        for record, value, index, note in tables
    )
    cell = b"\x0e" + string("TOP") + b"".join(texts_and_properties())
    end = b"\x02\xfc\x01" + bytes(253)
    return start + names + cell + end


def assert_bindings(layout):
    texts = layout.elements("TOP")
    assert [(e["text"], e.get("text_reference")) for e in texts] == [
        ("PIN", 2),
        ("PIN", 9),
        ("PIN", None),
    ]
    expected = [
        Property.named(TableRef("KEY", 4), TableRef("same", 7)),
        Property.named(TableRef("KEY", 4), TableRef("same", 14)),
        Property.named("KEY", "same"),
    ]
    for i, prop in enumerate(expected):
        assert layout.get_properties(cell="TOP", element=i) == [prop]
        assert texts[i]["properties"] == [prop]
    assert layout.lookup_table_properties("text", "PIN", reference=2) == [
        Property.named("OWNER", 1)
    ]
    assert layout.lookup_table_properties("text", "PIN", reference=9) == [
        Property.named("OWNER", 2)
    ]
    (orphan,) = [
        entry for entry in layout.table_properties if entry["kind"] == "cell_name"
    ]
    assert orphan["value"] == "UNUSED"
    assert orphan["properties"] == [Property.named("OWNER", 7)]
    assert layout.cell_names == ["TOP"]


def test_wire_input_and_get_set_roundtrip():
    layout = Layout.from_bytes(fixture_bytes())
    assert_bindings(layout)
    for i in range(3):
        properties = layout.get_properties(cell="TOP", element=i)
        layout.set_properties(properties, cell="TOP", element=i)
    for table in layout.table_properties:
        layout.set_table_properties(
            table["kind"],
            table["value"],
            table["properties"],
            reference=table.get("reference"),
        )
    data = layout.to_bytes("oas")
    # This tiny cell stays uncompressed; compare record fields to the hand-built input.
    for records in texts_and_properties():
        assert records in data
    assert_bindings(Layout.from_bytes(data))


def test_defining_annotated_cell_name_moves_only_its_name_properties():
    layout = Layout.from_bytes(fixture_bytes())
    layout.add_cell("UNUSED")
    assert all(t["kind"] != "cell_name" for t in layout.table_properties)
    assert layout.get_properties(cell="UNUSED") == []
    with pytest.raises(LayoutError, match="cell_name=True"):
        layout.set_table_properties("cell_name", "UNUSED", [Property.named("WRONG", 0)])
    restored = Layout.from_bytes(layout.to_bytes("oas"))
    assert restored.get_properties(cell="UNUSED", cell_name=True) == [
        Property.named("OWNER", 7)
    ]


def test_author_explicit_aliases_empty_entry_and_removal():
    layout = Layout()
    layout.add_cell("TOP")
    layout.set_table_properties(
        "property_name", "KEY", [Property.named("ID", 4)], reference=4
    )
    layout.set_table_properties("property_string", b"same", [], reference=7)
    layout.set_table_properties(
        "property_string", b"same", [Property.named("ID", 14)], reference=14
    )
    layout.set_table_properties("text", "PIN", [Property.named("ID", 2)], reference=2)
    layout.set_table_properties("text", "PIN", [Property.named("ID", 9)], reference=9)
    for idx, (name, value, text_id) in enumerate(
        [(4, 7, 2), (4, 14, 9), (None, None, None)], start=1
    ):
        layout.add_text("TOP", (1, 0), (idx, 0), "PIN", text_reference=text_id)
        prop = (
            Property.named(TableRef("KEY", name), TableRef("same", value))
            if name is not None
            else Property.named("KEY", "same")
        )
        layout.set_properties([prop], cell="TOP", element=idx - 1)
    data = layout.to_bytes("oas")
    for records in texts_and_properties():
        assert records in data
    (empty,) = [
        owner
        for owner in Layout.from_bytes(data).table_properties
        if owner["kind"] == "property_string" and owner["reference"] == 7
    ]
    assert empty["properties"] == []
    with pytest.raises(LayoutError, match="different value"):
        layout.set_table_properties("property_string", b"renamed", [], reference=7)
    layout.remove_table_properties("property_string", b"same", reference=7)
    with pytest.raises(LayoutError):
        layout.check_write("oas")


@pytest.mark.parametrize(
    ("kind", "payload", "code"),
    [("ascii", "same", 13), ("binary", b"same", 14), ("name", "same", 15)],
)
def test_property_string_alias_preserves_wire_value_type(kind, payload, code):
    layout = Layout()
    layout.add_cell("TOP")
    for index in (7, 14):
        layout.set_table_properties(
            "property_string", b"same", [Property.named("ID", index)], reference=index
        )
    values = [
        (kind, TableRef(payload, 7)),
        (kind, TableRef(payload, 14)),
        (kind, payload),
    ]
    layout.set_properties([("VALUES", False, values)], cell="TOP")
    data = layout.to_bytes("oas")
    assert (
        b"\x1c\x34"
        + string("VALUES")
        + bytes([code, 7, code, 14, code - 3])
        + string("same")
        in data
    )
    props = Layout.from_bytes(data).get_properties(cell="TOP")
    assert props == [("VALUES", False, values)]
    layout.set_properties(props, cell="TOP")
    assert layout.to_bytes("oas") == data


def test_explicit_bindings_survive_without_an_equal_inline_use():
    layout = Layout()
    layout.add_cell("TOP")
    annotation = [Property.named("owner", 1)]
    layout.set_table_properties("text", "PIN", annotation, reference=2)
    layout.set_table_properties("property_name", "KEY", annotation, reference=4)
    layout.set_table_properties("property_string", b"same", annotation, reference=7)
    layout.add_text("TOP", (1, 0), (1, 0), "PIN", text_reference=2)
    prop = Property.named(TableRef("KEY", 4), TableRef("same", 7))
    layout.set_properties([prop], cell="TOP", element=0)
    restored = Layout.from_bytes(layout.to_bytes("oas"))
    assert restored.elements("TOP")[0]["text_reference"] == 2
    assert restored.get_properties(cell="TOP", element=0) == [prop]
    assert restored.table_properties == layout.table_properties
