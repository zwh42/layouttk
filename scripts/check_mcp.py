"""Exercise the shipped MCPB according to its manifest in a clean directory.

Pass --wheels to compare the embedded wheels with the staged release, or to
provide local wheels for a development bundle. The only input is the public
photonic sample.
"""

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def smoke(archive, wheels, require_bundled=False):
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp).resolve()
        folder = temp / "layouttk bundle"
        review = temp / "layout review"
        review.mkdir()
        sample = review / "test.oas"
        shutil.copyfile(ROOT / "tests/fixtures/public_layouts/openebl-mzi.oas", sample)
        with ZipFile(archive) as package:
            names = package.namelist()
            assert len(names) == len(set(names))
            version = json.loads(package.read("manifest.json"))["version"]
            embedded = {name for name in names if re.fullmatch(
                rf"wheels/layouttk-{re.escape(version)}-cp311-abi3-[A-Za-z0-9_]+\.whl", name
            )}
            assert set(names) == {"manifest.json", "pyproject.toml", "server.py", "LICENSE", "icon.png"} | embedded
            if require_bundled:
                assert embedded, "Release MCPB has no bundled layouttk wheels"
            if wheels and embedded:
                assert embedded == {f"wheels/{p.name}" for p in wheels.glob("*.whl")}
                for name in embedded:
                    assert package.read(name) == (wheels / Path(name).name).read_bytes()
            package.extractall(folder)
        config = json.loads((folder / "manifest.json").read_bytes())
        params = config["server"]["mcp_config"]
        env = {k: v.replace("${user_config.root}", str(review)) for k, v in params["env"].items()}
        if wheels and not embedded:
            env["UV_FIND_LINKS"] = str(wheels.resolve(strict=True))
        # A previous candidate can have the same filename and version as this wheel.
        env["UV_CACHE_DIR"] = str(temp / "extension cache")
        env["UV_PROJECT_ENVIRONMENT"] = str(temp / "extension runtime")
        for key in ("UV_INDEX_URL", "UV_DEFAULT_INDEX", "UV_PYTHON", "UV_SYSTEM_CERTS"):
            if os.getenv(key):
                env[key] = os.environ[key]
        server = StdioServerParameters(command=params["command"], cwd=temp,
                                       args=[a.replace("${__dirname}", str(folder)) for a in params["args"]],
                                       env=env)
        async with stdio_client(server) as pipes, ClientSession(*pipes) as client:
            init = await client.initialize()
            assert init.server_info.version == config["version"]
            tools = (await client.list_tools()).tools
            assert {tool.name for tool in tools} == {row["name"] for row in config["tools"]}
            assert all(tool.annotations.read_only_hint for tool in tools)
            assert {"layout_export", "layout_generate_export", "layout_view3d_export"}.isdisjoint(
                tool.name for tool in tools
            )
            info = await client.read_resource("layouttk://session")
            assert json.loads(info.contents[0].text)["mode"] == "read-only"
            guide = await client.read_resource("layouttk://skill")
            assert guide.contents[0].text == (ROOT / ".agents/skills/layouttk/SKILL.md").read_text(encoding="utf-8")
            preview = await client.call_tool("layout_generate", {
                "spec": "在 7/0 层生成 3 列 2 行矩形阵列，尺寸 80×40 nm，周期 200×120 nm"
            })
            assert not preview.is_error, preview.content
            generated = preview.structured_content["report"]
            assert generated["audit"]["layers"][0]["placed_polygons"] == 6
            assert generated["bounds"] == [[0, 0], [480, 160]] and "file" not in generated
            for unavailable in ("../layouttk bundle/server.py", "missing.gds"):
                failure = await client.call_tool("layout_scan", {"path": unavailable})
                assert failure.is_error and "inside the configured root" in failure.content[0].text
                assert str(temp) not in failure.content[0].text
            scan = await client.call_tool("layout_scan", {"path": sample.name})
            assert not scan.is_error, scan.content
            digest = hashlib.sha256(sample.read_bytes()).hexdigest()
            assert scan.structured_content["input_sha256"] == digest
            clip = await client.call_tool("layout_svg", {
                "path": sample.name, "cell": scan.structured_content["report"]["top_cells"][0],
                "read_layers": True, "layers": [[1, 0], [1, 10], [1, 99]],
                "svg_window": [[53000, 121000], [108000, 151000]]
            })
            assert not clip.is_error, clip.content
            assert clip.structured_content["input_sha256"] == digest
            result = clip.structured_content["report"]
            assert (result["paths"], result["labels"], result["hidden_labels"]) == (32, 8, 4)
            scene = await client.call_tool("layout_view3d", {
                "path": sample.name, "read_layers": True, "layers": [[1, 0], [1, 10], [1, 99]],
                "window": [[53000, 121000], [108000, 151000]]
            })
            assert not scene.is_error, scene.content
            assert scene.structured_content["input_sha256"] == digest
            model = scene.structured_content["report"]
            assert model["shapes"] == 32 and model["triangles"] > 0 and "file" not in model
            assert list(review.iterdir()) == [sample]
            print(f"MCPB {init.server_info.version} · {len(tools)} read-only tools · "
                  "32 paths · 8 labels · 4 hidden · no writes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--wheels", type=Path)
    parser.add_argument("--require-bundled", action="store_true")
    args = parser.parse_args()
    asyncio.run(smoke(args.archive, args.wheels, args.require_bundled))
