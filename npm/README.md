![layouttk](https://raw.githubusercontent.com/nanoOPC/layouttk/main/brand/banner.jpg)

# layouttk CLI

Generate, inspect, clip and compare GDSII and OASIS layouts from a terminal or CI job.

```sh
npx layouttk --version
npx layouttk inventory chip.oas --summary --format json
npx layouttk extract chip.oas metal.gds --layer 7/0
```

For repeated use, run `npm install -g layouttk` and call `layouttk` directly.
The package bundles native binaries for Apple Silicon macOS, Linux x64 and Windows x64.
It runs locally without an install script, Python or a Rust toolchain.
Use `layouttk guide --lang en` or `layouttk guide --lang zh-CN` for offline help.

[CLI manual](https://layouttk.readthedocs.io/en/latest/command-line.html) · [简体中文](https://layouttk.readthedocs.io/en/latest/zh-CN/command-line.html) · [Desktop GUI](https://github.com/nanoOPC/layouttk#gui) · [Python library](https://pypi.org/project/layouttk/)
