# Native desktop app

[Build and usage](../docs/en/desktop.rst) · [中文指南](../docs/zh-CN/desktop.rst) · [Local protocol](engine/README.md) · [100 million placement benchmark](benchmark.md)

## Language and launch screen

Open the app without a file to choose the interferometer (SVG clip) or
inverter (Q for vertices). The language menu offers the system default,
English and Simplified Chinese. The Windows and Linux clients use
[one catalog](zh-CN.json). macOS uses its native localized bundles.
Run `python3 -B desktop/check_languages.py` after changing a caption.
Only interface strings go through localization. The engine protocol and
document identifiers are unchanged.

不带文件启动时，可直接打开干涉仪或反相器。界面默认跟随系统，
可随时切换英文或简体中文。切换时保留当前选择和未保存的修改。

| Component | Responsibilities |
| --- | --- |
| [Shared Rust library](../src/lib.rs) | Decode GDSII and OASIS, preserve signed integer DBU, traverse hierarchy and arrays, query an indexed scene, run encoder preflight and compare geometry and stored records. |
| [Desktop engine](engine/) | Keep a decoded snapshot and spatial index for each open document. Serve bounded requests from a child process over private pipes. |
| [macOS](macos/) | SwiftUI split view, searchable sidebar, inspector and commands. AppKit and Core Graphics handle magnification, cursor input and drawing. |
| [Windows](windows/) | WPF with Fluent controls, native keyboard commands and vector drawing. |
| [Linux](linux/) | GTK 4 or GTK 3 on EL8, system Python, PyGObject and Cairo. The Python process here is a UI client. |

A client holds camera, layer visibility, selection and ruler state. On a pan it sends a DBU window and scale. The worker prunes unrelated cell bounds and regular array ranges before producing outlines. Keep one frame in flight and discard stale replies. A proxy, a simplified path or an omitted label must never become input for saving or comparison. The worker applies revision-checked polygon edits to the in-memory definition and saves new copies only.

## Review visible layers in 3D

Use the matching engine included in each desktop download. Choose **3D View** or **3D** (Cmd/Ctrl+4) for a native snapshot of the current cell, window and visible pairs. The worker sends a compact binary mesh once. Drag to rotate, Shift-drag to pan, scroll to zoom, click to pick a layer and press X to cut. Heights start as illustrations. [Guide](../docs/en/viewer-3d.md) · [Benchmarks](benchmark.md#native-3d)

| Platform | Rendering | Offline HTML export from the 2D window |
| --- | --- | --- |
| macOS | MetalKit, instanced solids and on-demand GPU picking | Tools → Export 3D HTML… |
| Windows | WPF Viewport3D, frozen indexed meshes and background sectioning | More → Export 3D HTML… |
| Linux | GTK 4 or 3 GLArea, OpenGL 3.3 and instanced solids | More or File → Export 3D HTML… |

使用桌面安装包内的配套引擎。按 ⌘4 或 Ctrl+4 在原生窗口中查看可见图层。旋转、平移和缩放复用已上传的网格。要分享当前二维视窗，请另选**导出 3D HTML…**。[中文操作说明](../docs/zh-CN/viewer-3d.md)

## Try layouttk 0.13.0

* Use Cmd/Ctrl+Shift+L to scan a large layout. Open selected numeric layer pairs read-only, then export a local SVG. Full-file verification and edits require the complete layout. The [layer benchmark](benchmark.md) checks the result against KLayout.

* Choose the inverter example and press **Q** to edit the selected polygon. **P** draws, **Space** cycles through overlaps and **Delete** removes the selection. Use Cmd or Ctrl with Z to undo, Shift+Z to redo and S to save a new copy. Use **Only Here** from a top cell to separate the selected occurrence. **All Placements** updates the source definition.
* Open the photonics example, load the supplied `ports.lyp`, choose **SVG Clip** (Cmd/Ctrl+3) and drag across the splitter. Cmd/Ctrl+J accepts exact bounds from `--window=…` or SVG `data-window-dbu`. Use the same layers and DBU coordinates with the [scripted example](../docs/en/layout-exchange.md).
* Load `change.lyrdb` on the inverter to see the KLayout difference. [中文操作与核验](../docs/zh-CN/layout-exchange.md) · [Preview installers](../docs/en/desktop.rst) · [Edit and viewport measurements](benchmark.md).

Use platform controls for file access, keyboard traversal, focus, themes and accessibility. The macOS client follows the [Apple macOS design guidance](https://developer.apple.com/design/human-interface-guidelines/designing-for-macos) for the window, sidebar and toolbar. Keep high-contrast layer swatches accompanied by numeric layer identifiers. Use the same root cells, physical lengths, comparisons and diagnostics on every platform.

## Check a target volume

Use `python desktop/check_volume.py /path/to/layouttk-engine --directory /path/to/writable/folder`. The check uses a fresh temporary directory and the public inverter to test compressed GDSII readback, an existing file conflict, a layered SVG and KLayout layer settings. It requires Python 3.11+ and the standard library only. A guest test on a 32 MiB FAT16 image with Ubuntu 24.04 passed the same exports and GDSII comparison. A particular workstation, network share or machine controller needs its own test.

When adding a file operation, implement the semantics and tests in Rust first. Add a bounded [engine operation](engine/README.md), then connect the native commands. Keep the CLI, Python library and MCP independent of desktop dependencies. [Desktop CI](../.github/workflows/desktop.yml) checks the engine and native builds against the [licensed fixtures](../tests/fixtures/public_layouts/README.md).
