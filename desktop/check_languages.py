"""Check desktop message templates without requiring a GUI or platform SDK."""

import ast
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent


def unique(pairs):
    result = {}
    for key, value in pairs:
        assert key not in result, f"Duplicate translation for {key!r}"
        assert value.strip(), f"Empty translation for {key!r}"
        result[key] = value
    return result


def check_formats(catalog, pattern):
    for source, target in catalog.items():
        assert sorted(re.findall(pattern, source)) == sorted(re.findall(pattern, target)), source


def gtk_messages():
    for path in (ROOT / "linux").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for call in ast.walk(tree):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "tr":
                if isinstance(call.args[0], ast.Constant):
                    yield call.args[0].value


def windows_messages():
    for path in (ROOT / "windows").glob("*.xaml"):
        for item in ElementTree.parse(path).iter():
            for value in item.attrib.values():
                match = re.fullmatch(r"\{local:Tr '([^']+)'\}", value)
                if match:
                    yield match[1]
    # Literal lookups only. F(...) uses .NET composite formatting.
    for path in (ROOT / "windows").glob("*.cs"):
        source = path.read_text(encoding="utf-8")
        for message in re.findall(r'\bT\(("(?:[^"\\]|\\.)*")\)', source):
            yield json.loads(message)


def check_preferences():
    sys.path.insert(0, str(ROOT / "linux"))
    with TemporaryDirectory() as config, patch.dict(os.environ, {
            "XDG_CONFIG_HOME": config, "LAYOUTTK_LANGUAGE": "", "LANGUAGE": "zh_CN:en"}):
        import ui_text as ui

        labels = ui.Labels()
        assert ui.language() == "system" and ui.tr("Polygon") == "多边形"
        assert labels.switch("en") and ui._initial() == "en"
        assert ui.tr("Polygon") == "Polygon"
        with patch.object(os, "replace", side_effect=OSError("read-only")):
            assert not labels.switch("zh-CN") and ui._initial() == "en"
            assert [p.name for p in (Path(config) / "layouttk").iterdir()] == ["language"]
        assert labels.switch("zh-CN", save=False) and ui._initial() == "en"
        assert ui.tr("unmatched.engine.key") == "unmatched.engine.key"
        assert ui.tr("Compare with {}").format("Open") == "与 Open 比较"
        (Path(config) / "layouttk/language").write_text("invalid", encoding="ascii")
        assert ui._initial() == "system"
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(Path(config) / "layouttk/language")}):
            assert not labels.switch("en") and ui.tr("Polygon") == "Polygon"


def main():
    catalog = json.loads((ROOT / "zh-CN.json").read_text(encoding="utf-8"), object_pairs_hook=unique)
    check_formats(catalog, r"\{[^{}]*\}")
    missing = set(gtk_messages()).union(windows_messages()).difference(catalog)
    assert not missing, sorted(missing)
    for path in (ROOT / "macos/Resources").glob("*.lproj/Localizable.strings"):
        entries = re.findall(r'^(".*?") = (".*");$', path.read_text(encoding="utf-8"), re.M)
        strings = unique((json.loads(k), json.loads(v)) for k, v in entries)
        def arguments(text):
            fields = re.findall(r"%(?:(\d+)\$)?((?:ll)?[du@f])", text)
            return sorted((int(pos or i), kind) for i, (pos, kind) in enumerate(fields, 1))

        for key, value in strings.items():
            assert arguments(key) == arguments(value), key
        print(f"{path.parent.name}: {len(strings)} translations")
    check_preferences()
    print(f"GTK and WPF: {len(catalog)} templates, language preferences verified")


if __name__ == "__main__":
    main()
