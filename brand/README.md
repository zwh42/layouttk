# layouttk artwork

[app.jpg](app.jpg) is the square source for the desktop apps and browser icon.
Run `sh brand/render.sh` with ImageMagick 7 to rebuild the Linux PNG, Windows
ICO and favicon. [Icon.swift](../desktop/macos/Icon.swift) fits the same image
to the macOS icon grid during the app build.

[banner.jpg](banner.jpg) is the 16:9 illustration for both READMEs, the manual
home pages and social previews. Keep the full composition at narrow widths.
The project site uses a copy in `assets/img/layouttk/`.

The earlier resonator marks, lockups and social card remain available for
existing links. The legacy renderer `render.cjs` is only for those assets.
