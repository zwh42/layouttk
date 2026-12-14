"""Construct and process hierarchical layouts on their integer database grid."""

from . import hierarchy
from ._native import (
    ClipIndex,
    Layout,
    LayoutError,
    UnsupportedFeatureError,
    __version__,
    boolean,
    ellipse,
    elliptic_sector,
    mirror_points,
    scale_points,
    fillet,
    fracture,
    inside,
    offset,
    rectangle,
    regular_polygon,
    slice,
    transform_points,
)
from .arrays import PolygonBatch
from .cell import Cell
from .gds_tools import (
    cell_bytes, element_bytes,
    GdsWriter,
    gdsii_hash,
    get_binary_cells,
    get_gds_units,
    set_gdsii_timestamp,
)
from .metadata import Layer, LayerSet, Property, PropertyValue, TableRef, ValueType
from .paths import Curve, FlexPath, L1Path, Path, PathBuilder, PolyPath, RobustPath
from .polygons import Polygon, PolygonSet
from .region import Region
from .text import add_polygon_text, polygon_text
from .viewer import svg_fragment, to_svg, write_svg, write_viewer

from . import analysis, handoff, patterns, photonics, raster, shapes, templates

__all__ = [
    "analysis",
    "Cell",
    "ClipIndex",
    "Curve",
    "FlexPath",
    "GdsWriter",
    "L1Path",
    "Layer",
    "LayerSet",
    "Layout",
    "LayoutError",
    "Path",
    "PathBuilder",
    "PolyPath",
    "PolygonBatch",
    "Polygon",
    "PolygonSet",
    "cell_bytes",
    "element_bytes",
    "svg_fragment",
    "Property",
    "PropertyValue",
    "Region",
    "RobustPath",
    "UnsupportedFeatureError",
    "ValueType",
    "TableRef",
    "__version__",
    "add_polygon_text",
    "boolean",
    "ellipse",
    "elliptic_sector",
    "mirror_points",
    "scale_points",
    "fillet",
    "fracture",
    "gdsii_hash",
    "get_binary_cells",
    "get_gds_units",
    "handoff",
    "hierarchy",
    "inside",
    "offset",
    "patterns",
    "photonics",
    "polygon_text",
    "rectangle",
    "raster",
    "regular_polygon",
    "set_gdsii_timestamp",
    "shapes",
    "slice",
    "templates",
    "to_svg",
    "transform_points",
    "write_svg",
    "write_viewer",
]
