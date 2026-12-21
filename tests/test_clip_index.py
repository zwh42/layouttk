"""Compare indexed windows with the two-scan reader and independent material."""

import json
import subprocess
import sys
from pathlib import Path

import klayout.db as kdb
import pytest

from layouttk import ClipIndex, FlexPath, Layout, LayoutError, flow, tiles


def material(layout, cell, layer):
    lib = kdb.Layout()
    lib.read_bytes(layout.to_bytes("oas"))
    return kdb.Region(lib.cell(cell).begin_shapes_rec(lib.layer(*layer))).merged()


@pytest.mark.parametrize("suffix", ["gds", "oas"])
def test_dense_blocks_order_cold_reopen_and_tiles(tmp_path, suffix, monkeypatch):
    source = Layout(dbu_nm=0.5)
    source.add_cell("TOP")
    for x in range(-60_000, 60_000, 20):
        source.add_polygon("TOP", (7, 0), [(x, -5), (x + 10, -5), (x + 10, 5), (x, 5)])
    source.add_polygon("TOP", (8, 0), [(0, 0), (2, 0), (2, 2)])
    path, index = tmp_path / f"dense.{suffix}", tmp_path / "local.lti"
    source.write(path)
    read = dict(layers=[(7, 0)], oas_budget_bytes=4096)
    windows = [((-25, -4), (7, 6)), ((20, 40), (50, 60)), ((-25, -4), (7, 6))]
    expected = Layout.clip_file(path, "TOP", windows, **read)
    for warm in (False, True):
        cache = ClipIndex(path, index, **read)
        assert cache.reused is warm and cache.blocks > 5
        actual, count = cache.clip("TOP", windows)
        assert 0 < count < cache.blocks
        assert actual.to_bytes("oas") == expected.to_bytes("oas")
        assert cache.clip("TOP", [windows[1]])[1] == 0
        assert actual.dbu_nm == pytest.approx(0.5)
        assert material(actual, "WIN_1", (7, 0)).area() == 153
        assert not actual.elements("WIN_2")
        with pytest.raises(LayoutError, match="vertex budget"):
            cache.clip("TOP", windows, output_vertex_limit=3)

    class NoRescan:
        from_bytes = staticmethod(Layout.from_bytes)

    monkeypatch.setattr(tiles, "Layout", NoRescan)
    store = tiles.TileStore(
        path, "TOP", tmp_path / "tiles.db", size=100, halo=4, index=index, **read
    )
    assert store.index.reused
    rows = list(store.scan(((-400, -100), (400, 100)), workers=3, batch_size=2))
    assert len(rows) == 16
    for (i, j), _, tile in rows:
        reference = Layout.clip_file(
            path, "TOP", [store.window(i, j, expanded=True)], **read
        )
        assert (
            material(tile, "WIN_1", (7, 0)) ^ material(reference, "WIN_1", (7, 0))
        ).is_empty()


def test_index_rejects_stale_wrong_options_and_corruption(tmp_path):
    source = Layout()
    source.add_cell("TOP")
    source.add_polygon("TOP", (1, 0), [(0, 0), (3, 0), (3, 4)])
    path, index = tmp_path / "source.oas", tmp_path / "cache.lti"
    path.write_bytes(b"broken")
    with pytest.raises((ValueError, OSError)):
        ClipIndex(path, index)
    assert not index.exists()
    source.write(path)
    cache = ClipIndex(path, index)
    original = index.read_bytes()
    for kwargs in (dict(layers=[(1, 0)]), dict(oas_budget_bytes=4096)):
        with pytest.raises(LayoutError, match="mismatch"):
            ClipIndex(path, index, **kwargs)
    source.add_circle("TOP", (7, 0), (1, 0), 3)
    source.write(path)
    with pytest.raises(LayoutError, match="fingerprint"):
        ClipIndex(path, index)
    assert index.read_bytes() == original
    windows = [((-1, -1), (5, 5))]
    assert cache.clip("TOP", windows)[0].layers == [(1, 0)]
    index.write_bytes(bytes([original[0] ^ 1]) + original[1:])
    with pytest.raises(LayoutError, match="damaged"):
        cache.clip("TOP", windows)
    index.write_bytes(original[:-2])
    with pytest.raises(LayoutError, match="damaged"):
        ClipIndex(path, index)


@pytest.mark.parametrize(
    "name,top",
    [
        ("sky130-inv.gds", "sky130_fd_sc_hd__inv_1"),
        ("openebl-mzi.oas", "EBeam_LukasChrostowski_MZI"),
    ],
)
def test_public_layout_index(tmp_path, name, top):
    path = Path(__file__).parent / "fixtures" / "public_layouts" / name
    index = tmp_path / "public.lti"
    windows = [
        ((-1000000, -1000000), (1000000, 1000000)),
        ((-2000, -100), (1000, 2000)),
    ]
    for keep in (False, True):
        expected = Layout.clip_file(path, top, windows, keep_hierarchy=keep)
        cache = ClipIndex(path, index)
        actual, count = cache.clip(top, windows, keep_hierarchy=keep)
        assert 0 < count <= cache.blocks
        assert expected.to_bytes("oas") == actual.to_bytes("oas")


def test_shrunk_absolute_width_path_reaches_outside_scaled_bounds(tmp_path):
    source = Layout()
    source.add_cell("TOP")
    source.add_cell("WIRE")
    FlexPath([(0, 0), (1000, 0)], 40, scale_width=False, simple_path=True).add_to(
        source, "WIRE"
    )
    source.add_reference("TOP", "WIRE", magnification=0.1)
    path = tmp_path / "wire.gds"
    source.write(path)
    cache = ClipIndex(path, tmp_path / "wire.lti")
    window = [((10, 12), (30, 18))]
    for keep in (False, True):
        expected = Layout.clip_file(path, "TOP", window, keep_hierarchy=keep)
        actual, count = cache.clip("TOP", window, keep_hierarchy=keep)
        assert count == 1
        assert material(actual, "WIN_1", (0, 0)).area() == 120
        assert actual.to_bytes("oas") == expected.to_bytes("oas")


def test_flow_clip_plan_and_run_without_full_source_decode(tmp_path):
    source = Layout()
    source.add_cell("DIE")
    source.add_cell("TOP")
    source.add_polygon("DIE", (1, 0), [(0, 0), (10, 0), (0, 10)])
    source.add_reference(
        "TOP", "DIE", columns=10000, rows=10000, column_step=(20, 0), row_step=(0, 20)
    )
    path, target, index = (
        tmp_path / "big.oas",
        tmp_path / "out.oas",
        tmp_path / "big.lti",
    )
    source.write(path)
    step = dict(
        op="clip",
        windows=[[[0, 0], [100, 100]]],
        layers=[[1, 0]],
        index=str(index),
        keep_hierarchy=True,
    )
    job = dict(
        version=1,
        input=str(path),
        output=str(target),
        cell="TOP",
        operations=[step],
        limit=100,
    )
    for bad in (
        dict(windows=[]),
        dict(windows=[[0, 1, 2, 3]]),
        dict(tolerance_dbu=0),
        dict(oas_budget_bytes=False),
        dict(windows=[[[0, 0], [0, 2]]]),
        dict(keep_hierarchy=1),
        dict(output_vertex_limit=-1),
    ):
        with pytest.raises(ValueError):
            flow.validate(job | dict(operations=[step | bad]))
    plan = flow.execute(job, plan=True)
    assert plan["results"][0]["window_count"] == 1
    assert not index.exists() and not target.exists()
    job["sha256"] = plan["input_sha256"]
    result = subprocess.run(
        [sys.executable, "-m", "layouttk.flow", "run", "-"],
        input=json.dumps(job),
        text=True,
        capture_output=True,
        check=True,
    )
    report = json.loads(result.stdout)["report"]["results"][0]
    assert not report["index"]["reused"] and report["retained_cells"] == 1
    assert report["windows"][0]["references"] > 0
    before = target.read_bytes()
    assert material(Layout.read(target), "WIN_1", (1, 0)).area() == 1250
    assert flow.execute(job, replace=True)["results"][0]["index"]["reused"]
    step.update(output_vertex_limit=1)
    with pytest.raises(ValueError, match="vertex budget"):
        flow.execute(job, replace=True)
    assert target.read_bytes() == before


@pytest.mark.parametrize("suffix", ["gds", "oas"])
def test_interleaved_clusters_skip_gap_and_preserve_storage_order(tmp_path, suffix):
    src = Layout()
    src.add_cell("TOP")
    src.add_cell("LEAF")
    src.add_reference("TOP", "LEAF", (-100, 200), angle_deg=90, reflect_x=True)
    for i in range(1000):
        for x in (-1_000_000, 1_000_000):
            src.add_polygon(
                "LEAF", (2, 0), [(x, i * 10), (x + 8, i * 10), (x, i * 10 + 8)]
            )
    path, cache = tmp_path / f"runs.{suffix}", tmp_path / "index.lti"
    src.write(path)
    for reopened in (False, True):
        index = ClipIndex(path, cache)
        assert index.reused is reopened
        empty, n = index.clip("TOP", [((-200, 0), (800, 1000))])
        assert n == 0 and not empty.elements("WIN_1")
        windows = [
            ((-200, -1000000), (100, -999700)),
            ((-200, 1000200), (100, 1000300)),
        ]
        result, n = index.clip("TOP", windows)
        assert 0 < n < index.blocks
        assert result.to_bytes("oas") == Layout.clip_file(
            path, "TOP", windows
        ).to_bytes("oas")
        assert material(result, "WIN_1", (2, 0)).area() == 640
        assert material(result, "WIN_2", (2, 0)).area() == 640
        full = [((-500, -2000000), (20000, 2000000))]
        retained, n = index.clip("TOP", full, keep_hierarchy=True)
        assert n == index.blocks
        assert retained.elements("LEAF") == src.elements("LEAF")


def test_compact_oasis_shape_repetition_matches_independent_window_oracle(tmp_path):
    """Clip placed material, not the bounds of an encoded OASIS repetition."""
    import gdstk

    path = tmp_path / "repeated-shape.oas"
    writer = gdstk.Library(unit=1e-9, precision=1e-9)
    top = writer.new_cell("TOP")
    shape = gdstk.rectangle((0, 0), (8, 8), layer=7, datatype=0)
    shape.repetition = gdstk.Repetition(
        columns=1000, rows=1000, spacing=(20, 20)
    )
    top.add(shape)
    writer.write_oas(path)
    assert path.stat().st_size < 2048  # An encoded shape array, not expanded records.

    independent = kdb.Layout(False)
    independent.read(str(path))
    window = kdb.Box(7, 7, 28, 28)
    expected = (
        kdb.Region(
            independent.cell("TOP").begin_shapes_rec_touching(
                independent.layer(7, 0), window
            )
        )
        & kdb.Region(window)
    ).merged()
    assert sorted(part.area() for part in expected.each()) == [1, 8, 8, 64]

    windows = [((7, 7), (28, 28))]
    cache = ClipIndex(path, tmp_path / "repeated-shape.lti")
    for keep in (False, True):
        direct = Layout.clip_file(path, "TOP", windows, keep_hierarchy=keep)
        indexed, blocks = cache.clip("TOP", windows, keep_hierarchy=keep)
        assert 0 < blocks <= cache.blocks
        for result in (direct, indexed):
            actual = material(result, "WIN_1", (7, 0))
            assert actual.area() == expected.area() == 81
            assert (actual ^ expected).is_empty()

    # Preserve area while moving one boundary fragment by one DBU.
    moved = (expected - kdb.Region(kdb.Box(7, 7, 8, 8))) | kdb.Region(
        kdb.Box(8, 7, 9, 8)
    )
    assert moved.area() == expected.area()
    assert (moved ^ expected).area() == 2
