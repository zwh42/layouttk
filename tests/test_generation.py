"""Test new-file generation from an installed wheel, including independent readback."""

import hashlib
import json
import re
import subprocess
import sys
from io import BytesIO

import gdstk
import klayout.db as db
import numpy as np
import pytest
from PIL import Image

from layouttk import Layout, flow, generation, raster, skill

ZH = "在 7/0 层生成 3 列 2 行的矩形阵列，尺寸 80×40 nm，周期 200×120 nm，原点 (-20,10) nm"
EN = "Create a 3x2 array of rectangles on layer 7/0, size 80x40 nm, pitch 0.2x0.12 um, origin (-20,10) nm"


def packaged_assets(tmp_path):
    skill.install(tmp_path)
    return tmp_path / "layouttk/assets"


def test_installed_generation_guides_replay_the_same_prompts(tmp_path):
    assets = packaged_assets(tmp_path)
    photo = assets / "mona-lisa/mona-lisa.jpg"
    for name in ("pattern-array", "image-array"):
        spec = generation.example(name)
        assert spec == json.loads((assets / f"{name}.json").read_bytes())
        spec.clear()
        assert generation.example(name)["version"] == 1
    with pytest.raises(ValueError):
        generation.example("../../local")
    reports = []
    for language in ("en", "zh-CN"):
        guide = skill.guide(f"references/generation.{language}.md")
        prompts = list(dict.fromkeys(re.findall(r"--prompt '([^']+)'", guide)))
        assert len(prompts) == 2
        _, rectangles = generation.generate(prompts[0])
        _, image = generation.generate(prompts[1], image=photo)
        assert rectangles["bounds"] == [[-20, 10], [460, 170]]
        assert image["image"]["filled_pixels"] == 29_714
        reports.append((rectangles, image))
    assert reports[0] == reports[1]


def test_decoding_limits_and_empty_selections_fail_before_writing(tmp_path):
    def png(pixels):
        data = BytesIO()
        Image.fromarray(pixels).save(data, format="PNG")
        return data.getvalue()

    single = png(np.array([[128]], dtype=np.uint8))
    tall = png(np.zeros((generation.LIMITS["max_side"] + 1, 1), dtype=np.uint8))
    # 513 rows of 512 isolated runs per row exceed the rectangle cap.
    dense = png(np.tile(np.array([[0, 255], [255, 0]], dtype=np.uint8), (257, 512))[:513])
    dest = tmp_path / "bad.oas"
    for encoded, clause, reason in [
        (single, "alpha > 0", "no alpha"),
        (single, "luma > 255", "no pixels"),
        (single, "luma < 128", "no pixels"),
        (tall, "red >= 0", "image"),
        (dense, "luma >= 128", "rectangle limit"),
    ]:
        with pytest.raises(ValueError, match=reason):
            generation.generate(f"image 7/0 1 nm/px {clause}", image=encoded, output=dest)
    assert not list(tmp_path.iterdir())
    for clause in ["luma >= 128", "gray > 127", "gray <= 255"]:
        _, info = generation.generate(f"image 7/0 1 nm/px {clause}", image=single)
        assert info["image"]["filled_pixels"] == 1


def test_png_palette_transparency_depth_and_animation():
    def preview(source, clause, **options):
        data = BytesIO()
        source.save(data, format="PNG", **options)
        _, result = generation.generate(f"image 7/0 1 nm/px {clause}", image=data.getvalue())
        return result["image"]["filled_pixels"]

    indexed = Image.new("P", (3, 1))
    indexed.putpalette([0, 0, 0, 255, 255, 255])
    indexed.putdata([1, 0, 1])
    assert preview(indexed, "alpha >= 128", bits=1, transparency=bytes([255, 0])) == 1
    assert preview(indexed, "luma >= 0", bits=1, transparency=bytes([255, 0])) == 1
    assert preview(indexed, "luma >= 128", bits=1, transparency=bytes([255, 1])) == 2
    # The second sample still has the same high byte as the first.
    boundary = np.array([[385, 386, 65535]], dtype=np.uint16)
    assert preview(Image.fromarray(boundary), "luma >= 2") == 2
    with pytest.raises(ValueError, match="single-frame"):
        preview(Image.new("RGB", (2, 1)), "luma >= 0", save_all=True,
                append_images=[Image.new("RGB", (2, 1), "white")])


@pytest.mark.parametrize("mode", ["L", "RGB", "CMYK"])
def test_jpeg_color_modes(mode):
    pixels = np.zeros((8, 16), dtype=np.uint8)
    pixels[:, 8:] = 255
    data = BytesIO()
    Image.fromarray(pixels).convert(mode).save(data, format="JPEG", quality=95)
    _, result = generation.generate("image 7/0 2 nm/px red >= 128", image=data.getvalue())
    assert result["image"]["filled_pixels"] == 64
    assert result["bounds"] == [[16, 0], [32, 16]]
    with pytest.raises(ValueError, match="no alpha"):
        generation.generate("image 7/0 2 nm/px alpha > 0", image=data.getvalue())


def test_prompt_replay_preserves_one_placement_record(tmp_path):
    layout, preview = generation.generate(ZH)
    assert not list(tmp_path.iterdir())
    assert preview == generation.generate(EN)[1]
    assert preview["audit"]["layers"][0]["placed_shapes"] == 6
    assert preview["bounds"] == [[-20, 10], [460, 170]]
    assert len(layout.elements("TOP")) == 1
    assert layout.elements("TOP")[0]["array"] == dict(
        columns=3, rows=2, column_step=(200, 0), row_step=(0, 120)
    )
    target = tmp_path / "array.oas"
    restored, saved = generation.generate(
        preview["resolved_spec"], input_sha256=preview["input_sha256"], output=target,
    )
    assert saved["sha256"] == preview["sha256"] == hashlib.sha256(target.read_bytes()).hexdigest()
    assert restored.top_cells == ["TOP"] and restored.layers == [(7, 0)]
    reference = db.Layout()
    reference.read(str(target))
    assert reference.dbu == pytest.approx(0.001)
    assert {cell.name for cell in reference.each_cell()} == {"PATTERN", "TOP"}
    (instance,) = reference.top_cell().each_inst()
    assert instance.cell.name == "PATTERN" and instance.na * instance.nb == 6
    expected = db.Region()
    for i in range(3):
        for j in range(2):
            x, y = -20 + 200 * i, 10 + 120 * j
            expected.insert(db.Box(x, y, x + 80, y + 40))
    actual = db.Region(reference.top_cell().begin_shapes_rec(reference.find_layer(7, 0)))
    assert (expected ^ actual).is_empty()
    (top,) = gdstk.read_oas(target).top_level()
    assert len(top.references) == 1 and top.references[0].repetition.size == 6
    assert top.area(True)[7, 0] == pytest.approx(0.0192)
    layout.add_cell("LATER")
    assert len(preview["audit"]["cells"]) == 2 and "LATER" not in restored.cell_names


def test_multilayer_recipe_and_flow_have_identical_output(tmp_path):
    spec = json.loads((packaged_assets(tmp_path) / "pattern-array.json").read_bytes())
    _, plan = generation.generate(spec)
    dest = tmp_path / "contacts.oasis"
    job = dict(version=1, operations=[dict(op="generate", spec=spec)], output=str(dest))
    assert flow.validate(job)["limit"] == generation.DEFAULT_LIMIT
    proposal = flow.execute(job, plan=True)
    assert not dest.exists() and proposal["results"] == [plan]
    job["sha256"] = proposal["input_sha256"]
    changed = json.loads(json.dumps(job))
    changed["operations"][0]["spec"]["cells"][0]["elements"][0]["origin"][1] += 1
    with pytest.raises(ValueError, match="fingerprint"):
        flow.execute(changed)
    assert not dest.exists()
    completed = flow.execute(job)
    assert completed["artifact"]["sha256"] == plan["sha256"]
    assert completed["results"][0]["audit"] == plan["audit"]
    previous = dest.read_bytes()
    with pytest.raises(FileExistsError):
        flow.execute(job)
    with pytest.raises(ValueError, match="new files"):
        flow.execute(job, replace=True)
    assert dest.read_bytes() == previous
    check = db.Layout()
    check.read(str(dest))
    for tag, left, bottom, width, height in [((7, 0), 0, 0, 80, 40), ((8, 1), 30, 10, 20, 20)]:
        expected = db.Region()
        for i in range(3):
            for j in range(2):
                x, y = -20 + 200 * i + left, 10 + 120 * j + bottom
                expected.insert(db.Box(x, y, x + width, y + height))
        actual = db.Region(check.top_cell().begin_shapes_rec(check.find_layer(*tag)))
        assert (expected ^ actual).is_empty()


def test_rgba_image_array_independent_geometry_and_crops(tmp_path):
    # Asymmetry, a hole, alpha zero and threshold ties distinguish orientation and polarity.
    gray = np.array([[128, 128, 128, 0, 255], [128, 0, 128, 0, 0],
                     [128, 128, 128, 0, 0], [0, 0, 0, 127, 255]], dtype=np.uint8)
    rgba = np.repeat(gray[:, :, None], 4, axis=2)
    rgba[:, :, 3] = 255
    rgba[0, 4, 3] = 0
    data = BytesIO()
    Image.fromarray(rgba).save(data, format="PNG")
    source = tmp_path / "chip mark.png"
    source.write_bytes(data.getvalue())
    spec = "2x1 image array on layer 67/20, pixel 3 nm, luma threshold 128, light, pitch 21 nm, origin (-17,5) nm"
    _, preview = generation.generate(spec, image=source)
    info = preview["image"]
    assert (info["columns"], info["rows"], info["rectangles"], info["filled_pixels"]) == (5, 4, 5, 9)
    assert info["sha256"] == hashlib.sha256(data.getvalue()).hexdigest()
    target = tmp_path / "marks.oas"
    layout, saved = generation.generate(
        spec, image=source.read_bytes(), output=target, input_sha256=preview["input_sha256"]
    )
    assert saved == dict(preview, file=str(target))
    assert saved["bounds"] == [[-17, 5], [19, 17]]
    assert len(layout.elements("PATTERN")) == 5
    mask = (gray >= 128) & (rgba[:, :, 3] != 0)
    expected = np.concatenate([mask, np.zeros((4, 2), dtype=bool), mask], axis=1)
    restored = Layout.read(target)
    full = raster.to_mask(restored, "TOP", (67, 20), ((-17, 5), (19, 17)), pixel_size=3)
    crop = raster.to_mask(restored, "TOP", (67, 20), ((-14, 5), (16, 14)), pixel_size=3)
    np.testing.assert_array_equal(full, expected)
    np.testing.assert_array_equal(crop, expected[1:, 1:-1])
    independent = db.Layout()
    independent.read(str(target))
    actual = db.Region(independent.cell("TOP").begin_shapes_rec(independent.find_layer(67, 20)))
    ref = db.Region()
    for row, col in np.argwhere(expected):
        x, y = -17 + 3 * int(col), 14 - 3 * int(row)
        ref.insert(db.Box(x, y, x + 3, y + 3))
    assert (actual ^ ref).is_empty()
    dark, _ = generation.generate(spec.replace("light", "dark"), image=source)
    result = raster.to_mask(dark, "PATTERN", (67, 20), ((0, 0), (15, 12)), pixel_size=3)
    np.testing.assert_array_equal(result, (gray < 128) & (rgba[:, :, 3] != 0))


def test_jpeg_job_through_stdin_reuses_the_bundled_binary_reference(tmp_path):
    assets = packaged_assets(tmp_path)
    source = assets / "mona-lisa/mona-lisa.jpg"
    spec = json.loads((assets / "image-array.json").read_bytes())
    target = tmp_path / "picture.oas"
    job = dict(version=1, input=str(source), operations=[dict(op="generate", spec=spec)], output=str(target))

    def invoke(action, ok=True):
        proc = subprocess.run([sys.executable, "-I", "-m", "layouttk.flow", action, "-"],
                              input=json.dumps(job), text=True, capture_output=True)
        assert proc.returncode == (0 if ok else 1), (proc.stdout, proc.stderr)
        return json.loads(proc.stdout)["report"]

    assert invoke("describe")["generate"]["limits"] == generation.LIMITS
    assert invoke("validate")["operations"] == ["generate"]
    preview = invoke("plan")
    assert not target.exists()
    assert preview["results"][0]["image"]["filled_pixels"] == 29_714
    job["sha256"] = "0" * 64
    assert "fingerprint" in invoke("run", False)["message"] and not target.exists()
    job["sha256"] = preview["input_sha256"]
    assert invoke("run")["artifact"]["sha256"] == preview["results"][0]["sha256"]
    reference, actual = db.Layout(), db.Layout()
    reference.read(str(assets / "mona-lisa/mona-lisa.oas"))
    actual.read(str(target))
    baseline = db.Region(reference.top_cell().begin_shapes_rec(reference.find_layer(67, 20)))
    result = db.Region(actual.top_cell().begin_shapes_rec(actual.find_layer(67, 20)))
    assert (result ^ (baseline + baseline.moved(3500, 0))).is_empty()
    assert actual.cell("PORTRAIT").shapes(actual.find_layer(67, 20)).size() == 2667


@pytest.mark.parametrize("extra", [
    {"cell": "TOP"}, {"input": "unused.png"}, {"version": True},
    {"output": "bad.gds"}, {"output": "bad.oas.gz"}, {"output": None}, {"limit": False},
    {"limit": 2**63},
    {"operations": [{"op": "generate", "spec": EN}, {"op": "scan"}]},
    {"operations": [{"op": "generate", "spec": EN, "filename": "x.oas"}]},
    {"operations": [{"op": "generate", "spec": "7/0 rectangle, size 3.5x2 nm"}]},
])
def test_invalid_generation_job_fields(extra):
    job = dict(version=1, operations=[dict(op="generate", spec=EN)])
    with pytest.raises(ValueError):
        flow.validate(job | extra)


def test_flow_rejects_duplicate_dimensions_before_decoding_the_design(tmp_path):
    job = r'''{"version":1, "output":"bad.oas", "operations":[{"op":"generate","spec":{
        "version":1,"name":"MASK","dbu_nm":1,"cells":[{"name":"TOP","elements":[
            {"kind":"circle","layer":[1,0],"center":[0,0],"radius":12,"radius":13}
        ]}]}}]}'''
    proc = subprocess.run([sys.executable, "-I", "-m", "layouttk.flow", "run", "-"],
                          input=job, cwd=tmp_path, text=True, capture_output=True)
    assert proc.returncode == 1
    assert "duplicate JSON field" in json.loads(proc.stdout)["report"]["message"]
    assert not list(tmp_path.iterdir())


def test_invalid_inputs_leave_existing_target_untouched(tmp_path):
    target = tmp_path / "existing.oas"
    target.write_bytes(b"existing")
    for options in [dict(limit=0), dict(limit=True), dict(limit=5), dict(oas_budget_bytes=1),
                    dict(image=b"not requested"), dict(input_sha256="mismatch"), {}]:
        with pytest.raises((OSError, ValueError)):
            generation.generate(EN, output=target, **options)
    assert target.read_bytes() == b"existing" and list(tmp_path.iterdir()) == [target]
    with pytest.raises(ValueError, match="PNG or JPEG"):
        generation.generate("image 1/0 pixel 1 nm dark luma threshold 128", image=b"invalid")
