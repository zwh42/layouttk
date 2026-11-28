//! User guides for Python, Rust, and the command-line tools.
//!
//! Start with [your first mask](getting_started/) and continue with
//! [Python workflows](python_workflows/) for executable examples or
//! [polygon drafting](polygon_drafts/) for coordinate and rounding conventions.
//! Look up file, cell, geometry and array operations in the [Python API reference](python_api/).
//! The [upstream study and roadmap](upstream_research_and_roadmap/) and
//! [community requirements](community_needs/) explain the design decisions and
//! their acceptance criteria.

#[doc = include_str!("../docs/en/benchmarks.md")]
pub mod benchmarks {}
#[doc = include_str!("../docs/en/ci.md")]
pub mod ci {}
#[doc = include_str!("../docs/en/community-needs.md")]
pub mod community_needs {}
#[doc = include_str!("../docs/en/gdspy-coverage.md")]
pub mod gdspy_coverage {}
#[doc = include_str!("../docs/en/getting-started.md")]
pub mod getting_started {}
#[doc = include_str!("../docs/en/polygon-drafts.md")]
pub mod polygon_drafts {}
#[doc = include_str!("../docs/en/python-api.md")]
pub mod python_api {}
#[doc = include_str!("../docs/en/python-workflows.md")]
pub mod python_workflows {}
#[doc = include_str!("../docs/en/releasing.md")]
pub mod releasing {}
#[doc = include_str!("../docs/en/upstream-research-and-roadmap.md")]
pub mod upstream_research_and_roadmap {}
