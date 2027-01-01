#[path = "python_hierarchy.rs"]
mod hierarchy_bindings;
#[path = "python_metadata.rs"]
mod metadata;
use crate::{Array, Element, Error, Layer, Layout, Point, Transform};
use crate::{PathEnds, Repetition};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyBytes, PyDict, PyList, PyTuple};
use std::collections::BTreeSet;
use std::path::PathBuf;

pyo3::create_exception!(layouttk, LayoutError, PyValueError);
pyo3::create_exception!(layouttk, UnsupportedFeatureError, LayoutError);

impl From<Error> for PyErr {
    fn from(error: Error) -> Self {
        match error {
            Error::Io(err) => err.into(),
            Error::Unsupported(msg) => UnsupportedFeatureError::new_err(msg),
            Error::Invalid(msg) => LayoutError::new_err(msg),
        }
    }
}
type XY = (i64, i64);
type Tag = (u32, u32);
type ReferenceArray = (String, XY, (u32, u32), XY);

fn point((x, y): XY) -> Point {
    Point { x, y }
}
fn coords(p: Point) -> XY {
    (p.x, p.y)
}
fn layer((number, datatype): Tag) -> Layer {
    Layer { number, datatype }
}

fn selected_layers(layers: Option<&Bound<'_, PyAny>>) -> PyResult<Option<BTreeSet<Layer>>> {
    let Some(layers) = layers else {
        return Ok(None);
    };
    // JSON jobs supply lists. Python callers also pass tuples and Layer
    // named tuples. Do not treat booleans as numeric layer identifiers.
    let invalid =
        || PyValueError::new_err("expected [layer, datatype] as unsigned 32-bit integers");
    let mut selection = BTreeSet::new();
    for item in layers.try_iter()? {
        let pair = item?;
        if !(pair.is_instance_of::<PyTuple>() || pair.is_instance_of::<PyList>())
            || pair.len()? != 2
        {
            return Err(invalid());
        }
        let number = |i: usize| -> PyResult<u32> {
            let value = pair.get_item(i)?;
            if value.is_instance_of::<PyBool>() {
                return Err(invalid());
            }
            value.extract().map_err(|_| invalid())
        };
        selection.insert(layer((number(0)?, number(1)?)));
    }
    Ok(Some(selection))
}

fn clip_windows(windows: Vec<(XY, XY)>) -> crate::Result<Vec<crate::file_workflows::Window>> {
    windows
        .into_iter()
        .map(|(lower, upper)| crate::file_workflows::Window::new(point(lower), point(upper)))
        .collect()
}

/// A fixed material snapshot. Reopen to verify the source before another session.
#[pyclass(name = "ClipIndex", module = "layouttk._native", frozen)]
struct PyClipIndex(crate::file_workflows::ClipIndex);

#[pymethods]
impl PyClipIndex {
    #[new]
    #[pyo3(signature=(path, cache, *, layers=None, oas_budget_bytes=crate::DEFAULT_OAS_BUDGET))]
    fn new(
        py: Python<'_>,
        path: PathBuf,
        cache: PathBuf,
        layers: Option<&Bound<'_, PyAny>>,
        oas_budget_bytes: usize,
    ) -> PyResult<Self> {
        let layers = selected_layers(layers)?;
        Ok(Self(py.detach(|| {
            crate::file_workflows::ClipIndex::open(
                path,
                cache,
                crate::ReadOptions {
                    layers: layers.as_ref(),
                    oas_budget_bytes,
                },
            )
        })?))
    }

    #[getter]
    fn reused(&self) -> bool {
        self.0.reused()
    }

    #[getter]
    fn blocks(&self) -> usize {
        self.0.blocks()
    }

    /// Return (layout, number of material blocks read) in the requested window order.
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature=(top, windows, *, placement_limit=crate::hierarchy::DEFAULT_EXPANSION_LIMIT, output_vertex_limit=4_000_000, tolerance_dbu=0.25, keep_hierarchy=false))]
    fn clip(
        &self,
        py: Python<'_>,
        top: &str,
        windows: Vec<(XY, XY)>,
        placement_limit: usize,
        output_vertex_limit: usize,
        tolerance_dbu: f64,
        keep_hierarchy: bool,
    ) -> PyResult<(PyLayout, usize)> {
        let windows = clip_windows(windows)?;
        let (inner, count) = py.detach(|| {
            self.0.clip(
                top,
                &windows,
                crate::file_workflows::ClipOptions {
                    read: self.0.read_options(),
                    placement_limit,
                    output_vertex_limit,
                    tolerance_dbu,
                    keep_hierarchy,
                },
            )
        })?;
        Ok((PyLayout { inner }, count))
    }
}

#[pyclass(name = "Layout", module = "layouttk._native")]
pub(crate) struct PyLayout {
    pub(crate) inner: Layout,
}

/// Immutable spatial index of an independent snapshot for SVG and 3D windows.
#[pyclass(name = "SvgClipIndex", module = "layouttk._native", frozen)]
struct PySvgClipIndex {
    scene: crate::hierarchy::scene::SceneIndex,
}

#[pymethods]
impl PySvgClipIndex {
    #[new]
    fn new(py: Python<'_>, layout: &PyLayout) -> PyResult<Self> {
        let scene = py.detach(|| crate::hierarchy::scene::SceneIndex::new(layout.inner.clone()))?;
        Ok(Self { scene })
    }

    /// Read a subset directly into the index. No Python Layout or second copy is made.
    #[staticmethod]
    #[pyo3(signature=(path, *, layers, budget_bytes=crate::DEFAULT_OAS_BUDGET))]
    fn from_file(
        py: Python<'_>,
        path: PathBuf,
        layers: &Bound<'_, PyAny>,
        budget_bytes: usize,
    ) -> PyResult<Self> {
        let layers = selected_layers(Some(layers))?.unwrap_or_default();
        let scene = py.detach(|| {
            crate::hierarchy::scene::SceneIndex::read_layers(
                std::fs::File::open(path)?,
                &layers,
                budget_bytes,
            )
        })?;
        Ok(Self { scene })
    }

    #[getter]
    fn dbu_nm(&self) -> f64 {
        self.scene.layout().dbu_meters * 1e9
    }

    #[getter]
    fn cell_names(&self) -> Vec<String> {
        self.scene
            .layout()
            .cells
            .iter()
            .map(|c| c.name.clone())
            .collect()
    }

    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature=(*, cell=None, window=None, layers=None, stack=None, tolerance_dbu=0.25, limit=100_000, output=None, lyp=None))]
    fn _viewer_3d_json(
        &self,
        py: Python<'_>,
        cell: Option<&str>,
        window: Option<(XY, XY)>,
        layers: Option<&Bound<'_, PyAny>>,
        stack: Option<&str>,
        tolerance_dbu: f64,
        limit: usize,
        output: Option<PathBuf>,
        lyp: Option<&[u8]>,
    ) -> PyResult<String> {
        use crate::hierarchy::scene::{LayerHeight, Viewer3dOptions};
        let layers = selected_layers(layers)?;
        let window = window
            .map(|(a, b)| crate::file_workflows::Window::new(point(a), point(b)))
            .transpose()?;
        py.detach(|| {
            let view = lyp
                .map(|data| self.scene.layer_view(Some(data)))
                .transpose()?;
            let stack = stack
                .map(serde_json::from_str::<Vec<LayerHeight>>)
                .transpose()
                .map_err(|err| LayoutError::new_err(format!("invalid 3D stack: {err}")))?;
            let viewer = self.scene.viewer_3d(
                cell,
                window,
                Viewer3dOptions {
                    layers: layers.as_ref(),
                    view: view.as_ref(),
                    stack: stack.as_deref(),
                    tolerance_dbu,
                    limit,
                },
            )?;
            let report = serde_json::to_string(&viewer.report)
                .map_err(|e| LayoutError::new_err(e.to_string()))?;
            if let Some(path) = output {
                viewer.save_new(path)?;
            }
            Ok(report)
        })
    }

    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature=(cell, window, *, layers=None, labels=true, transparent=false, tolerance_dbu=0.25, limit=100_000, output=None, lyp=None))]
    fn _svg_clip_json(
        &self,
        py: Python<'_>,
        cell: &str,
        window: (XY, XY),
        layers: Option<&Bound<'_, PyAny>>,
        labels: bool,
        transparent: bool,
        tolerance_dbu: f64,
        limit: usize,
        output: Option<PathBuf>,
        lyp: Option<&[u8]>,
    ) -> PyResult<String> {
        use crate::hierarchy::scene::SvgOptions;
        let layers = selected_layers(layers)?;
        let window = crate::file_workflows::Window::new(point(window.0), point(window.1))?;
        py.detach(|| {
            let view = lyp
                .map(|data| self.scene.layer_view(Some(data)))
                .transpose()?;
            let clip = self.scene.svg_clip(
                cell,
                window,
                SvgOptions {
                    layers: layers.as_ref(),
                    view: view.as_ref(),
                    labels,
                    transparent,
                    tolerance_dbu,
                    limit,
                },
            )?;
            let report = serde_json::to_string(&clip.report)
                .map_err(|e| LayoutError::new_err(e.to_string()))?;
            if let Some(path) = output {
                clip.save_new(path)?;
            }
            Ok(report)
        })
    }
}

#[pymethods]
impl PyLayout {
    #[pyo3(signature=(lyrdb, *, offset=0, limit=128))]
    fn _markers_json(
        &self,
        py: Python<'_>,
        lyrdb: &[u8],
        offset: usize,
        limit: usize,
    ) -> PyResult<String> {
        py.detach(|| {
            let report = self.inner.review_marker_bytes(lyrdb, offset, limit)?;
            serde_json::to_string(&report).map_err(|e| LayoutError::new_err(e.to_string()))
        })
    }

    #[pyo3(signature=(*, layers=None, output=None, lyp=None))]
    fn _layer_view_json(
        &self,
        py: Python<'_>,
        layers: Option<&Bound<'_, PyAny>>,
        output: Option<PathBuf>,
        lyp: Option<&[u8]>,
    ) -> PyResult<String> {
        use crate::layer_view::LayerView;
        let layers = selected_layers(layers)?;
        py.detach(|| {
            let mut view = match lyp {
                Some(data) => LayerView::from_lyp(&self.inner, data)?,
                None => LayerView::new(&self.inner)?,
            };
            if let Some(layers) = layers {
                view.set_visible(&layers)?;
            }
            let report =
                serde_json::to_string(&view).map_err(|e| LayoutError::new_err(e.to_string()))?;
            if let Some(path) = output {
                view.save_new(path)?;
            }
            Ok(report)
        })
    }

    fn _clip_windows_json(&self, windows: Vec<(XY, XY)>, keep_hierarchy: bool) -> PyResult<String> {
        let windows = clip_windows(windows)?;
        let reports =
            crate::file_workflows::clip_window_reports(&self.inner, &windows, keep_hierarchy);
        serde_json::to_string(&reports).map_err(|error| LayoutError::new_err(error.to_string()))
    }

    fn _check_outline_budget(&self, py: Python<'_>, cell: &str, limit: u64) -> PyResult<()> {
        py.detach(|| crate::file_workflows::check_outline_budget(&self.inner, cell, limit, 0.25))?;
        Ok(())
    }

    fn _select_json(
        &self,
        py: Python<'_>,
        cell: &str,
        filter: &str,
        limit: usize,
        max_results: usize,
    ) -> PyResult<String> {
        let filter =
            serde_json::from_str(filter).map_err(|e| PyValueError::new_err(e.to_string()))?;
        py.detach(|| {
            serde_json::to_string(&self.inner.select(cell, &filter, limit, max_results)?)
                .map_err(|e| LayoutError::new_err(e.to_string()))
        })
    }

    /// Write OASIS with maximum DEFLATE compression, preserving the stored model.
    fn write_compressed_oasis(&self, py: Python<'_>, path: PathBuf) -> PyResult<()> {
        py.detach(|| crate::write_compressed_oasis(&self.inner, path))?;
        Ok(())
    }

    fn snap_coordinates(&self, py: Python<'_>, grid_dbu: u32) -> PyResult<Self> {
        Ok(Self {
            inner: py.detach(|| self.inner.snap_coordinates(grid_dbu))?,
        })
    }
    fn _fold_cells(
        &self,
        py: Python<'_>,
    ) -> PyResult<(Self, std::collections::BTreeMap<String, String>)> {
        py.detach(|| {
            let (inner, aliases) = self.inner.fold_cells()?;
            Ok((Self { inner }, aliases))
        })
    }

    fn _maintenance(
        &self,
        py: Python<'_>,
        deduplicate: bool,
        simplify: bool,
        optimize: bool,
    ) -> PyResult<(Self, String)> {
        py.detach(|| {
            let (inner, report) = self.inner.maintenance(deduplicate, simplify, optimize)?;
            Ok((
                Self { inner },
                serde_json::to_string(&report).map_err(|e| LayoutError::new_err(e.to_string()))?,
            ))
        })
    }

    fn _audit_json(
        &self,
        py: Python<'_>,
        cell: &str,
        required_layers: Vec<Tag>,
        grid_dbu: Option<i64>,
        limit: usize,
        max_examples: usize,
    ) -> PyResult<String> {
        let layers: Vec<_> = required_layers.into_iter().map(layer).collect();
        py.detach(|| {
            let audit = self
                .inner
                .audit(cell, &layers, grid_dbu, limit, max_examples)?;
            serde_json::to_string(&audit).map_err(|error| LayoutError::new_err(error.to_string()))
        })
    }

    #[new]
    #[pyo3(signature=(name="LIBRARY", *, dbu_nm=None, dbu_meters=None))]
    fn new(name: &str, dbu_nm: Option<f64>, dbu_meters: Option<f64>) -> PyResult<Self> {
        let dbu_meters = match (dbu_nm, dbu_meters) {
            (Some(_), Some(_)) => {
                return Err(PyValueError::new_err("choose either dbu_nm or dbu_meters"));
            }
            (Some(nm), None) => nm / 1e9,
            (None, Some(meters)) => meters,
            (None, None) => 1e-9,
        };
        Ok(Self {
            inner: Layout::new(name, dbu_meters)?,
        })
    }

    /// Detect GDSII/OASIS by its header. A layer filter keeps all cells and references.
    #[staticmethod]
    #[pyo3(signature=(path, *, layers=None, top=None, oas_budget_bytes=crate::DEFAULT_OAS_BUDGET,allow_external_references=false))]
    fn read(
        py: Python<'_>,
        path: PathBuf,
        layers: Option<&Bound<'_, PyAny>>,
        top: Option<String>,
        oas_budget_bytes: usize,
        allow_external_references: bool,
    ) -> PyResult<Self> {
        let selection = selected_layers(layers)?;
        let inner = py.detach(move || -> crate::Result<Layout> {
            let mut layout = crate::ReadOptions {
                layers: selection.as_ref(),
                oas_budget_bytes,
            }
            .read_fragment(std::fs::File::open(path)?, allow_external_references)?;
            if let Some(top) = top {
                layout.retain_tree(&top)?;
            }
            Ok(layout)
        })?;
        Ok(Self { inner })
    }

    /// Read file windows as independent cells of filled material in root DBU.
    #[staticmethod]
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature=(path, top, windows, *, layers=None, oas_budget_bytes=crate::DEFAULT_OAS_BUDGET, placement_limit=crate::hierarchy::DEFAULT_EXPANSION_LIMIT, output_vertex_limit=4_000_000, tolerance_dbu=0.25, keep_hierarchy=false))]
    fn clip_file(
        py: Python<'_>,
        path: PathBuf,
        top: &str,
        windows: Vec<(XY, XY)>,
        layers: Option<&Bound<'_, PyAny>>,
        oas_budget_bytes: usize,
        placement_limit: usize,
        output_vertex_limit: usize,
        tolerance_dbu: f64,
        keep_hierarchy: bool,
    ) -> PyResult<Self> {
        use crate::file_workflows::{ClipOptions, clip_file};
        let windows = clip_windows(windows)?;
        let selection = selected_layers(layers)?;
        let options = ClipOptions {
            read: crate::ReadOptions {
                layers: selection.as_ref(),
                oas_budget_bytes,
            },
            placement_limit,
            output_vertex_limit,
            tolerance_dbu,
            keep_hierarchy,
        };
        let inner = py.detach(|| clip_file(path, top, &windows, options))?;
        Ok(Self { inner })
    }

    /// Decode immutable bytes, including data obtained from an in-memory stream.
    #[staticmethod]
    #[pyo3(signature=(data, *, layers=None, oas_budget_bytes=crate::DEFAULT_OAS_BUDGET,allow_external_references=false))]
    fn from_bytes(
        py: Python<'_>,
        data: &[u8],
        layers: Option<&Bound<'_, PyAny>>,
        oas_budget_bytes: usize,
        allow_external_references: bool,
    ) -> PyResult<Self> {
        let selection = selected_layers(layers)?;
        let inner = py.detach(|| {
            crate::ReadOptions {
                layers: selection.as_ref(),
                oas_budget_bytes,
            }
            .read_fragment(data, allow_external_references)
        })?;
        Ok(Self { inner })
    }

    /// Serialize to an in-memory GDSII or OASIS file.
    #[pyo3(signature=(format, *, regrid_factor=1))]
    fn to_bytes(&self, py: Python<'_>, format: &str, regrid_factor: u32) -> PyResult<Py<PyBytes>> {
        let format = format.parse()?;
        let mut bytes = Vec::new();
        py.detach(|| {
            crate::write_to(
                self.inner.with_regrid(regrid_factor)?.as_ref(),
                &mut bytes,
                format,
            )
        })?;
        Ok(PyBytes::new(py, &bytes).unbind())
    }

    /// Run the target codec without creating a file. Raises on the first unsupported feature.
    fn check_write(&self, py: Python<'_>, format: &str) -> PyResult<()> {
        let format = format.parse()?;
        py.detach(|| crate::check_write(&self.inner, format))?;
        Ok(())
    }

    /// Write using the output extension. The destination is replaced after successful encoding.
    #[pyo3(signature=(path, *, regrid_factor=1))]
    fn write(&self, py: Python<'_>, path: PathBuf, regrid_factor: u32) -> PyResult<()> {
        py.detach(|| crate::write(self.inner.with_regrid(regrid_factor)?.as_ref(), path))?;
        Ok(())
    }

    /// Report destination format constraints and metadata normalizations, with element locations.
    #[pyo3(signature=(format, *, regrid_factor=1))]
    fn diagnostics(
        &self,
        py: Python<'_>,
        format: &str,
        regrid_factor: u32,
    ) -> PyResult<Vec<Py<PyDict>>> {
        let format = format.parse()?;
        let rows = py.detach(|| -> crate::Result<_> {
            Ok(self
                .inner
                .with_regrid(regrid_factor)?
                .conversion_diagnostics(format))
        })?;
        crate::conversion::python_rows(py, rows)
    }

    /// True if at least one reference points at this definition.
    fn cell_is_referenced(&self, cell: &str) -> bool {
        self.inner.cell_is_referenced(cell)
    }

    /// Exact local coordinates before placement, with repetition and shared-definition flags.
    fn polygon_info(&self, py: Python<'_>, cell: &str, element: usize) -> PyResult<Py<PyDict>> {
        let info = py.detach(|| self.inner.polygon_info(cell, element))?;
        let d = PyDict::new(py);
        d.set_item("cell", info.cell)?;
        d.set_item("element", element)?;
        d.set_item("layer", info.layer)?;
        d.set_item("points", info.points)?;
        d.set_item("referenced", info.referenced)?;
        d.set_item("repeated", info.repeated)?;
        d.set_item("properties", info.properties)?;
        Ok(d.unbind())
    }

    /// Apply an add, replace or delete change dictionary to one definition.
    /// Pass original layer and expected local points for replace/delete.
    fn edit_polygon(&mut self, py: Python<'_>, change: &Bound<'_, PyDict>) -> PyResult<usize> {
        let json: String = py
            .import("json")?
            .call_method1("dumps", (change,))?
            .extract()?;
        let edit = serde_json::from_str(&json).map_err(|e| PyValueError::new_err(e.to_string()))?;
        Ok(py.detach(|| self.inner.edit_polygon(&edit))?)
    }

    /// Isolate one placed polygon using its full spatial.select path from a top.
    /// Pass local points as for edit_polygon. Replace/delete only. Returns the
    /// new cell, element, created_cells, split_groups and path (None on delete).
    fn edit_polygon_at(
        &mut self,
        py: Python<'_>,
        change: &Bound<'_, PyDict>,
        occurrence: &Bound<'_, PyAny>,
    ) -> PyResult<Py<PyDict>> {
        let json = py.import("json")?;
        let data: String = json
            .call_method1("dumps", ((change, occurrence),))?
            .extract()?;
        let (edit, path): (
            crate::polygon_edit::PolygonEdit,
            crate::polygon_edit::PolygonPath,
        ) = serde_json::from_str(&data).map_err(|e| PyValueError::new_err(e.to_string()))?;
        let result = py.detach(|| self.inner.edit_polygon_at(&edit, &path))?;
        let data =
            serde_json::to_string(&result).map_err(|e| LayoutError::new_err(e.to_string()))?;
        Ok(json
            .call_method1("loads", (data,))?
            .cast_into::<PyDict>()?
            .unbind())
    }

    /// Change one stored label in place for all instances. Require the current string.
    fn replace_label(
        &mut self,
        cell: &str,
        element: usize,
        expected: &str,
        text: &str,
    ) -> PyResult<()> {
        Ok(self.inner.replace_label(cell, element, expected, text)?)
    }

    /// Expand unsupported repetitions in a copy for GDSII. Check diagnostics on the returned layout.
    #[pyo3(signature=(*, limit=100_000))]
    fn expand_for_gds(&self, py: Python<'_>, limit: u64) -> PyResult<(Self, Py<PyDict>)> {
        let (inner, stats) = py.detach(|| self.inner.expand_for_gds(limit))?;
        let d = PyDict::new(py);
        d.set_item("shape_groups", stats.shape_groups)?;
        d.set_item("text_groups", stats.text_groups)?;
        d.set_item("reference_groups", stats.reference_groups)?;
        d.set_item("preserved_arrays", stats.preserved_arrays)?;
        d.set_item("emitted_records", stats.emitted_records)?;
        Ok((Self { inner }, d.unbind()))
    }

    /// Make an independent copy without GDSII text styling. Return the copy
    /// and counts with up to 32 original styles. Text anchor positions survive.
    fn oas_text_anchors(&self, py: Python<'_>) -> PyResult<(Self, Py<PyDict>)> {
        let (inner, report) = py.detach(|| -> crate::Result<_> {
            let mut layout = self.inner.clone();
            let changes = layout.project_oas_text_anchors()?;
            Ok((layout, changes))
        })?;
        let data =
            serde_json::to_string(&report).map_err(|e| LayoutError::new_err(e.to_string()))?;
        let dict = py
            .import("json")?
            .call_method1("loads", (data,))?
            .cast_into::<PyDict>()?;
        Ok((Self { inner }, dict.unbind()))
    }

    /// Return an independent layout with exactly refined integer database units.
    fn regrid(&self, py: Python<'_>, factor: u32) -> PyResult<Self> {
        Ok(Self {
            inner: py.detach(|| self.inner.regrid_exact(factor))?,
        })
    }

    /// Copy unchanged coordinates to a deliberately different physical DBU.
    fn reinterpret_dbu(&self, py: Python<'_>, dbu_meters: f64) -> PyResult<Self> {
        Ok(Self {
            inner: py.detach(|| self.inner.reinterpret_dbu(dbu_meters))?,
        })
    }

    /// Copy all coordinates to a new physical DBU; nearest ties round away from zero.
    #[pyo3(signature=(dbu_meters,*,rounding="exact"))]
    fn resample(&self, py: Python<'_>, dbu_meters: f64, rounding: &str) -> PyResult<Self> {
        let rounding = match rounding {
            "exact" => crate::GridRounding::Exact,
            "nearest" => crate::GridRounding::Nearest,
            _ => return Err(LayoutError::new_err("rounding must be exact or nearest")),
        };
        Ok(Self {
            inner: py.detach(|| self.inner.resample(dbu_meters, rounding))?,
        })
    }

    /// Return an independent copy of the root cell and every referenced cell.
    fn extract(&self, py: Python<'_>, top: &str) -> PyResult<Self> {
        Ok(Self {
            inner: py.detach(|| self.inner.subtree(top))?,
        })
    }

    #[getter]
    fn external_references(&self) -> Vec<&str> {
        self.inner.external_references().into_iter().collect()
    }
    #[getter]
    fn name(&self) -> &str {
        &self.inner.name
    }
    #[getter]
    fn dbu_meters(&self) -> f64 {
        self.inner.dbu_meters
    }

    #[getter]
    fn dbu_nm(&self) -> f64 {
        self.inner.dbu_meters * 1e9
    }
    #[getter]
    fn cell_names(&self) -> Vec<&str> {
        self.inner.cells.iter().map(|c| c.name.as_str()).collect()
    }
    #[getter]
    fn top_cells(&self) -> Vec<String> {
        self.inner.summary().top_cells
    }
    #[getter]
    fn layers(&self) -> Vec<Tag> {
        self.inner
            .summary()
            .layers
            .into_iter()
            .map(|l| (l.number, l.datatype))
            .collect()
    }

    /// List a cell's own layers, or include referenced cells without flattening arrays.
    #[pyo3(signature=(cell, *, recursive=true))]
    fn layers_in(&self, py: Python<'_>, cell: &str, recursive: bool) -> PyResult<Vec<Tag>> {
        Ok(py
            .detach(|| self.inner.layers_in(cell, recursive))?
            .into_iter()
            .map(|l| (l.number, l.datatype))
            .collect())
    }

    /// Replace properties on the file, cell, cell-name table entry, or indexed element.
    #[pyo3(signature=(properties, *, cell=None, element=None, cell_name=false))]
    fn set_properties(
        &mut self,
        py: Python<'_>,
        properties: metadata::PyProperties,
        cell: Option<&str>,
        element: Option<usize>,
        cell_name: bool,
    ) -> PyResult<()> {
        let replacement = metadata::decode(py, properties)?;
        match (cell, element, cell_name) {
            (None, None, false) => self.inner.properties = replacement,
            (Some(name), None, table) => {
                let c = self.cell_mut(name)?;
                if table {
                    c.name_properties = replacement;
                } else {
                    c.properties = replacement;
                }
            }
            (Some(name), Some(i), false) => {
                self.element_mut(name, i)?.set_properties(replacement);
            }
            _ => {
                return Err(LayoutError::new_err(
                    "specify a cell for element or cell-name properties",
                ));
            }
        }
        Ok(())
    }

    #[pyo3(signature=(*, cell=None, element=None, cell_name=false))]
    fn get_properties(
        &self,
        py: Python<'_>,
        cell: Option<&str>,
        element: Option<usize>,
        cell_name: bool,
    ) -> PyResult<Py<PyAny>> {
        let p = match (cell, element, cell_name) {
            (None, None, false) => &self.inner.properties[..],
            (Some(name), None, table) => {
                let c = self.lookup(name)?;
                if table {
                    &c.name_properties
                } else {
                    &c.properties
                }
            }
            (Some(name), Some(i), false) => self
                .lookup(name)?
                .elements
                .get(i)
                .ok_or_else(|| LayoutError::new_err("element index out of range"))?
                .properties(),
            _ => {
                return Err(LayoutError::new_err(
                    "specify a cell for element or cell-name properties",
                ));
            }
        };
        metadata::property_objects(py, p)
    }

    /// Replace or remove an array. Offsets exclude the implicit first occurrence.
    #[pyo3(signature=(cell,element,offsets=None,*,columns=1,rows=1,column_step=(0,0),row_step=(0,0)))]
    #[allow(clippy::too_many_arguments)]
    fn set_repetition(
        &mut self,
        cell: &str,
        element: usize,
        offsets: Option<Vec<XY>>,
        columns: u32,
        rows: u32,
        column_step: XY,
        row_step: XY,
    ) -> PyResult<()> {
        let regular = columns != 1 || rows != 1 || column_step != (0, 0) || row_step != (0, 0);
        if regular && offsets.is_some() {
            return Err(LayoutError::new_err(
                "choose regular steps or explicit offsets",
            ));
        }
        let repetition = if let Some(offsets) = offsets {
            Some(Repetition::Offsets(
                offsets.into_iter().map(point).collect(),
            ))
        } else if regular {
            Some(Repetition::Regular(Array {
                columns,
                rows,
                column_step: point(column_step),
                row_step: point(row_step),
            }))
        } else {
            None
        };
        self.element_mut(cell, element)?
            .set_repetition(repetition)?;
        Ok(())
    }

    #[getter]
    fn layer_names<'py>(&self, py: Python<'py>) -> PyResult<Vec<Bound<'py, PyDict>>> {
        self.inner
            .layer_names
            .iter()
            .map(|l| metadata::layer_dict(py, l))
            .collect()
    }
    #[pyo3(signature=(name,layers,datatypes,*,text=false,properties=None))]
    fn add_layer_name(
        &mut self,
        py: Python<'_>,
        name: String,
        layers: metadata::Bounds,
        datatypes: metadata::Bounds,
        text: bool,
        properties: Option<metadata::PyProperties>,
    ) -> PyResult<()> {
        let props = metadata::decode(py, properties.unwrap_or_default())?;
        self.inner
            .layer_names
            .push(metadata::layer_name(name, text, layers, datatypes, props)?);
        Ok(())
    }

    /// Snapshot table owners with their kind, value, properties and any explicit reference.
    #[getter]
    fn table_properties<'py>(&self, py: Python<'py>) -> PyResult<Vec<Bound<'py, PyDict>>> {
        self.inner
            .table_properties
            .iter()
            .map(|t| metadata::table_dict(py, t))
            .collect()
    }
    /// Set metadata on one OASIS name-table entry. Explicit empty entries define aliases.
    #[pyo3(signature = (kind, value, properties, *, reference=None))]
    fn set_table_properties(
        &mut self,
        py: Python<'_>,
        kind: &str,
        value: &Bound<'_, PyAny>,
        properties: metadata::PyProperties,
        reference: Option<u64>,
    ) -> PyResult<()> {
        let entry = metadata::table_entry(kind, value)?;
        let properties = metadata::decode(py, properties)?;
        if let crate::TableEntry::CellName(name) = &entry
            && self.inner.cells.iter().any(|cell| &cell.name == name)
        {
            return Err(LayoutError::new_err(format!(
                "cell {name:?} is defined; set its name properties with set_properties(..., cell={name:?}, cell_name=True)"
            )));
        }
        let table = &mut self.inner.table_properties;
        if let Some(id) = reference
            && table.iter().any(|item| {
                item.reference == Some(id)
                    && std::mem::discriminant(&item.entry) == std::mem::discriminant(&entry)
                    && item.entry != entry
            })
        {
            return Err(LayoutError::new_err(format!(
                "{kind} table reference {id} already identifies a different value"
            )));
        }
        let present = table
            .iter()
            .position(|item| item.entry == entry && item.reference == reference);
        if reference.is_none() && properties.is_empty() {
            if let Some(i) = present {
                table.remove(i);
            }
        } else if let Some(i) = present {
            table[i].properties = properties;
        } else {
            table.push(crate::TableProperties {
                entry,
                reference,
                properties,
            });
        }
        Ok(())
    }

    /// Return the properties for this exact table binding, or an empty list if absent.
    #[pyo3(signature = (kind, value, *, reference=None))]
    fn lookup_table_properties(
        &self,
        py: Python<'_>,
        kind: &str,
        value: &Bound<'_, PyAny>,
        reference: Option<u64>,
    ) -> PyResult<Py<PyAny>> {
        let entry = metadata::table_entry(kind, value)?;
        let props = self
            .inner
            .table_properties
            .iter()
            .find(|item| item.entry == entry && item.reference == reference)
            .map_or(&[][..], |item| item.properties.as_slice());
        metadata::property_objects(py, props)
    }

    /// Remove a table entry. Any remaining uses of its explicit reference must be updated.
    #[pyo3(signature = (kind, value, *, reference=None))]
    fn remove_table_properties(
        &mut self,
        kind: &str,
        value: &Bound<'_, PyAny>,
        reference: Option<u64>,
    ) -> PyResult<()> {
        let entry = metadata::table_entry(kind, value)?;
        self.inner
            .table_properties
            .retain(|item| item.entry != entry || item.reference != reference);
        Ok(())
    }

    /// Create a cell definition and return a handle owned by this layout.
    fn add_cell(mut slf: PyRefMut<'_, Self>, name: &str) -> PyResult<Py<PyAny>> {
        slf.inner.add_cell(name)?;
        let py = slf.py();
        Ok(py
            .import("layouttk.cell")?
            .getattr("Cell")?
            .call1((slf, name))?
            .unbind())
    }
    /// Iterate named cell handles in definition order.
    fn __iter__(slf: PyRef<'_, Self>) -> PyResult<Py<PyAny>> {
        let py = slf.py();
        Ok(py
            .import("layouttk.cell")?
            .getattr("_iter_cells")?
            .call1((slf,))?
            .unbind())
    }
    /// Access an existing definition by name without copying its geometry.
    fn cell(slf: PyRef<'_, Self>, name: &str) -> PyResult<Py<PyAny>> {
        slf.lookup(name)?;
        let py = slf.py();
        Ok(py
            .import("layouttk.cell")?
            .getattr("Cell")?
            .call1((slf, name))?
            .unbind())
    }
    fn add_circle(&mut self, cell: &str, layer: Tag, center: XY, radius: u64) -> PyResult<()> {
        self.inner.add_element(
            cell,
            Element::Circle {
                layer: self::layer(layer),
                center: point(center),
                radius,
            },
        )?;
        Ok(())
    }

    fn add_polygon(&mut self, cell: &str, layer: Tag, points: Vec<XY>) -> PyResult<()> {
        self.inner.add_element(
            cell,
            Element::Polygon {
                layer: self::layer(layer),
                points: points.into_iter().map(point).collect(),
            },
        )?;
        Ok(())
    }
    #[pyo3(signature=(cell,layer,points,width,*,ends=None,absolute_width=false))]
    fn add_path(
        &mut self,
        cell: &str,
        layer: Tag,
        points: Vec<XY>,
        width: i64,
        ends: Option<&Bound<'_, PyAny>>,
        absolute_width: bool,
    ) -> PyResult<()> {
        let ends = match ends {
            None => PathEnds::Flush,
            Some(value) => {
                if let Ok(s) = value.extract::<String>() {
                    match s.as_str() {
                        "flush" => PathEnds::Flush,
                        "round" => PathEnds::Round,
                        "half_width" => PathEnds::HalfWidth,
                        _ => {
                            return Err(LayoutError::new_err(
                                "ends must be flush, round, half_width, or a pair of integer extensions",
                            ));
                        }
                    }
                } else {
                    let (begin, end) = value.extract()?;
                    PathEnds::Explicit { begin, end }
                }
            }
        };
        let points = points.into_iter().map(point).collect();
        let layer = self::layer(layer);
        let path = if ends == PathEnds::Flush && !absolute_width {
            Element::Path {
                layer,
                points,
                width,
            }
        } else {
            Element::ExtendedPath {
                layer,
                points,
                width,
                absolute_width,
                ends,
            }
        };
        self.inner.add_element(cell, path)?;
        Ok(())
    }
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature=(cell,layer,origin,text,*,presentation=0,angle_deg=0.0,magnification=1.0,reflect_x=false,path_type=None,width=None,text_reference=None))]
    fn add_text(
        &mut self,
        cell: &str,
        layer: Tag,
        origin: XY,
        text: String,
        presentation: u16,
        angle_deg: f64,
        magnification: f64,
        reflect_x: bool,
        path_type: Option<u16>,
        width: Option<i64>,
        text_reference: Option<u64>,
    ) -> PyResult<()> {
        let transform = Transform {
            angle_deg,
            magnification,
            reflect_x,
        };
        let style = (path_type.is_some()
            || width.is_some()
            || presentation != 0
            || transform != Transform::default())
        .then_some(crate::TextStyle {
            presentation,
            path_type,
            width,
            transform,
        });
        self.inner.add_element(
            cell,
            Element::Text {
                layer: self::layer(layer),
                origin: point(origin),
                text,
                text_reference,
                style,
            },
        )?;
        Ok(())
    }

    /// Place a cell or an array. Origins and step vectors are integer DBU in parent coordinates.
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature=(cell,target,origin=(0,0),*,angle_deg=0.0,magnification=1.0,reflect_x=false,columns=1,rows=1,column_step=(0,0),row_step=(0,0)))]
    fn add_reference(
        &mut self,
        cell: &str,
        target: String,
        origin: XY,
        angle_deg: f64,
        magnification: f64,
        reflect_x: bool,
        columns: u32,
        rows: u32,
        column_step: XY,
        row_step: XY,
    ) -> PyResult<()> {
        let array = (columns != 1 || rows != 1).then(|| {
            Repetition::Regular(Array {
                columns,
                rows,
                column_step: point(column_step),
                row_step: point(row_step),
            })
        });
        self.inner.add_element(
            cell,
            Element::Reference {
                cell: target,
                origin: point(origin),
                transform: Transform {
                    angle_deg,
                    magnification,
                    reflect_x,
                },
                array,
            },
        )?;
        Ok(())
    }

    /// Append the validated axis-aligned references from a Python placement template.
    fn _add_reference_arrays(&mut self, cell: &str, arrays: Vec<ReferenceArray>) -> PyResult<()> {
        self.lookup(cell)?;
        let mut checked = BTreeSet::new();
        let mut elements = Vec::with_capacity(arrays.len());
        for (target, origin, (columns, rows), (px, py)) in arrays {
            if checked.insert(target.clone()) {
                let dependencies = self.inner.dependencies(&target, true)?;
                if target == cell || dependencies.iter().any(|name| name == cell) {
                    return Err(Error::invalid(format!(
                        "placing {target:?} in {cell:?} creates a reference cycle"
                    ))
                    .into());
                }
            }
            if columns == 0 || rows == 0 {
                return Err(Error::invalid("template reference counts must be positive").into());
            }
            for (base, step, count) in [(origin.0, px, columns), (origin.1, py, rows)] {
                let last = i128::from(base) + i128::from(step) * i128::from(count - 1);
                i64::try_from(last)
                    .map_err(|_| Error::invalid("template reference exceeds signed 64-bit DBU"))?;
            }
            let array = (columns != 1 || rows != 1).then(|| {
                Repetition::Regular(Array {
                    columns,
                    rows,
                    column_step: point((px, 0)),
                    row_step: point((0, py)),
                })
            });
            let element = Element::Reference {
                cell: target,
                origin: point(origin),
                transform: Transform::default(),
                array,
            };
            element.validate()?;
            elements.push(element);
        }
        self.cell_mut(cell)?.elements.extend(elements);
        Ok(())
    }

    /// Return a snapshot of the cell's stored elements without expanding references.
    fn elements<'py>(&self, py: Python<'py>, cell: &str) -> PyResult<Vec<Bound<'py, PyDict>>> {
        let c = self
            .inner
            .cells
            .iter()
            .find(|c| c.name == cell)
            .ok_or_else(|| LayoutError::new_err(format!("unknown cell {cell:?}")))?;
        c.elements.iter().map(|e| element_dict(py, e)).collect()
    }
}

impl PyLayout {
    fn lookup(&self, name: &str) -> PyResult<&crate::Cell> {
        self.inner
            .cells
            .iter()
            .find(|c| c.name == name)
            .ok_or_else(|| LayoutError::new_err(format!("unknown cell {name:?}")))
    }
    fn cell_mut(&mut self, name: &str) -> PyResult<&mut crate::Cell> {
        self.inner
            .cells
            .iter_mut()
            .find(|c| c.name == name)
            .ok_or_else(|| LayoutError::new_err(format!("unknown cell {name:?}")))
    }
    fn element_mut(&mut self, name: &str, i: usize) -> PyResult<&mut Element> {
        self.cell_mut(name)?
            .elements
            .get_mut(i)
            .ok_or_else(|| LayoutError::new_err(format!("cell {name:?}, element {i} out of range")))
    }
}
fn array_dict(py: Python<'_>, repetition: &Repetition) -> PyResult<Py<PyDict>> {
    let values = PyDict::new(py);
    let array = match repetition {
        Repetition::Regular(array) => array,
        Repetition::Offsets(points) => {
            values.set_item(
                "offsets",
                points.iter().copied().map(coords).collect::<Vec<_>>(),
            )?;
            return Ok(values.unbind());
        }
    };
    values.set_item("columns", array.columns)?;
    values.set_item("rows", array.rows)?;
    values.set_item("column_step", coords(array.column_step))?;
    values.set_item("row_step", coords(array.row_step))?;
    Ok(values.unbind())
}

fn element_dict<'py>(py: Python<'py>, element: &Element) -> PyResult<Bound<'py, PyDict>> {
    if let Element::Attributed {
        element,
        properties,
    } = element
    {
        let d = element_dict(py, element)?;
        d.set_item("properties", metadata::property_objects(py, properties)?)?;
        return Ok(d);
    }
    let d = PyDict::new(py);
    if let Some(layer) = element.layer() {
        d.set_item("layer", (layer.number, layer.datatype))?;
    }
    match element {
        Element::Attributed { .. } => unreachable!(),
        Element::ExtendedPath {
            points,
            width,
            absolute_width,
            ends,
            ..
        } => {
            d.set_item("kind", "path")?;
            d.set_item(
                "points",
                points.iter().copied().map(coords).collect::<Vec<_>>(),
            )?;
            d.set_item("width", width)?;
            d.set_item("absolute_width", absolute_width)?;
            match ends {
                PathEnds::Flush => d.set_item("ends", "flush")?,
                PathEnds::Round => d.set_item("ends", "round")?,
                PathEnds::HalfWidth => d.set_item("ends", "half_width")?,
                PathEnds::Explicit { begin, end } => d.set_item("ends", (begin, end))?,
            }
        }
        Element::Circle { center, radius, .. } => {
            d.set_item("kind", "circle")?;
            d.set_item("center", coords(*center))?;
            d.set_item("radius", radius)?;
        }
        Element::Repeated { element, array } => {
            d.set_item("kind", "repeated")?;
            d.set_item("element", element_dict(py, element)?)?;
            d.set_item("array", array_dict(py, array)?)?;
        }
        Element::Polygon { points, .. } | Element::Path { points, .. } => {
            if let Element::Path { width, .. } = element {
                d.set_item("kind", "path")?;
                d.set_item("width", width)?;
            } else {
                d.set_item("kind", "polygon")?;
            }
            d.set_item(
                "points",
                points.iter().copied().map(coords).collect::<Vec<_>>(),
            )?;
        }
        Element::Text {
            origin,
            text,
            text_reference,
            style,
            ..
        } => {
            d.set_item("kind", "text")?;
            d.set_item("origin", coords(*origin))?;
            d.set_item("text", text)?;
            if let Some(reference) = text_reference {
                d.set_item("text_reference", reference)?;
            }
            if let Some(style) = style {
                let values = PyDict::new(py);
                values.set_item("presentation", style.presentation)?;
                if let Some(t) = style.path_type {
                    values.set_item("path_type", t)?;
                }
                if let Some(w) = style.width {
                    values.set_item("width", w)?;
                }
                values.set_item("angle_deg", style.transform.angle_deg)?;
                values.set_item("magnification", style.transform.magnification)?;
                values.set_item("reflect_x", style.transform.reflect_x)?;
                d.set_item("style", values)?;
            }
        }
        Element::Reference {
            cell,
            origin,
            transform,
            array,
        } => {
            d.set_item("kind", "reference")?;
            d.set_item("target", cell)?;
            d.set_item("origin", coords(*origin))?;
            d.set_item("angle_deg", transform.angle_deg)?;
            d.set_item("magnification", transform.magnification)?;
            d.set_item("reflect_x", transform.reflect_x)?;
            if let Some(a) = array {
                d.set_item("array", array_dict(py, a)?)?;
            } else {
                d.set_item("array", py.None())?;
            }
        }
    }
    Ok(d)
}

#[pyfunction]
fn _scan_layers_json(py: Python<'_>, path: PathBuf, budget_bytes: usize) -> PyResult<String> {
    py.detach(|| {
        let scan =
            crate::layer_scan::LayerScan::read_from(std::fs::File::open(path)?, budget_bytes)?;
        serde_json::to_string(&scan).map_err(|e| LayoutError::new_err(e.to_string()))
    })
}

#[pyfunction]
#[pyo3(signature=(path, oas_budget_bytes, top=None, layers=None))]
fn _inventory_summary_json(
    py: Python<'_>,
    path: PathBuf,
    oas_budget_bytes: usize,
    top: Option<&str>,
    layers: Option<&Bound<'_, PyAny>>,
) -> PyResult<String> {
    let layers = selected_layers(layers)?;
    py.detach(|| {
        let inventory = crate::file_workflows::inventory(
            crate::ReadOptions {
                oas_budget_bytes,
                layers: layers.as_ref(),
            },
            path,
            top,
        )?;
        serde_json::to_string(&inventory.summary())
            .map_err(|error| LayoutError::new_err(error.to_string()))
    })
}

/// Flow has already encoded, read back and hashed this file in its private
/// staging directory. Its owner retains responsibility for cleanup on failure.
#[pyfunction]
fn _publish_new(py: Python<'_>, staged: PathBuf, target: PathBuf) -> PyResult<()> {
    py.detach(|| {
        let mut file = tempfile::TempPath::try_from_path(staged)?;
        file.disable_cleanup(true);
        file.persist_noclobber(target).map_err(|e| e.error)?;
        Ok(())
    })
}

fn generation_request(spec: &str, prompt: bool) -> crate::Result<crate::generation::Request> {
    if prompt {
        crate::generation::Request::from_prompt(spec)
    } else {
        crate::generation::Request::from_json(spec.as_bytes())
    }
}

#[pyfunction]
fn _validate_generation(spec: &str, prompt: bool, has_image: bool) -> PyResult<()> {
    Ok(generation_request(spec, prompt)?.validate(has_image)?)
}

#[pyfunction]
#[pyo3(signature=(spec, prompt, image, limits, output, input_sha256))]
fn _generate_oasis(
    py: Python<'_>,
    spec: &str,
    prompt: bool,
    image: Option<&[u8]>,
    limits: (usize, usize),
    output: Option<PathBuf>,
    input_sha256: Option<&str>,
) -> PyResult<(PyLayout, String)> {
    py.detach(|| {
        let result = generation_request(spec, prompt)?.generate(image, limits.0, limits.1)?;
        if let Some(expected) = input_sha256 {
            result.check_input(expected)?;
        }
        let report = serde_json::to_string(result.report())
            .map_err(|err| LayoutError::new_err(err.to_string()))?;
        if let Some(path) = output {
            result.save_new(path)?;
        }
        Ok((
            PyLayout {
                inner: result.into_layout(),
            },
            report,
        ))
    })
}

#[pyfunction]
fn _skill_archive(py: Python<'_>) -> Bound<'_, PyBytes> {
    PyBytes::new(py, crate::skill::archive())
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<PyLayout>()?;
    m.add_class::<PyClipIndex>()?;
    m.add_class::<PySvgClipIndex>()?;
    m.add_function(wrap_pyfunction!(_scan_layers_json, m)?)?;
    m.add_function(wrap_pyfunction!(_skill_archive, m)?)?;
    m.add_function(wrap_pyfunction!(_validate_generation, m)?)?;
    m.add_function(wrap_pyfunction!(_generate_oasis, m)?)?;
    m.add_function(wrap_pyfunction!(_publish_new, m)?)?;
    m.add_function(wrap_pyfunction!(_inventory_summary_json, m)?)?;
    m.add_function(wrap_pyfunction!(metadata::_verify_json, m)?)?;
    crate::python_geometry::register(m)?;
    crate::python_arrays::register(m)?;
    crate::python_paths::register(m)?;
    crate::python_gds_tools::register(m)?;
    hierarchy_bindings::register(m)?;
    m.add("LayoutError", m.py().get_type::<LayoutError>())?;
    m.add(
        "UnsupportedFeatureError",
        m.py().get_type::<UnsupportedFeatureError>(),
    )?;
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    m.add("_GENERATION_LIMITS", crate::generation::limits())?;
    Ok(())
}
