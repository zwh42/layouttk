"""Exercise the embedded indexed mesh, independently of the renderer."""
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest

from layouttk import Layer, Layout, SvgClipIndex, write_viewer_3d
from layouttk import flow

FIXTURES = Path(__file__).parent / "fixtures" / "public_layouts"


def model(path):
    html = path.read_text(encoding="utf-8")
    assert "default-src 'none'" in html and "<script src" not in html
    assert "<!--@" not in html and "/*@" not in html
    return json.loads(re.search(r'id="model">(.*?)</script>', html).group(1))


def test_bilingual_3d_guide_examples(tmp_path, monkeypatch):
    docs = Path(__file__).resolve().parents[1] / "docs"

    def examples(language):
        guide = docs / language / "viewer-3d.md"
        return re.findall(r"^```(\w+)\n(.*?)^```$", guide.read_text(encoding="utf-8"), re.M | re.S)

    blocks = examples("en")
    assert blocks == examples("zh-CN")
    stack, job = [json.loads(code) for kind, code in blocks if kind == "json"]
    script, = [code for kind, code in blocks if kind == "python"]
    source = tmp_path / job["input"]
    source.parent.mkdir(parents=True)
    source.write_bytes((FIXTURES / source.name).read_bytes())
    monkeypatch.chdir(tmp_path)
    Path("stack.json").write_text(json.dumps(stack), encoding="utf-8")
    exec(compile(script, "viewer-3d.md", "exec"), {"__name__": "__main__"})
    preview = flow.execute(job, plan=True)
    assert not Path(job["output"]).exists()
    assert flow.execute(job)["results"] == preview["results"]
    python, workflow = model(Path("pair-python.html")), model(Path(job["output"]))
    assert python["stack"] == stack and workflow["stack"] is None
    assert python["layers"] == workflow["layers"]


@pytest.mark.parametrize("filename,cell,layers,count", [
    ("sky130-inv.gds", None, None, 17),
    ("openebl-mzi.oas", None, None, 8),
    ("asap7-stdcell.gds.gz", "DFFHQNx3_ASAP7_75t_R",
     [(n, 0) for n in (2, 7, 10, 16, 17, 18, 19, 20, 21)], 9),
])
def test_3d_caps_match_klayout_on_every_layer(tmp_path, filename, cell, layers, count):
    db = pytest.importorskip("klayout.db")
    source = FIXTURES / filename
    reference = db.Layout()
    reference.read(str(source))
    target = tmp_path / "scene.html"
    top = reference.cell(cell) if cell else reference.top_cell()
    report = write_viewer_3d(Layout.read(source), target, cell=cell, layers=layers)
    data = model(target)
    assert data["cell"] == report["cell"] == top.name
    assert data["dbu_nm"] == pytest.approx(reference.dbu * 1000)
    assert data["stack"] is report["stack"] is None
    assert report["size_bytes"] == target.stat().st_size
    assert len(report["layers"]) == count
    if cell:
        sample = Path(__file__).parents[1] / "docs/en/_extra/asap7-3d.html"
        assert report["shapes"] == 185
        assert data == model(sample)
    assert [m["pair"] for m in data["layers"]] == report["layers"]
    assert report["triangles"] == 2 * sum(len(m["points"]) + len(m["faces"]) for m in data["layers"])
    x0, y0 = map(int, data["origin"])
    for m in data["layers"]:
        tag = reference.layer(*m["pair"])
        expected = db.Region(top.begin_shapes_rec(tag))
        vertices = [db.Point(x + x0, y + y0) for x, y in m["points"]]
        cap = db.Region()
        for face in m["faces"]:
            cap.insert(db.Polygon([vertices[i] for i in face]))
        assert (expected ^ cap).is_empty(), m["pair"]
        assert m["ends"][-1] == len(vertices)


def test_clipped_reflected_hole_and_overlap(tmp_path):
    db = pytest.importorskip("klayout.db")
    mask = db.Layout()
    mask.dbu = 0.0005
    leaf = mask.create_cell("LEAF")
    top = mask.create_cell("TOP")
    metal = mask.layer(7, 3)
    ring = db.Polygon(db.Box(0, 0, 100, 150))
    ring.insert_hole(db.Box(20, 30, 80, 130))
    leaf.shapes(metal).insert(ring)
    leaf.shapes(mask.layer(7, 4)).insert(db.Text("DO NOT EMBED", db.Trans()))
    top.insert(db.CellInstArray(leaf.cell_index(), db.Trans(1, True, -50, -30),
                                db.Vector(160, 0), db.Vector(0, 120), 4, 3))
    top.shapes(metal).insert(db.Box(-40, -30, -10, 70))
    source = tmp_path / "mask.oas"
    mask.write(str(source))
    out = tmp_path / "window.html"
    args = dict(window=((-45, -30), (290, 155)), layers=[Layer(7, 3)],
                stack=[dict(layer=[7, 3], bottom_nm=-8.0, thickness_nm=12.5)])
    layout = Layout.read(source)
    idx = SvgClipIndex.from_file(source, layers=args["layers"])
    preview = write_viewer_3d(idx, **args)
    assert preview == write_viewer_3d(layout, out, **args)
    assert preview["dbu_nm"] == 0.5 and preview["stack"] == args["stack"]
    assert preview["window"] == [-45, -30, 290, 155]
    assert "DO NOT EMBED" not in out.read_text(encoding="utf-8")
    m, = model(out)["layers"]
    vertices = [db.Point(x - 45, y - 30) for x, y in m["points"]]
    expected = db.Region(top.begin_shapes_rec(metal)) & db.Region(db.Box(*preview["window"]))
    actual = db.Region()
    for face in m["faces"]:
        actual.insert(db.Polygon([vertices[i] for i in face]))
    assert (expected ^ actual).is_empty()
    assert not (tmp_path / "empty.html").exists()
    with pytest.raises(ValueError, match="no visible"):
        write_viewer_3d(layout, tmp_path / "empty.html", layers=[(7, 4)])
    with pytest.raises(ValueError, match="resource limits"):
        write_viewer_3d(layout, tmp_path / "empty.html", limit=1)
    assert not (tmp_path / "empty.html").exists()


def test_3d_precision_names_profiles_and_new_files(tmp_path):
    layout = Layout()
    cell = 'X</script><script>alert("cell")</script>雪'
    n = 2**54 + 101
    layout.add_cell(cell)
    layout.add_polygon(cell, (10, 2), [(n, -n), (n+1, -n), (n+1, 7-n), (n, 7-n)])
    layout.add_circle(cell, (2, 1), (n+10, 14-n), 6)
    profile = b"""<layer-properties>
      <properties><source>10/2@1</source><fill-color>#12aAbB</fill-color>
        <name>&lt;/script&gt;&amp;</name></properties>
      <properties><source>2/1@1</source><visible>false</visible></properties>
    </layer-properties>"""
    out = tmp_path / "private.html"
    report = write_viewer_3d(layout, out, lyp=profile)
    assert report["layers"] == [[10, 2]] and report["triangles"] == 12
    assert report["window"] == [n, -n, n+1, 7-n]
    assert write_viewer_3d(layout, lyp=profile, layers=[(2, 1)])["layers"] == [[2, 1]]
    data = model(out)
    assert data["cell"] == cell and data["origin"] == [str(n), str(-n)]
    assert data["size"] == [1, 7]
    assert data["layers"][0]["color"] == "#12AABB"
    assert data["layers"][0]["name"] == "</script>&"
    original = out.read_bytes()
    assert original.count(b"</script>") == 2
    with pytest.raises(FileExistsError):
        write_viewer_3d(layout, out)
    assert out.read_bytes() == original
    layout.add_cell("OTHER")
    with pytest.raises(ValueError, match="unique top"):
        write_viewer_3d(layout)
    with pytest.raises(ValueError, match="fingerprint"):
        write_viewer_3d(layout, cell=cell, lyp=profile, lyp_sha256="stale")


def test_3d_flow_validation_and_cli(tmp_path):
    source = FIXTURES / "sky130-inv.gds"
    step = dict(op="view3d", layers=[[65, 20], [66, 20]], read_layers=True,
                stack=[dict(layer=[65, 20], bottom_nm=100, thickness_nm=25),
                       dict(layer=[66, 20], bottom_nm=0, thickness_nm=50)])
    out = tmp_path / "flow.html"
    job = dict(version=1, input=str(source), output=str(out), operations=[step])
    for bad in (dict(stack=[]), dict(stack=step["stack"]*2), dict(tolerance_dbu=0),
                dict(stack=[step["stack"][0] | {"thickness_nm": False}]),
                dict(window=[[False, 0], [2, 4]]), dict(layers=[])):
        with pytest.raises(ValueError):
            flow.validate(job | dict(operations=[step | bad]))
    for bad in (dict(limit=100001), dict(output="file.svg"), dict(operations=[step, step])):
        with pytest.raises(ValueError):
            flow.validate(job | bad)
    with pytest.raises(ValueError, match="missing 3D stack layer"):
        flow.execute(job | dict(operations=[step | dict(stack=step["stack"][:1])]))
    plan = flow.execute(job, plan=True)
    assert not out.exists()
    with pytest.raises(ValueError, match="fingerprint"):
        flow.execute(job | dict(sha256="wrong"))
    assert not out.exists()
    job["sha256"] = plan["input_sha256"]
    result = subprocess.run(
        [sys.executable, "-m", "layouttk.flow", "run"], input=json.dumps(job), text=True,
        capture_output=True, check=True,
    )
    saved = json.loads(result.stdout)["report"]
    assert saved["results"] == plan["results"]
    report = saved["results"][0]
    assert saved["cell"] == report["cell"] == "sky130_fd_sc_hd__inv_1"
    assert report["layers"] == [[66, 20], [65, 20]]
    assert report["stack"] == step["stack"][::-1]
    assert model(out)["stack"] == report["stack"]
    with pytest.raises(FileExistsError):
        flow.execute(job, replace=True)
