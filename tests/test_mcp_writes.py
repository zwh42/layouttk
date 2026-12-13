"""Opt-in local MCP file creation, exercised with the installed stdio server."""

import asyncio
import subprocess
import sys

import klayout.db as kdb
import pytest

pytest.importorskip("mcp")
from test_mcp import call, connect


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "layouts"
    root.mkdir()
    (root / "out").mkdir()
    db = kdb.Layout()
    db.dbu = 0.001
    top = db.create_cell("TOP")
    child = db.create_cell("CORE")
    child.shapes(db.layer(1, 0)).insert(kdb.Box(0, 0, 40, 20))
    top.insert(kdb.CellInstArray(child.cell_index(), kdb.Trans(30, 10)))
    top.shapes(db.layer(10, 0)).insert(kdb.Text("ID", kdb.Trans()))
    db.write(str(root / "chip.gds"))
    db.write(str(root / "chip.oas"))
    db.write(str(tmp_path / "outside.oas"))
    return root


def read(path):
    db = kdb.Layout()
    db.read(str(path))
    return db


def material(db):
    return kdb.Region(db.top_cell().begin_shapes_rec(db.find_layer(1, 0)))


async def rejected(client, tool, reason=None, **arguments):
    result = await client.call_tool(tool, arguments)
    assert result.is_error, result
    assert result.structured_content is None
    if reason:
        assert reason in result.content[0].text


def test_mcp_creates_only_opt_in_files_with_independent_readback(root):
    async def check():
        async with connect(root, "--output-dir", "out") as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert {
                name for name, t in tools.items() if not t.annotations.read_only_hint
            } == {
                "layout_convert",
                "layout_extract",
                "layout_clip",
                "layout_line_space",
            }
            for name, tool in tools.items():
                if tool.annotations.read_only_hint:
                    continue
                assert not tool.annotations.destructive_hint
                assert not tool.annotations.open_world_hint
                assert "output" in tool.input_schema["required"]
                assert "report" in tool.output_schema["required"]

            async def create(tool, name, **arguments):
                result = await call(client, tool, output=name, **arguments)
                assert result["status"] == "ok"
                report = result["report"]
                assert report["file"] == "out/" + name
                path = root / report["file"]
                assert report["size_bytes"] == path.stat().st_size > 0
                assert all(
                    row["severity"] == "warning" for row in report["diagnostics"]
                )
                db = read(path)
                assert report["dbu_nm"] == pytest.approx(db.dbu * 1000)
                return db

            generated = await create(
                "layout_line_space",
                "matrix.gds",
                widths=[80, 100, 120],
                gaps=[100, 150, 200],
            )
            assert generated.top_cell().name == "TOP"
            assert material(generated).count() == 90
            assert material(generated).area() == 90_000_000
            converted = await create(
                "layout_convert", "copy.oas", path="out/matrix.gds"
            )
            assert (material(converted) ^ material(generated)).is_empty()
            comparison = await call(
                client, "layout_verify", left="out/matrix.gds", right="out/copy.oas"
            )
            assert comparison["status"] == "equal"
            extracted = await create(
                "layout_extract",
                "core.gds",
                path="out/copy.oas",
                top="W100_S150",
                layers=[[1, 0]],
                regrid_factor=2,
            )
            assert extracted.cells() == 1 and extracted.top_cell().name == "W100_S150"
            assert extracted.find_layer(10, 0) is None
            assert extracted.dbu == pytest.approx(0.0005)
            assert material(extracted).bbox() == kdb.Box(0, 0, 4700, 20000)
            filtered = await create(
                "layout_extract", "layers.oas", path="chip.gds", layers=[[1, 0]]
            )
            assert filtered.cells() == 2
            assert filtered.find_layer(10, 0) is None
            assert material(filtered).bbox() == kdb.Box(30, 10, 70, 30)
            clipped = await create(
                "layout_clip",
                "window.oas",
                path="chip.oas",
                top="TOP",
                window=[[20, -10], [60, 22]],
                keep_hierarchy=True,
            )
            assert clipped.top_cell().name == "WIN_1"
            assert material(clipped).bbox() == kdb.Box(30, 10, 60, 22)
            assert material(clipped).area() == 360

    asyncio.run(check())


def test_mcp_conversion_diagnostics_match_preflight_and_preserve_input(root):
    db = read(root / "chip.gds")
    db.cell("TOP").shapes(db.layer(7, 3)).insert(
        kdb.Path([kdb.Point(0, 0), kdb.Point(20, 0)], 3)
    )
    db.write(str(root / "odd.gds"))
    original = (root / "odd.gds").read_bytes()

    async def check():
        async with connect(root, "--output-dir", str(root / "out")) as client:
            kwargs = {"path": "odd.gds", "output": "odd.oas"}
            preflight = await call(client, "layout_check", path="odd.gds", to="oas")
            result = await call(client, "layout_convert", **kwargs)
            assert result["status"] == "error"
            report = result["report"]
            assert report["code"] == "conversion_preflight_failed"
            assert report["diagnostics"] == preflight["report"]["diagnostics"]
            assert any(row["field"] == "path.width" for row in report["diagnostics"])
            assert "file" not in report and "size_bytes" not in report
            assert not list((root / "out").iterdir())
            success = await call(client, "layout_convert", **kwargs, regrid_factor=2)
            assert success["report"]["dbu_nm"] == pytest.approx(0.5)
            converted = read(root / success["report"]["file"])
            assert converted.dbu == pytest.approx(0.0005)
            shape = next(
                converted.cell("TOP").shapes(converted.find_layer(7, 3)).each()
            )
            assert shape.path.width == 6

    asyncio.run(check())
    assert (root / "odd.gds").read_bytes() == original


def test_mcp_refuses_invalid_paths_overwrites_and_arguments(root):
    target = root / "out" / "reserved.oas"
    target.write_bytes(b"keep")
    source = (root / "chip.gds").read_bytes()

    async def check():
        async with connect(root, "--output-dir", "out") as client:
            for output in [
                "../escape.gds",
                "sub/file.oas",
                str(root / "abs.gds"),
                "./foo.gds",
                r"..\outside.gds",
                r"D:\chip.gds",
                "chip:stream.gds",
                "CON.gds",
                "chip.svg",
                "chip",
                ".gds",
                "",
                "x\0.gds",
            ]:
                await rejected(client, "layout_convert", path="chip.gds", output=output)
            await rejected(
                client,
                "layout_convert",
                "already exists",
                path="chip.gds",
                output=target.name,
            )
            await rejected(
                client,
                "layout_convert",
                "inside the configured root",
                path="../outside.oas",
                output="copy.oas",
            )
            for kwargs in (
                {},
                {"top": "ABSENT"},
                {"layers": []},
                {"layers": [[1, -1]]},
                {"top": "TOP", "regrid_factor": True},
            ):
                await rejected(
                    client, "layout_extract", path="chip.gds", output="x.gds", **kwargs
                )
            for window in ([[0, 0], [0, 1]], [[1.1, 1], [2, 3]], [[1, 1], [2**63, 3]]):
                await rejected(
                    client,
                    "layout_clip",
                    path="chip.gds",
                    output="x.gds",
                    top="TOP",
                    window=window,
                )
            for widths in ([], [0], [1, 1], list(range(1, 34))):
                await rejected(
                    client,
                    "layout_line_space",
                    output="x.gds",
                    widths=widths,
                    gaps=[200],
                )

        async with connect(root, "--output-dir", ".") as client:
            await rejected(
                client,
                "layout_convert",
                "already exists",
                path="chip.gds",
                output="chip.gds",
            )

    asyncio.run(check())
    assert (root / "chip.gds").read_bytes() == source
    assert list((root / "out").iterdir()) == [target]
    assert target.read_bytes() == b"keep"


@pytest.mark.parametrize(
    "option, reason",
    [
        ("--max-file-bytes", "input limit"),
        ("--oas-budget-bytes", "budget"),
        ("--max-output-bytes", "byte limit"),
    ],
)
def test_mcp_write_budgets_leave_no_partial_file(root, option, reason):
    async def check():
        async with connect(root, "--output-dir", "out", option, "1") as client:
            for tool, args in (
                ("layout_convert", {}),
                ("layout_extract", {"top": "TOP"}),
                ("layout_clip", {"top": "TOP", "window": [[0, 0], [80, 50]]}),
            ):
                await rejected(
                    client, tool, reason, path="chip.oas", output="x.gds", **args
                )
            if option == "--max-output-bytes":
                await rejected(
                    client,
                    "layout_line_space",
                    reason,
                    output="x.oas",
                    widths=[80],
                    gaps=[150],
                )

    asyncio.run(check())
    assert not list((root / "out").iterdir())


def test_mcp_placement_limit_applies_to_clip_and_generation(root):
    async def check():
        async with connect(
            root, "--output-dir", "out", "--placement-limit", "1"
        ) as client:
            await rejected(
                client,
                "layout_line_space",
                "line limit",
                output="x.oas",
                widths=[80],
                gaps=[150],
            )
            await rejected(
                client,
                "layout_clip",
                "limit",
                output="x.gds",
                path="chip.gds",
                top="TOP",
                window=[[0, 0], [80, 50]],
            )

    asyncio.run(check())
    assert not list((root / "out").iterdir())


def test_mcp_rejects_symlinks_and_a_replaced_output_directory(root):
    out = root / "out"
    target = root.parent / "outside.oas"
    original = target.read_bytes()
    try:
        (out / "live.oas").symlink_to(target)
        (out / "dangling.oas").symlink_to(root.parent / "missing.oas")
    except OSError as error:
        pytest.skip(f"Symlinks unavailable: {error}")

    async def check():
        async with connect(root, "--output-dir", "out") as client:
            for output in ("live.oas", "dangling.oas"):
                await rejected(
                    client,
                    "layout_convert",
                    "already exists",
                    path="chip.gds",
                    output=output,
                )
            out.rename(root / "old")
            out.symlink_to(root.parent, target_is_directory=True)
            await rejected(
                client,
                "layout_convert",
                "directory changed",
                path="chip.gds",
                output="missing.oas",
            )

    asyncio.run(check())
    assert target.read_bytes() == original
    assert not (root.parent / "missing.oas").exists()


def test_mcp_rejects_output_configuration_at_startup(root):
    for options in (
        ["--output-dir", ".."],
        ["--output-dir", "chip.gds"],
        ["--output-dir", "missing"],
        ["--max-output-bytes", "0"],
    ):
        process = subprocess.run(
            [sys.executable, "-I", "-m", "layouttk.mcp", "--root", str(root), *options],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
        assert process.returncode == 2
        assert options[0] in process.stderr or "missing" in process.stderr
