# Native desktop inspection and editing

The 0.6.0 desktop downloads are read-only. For editing, build the native client and its private engine together from the `codex/desktop-editing` branch.

[Build and usage](../docs/en/desktop.rst) · [中文指南](../docs/zh-CN/desktop.rst) · [Local protocol](engine/README.md) · [100 million placement benchmark](benchmark.md)

| Component | Responsibilities |
| --- | --- |
| [Shared Rust library](../src/lib.rs) | Decode GDSII and OASIS, preserve signed integer DBU, traverse hierarchy and arrays, query an indexed scene, run encoder preflight and compare geometry and stored records. |
| [Desktop engine](engine/) | Manage the working copy, spatial index, undo history and Save As for each open document. Serve bounded requests from a child process over private pipes. |
| [macOS](macos/) | SwiftUI split view, searchable sidebar, inspector and commands. AppKit and Core Graphics handle magnification, cursor input and drawing. |
| [Windows](windows/) | WPF with Fluent controls, native keyboard commands and vector drawing. |
| [Linux](linux/) | GTK 4, system Python, PyGObject and Cairo. The Python process here is a UI client. |

A client holds camera, layer visibility, selection and ruler state. On a pan it sends a DBU window and scale. The worker prunes unrelated cell bounds and regular array ranges before producing outlines. Keep one frame in flight and discard stale replies. A proxy, a simplified path or an omitted label must never become input for saving or comparison.

## Editing a working copy

- For **Move Instance**, pass the displayed cell and the selected item's `instance_element`. The engine moves one direct reference by signed integer DBU. It rejects arrays. A nested pick moves the first reference below the displayed cell.
- For **Edit Label**, pass the source `cell` and `element`. The replacement applies to every occurrence of that record. Other records with the same spelling keep their text.
- After an edit, undo or redo, invalidate selections, comparison results and stale frames. Preflight and comparison use the working copy. **Save As** writes the whole layout, including hidden layers, to a new file. It preserves the opening path and undo history. Prompt before discarding unsaved edits.

From the repository root, run the [independent KLayout checks](engine/tests/interop.py) on the built engine.

```sh
cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
uv run --no-project --python 3.11 --with klayout==0.30.14 python desktop/engine/tests/interop.py
```

## Native clients

Use platform controls for file access, keyboard traversal, focus, themes and accessibility. The macOS client follows the [Apple macOS design guidance](https://developer.apple.com/design/human-interface-guidelines/designing-for-macos) for the window, sidebar and toolbar. Keep high-contrast layer swatches accompanied by numeric layer identifiers. Use the same root cells, physical lengths, comparisons and diagnostics on every platform.

When adding a file operation, implement the semantics and tests in Rust first. Add a bounded [engine operation](engine/README.md), then connect the native commands. Keep the CLI, Python library and MCP independent of desktop dependencies. [Desktop CI](../.github/workflows/desktop.yml) checks the engine and native builds against the [licensed fixtures](../tests/fixtures/public_layouts/README.md).
