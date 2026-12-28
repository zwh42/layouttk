"""Exercise the shipped MCPB according to its manifest in a clean directory.

Pass --wheels before publication. Without it, uv installs the version from
the configured index. The only input is the public photonic sample.
"""

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def smoke(archive, wheels):
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp).resolve()
        folder = temp / "layouttk bundle"
        review = temp / "layout review"
        review.mkdir()
        sample = review / "test.oas"
        shutil.copyfile(ROOT / "tests/fixtures/public_layouts/openebl-mzi.oas", sample)
        with ZipFile(archive) as package:
            assert set(package.namelist()) == {"manifest.json", "pyproject.toml", "server.py", "LICENSE", "icon.png"}
            package.extractall(folder)
        config = json.loads((folder / "manifest.json").read_bytes())
        params = config["server"]["mcp_config"]
        env = {k: v.replace("${user_config.root}", str(review)) for k, v in params["env"].items()}
        if wheels:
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
            assert "layout_export" not in {tool.name for tool in tools}
            info = await client.read_resource("layouttk://session")
            assert json.loads(info.contents[0].text)["mode"] == "read-only"
            guide = await client.read_resource("layouttk://skill")
            assert guide.contents[0].text == (ROOT / ".agents/skills/layouttk/SKILL.md").read_text(encoding="utf-8")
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
            assert list(review.iterdir()) == [sample]
            print(f"MCPB {init.server_info.version} · {len(tools)} read-only tools · "
                  "32 paths · 8 labels · 4 hidden · no writes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--wheels", type=Path)
    args = parser.parse_args()
    asyncio.run(smoke(args.archive, args.wheels))
