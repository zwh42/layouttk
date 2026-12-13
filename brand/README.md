# layouttk visual identity

Two concentric waveguide bends form a lowercase **l**. A circular contact in the open corner keeps the mark recognizable at small sizes. The lowercase wordmark uses vector outlines. Keep its 4:1 aspect ratio and leave at least a quarter of the mark’s width on all sides. Below 140 px, use the mark alone.

| Theme | Wordmark | Mark | Canvas | Text | Accent |
| --- | --- | --- | --- | --- | --- |
| Light | [SVG](lockup-light.svg) · [PNG](lockup-light.png) | [SVG](mark-light.svg) · [PNG](mark-light.png) | `#FFFFFF` | `#211D2B` | `#6D3DE1` |
| Dark | [SVG](lockup-dark.svg) · [PNG](lockup-dark.png) | [SVG](mark-dark.svg) · [PNG](mark-dark.png) | `#17141F` | `#F6F4FC` | `#B498FF` |

Use violet for the active tool, focus and primary actions. Keep the surrounding chrome quiet. In layout views, retain distinct layer colors, numeric layer and datatype labels, and separate markers for A and B. A change of appearance must preserve the layer order and visibility.

Use the [single-color lockup](lockup.png) on package indexes that strip picture sources. The [favicon](favicon.png) includes a white tile. The [sharing card](social.png) is 1200 × 630. The [macOS icon](../desktop/macos/Icon.swift) includes Dock margins. Windows uses a seven-size ICO and a matching vector. GTK loads the bundled PNG.

To regenerate the artwork and the Windows and GTK icons, run the following from the repository root with Node.js and Arial installed. The macOS build renders its icon separately. The apps do not need Node.js.

```sh
npm install --prefix target/brand --no-audit --no-fund @resvg/resvg-js@2.6.2
NODE_PATH="$PWD/target/brand/node_modules" node brand/render.cjs
```

## 简体中文

两条同心弯折的波导构成小写字母 **l**，右上方的圆形触点让图标在小尺寸下依然清晰。组合标识的宽高比为 4:1，四周至少留出图标宽度的四分之一。宽度不足 140 像素时只使用图标。

浅色界面以白色为底，深色界面采用接近黑色的紫灰色。紫色突出当前工具、焦点和主要操作。不同图层保留独立配色以及层号和数据类型，按点选顺序标明 A 和 B。切换外观时保持图层顺序和可见性。

不支持浅深色切换的页面使用单色组合标识。分享图为 1200 × 630 像素。上面的命令会生成网页、Windows 和 GTK 资源。macOS 应用图标在构建时单独生成。
