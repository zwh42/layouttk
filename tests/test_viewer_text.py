"""Polygon font and portable SVG/HTML rendering on an integer layout grid."""

import os
import subprocess
import sys
from xml.etree import ElementTree as ET

import pytest

from layouttk import Layout
from layouttk.text import add_polygon_text, polygon_text
from layouttk.viewer import to_svg, write_svg, write_viewer

NS = {"s": "http://www.w3.org/2000/svg"}


def test_polygon_font_glyph_advance_and_rotation():
    # The exclamation point has a detached dot. Lowercase letters and
    # punctuation use their own outlines, and unknown code points advance.
    dot = [(2, 2), (3, 2), (3, 3), (2, 3)]
    assert polygon_text("!", 9)[0] == dot
    assert polygon_text("g", 9) != polygon_text("G", 9)
    assert polygon_text("Ω!\n!", 9)[0] == [(x + 8, y) for x, y in dot]
    assert polygon_text("Ω!\n!", 9)[2] == [(x, y - 11) for x, y in dot]
    assert polygon_text("!\n\t!", 9, horizontal=False)[2] == [
        (x + 8, y - 33) for x, y in dot
    ]
    x0, y0 = 2**53 + 119, -(2**53) - 7
    assert polygon_text("!", 9, (x0, y0), angle_deg=90)[0] == [
        (x0 - y, y0 + x) for x, y in dot
    ]


def test_polygon_font_inserts_ordinary_exportable_polygons():
    layout = Layout()
    layout.add_cell("TEXT")
    rings = polygon_text("Re: 47", 90, (5, -24), horizontal=False, angle_deg=15)
    add_polygon_text(
        layout, "TEXT", (4, 7), "Re: 47", 90, (5, -24), horizontal=False, angle_deg=15
    )
    stored = Layout.from_bytes(layout.to_bytes("gds")).elements("TEXT")
    assert stored == [
        {"kind": "polygon", "layer": (4, 7), "points": ring} for ring in rings
    ]
    with pytest.raises(ValueError, match="grid"):
        add_polygon_text(layout, "TEXT", (4, 7), "A", 0.01)
    assert layout.elements("TEXT") == stored


def test_svg_nested_shared_cells_xml_escaping_and_dimensions(tmp_path):
    layout = Layout(dbu_meters=2e-9)
    for name in ("TOP", "MID", "M<&", "unused"):
        layout.add_cell(name)
    layout.add_polygon("M<&", (9, 2), [(0, 0), (30, 0), (30, 10), (0, 10)])
    layout.add_reference(
        "MID",
        "M<&",
        (10, 20),
        angle_deg=90,
        magnification=2,
        reflect_x=True,
        columns=2,
        column_step=(-80, 0),
    )
    layout.add_reference("TOP", "MID", (3, -7))
    svg = to_svg(layout, "TOP", pad=0, scaling=2, style={(9, 2): {"fill": "#000099"}})
    root = ET.fromstring(svg)
    assert tuple(map(float, root.get("viewBox").split())) == (-67, -73, 100, 60)
    assert float(root.get("width")) == 200
    assert float(root.get("data-dbu-meters")) == pytest.approx(2e-9)
    (polygon,) = root.findall(".//s:polygon", NS)
    assert polygon.get("fill") == "#000099"
    assert "unused" not in svg
    assert root.find(".//s:g[@data-cell-name='M<&']", NS) is not None
    use = root.findall(".//s:g[@data-cell-name='MID']/s:use[@data-cell]", NS)
    assert len(use) == 2 and use[0].get("href") == use[1].get("href")
    assert (
        use[1].get("transform")
        == "translate(-80 0) translate(10 20) rotate(90) scale(2 -2)"
    )
    path = tmp_path / "drawing.svg"
    write_svg(layout, path, cell="TOP", pad=0)
    assert ET.parse(path).getroot().get("viewBox") == root.get("viewBox")


def test_styled_label_and_absolute_path_from_gds(tmp_path):
    import gdstk

    lib = gdstk.Library(unit=1e-9, precision=1e-9)
    top, leaf = lib.new_cell("top"), lib.new_cell("leaf")
    from math import pi

    leaf.add(
        gdstk.Label(
            '<mask & "pins">',
            (13, 24),
            anchor="e",
            layer=4,
            texttype=9,
            rotation=pi / 2,
            x_reflection=True,
            magnification=2,
        )
    )
    # scale_width=False requests a negative (absolute) GDS width.
    leaf.add(
        gdstk.FlexPath(
            [(5, 0), (55, 0)], 10, ends="round", simple_path=True, scale_width=False
        )
    )
    top.add(gdstk.Reference(leaf, magnification=5))
    src = tmp_path / "source.gds"
    lib.write_gds(src)
    root = ET.fromstring(
        to_svg(Layout.read(src), "top", fontstyle={(4, 9): {"fill": "pink"}})
    )
    labels = root.findall(".//s:text", NS)
    assert all(
        node.text == '<mask & "pins">' and node.get("text-anchor") == "end"
        for node in labels
    )
    assert labels[0].get("dominant-baseline") == "central"
    assert (
        labels[0].get("transform")
        == "translate(13 24) rotate(90) scale(2 -2) scale(1 -1)"
    )
    assert labels[0].get("fill") == "pink"
    # The definition used at five-times magnification gets a 2 DBU stroke.
    widths = {float(p.get("stroke-width")) for p in root.findall(".//s:polyline", NS)}
    assert widths == {2, 10}
    assert all(
        p.get("stroke-linecap") == "round" for p in root.findall(".//s:polyline", NS)
    )


def test_viewer_contains_safe_cell_and_layer_controls(tmp_path):
    layout = Layout()
    name = 'MASK</script>&"'
    layout.add_cell(name)
    layout.add_circle(name, (5, 4), (-20, 10), 5)
    layout.add_text(name, (12, 0), (0, 0), "<&>")
    path = tmp_path / "版图预览.html"
    write_viewer(
        layout,
        path,
        cell=name,
        hidden_layers=[(12, 0)],
        colors={(5, 4): "#aa2200"},
        patterns={(5, 4): "hatch"},
        depth=0,
    )
    html = path.read_text(encoding="utf-8")
    assert name not in html and html.count("</script>") == 1
    assert (
        "MASK&lt;/script&gt;&amp;" in html and "<option selected>hatch</option>" in html
    )
    assert '<input type="checkbox"> 12/0' in html and 'value="#aa2200"' in html
    assert '<option value="0" selected>' in html
    assert 'id="measure"' in html and 'id="ruler"' in html
    assert "script src=" not in html
    assert "<!--@" not in html and "/*@" not in html
    assert 'id="language"' in html and 'value="zh-CN"' in html
    assert '<meta charset="utf-8">' in html and "简体中文" in html
    assert 'id="region"' in html and 'id="agent"' in html
    assert 'data-dbu-meters="1e-09"' in html
    assert 'id="labels"' in html and 'id="edges"' in html
    assert 'display="var(--labels-display, var(--l1-display, inline))"' in html
    assert 'fill-opacity="var(--opacity, .35)"' in html
    assert "default-src 'none'" in html and "svg_window" in html


def test_irregular_array_includes_origin_and_respects_budget():
    layout = Layout()
    layout.add_cell("A")
    layout.add_circle("A", (1, 7), (10, 20), 2)
    layout.set_repetition("A", 0, offsets=[(100, 0), (-10, 40)])
    root = ET.fromstring(to_svg(layout, "A", pad=0))
    uses = root.findall(".//s:g[@id='shapes-c0']/s:use", NS)
    assert {(int(p.get("x")), int(p.get("y"))) for p in uses} == {
        (0, 0),
        (100, 0),
        (-10, 40),
    }
    assert tuple(map(float, root.get("viewBox").split())) == (-2, -62, 114, 44)
    with pytest.raises(ValueError, match="instance limit"):
        to_svg(layout, "A", max_instances=2)


def test_all_numbered_patterns_and_default_can_be_selected(tmp_path):
    from html.parser import HTMLParser

    class SelectedPatterns(HTMLParser):
        def __init__(self):
            super().__init__()
            self.active = None
            self.selected = {}
            self.choices = {}

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "select":
                self.active = attrs.get("aria-label", "")
            if tag == "option" and self.active and self.active.startswith("Pattern "):
                self.is_selected = "selected" in attrs

        def handle_data(self, data):
            if self.active and self.active.startswith("Pattern ") and data.strip():
                self.choices.setdefault(self.active, []).append(data)
                if self.is_selected:
                    self.selected[self.active] = data

        def handle_endtag(self, tag):
            if tag == "select":
                self.active = None

    layout = Layout()
    layout.add_cell("A")
    for i in range(11):
        layout.add_circle("A", (i, 0), (i * 30, 0), 10)
    patterns = {(i, 0): i for i in range(10)}
    write_viewer(layout, tmp_path / "viewer.html", patterns=patterns | {"default": 1})
    document = (tmp_path / "viewer.html").read_text(encoding="utf-8")
    parsed = SelectedPatterns()
    parsed.feed(document)
    choices = parsed.choices["Pattern 0/0"]
    assert len(set(choices)) == 10
    assert all(parsed.selected[f"Pattern {n}/0"] == choices[n] for n in range(10))
    assert choices[8:] == ["solid", "outline"]
    assert parsed.selected["Pattern 10/0"] == "hatch"
    for name in choices[:8]:
        assert f'id="l0-{name.replace(" ", "-")}"' in document
    assert 'id="box-zoom"' in document and 'id="zoom-selection"' in document
    with pytest.raises(ValueError, match="0 through 9"):
        write_viewer(layout, tmp_path / "viewer.html", patterns={"default": 10})


def test_svg_fragments_embed_selected_elements_with_isolated_references():
    from layouttk.viewer import svg_fragment

    layout = Layout()
    layout.add_cell("TOP")
    layout.add_cell("L & β")
    layout.add_text("TOP", (3, 1), (2, 1), "unselected")
    layout.add_text("L & β", (5, 0), (7, 11), "<port & 'in'>", angle_deg=90)
    layout.add_reference(
        "TOP", "L & β", (8, -15), reflect_x=True, columns=2, column_step=(8, 0)
    )
    selected = svg_fragment(
        layout,
        "TOP",
        element=1,
        origin=(2, 4),
        angle_deg=47,
        scaling=3,
        fontstyle={(5, 0): {"fill": "#bb1111"}},
        id_prefix="instance-1",
    )
    full = svg_fragment(layout, "TOP", id_prefix="complete")
    document = ET.fromstring(f'<svg xmlns="{NS["s"]}">{selected}{full}</svg>')
    partial, whole = document
    assert partial.tag == f"{{{NS['s']}}}g"
    assert (
        partial.find("s:g", NS).get("transform")
        == "scale(1 -1) translate(2 4) rotate(47) scale(3)"
    )
    assert [n.text for n in partial.findall(".//s:text", NS)] == ["<port & 'in'>"]
    assert partial.find(".//s:text", NS).get("fill") == "#bb1111"
    assert "unselected" in [n.text for n in whole.findall(".//s:text", NS)]
    refs = partial.findall(".//s:g[@data-cell-name='TOP']/s:use", NS)
    assert len(refs) == 2 and refs[0].get("href") == refs[1].get("href")
    ids = [n.get("id") for n in document.iter() if n.get("id")]
    assert len(ids) == len(set(ids))
    for group, name in ((partial, "instance-1"), (whole, "complete")):
        for node in group.findall(".//s:use", NS):
            target = node.get("href")[1:]
            assert target.startswith(name + "-") and target in ids
    assert "unselected" not in selected and "L &amp; β" in selected



def test_html_viewer_keeps_far_cells_local_and_preserves_array_vectors(tmp_path):
    layout = Layout()
    for name in ("TOP", "FAR", "LOCAL"):
        layout.add_cell(name)
    o = 2**54 + 45
    layout.add_polygon(
        "FAR", (1, 0), [(o, -o), (o + 1200, -o), (o + 1200, 900 - o), (o, 900 - o)]
    )
    layout.add_reference(
        "TOP", "FAR", (17, -93), angle_deg=90, reflect_x=True,
        columns=2, column_step=(2000, 0),
    )
    # A parent's translation can cancel exactly with a distant child.
    layout.add_reference("LOCAL", "FAR", (-o + 17, o - 32))
    before = [layout.elements(c) for c in layout.cell_names]
    path = tmp_path / "far.html"
    write_viewer(layout, path, cell="TOP")
    html = path.read_text(encoding="utf-8")
    assert f'data-origin-x="{o}" data-origin-y="{-o}">FAR' in html
    assert f'data-origin-x="{17-o}" data-origin-y="{o-93}" selected>TOP' in html
    assert 'data-origin-x="0" data-origin-y="0">LOCAL' in html
    assert 'points="0,0 1200,0 1200,900 0,900"' in html
    assert "translate(2000 0) translate(0 0) rotate(90) scale(1 -1)" in html
    assert "translate(17 -32) rotate(0) scale(1 1)" in html
    assert 'data-view="-145 -1345 3190 1490"' in html
    assert [layout.elements(c) for c in layout.cell_names] == before
    assert f'points="{o},{-o} ' in to_svg(layout, cell="FAR")


def test_export_order_is_independent_of_python_hash_seed(tmp_path):
    layout = Layout()
    layout.add_cell("TOP")
    for x, name in enumerate(("pad", "wire", "port", "via", "pin", "label")):
        layout.add_cell(name)
        layout.add_polygon(name, (x, 0), [(0, 0), (8, 0), (8, 8)])
        layout.add_reference("TOP", name, (10 * x, 0))
    source = tmp_path / "input.oas"
    layout.write(source)
    script = """
from layouttk import Layout, write_svg, write_viewer
import sys
layout = Layout.read(sys.argv[1])
write_svg(layout, sys.argv[2], cell="TOP")
write_viewer(layout, sys.argv[3], cell="TOP")
"""

    def render(seed):
        files = [tmp_path / f"{seed}.{ext}" for ext in ("svg", "html")]
        subprocess.run(
            [sys.executable, "-c", script, source, *files],
            env={**os.environ, "PYTHONHASHSEED": str(seed)},
            check=True,
        )
        return [p.read_bytes() for p in files]

    svg, html = render(1)
    assert [svg, html] == render(2)
    assert b"\r\n" not in html
