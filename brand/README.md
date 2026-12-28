# layouttk identity

The mark uses a 16-unit grid. A light L turns through 45° around a copper
corner and a single square contact. Keep the contact and the space around
it visible down to 16 px. The wordmark is drawn as paths and needs no font.

| Use | Artwork |
| --- | --- |
| Light background | [Lockup](lockup-light.svg) · [Mark](mark-light.svg) |
| Dark background | [Lockup](lockup-dark.svg) · [Mark](mark-dark.svg) |
| Desktop | [Square source](app.svg) · PNG for macOS, rounded PNG and ICO for Linux and Windows |
| Offline viewer | [Adaptive lockup](../python/layouttk/_viewer/brand.svg) using the surrounding text color |
| Documentation and links | [Favicon](favicon.png) · [Banner](banner.jpg) · [Social card](social.svg) |

To regenerate with Node.js 18+, ImageMagick 7 and the release CLI, run from
the repository root.

```sh
npm install --prefix target/brand-tools --no-save @resvg/resvg-js@2.6.2
cargo build --release --locked --bin layouttk
NODE_PATH="$PWD/target/brand-tools/node_modules" LAYOUTTK_CLI="$PWD/target/release/layouttk" sh brand/render.sh
```

[render.cjs](render.cjs) also creates the two desktop thumbnails from the
[SiEPIC and SKY130 examples](../tests/fixtures/public_layouts/README.md).
The thumbnails show selected regions without text. They are for navigation.
Opening an example always reads the original GDSII or OASIS file. The
corresponding license files ship alongside the examples.

[Icon.swift](../desktop/macos/Icon.swift) applies the macOS corner mask
and optical margin once. Keep `app.png` square. The JPEG aliases and
unqualified lockup remain available for older documentation links.
