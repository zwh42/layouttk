"""UI strings for the GTK shells. Leave engine keys and document data alone."""

import json
import os
import tempfile
from pathlib import Path


def _catalog():
    here = Path(__file__).resolve().parent
    local = here / "zh-CN.json"
    return json.loads((local if local.is_file() else here.parent / "zh-CN.json").read_text(encoding="utf-8"))


ZH = _catalog()
LANGUAGES = ("system", "en", "zh-CN")


def _preference():
    directory = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(directory) / "layouttk" / "language"


def _initial():
    tag = os.environ.get("LAYOUTTK_LANGUAGE")
    if tag not in LANGUAGES:
        try:
            tag = _preference().read_text(encoding="ascii").strip()
        except (OSError, UnicodeError, RuntimeError):
            return "system"
    return tag if tag in LANGUAGES else "system"


def _is_chinese(tag):
    if tag == "system":
        # GNU LANGUAGE can contain a list, e.g. zh_CN:en.
        tag = next((os.environ[key] for key in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
                    if os.environ.get(key)), "en")
    return tag.lower().split(":", 1)[0].replace("_", "-").split(".")[0].split("-")[0] == "zh"


_current = _initial()
_chinese = _is_chinese(_current)


def language():
    return _current


def tr(message):
    return ZH.get(message, message) if _chinese else message


class Labels:
    """Keep only persistent controls. Dialogs translate on creation."""

    def __init__(self):
        self.fields = []

    def bind(self, widget, **properties):
        for name, key in properties.items():
            self.fields.append((widget, name, key))
            widget.set_property(name, tr(key))
        return widget

    def switch(self, tag, save=True):
        global _current, _chinese
        if tag not in LANGUAGES:
            raise ValueError(tag)
        _current, _chinese = tag, _is_chinese(tag)
        for widget, name, key in self.fields:
            widget.set_property(name, tr(key))
        if save:
            temporary = None
            try:
                path = _preference()
                path.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=str(path.parent), delete=False) as f:
                    temporary = f.name
                    f.write(tag.encode("ascii"))
                os.replace(temporary, str(path))
            except (OSError, RuntimeError):
                if temporary:
                    try:
                        os.unlink(temporary)
                    except OSError:
                        pass
                return False
        return True
