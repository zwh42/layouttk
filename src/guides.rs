//! Guides for working with GDSII and OASIS in Python, Rust, and the terminal.
//!
//! ## Getting started
//!
//! - [Create your first layout](getting_started/) in Python and check it in KLayout.
//! - [Use the CLI](command_line/) to create layouts from JSON, extract layers, and check conversions.
//!
//! ## User guide
//!
//! - [Agent setup](agents/) covers the Skill, MCP client setup, permissions and offline use.
//! - [Review, edit and exchange layouts](layout_exchange/) follows a splitter and an inverter through the GUI, scripts and KLayout.
//! - [3D viewer](viewer_3d/) explains offline models, cross sections and optional layer heights in nanometres.
//! - [Industry workflows](industry_workflows/) compares viewer, editor and signoff tasks with practitioner feedback.
//! - [Engineering workflows](engineering/) covers measurement, rules, indexed tiles, repair, routing and agent jobs.
//! - [Public layouts and agent workflows](public_layouts/) covers standard-cell generation, rasterization, and pattern boxes.
//! - [Python workflows](python_workflows/) cover hierarchy, paths, geometry, and NumPy/PyTorch exchange.
//! - [Polygon drafting](polygon_drafts/) explains snapping and grid choices.
//! - [Binary images and layout windows](raster_images/) covers NumPy masks, OASIS, and PNG output.
//! - [Exchange files with gdspy, gdstk and KLayout](interoperability/) maps units and checks placed geometry.
//! - [Silicon photonics layout and handoff](silicon_photonics/) covers port metadata, curves, and simulation windows.
//! - [Migrate from gdspy](gdspy_coverage/) maps drawing, I/O, and inspection workflows.
//!
//! ## Reference and development
//!
//! - [Python API by task](python_api/) and [Rust API](../) give operation details.
//! - [Benchmarks](benchmarks/), the [upstream study](upstream_research_and_roadmap/),
//!   and [community requirements](community_needs/) describe performance and coverage.
//! - [Wheel verification](ci/) and the [release guide](releasing/) explain publication.

#[doc = include_str!("../docs/en/agents.md")]
pub mod agents {}
#[doc = include_str!("../docs/en/benchmarks.md")]
pub mod benchmarks {}
#[doc = include_str!("../docs/en/ci.md")]
pub mod ci {}
#[doc = include_str!("../docs/en/command-line.md")]
pub mod command_line {}
#[doc = include_str!("../docs/en/community-needs.md")]
pub mod community_needs {}
#[doc = include_str!("../docs/en/engineering.md")]
pub mod engineering {}
#[doc = include_str!("../docs/en/gdspy-coverage.md")]
pub mod gdspy_coverage {}
#[doc = include_str!("../docs/en/getting-started.md")]
pub mod getting_started {}
#[doc = include_str!("../docs/en/interoperability.md")]
pub mod interoperability {}
#[doc = include_str!("../docs/en/industry-workflows.md")]
pub mod industry_workflows {}
#[doc = include_str!("../docs/en/layout-exchange.md")]
pub mod layout_exchange {}
#[doc = include_str!("../docs/en/polygon-drafts.md")]
pub mod polygon_drafts {}
#[doc = include_str!("../docs/en/public-layouts.md")]
pub mod public_layouts {}
#[doc = include_str!("../docs/en/python-api.md")]
pub mod python_api {}
#[doc = include_str!("../docs/en/python-workflows.md")]
pub mod python_workflows {}
#[doc = include_str!("../docs/en/raster-images.md")]
pub mod raster_images {}
#[doc = include_str!("../docs/en/releasing.md")]
pub mod releasing {}
#[doc = include_str!("../docs/en/upstream-research-and-roadmap.md")]
pub mod upstream_research_and_roadmap {}

#[doc = include_str!("../docs/en/silicon-photonics.md")]
pub mod silicon_photonics {}

#[cfg_attr(feature = "viewer", doc = include_str!("../docs/en/viewer-3d.md"))]
#[cfg_attr(
    not(feature = "viewer"),
    doc = "Enable the `viewer` feature for [offline 3D review](https://layouttk.readthedocs.io/en/latest/viewer-3d.html)."
)]
pub mod viewer_3d {}
