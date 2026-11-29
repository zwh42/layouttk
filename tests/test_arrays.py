import gc
import subprocess
import sys

import pytest

import layouttk as lt

np = pytest.importorskip("numpy")


def source():
    return np.array(
        [(0, 0), (8, 0), (8, 5), (0, 5), (10, 0), (15, 0), (10, 5)], dtype=np.int64
    ), np.array([0, 4, 7], dtype=np.int64)


def test_optional_packages_are_lazy():
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys; sys.modules['numpy']=sys.modules['torch']=sys.modules['PIL']=None; "
            "import layouttk; assert layouttk.Layout().cell_names == []; "
            "assert layouttk.PolygonBatch.__name__ == 'PolygonBatch'; "
            "assert callable(layouttk.raster.to_mask)",
        ],
        check=True,
    )


def test_numpy_borrow_copy_and_lifetime():
    vertices, indptr = source()
    batch = lt.PolygonBatch.from_numpy(vertices, indptr)
    standalone = lt.PolygonBatch(vertices, indptr)
    assert len(batch) == 2
    x, p = batch.to_numpy()
    assert np.shares_memory(x, vertices) and np.shares_memory(p, indptr)
    vertices[1, 0] = 7
    assert x[1, 0] == 7
    assert standalone.vertices[1, 0] == 8
    x.shape = (14,)
    assert batch.vertices.shape == (7, 2)
    x2, p2 = batch.to_numpy(copy=True)
    assert not np.shares_memory(x2, vertices) and not np.shares_memory(p2, indptr)
    del batch, vertices, indptr
    gc.collect()
    assert p.tolist() == [0, 4, 7] and x[2] == 7


def test_dtype_endian_strides_and_overflow():
    vertices, indptr = source()
    for different in (
        vertices.astype(">i8"),
        np.asfortranarray(vertices),
        vertices[::-1],
        vertices.astype("i2"),
    ):
        with pytest.raises(ValueError, match="copy=False"):
            lt.PolygonBatch(different, indptr, copy=False)
        batch = lt.PolygonBatch(different, indptr)
        assert batch.vertices.dtype == np.int64 and batch.vertices.flags.c_contiguous
        np.testing.assert_array_equal(batch.vertices, different)
    for dtype in ("float64", "bool", "object", "complex64"):
        with pytest.raises(TypeError, match="integer"):
            lt.PolygonBatch(vertices.astype(dtype), indptr)
    unsigned = vertices.astype("uint64")
    unsigned[0, 0] = 1 << 63
    with pytest.raises(OverflowError):
        lt.PolygonBatch(unsigned, indptr)


@pytest.mark.parametrize(
    "p",
    [
        [],
        [1, 7],
        [0, 2, 7],
        [0, 4, 3, 7],
        [0, 7, 2**63 - 1, -(2**63), 7],
        [0, 6],
        [[0, 7]],
    ],
)
def test_indptr_validation(p):
    vertices, _ = source()
    with pytest.raises(ValueError):
        lt.PolygonBatch(vertices, np.asarray(p, dtype=np.int64))


def test_shape_and_mutation_validation_is_atomic():
    vertices, indptr = source()
    with pytest.raises(ValueError, match="shape"):
        lt.PolygonBatch(vertices.T, indptr)
    batch = lt.PolygonBatch(vertices, indptr, copy=False)
    layout = lt.Layout()
    layout.add_cell("TOP")
    vertices[-1] = vertices[4]
    with pytest.raises(ValueError, match="clos"):
        batch.add_to(layout, "TOP", (2, 0))
    assert layout.elements("TOP") == []
    vertices[-1, 1] = 5
    indptr[1] = 981
    with pytest.raises(ValueError):
        batch.add_to(layout, "TOP", (2, 0))
    assert layout.elements("TOP") == []


def test_native_layout_bulk_snapshots():
    vertices, indptr = source()
    batch = lt.PolygonBatch.from_numpy(vertices, indptr)
    layout = lt.Layout()
    layout.add_cell("TOP")
    layout.add_cell("LEAF")
    layout.add_reference("TOP", "LEAF")
    layout.add_path("TOP", (2, 0), [(2, 3), (7, 3)], 2)
    layout.add_polygon("TOP", (2, 1), [(0, 0), (5, 0), (2, 3)])
    batch.add_to(layout, "TOP", (2, 0))
    vertices[:] += 100
    snapshot = lt.PolygonBatch.from_layout(layout, "TOP", (2, 0))
    assert snapshot.vertices.tolist() == (vertices - 100).tolist()
    assert snapshot.indptr.tolist() == [0, 4, 7]
    empty = lt.PolygonBatch.from_layout(layout, "LEAF", (2, 0))
    assert empty.vertices.shape == (0, 2) and empty.indptr.tolist() == [0]
    empty.add_to(layout, "LEAF", (0, 0))
    del layout
    gc.collect()
    assert snapshot.vertices[3, 1] == 5
    snapshot.vertices[0, 0] = 91


def test_packed_geometry_preserves_holes():
    outer = lt.PolygonBatch(lt.rectangle((0, 0), (20, 20)), [0, 4])
    inner = lt.PolygonBatch(lt.rectangle((5, 5), (15, 15)), [0, 4])
    donut = outer.boolean(inner, "difference")
    assert len(donut) == 2
    parts = donut.fracture(3)
    assert all(np.diff(parts.indptr) == 3)
    triangles = parts.vertices.reshape(-1, 3, 2)
    edges = triangles[:, 1:] - triangles[:, :1]
    cross = edges[:, 0, 0] * edges[:, 1, 1] - edges[:, 0, 1] * edges[:, 1, 0]
    assert np.all(cross > 0) and int(cross.sum()) == 2 * 300
    assert len(donut.boolean(parts, "xor")) == 0


@pytest.mark.parametrize("format", ["gds", "oas"])
def test_placed_layer_to_numpy_and_back_preserves_holes(format):
    layer = lt.Layer(12, 3)
    source = lt.Layout()
    leaf = source.add_cell("LEAF")
    top = source.add_cell("TOP")
    donut = lt.Region.box((0, 0), (20, 20)) - lt.Region.box((5, 5), (15, 15))
    leaf.add_region(donut, layer=layer)
    top.add_reference(leaf, (-60, 10), angle_deg=90)
    region = top.region(layer)
    assert region.area == 300
    assert region.bounds == ((-80, 10), (-60, 30))
    assert len(lt.PolygonBatch.from_layout(source, "TOP", layer)) == 0

    batch = lt.PolygonBatch.from_region(region, max_points=3)
    vertices, indptr = batch.to_numpy()
    assert vertices.dtype == indptr.dtype == np.int64
    assert np.all(np.diff(indptr) == 3)
    shift = np.array([2, -3], dtype=np.int64)
    result = lt.Layout(dbu_meters=source.dbu_meters)
    result.add_cell("TOP")
    lt.PolygonBatch.from_numpy(vertices + shift, indptr).add_to(result, "TOP", layer)
    restored = lt.Layout.from_bytes(result.to_bytes(format)).cell("TOP").region(layer)
    translated = lt.Region(
        [[(x + 2, y - 3) for x, y in contour] for contour in region.contours]
    )
    assert restored == translated

    empty = lt.PolygonBatch.from_region(lt.Region())
    assert empty.vertices.shape == (0, 2) and empty.indptr.tolist() == [0]


def test_torch_bidirectional_and_dlpack_capsules():
    torch = pytest.importorskip("torch")
    a, p = source()
    x, i = torch.from_numpy(a), torch.from_numpy(p)
    batch = lt.PolygonBatch.from_torch(x, i)
    y, j = batch.to_torch()
    assert x.data_ptr() == y.data_ptr() and i.data_ptr() == j.data_ptr()
    y[2, 0] = 12
    assert batch.vertices[2, 0] == 12
    xc, ic = batch.to_torch(copy=True)
    assert xc.data_ptr() != y.data_ptr() and ic.data_ptr() != j.data_ptr()
    cap_x, cap_p = batch.to_dlpack()
    del x, i, y, j, a, p, batch
    gc.collect()
    assert torch.from_dlpack(cap_x)[2, 0].item() == 12
    assert torch.from_dlpack(cap_p).tolist() == [0, 4, 7]


def test_torch_strides_dtype_and_device():
    torch = pytest.importorskip("torch")
    a, p = source()
    x = torch.from_numpy(a).T.contiguous().T
    i = torch.from_numpy(p)
    with pytest.raises(ValueError, match="copy=False"):
        lt.PolygonBatch.from_torch(x, i)
    typed = lt.PolygonBatch.from_torch(x.to(torch.int32), i, copy=True)
    np.testing.assert_array_equal(typed.vertices, a)
    with pytest.raises(TypeError, match="integer"):
        lt.PolygonBatch.from_torch(x.float(), i, copy=True)
    with pytest.raises(ValueError, match="CPU"):
        lt.PolygonBatch.from_torch(x.to("meta"), i)


def test_dlpack_producer_ownership_and_readonly():
    torch = pytest.importorskip("torch")
    a, p = source()
    x, i = torch.from_numpy(a), torch.from_numpy(p)
    batch = lt.PolygonBatch.from_dlpack(x, i)
    assert np.shares_memory(batch.vertices, a)
    x[0, 1] = 4
    assert batch.vertices[0, 1] == 4
    if not batch.vertices.flags.writeable:
        with pytest.raises(ValueError, match="read-only"):
            batch.to_torch()
        with pytest.raises(ValueError, match="read-only"):
            batch.to_dlpack()
    del a, p, x, i
    gc.collect()
    out, _ = batch.to_torch(copy=True)
    assert out[0, 1].item() == 4
    borrowed = lt.PolygonBatch.from_dlpack(*source())
    np.testing.assert_array_equal(borrowed.vertices, source()[0])

    class Accelerator:
        def __dlpack_device__(self):
            return (2, 0)

        def __dlpack__(self):
            raise AssertionError("unexpected accelerator transfer")

    with pytest.raises(ValueError, match="CPU"):
        lt.PolygonBatch.from_dlpack(Accelerator(), object())


def test_torch_device_transfers_require_explicit_copy():
    torch = pytest.importorskip("torch")
    vertices, indptr = source()
    batch = lt.PolygonBatch.from_numpy(vertices, indptr)
    points, _ = batch.to_torch(device=torch.device("cpu:0"))
    assert points.data_ptr() == torch.from_numpy(vertices).data_ptr()
    with pytest.raises(ValueError, match="copy=True"):
        batch.to_torch(device="cuda")
    with pytest.raises(ValueError, match="meta"):
        batch.to_torch(device="meta", copy=True)
    with pytest.raises(ValueError, match="meta"):
        lt.PolygonBatch.from_torch(
            points.to("meta"), torch.from_numpy(indptr), copy=True
        )


def test_torch_accelerator_roundtrip():
    torch = pytest.importorskip("torch")
    devices = [
        name
        for name, ok in (
            ("cuda", torch.cuda.is_available()),
            ("mps", torch.backends.mps.is_available()),
        )
        if ok
    ]
    if not devices:
        pytest.skip("requires a CUDA or MPS device")
    vertices, indptr = source()
    batch = lt.PolygonBatch.from_numpy(vertices, indptr)
    for device in devices:
        pts, ptr = batch.to_torch(device=device, copy=True)
        assert pts.device.type == ptr.device.type == device
        pts += 7
        with pytest.raises(ValueError, match="copy=True"):
            lt.PolygonBatch.from_torch(pts, ptr)
        restored = lt.PolygonBatch.from_torch(pts, ptr, copy=True)
        pts += 1
        np.testing.assert_array_equal(restored.vertices, vertices + 7)
        np.testing.assert_array_equal(restored.indptr, indptr)
