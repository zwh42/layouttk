"""Packed integer-DBU polygon buffers for NumPy, PyTorch and CPU DLPack."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np
    import torch

    from ._native import Layout
    from .region import Region


def _numpy():
    try:
        import numpy as np
    except ImportError as exc:
        raise ImportError(
            "This operation requires NumPy. Install layouttk[numpy]."
        ) from exc
    return np


def _integer_array(value, copy, name):
    np = _numpy()
    if not copy and not isinstance(value, np.ndarray):
        raise ValueError(f"{name} requires a NumPy array for copy=False")
    if np.ma.isMaskedArray(value) and np.ma.is_masked(value):
        raise ValueError(f"{name} contains masked values")
    array = np.asarray(value)
    if array.dtype.kind not in "iu":
        raise TypeError(f"{name} needs an integer dtype, got {array.dtype}")
    if not copy:
        if (
            array.dtype != np.int64
            or not array.flags.c_contiguous
            or not array.flags.aligned
            or any(s < 0 or s % 8 for s in array.strides)
        ):
            raise ValueError(
                f"{name} needs aligned C-contiguous native-endian int64 for copy=False"
            )
        return array.view()
    if array.dtype.kind == "u" and array.size and int(array.max()) > (1 << 63) - 1:
        raise OverflowError(f"{name} contains a value outside signed int64")
    return np.array(array, dtype=np.int64, order="C", copy=True)


def _validate(vertices, indptr):
    np = _numpy()
    if vertices.ndim != 2 or vertices.shape[1] != 2:
        raise ValueError("vertices must have shape (N, 2)")
    if indptr.ndim != 1 or len(indptr) == 0:
        raise ValueError("indptr must be a nonempty one-dimensional array")
    if indptr[0] != 0 or indptr[-1] != len(vertices):
        raise ValueError("indptr must begin at zero and end at the vertex count")
    if len(indptr) > 1:
        if np.any(indptr[1:] < indptr[:-1]) or np.any(indptr[1:] - indptr[:-1] < 3):
            raise ValueError(
                "each polygon needs at least three vertices in increasing indptr order"
            )
        if np.any(np.all(vertices[indptr[:-1]] == vertices[indptr[1:] - 1], axis=1)):
            raise ValueError(
                "polygon rings use an implicit closing edge; omit the repeated endpoint"
            )


class PolygonBatch:
    """A pair of C-contiguous native int64 arrays in integer database units.

    `vertices` has shape (N, 2), and `indptr` has shape (K + 1,). Ring i
    occupies vertices[indptr[i]:indptr[i + 1]]. Supply an empty (0, 2)
    vertex array and [0] for zero rings. The constructor copies by default,
    accepting any integer dtype exactly representable as int64.

    With copy=False, the batch aliases the supplied arrays and keeps their
    owners alive. Writable views reflect edits in both directions. Complete
    edits before export or insertion; concurrent writes require caller
    synchronization. Layout insertion and retrieval always produce snapshots.

    The batch preserves ring order and winding. Layout stores each inserted
    ring as a separate filled boundary. Fracture regions with holes before
    inserting their pieces. Extraction selects stored local polygons on one
    layer and preserves their vertices, without expanding references or
    repetitions. Shape properties are outside the two-buffer representation.
    """

    __slots__ = ("_vertices", "_indptr")

    def __init__(self, vertices: Any, indptr: Any, *, copy: bool = True):
        self._vertices = _integer_array(vertices, copy, "vertices")
        self._indptr = _integer_array(indptr, copy, "indptr")
        _validate(self._vertices, self._indptr)

    def __len__(self) -> int:
        return len(self._indptr) - 1

    @property
    def vertices(self) -> np.ndarray:
        """Aliased view of all (x, y) positions, in DBU."""
        return self._vertices.view()

    @property
    def indptr(self) -> np.ndarray:
        """Aliased view of the start indices and final vertex count."""
        return self._indptr.view()

    def to_numpy(self, *, copy: bool = False) -> tuple[np.ndarray, np.ndarray]:
        """Return vertices and indptr. copy=True returns independent writable arrays."""
        _validate(self._vertices, self._indptr)
        if copy:
            return self._vertices.copy(), self._indptr.copy()
        return self.vertices, self.indptr

    @classmethod
    def from_numpy(
        cls, vertices: np.ndarray, indptr: np.ndarray, *, copy: bool = False
    ) -> PolygonBatch:
        """Borrow native int64 arrays by default. Set copy=True to convert or isolate."""
        return cls(vertices, indptr, copy=copy)

    @classmethod
    def from_torch(
        cls, vertices: torch.Tensor, indptr: torch.Tensor, *, copy: bool = False
    ) -> PolygonBatch:
        """Borrow dense CPU int64 tensors, or copy integer tensors from a device."""
        import torch

        def array(t, name):
            if not isinstance(t, torch.Tensor):
                raise TypeError("from_torch expects two tensors")
            if t.layout != torch.strided:
                raise ValueError("from_torch expects dense strided tensors")
            if t.device.type != "cpu" and not copy:
                raise ValueError(
                    "sharing requires CPU tensors; use copy=True for a device transfer"
                )
            if t.device.type == "meta":
                raise ValueError("a meta tensor has no coordinate data")
            if (
                t.is_floating_point()
                or t.is_complex()
                or t.dtype == torch.bool
                or t.is_quantized
            ):
                raise TypeError(f"{name} needs an integer dtype, got {t.dtype}")
            if t.is_neg():
                if not copy:
                    raise ValueError("a negative-bit tensor requires copy=True")
                t = t.resolve_neg()
            if t.device.type == "cpu":
                return _integer_array(t.detach().numpy(), copy, name)
            # The transfer owns fresh CPU storage. Reuse it for native int64.
            host = t.detach().to("cpu", memory_format=torch.contiguous_format)
            return _integer_array(host.numpy(), host.dtype != torch.int64, name)

        return cls(array(vertices, "vertices"), array(indptr, "indptr"), copy=False)

    def to_torch(
        self, *, device: torch.device | str = "cpu", copy: bool = False
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """Share writable CPU buffers. Use copy=True to isolate or transfer to a device."""
        import torch

        target = torch.device(device)
        if target.type == "meta":
            raise ValueError("a meta tensor cannot store coordinate data")
        if target.type != "cpu" and not copy:
            raise ValueError(
                "sharing requires a CPU device; use copy=True for a device transfer"
            )
        vertices, indptr = self.to_numpy(copy=copy and target.type == "cpu")
        if not vertices.flags.writeable or not indptr.flags.writeable:
            if not copy:
                raise ValueError(
                    "read-only buffers require copy=True for writable PyTorch tensors"
                )
            vertices, indptr = vertices.copy(), indptr.copy()
        points, starts = torch.from_numpy(vertices), torch.from_numpy(indptr)
        if target.type == "cpu":
            return points, starts
        return points.to(target), starts.to(target)

    @classmethod
    def from_dlpack(
        cls, vertices: Any, indptr: Any, *, copy: bool = False
    ) -> PolygonBatch:
        """Consume two CPU DLPack producers, such as tensors or NumPy arrays.

        NumPy consumers can expose read-only views. Use copy=True to own writable
        buffers or convert a strided/non-int64 integer input. The exporter owns
        its own DLPack implementation; producer objects must implement both
        __dlpack__ and __dlpack_device__.
        """
        np = _numpy()

        def array(producer):
            if not hasattr(producer, "__dlpack__") or not hasattr(
                producer, "__dlpack_device__"
            ):
                raise TypeError("from_dlpack expects DLPack producer objects")
            if producer.__dlpack_device__()[0] != 1:  # DLPack kDLCPU
                raise ValueError("only CPU DLPack producers are supported")
            if not copy and np.lib.NumpyVersion(np.__version__) >= "2.1.0":
                return np.from_dlpack(producer, copy=False)
            return np.from_dlpack(producer)

        return cls(array(vertices), array(indptr), copy=copy)

    def to_dlpack(self, *, copy: bool = False) -> tuple[Any, Any]:
        """Export two single-use CPU DLPack capsules, for e.g. torch.from_dlpack.

        The capsules keep the buffers alive. The legacy capsule protocol needs
        writable storage; choose copy=True for read-only input. For consumers
        that require producer objects, pass each array from to_numpy().
        """
        vertices, indptr = self.to_numpy(copy=copy)
        if not vertices.flags.writeable or not indptr.flags.writeable:
            raise ValueError(
                "read-only buffers require copy=True for legacy DLPack capsules"
            )
        return vertices.__dlpack__(), indptr.__dlpack__()

    def add_to(self, layout: Layout, cell: str, layer: tuple[int, int]) -> None:
        """Append all rings to one layer atomically, copying coordinates into Rust."""
        from ._native import _add_polygon_buffers

        _add_polygon_buffers(layout, cell, layer, self._vertices, self._indptr)

    @classmethod
    def from_layout(
        cls, layout: Layout, cell: str, layer: tuple[int, int]
    ) -> PolygonBatch:
        """Take a writable snapshot of a cell's local polygon coordinates on one layer."""
        from ._native import _polygon_buffers

        return cls._from_buffers(*_polygon_buffers(layout, cell, layer))

    @classmethod
    def from_region(cls, region: Region, *, max_points: int = 199) -> PolygonBatch:
        """Pack a filled region as writable, independently filled polygons.

        Holes are preserved by fracturing. Pass Cell.region(layer) for placed
        material or a region from analysis.clip_windows for a clipped window.
        """
        np = _numpy()
        rings = region.polygons(max_points=max_points)
        indptr = np.zeros(len(rings) + 1, dtype=np.int64)
        np.cumsum([len(ring) for ring in rings], dtype=np.int64, out=indptr[1:])
        if rings:
            vertices = np.concatenate(rings, axis=0, dtype=np.int64)
        else:
            vertices = np.empty((0, 2), dtype=np.int64)
        return cls(vertices, indptr, copy=False)

    @classmethod
    def _from_buffers(cls, vertices, indptr):
        np = _numpy()
        return cls(
            np.frombuffer(vertices, np.int64).reshape(-1, 2),
            np.frombuffer(indptr, np.int64),
            copy=False,
        )

    def boolean(self, other: PolygonBatch, operation: str) -> PolygonBatch:
        """Run an integer polygon Boolean directly on the two packed regions."""
        from ._native import _boolean_buffers

        if not isinstance(other, PolygonBatch):
            raise TypeError("other must be a PolygonBatch")
        buffers = _boolean_buffers(
            (self._vertices, self._indptr), (other._vertices, other._indptr), operation
        )
        return self._from_buffers(*buffers)

    def fracture(self, max_points: int = 199) -> PolygonBatch:
        """Return bounded hole-free polygons suitable for insertion into a layout."""
        from ._native import _fracture_buffers

        return self._from_buffers(
            *_fracture_buffers((self._vertices, self._indptr), max_points)
        )
