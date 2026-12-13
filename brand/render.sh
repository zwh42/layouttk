#!/bin/sh
set -eu
cd "$(dirname "$0")"
magick app.jpg -strip -resize 512x512 ../desktop/linux/layouttk.png
magick app.jpg -strip -define icon:auto-resize=256,128,96,64,48,32,24,16 ../desktop/windows/layouttk.ico
magick app.jpg -strip -resize 64x64 favicon.png
