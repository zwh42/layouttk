"""Structured destination diagnostics and exact physical-coordinate refinement."""

import pytest
from layouttk import Layout


def test_refined_path_survives_independent_oasis_reader_and_atomic_failure(tmp_path):
    kdb = pytest.importorskip("klayout.db")
    layout = Layout("MASK", dbu_meters=1e-9)
    layout.add_cell("TOP")
    layout.add_path("TOP", (7, 11), [(-5, 7), (9, 7)], 3)
    issues = layout.diagnostics("oas")
    assert any(
        d["severity"] == "error"
        and d["field"] == "path.width"
        and d["cell"] == "TOP"
        and d["element"] == 0
        and d["layer"] == (7, 11)
        for d in issues
    )
    assert not any(
        d["severity"] == "error" for d in layout.diagnostics("oas", regrid_factor=2)
    )
    output = tmp_path / "converted.oas"
    output.write_bytes(b"previous version")
    with pytest.raises(ValueError):
        layout.write(output)
    assert output.read_bytes() == b"previous version"

    layout.write(output, regrid_factor=2)
    foreign = kdb.Layout()
    foreign.read(str(output))
    assert foreign.dbu == pytest.approx(0.0005)  # KLayout DBU in micrometres
    (shape,) = foreign.cell("TOP").shapes(foreign.layer(7, 11)).each()
    assert shape.is_path()
    assert shape.path.width == 6
    assert [(p.x, p.y) for p in shape.path.each_point()] == [(-10, 14), (18, 14)]
    assert layout.dbu_meters == 1e-9
    copy = Layout.from_bytes(layout.to_bytes("oas", regrid_factor=2))
    assert copy.elements("TOP")[0]["width"] == 6
    assert layout.regrid(2).elements("TOP")[0]["width"] == 6
