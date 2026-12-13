"""Independent check after running desktop/macos/test.sh from the repo root."""
from pathlib import Path

import klayout.db as db


def check(path):
    layout = db.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    assert top.name == "TOP" and abs(layout.dbu - 0.001) < 1e-12
    assert layout.cells() == 2
    instances = list(top.each_inst())
    assert all(i.cell.name == "PAD" for i in instances)
    assert sorted((i.trans.disp.x, i.trans.disp.y) for i in instances) == [
        (-1500, 200), (2000, 3000)
    ]
    pads = db.Region(top.begin_shapes_rec(layout.find_layer(1, 0)))
    expected = db.Region(db.Box(-1500, 200, -500, 700))
    expected.insert(db.Box(2000, 3000, 3000, 3500))
    assert (pads ^ expected).is_empty()
    shapes = list(top.shapes(layout.find_layer(7, 2)).each())
    assert len(shapes) == 2
    path_shape, = (s.path for s in shapes if s.is_path())
    assert path_shape.width == 120
    assert list(path_shape.each_point()) == [db.Point(0, 0), db.Point(0, 500), db.Point(500, 500)]
    triangle, = (s for s in shapes if s.is_polygon())
    assert triangle.area() == 40000
    label, = top.shapes(layout.find_layer(8, 0)).each()
    assert label.is_text() and label.text.string == "IN"
    assert label.text.trans.disp == db.Vector(50, 70)


if __name__ == "__main__":
    for suffix in ("gds", "oas"):
        check(Path("target/desktop/editor-smoke") / f"hierarchy.{suffix}")
        fine = db.Layout()
        fine.read(str(Path("target/desktop/editor-smoke") / f"fine.{suffix}"))
        assert abs(fine.dbu - 0.0005) < 1e-12
        assert fine.top_cell().name == "FINE"
        assert fine.top_cell().dbbox() == db.DBox(0, 0, 0.5, 0.25)
        print(f"KLayout verified {suffix} at 1 and 0.5 nm/DBU")
