# Native desktop preview

[Build and usage](../docs/en/desktop.rst) · [中文指南](../docs/zh-CN/desktop.rst) · [Local protocol](engine/README.md) · [100 million placement benchmark](benchmark.md)

| Component | Responsibilities |
| --- | --- |
| [Shared Rust library](../src/lib.rs) | Decode GDSII and OASIS, preserve signed integer DBU, traverse hierarchy and arrays, query an indexed scene, run encoder preflight and compare geometry and stored records. |
| [Desktop engine](engine/) | Keep a decoded snapshot and spatial index for each open document. Serve bounded requests from a child process over private pipes. |
| [macOS](macos/) | SwiftUI split view, searchable sidebar, inspector and commands. AppKit and Core Graphics handle magnification, cursor input and drawing. |
| [Windows](windows/) | WPF with Fluent controls, native keyboard commands and vector drawing. |
| [Linux](linux/) | GTK 4, system Python, PyGObject and Cairo. The Python process here is a UI client. |

A client holds camera, layer visibility, selection and ruler state. On a pan it sends a DBU window and scale. The worker prunes unrelated cell bounds and regular array ranges before producing outlines. Keep one frame in flight and discard stale replies. A proxy, a simplified path or an omitted label must never become input for saving or comparison. The worker is currently read-only.

Use platform controls for file access, keyboard traversal, focus, themes and accessibility. The macOS client follows the [Apple macOS design guidance](https://developer.apple.com/design/human-interface-guidelines/designing-for-macos) for the window, sidebar and toolbar. Keep high-contrast layer swatches accompanied by numeric layer identifiers. Use the same root cells, physical lengths, comparisons and diagnostics on every platform.

When adding a file operation, implement the semantics and tests in Rust first. Add a bounded [engine operation](engine/README.md), then connect the native commands. Keep the CLI, Python library and MCP independent of desktop dependencies. [Desktop CI](../.github/workflows/desktop.yml) checks the engine and native builds against the [licensed fixtures](../tests/fixtures/public_layouts/README.md).
