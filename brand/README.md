# layouttk visual identity

The mark combines an optical ring with two opposing waveguides. The wordmark uses hand-drawn lowercase lettering. Keep the icon and type on the same baseline, preserve the 4:1 lockup ratio, and leave a quarter of the icon width clear on each side. At less than 140 px wide, use just the mark.

| Background | Wordmark | Mark | Ink | Accent |
| --- | --- | --- | --- | --- |
| Light | [SVG](lockup-light.svg) · [PNG](lockup-light.png) | [SVG](mark-light.svg) · [PNG](mark-light.png) | `#101D36` | `#244EE5` |
| Dark | [SVG](lockup-dark.svg) · [PNG](lockup-dark.png) | [SVG](mark-dark.svg) · [PNG](mark-dark.png) | `#F4F8FF` | `#59DDFD` |

Use the [neutral lockup](lockup.png) where picture sources are stripped. In small browser tabs use the [favicon](favicon.png). The [sharing card](social.png) is 1200 × 630. The [macOS icon source](../desktop/macos/Icon.swift) includes optical margins for the Dock. Windows uses the ICO bundle and a matching WPF vector. GTK loads its PNG from the viewer directory.

To regenerate from the repository root, use Node.js and Arial for the sharing card caption. No rendering tool is needed to run layouttk.

```sh
npm install --prefix target/brand --no-audit --no-fund @resvg/resvg-js@2.6.2
NODE_PATH="$PWD/target/brand/node_modules" node brand/render.cjs
```

## 简体中文

图标取自一个微环和两条反向弯曲的波导。浅色背景选用 light 文件，深色背景选用 dark 文件。保持组合标识 4:1 的宽高比，四周至少留出图标宽度的四分之一。空间不足 140 像素时使用独立图标。无法按主题切换的页面使用中性颜色版本。网页分享图为 1200 × 630 像素。
