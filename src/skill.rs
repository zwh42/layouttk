//! The same offline Agent Skill ships with the CLI and Python extension.

/// Version-matched examples, instructions and notices in a ZIP with one
/// top-level `layouttk/` directory. The embedding is immutable.
pub fn archive() -> &'static [u8] {
    include_bytes!("../docs/downloads/layouttk-agent-examples.zip")
}

/// Write a new `.zip` file without replacing an existing destination.
pub fn save_new(path: impl AsRef<std::path::Path>) -> crate::Result<()> {
    crate::layer_view::save_new(path.as_ref(), "zip", archive())
}
