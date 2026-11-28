//! Bulk polygon snapshots through the stable Python buffer protocol.
use crate::geometry::{self, Region};
use crate::python::PyLayout;
use crate::{Element, Error, Layer, Point};
use pyo3::buffer::PyBuffer;
use pyo3::prelude::*;
use pyo3::types::PyByteArray;

type Input = (PyBuffer<i64>, PyBuffer<i64>);

fn read_rings(py: Python<'_>, (vertices, indptr): Input) -> PyResult<Region> {
    if vertices.shape().len() != 2 || vertices.shape()[1] != 2 || indptr.shape().len() != 1 {
        return Err(
            Error::invalid("expected vertices of shape (N, 2) and one-dimensional indptr").into(),
        );
    }
    if !vertices.is_c_contiguous() || !indptr.is_c_contiguous() {
        return Err(Error::invalid("polygon buffers must be C-contiguous").into());
    }
    for buffer in [&vertices, &indptr] {
        let prefix = buffer.format().to_bytes().first();
        if (cfg!(target_endian = "little") && matches!(prefix, Some(b'>' | b'!')))
            || (cfg!(target_endian = "big") && prefix == Some(&b'<'))
        {
            return Err(Error::invalid("polygon buffers must be native-endian int64").into());
        }
    }
    // Snapshot while attached. No borrowed Python memory crosses the detach.
    let offsets = indptr.to_vec(py)?;
    let xy = vertices.to_vec(py)?;
    Ok(py.detach(|| -> crate::Result<Region> {
        let count = xy.len() / 2;
        if offsets.first() != Some(&0)
            || offsets.last().and_then(|v| usize::try_from(*v).ok()) != Some(count)
        {
            return Err(Error::invalid(
                "indptr must begin at zero and end at the vertex count",
            ));
        }
        let mut rings = Region::with_capacity(offsets.len() - 1);
        let mut start = 0;
        for &stop in &offsets[1..] {
            let end =
                usize::try_from(stop).map_err(|_| Error::invalid("negative polygon index"))?;
            if end > count || end < start || end - start < 3 {
                return Err(Error::invalid(
                    "invalid indptr or polygon with fewer than three vertices",
                ));
            }
            let points: Vec<_> = xy[2 * start..2 * end]
                .as_chunks::<2>()
                .0
                .iter()
                .map(|v| Point { x: v[0], y: v[1] })
                .collect();
            if points.first() == points.last() {
                return Err(Error::invalid(
                    "polygon rings need an implicit closing edge",
                ));
            }
            rings.push(points);
            start = end;
        }
        Ok(rings)
    })?)
}

#[pyfunction]
fn _add_polygon_buffers(
    py: Python<'_>,
    layout: &mut PyLayout,
    cell: &str,
    layer: (u32, u32),
    vertices: PyBuffer<i64>,
    indptr: PyBuffer<i64>,
) -> PyResult<()> {
    let target = layout
        .inner
        .cells
        .iter_mut()
        .find(|c| c.name == cell)
        .ok_or_else(|| Error::invalid(format!("unknown cell {cell:?}")))?;
    let rings = read_rings(py, (vertices, indptr))?;
    let layer = Layer {
        number: layer.0,
        datatype: layer.1,
    };
    let elements: Vec<_> = rings
        .into_iter()
        .map(|points| Element::Polygon { layer, points })
        .collect();
    for e in &elements {
        e.validate()?;
    }
    target.elements.extend(elements);
    Ok(())
}

type PackedBuffers<'py> = (Bound<'py, PyByteArray>, Bound<'py, PyByteArray>);

#[pyfunction]
fn _polygon_buffers<'py>(
    py: Python<'py>,
    layout: &PyLayout,
    cell: &str,
    layer: (u32, u32),
) -> PyResult<PackedBuffers<'py>> {
    let target = layout
        .inner
        .cells
        .iter()
        .find(|c| c.name == cell)
        .ok_or_else(|| Error::invalid(format!("unknown cell {cell:?}")))?;
    let layer = Layer {
        number: layer.0,
        datatype: layer.1,
    };
    let rings: Vec<_> = target
        .elements
        .iter()
        .filter_map(|element| match element.unadorned() {
            Element::Polygon { layer: tag, points } if *tag == layer => Some(points.as_slice()),
            _ => None,
        })
        .collect();
    export_rings(py, &rings)
}

fn export_rings<'py, R: AsRef<[Point]>>(
    py: Python<'py>,
    rings: &[R],
) -> PyResult<PackedBuffers<'py>> {
    let count: usize = rings.iter().map(|r| r.as_ref().len()).sum();
    let bytes = count
        .checked_mul(16)
        .ok_or_else(|| Error::invalid("polygon buffer exceeds address space"))?;
    let vertices = PyByteArray::new_with(py, bytes, |data| {
        for (buf, p) in data
            .as_chunks_mut::<16>()
            .0
            .iter_mut()
            .zip(rings.iter().flat_map(|ring| ring.as_ref().iter()))
        {
            buf[..8].copy_from_slice(&p.x.to_ne_bytes());
            buf[8..].copy_from_slice(&p.y.to_ne_bytes());
        }
        Ok(())
    })?;
    let indptr = PyByteArray::new_with(py, (rings.len() + 1) * 8, |data| {
        let mut index = 0_i64;
        data[..8].copy_from_slice(&index.to_ne_bytes());
        for (buf, ring) in data[8..].as_chunks_mut::<8>().0.iter_mut().zip(rings) {
            index += ring.as_ref().len() as i64;
            buf.copy_from_slice(&index.to_ne_bytes());
        }
        Ok(())
    })?;
    Ok((vertices, indptr))
}

#[pyfunction]
fn _boolean_buffers<'py>(
    py: Python<'py>,
    left: Input,
    right: Input,
    operation: &str,
) -> PyResult<PackedBuffers<'py>> {
    let op = operation.parse()?;
    let a = read_rings(py, left)?;
    let b = read_rings(py, right)?;
    let result = py.detach(|| geometry::boolean(&a, &b, op))?;
    export_rings(py, &result)
}

#[pyfunction]
fn _fracture_buffers<'py>(
    py: Python<'py>,
    input: Input,
    max_points: usize,
) -> PyResult<PackedBuffers<'py>> {
    let a = read_rings(py, input)?;
    let result = py.detach(|| geometry::fracture(&a, max_points))?;
    export_rings(py, &result)
}

/// Copy the validated contents of a staged draft in one destination mutation.
#[pyfunction]
fn _append_polygon_draft(layout: &mut PyLayout, cell: &str, staged: &PyLayout) -> PyResult<()> {
    let source = staged
        .inner
        .cells
        .iter()
        .find(|c| c.name == cell)
        .ok_or_else(|| Error::invalid("unknown staged polygon cell"))?;
    let dest = layout
        .inner
        .cells
        .iter_mut()
        .find(|c| c.name == cell)
        .ok_or_else(|| Error::invalid(format!("unknown cell {cell:?}")))?;
    if source
        .elements
        .iter()
        .any(|e| !matches!(e.unadorned(), Element::Polygon { .. }))
    {
        return Err(Error::invalid("draft contains a non-polygon element").into());
    }
    dest.elements.extend_from_slice(&source.elements);
    Ok(())
}

pub(crate) fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(_append_polygon_draft, m)?)?;
    m.add_function(wrap_pyfunction!(_add_polygon_buffers, m)?)?;
    m.add_function(wrap_pyfunction!(_polygon_buffers, m)?)?;
    m.add_function(wrap_pyfunction!(_boolean_buffers, m)?)?;
    m.add_function(wrap_pyfunction!(_fracture_buffers, m)?)?;
    Ok(())
}
