"""Build the read-only MCPB and a matching MCP Registry server.json.

Run with the release wheel (including its MCP extra) installed. This does
not publish anything. The bundle uses the uv host runtime to install the
exact same layouttk version from PyPI, independent of the working directory.
"""

import argparse
import asyncio
import hashlib
import json
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from layouttk import __version__
from layouttk.mcp import _server

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/zwh42/layouttk"
VERSION = tomllib.loads((ROOT / "Cargo.toml").read_text(encoding="utf-8"))["package"]["version"]
NAME = "io.github.zwh42/layouttk"


def encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()


async def manifest():
    data = json.loads((ROOT / "integrations/mcp/manifest.json").read_bytes())
    server = _server(ROOT, 512 * 1024**2, 512 * 1024**2, 1_000_000)
    tools = await server.list_tools()
    if any(t.name == "layout_export" or not t.annotations.read_only_hint for t in tools):
        raise ValueError("Expected a read-only tool set")
    data["version"] = VERSION
    data["tools"] = [{"name": t.name, "description": t.description.splitlines()[0]} for t in tools]
    # These are parameterized MCP prompts discovered at runtime, not static text snippets.
    data["prompts_generated"] = bool(await server.list_prompts())
    return data


def build(out):
    if __version__ != VERSION:
        raise SystemExit(f"Install the {VERSION} wheel before packaging the extension")
    data = asyncio.run(manifest())
    project = f"""[project]
name = "layouttk-review"
version = "{VERSION}"
requires-python = ">=3.11"
dependencies = ["layouttk[mcp]=={VERSION}"]

[tool.uv]
package = false
"""
    out.mkdir(parents=True, exist_ok=True)
    archive = out / f"layouttk-{VERSION}.mcpb"
    with ZipFile(archive, "w") as bundle:
        for name, content in {
            "manifest.json": encode(data),
            "pyproject.toml": project.encode(),
            "server.py": (ROOT / "integrations/mcp/server.py").read_bytes(),
            "LICENSE": (ROOT / "LICENSE").read_bytes(),
            "icon.png": (ROOT / "desktop/linux/layouttk.png").read_bytes(),
        }.items():
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, content, compress_type=ZIP_DEFLATED)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    server = {
        "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
        "name": NAME,
        "title": data["display_name"],
        "description": data["description"],
        "repository": {"url": REPO, "source": "github"},
        "websiteUrl": data["homepage"],
        "version": VERSION,
        "packages": [{
            "registryType": "mcpb",
            "identifier": f"{REPO}/releases/download/v{VERSION}/{archive.name}",
            "fileSha256": digest,
            "transport": {"type": "stdio"},
        }],
    }
    (out / "server.json").write_bytes(encode(server))
    print(f"{archive.name} · {len(data['tools'])} read-only tools · {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)
