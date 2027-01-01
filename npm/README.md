![layouttk](https://raw.githubusercontent.com/zwh42/layouttk/main/brand/banner.jpg)

# layouttk CLI

Generate, inspect, clip and compare GDSII and OASIS layouts from a terminal or CI job.

```sh
npx layouttk --version
npx layouttk inventory chip.oas --summary --format json
npx layouttk extract chip.oas metal.gds --layer 7/0
npx layouttk view scan chip.oas --format json
npx layouttk view 3d chip.oas stack.html --cell TOP --format json
npx layouttk view svg chip.oas detail.svg --cell TOP --window=0,0,5000,8000 --layer 7/0 --read-layers
```

Install the [release tarball](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.tgz) with `npm install -g ./layouttk-0.13.0.tgz`. Verify `layouttk --version` before processing a file. Use `layouttk skill fresh.zip` to export the matching Agent Skill. The [MCP server](https://layouttk.readthedocs.io/en/latest/agents.html) installs separately.
The package bundles native binaries for Apple silicon and Intel Macs, Linux x64 and arm64, and Windows x64.
It runs locally without an install script, Python or a Rust toolchain.
Use `layouttk guide --lang en` or `layouttk guide --lang zh-CN` for offline help.

[CLI manual](https://layouttk.readthedocs.io/en/latest/command-line.html) · [简体中文](https://layouttk.readthedocs.io/en/latest/zh-CN/command-line.html) · [Desktop GUI](https://github.com/zwh42/layouttk#gui) · [Python library](https://pypi.org/project/layouttk/)
