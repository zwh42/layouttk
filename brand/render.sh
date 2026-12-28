#!/bin/sh
set -eu
cd "$(dirname "$0")"
node render.cjs
# JPEG aliases for older README and link-preview URLs.
for name in app banner; do
  magick "$name.png" -sampling-factor 4:4:4 -quality 96 -strip "$name.jpg"
done
magick mark-light.png -strip -define icon:auto-resize=256,128,96,64,48,32,24,16 ../desktop/windows/layouttk.ico
