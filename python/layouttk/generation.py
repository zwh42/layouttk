"""Generate and reopen OASIS in memory, optionally publishing a new file."""

from __future__ import annotations

import json
from os import PathLike
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

from ._native import Layout, _GENERATION_LIMITS, _generate_oasis, _validate_generation

LIMITS = MappingProxyType(_GENERATION_LIMITS)
MAX_IMAGE_BYTES = LIMITS["max_image_bytes"]
DEFAULT_LIMIT = LIMITS["default_limit"]
Spec = dict[str, Any] | str


def example(name: Literal["pattern-array", "image-array"]) -> dict[str, Any]:
    """Read a fresh, editable design from the bundled Skill without file access."""
    from .skill import _files

    if name in ("pattern-array", "image-array"):
        for path, data in _files():
            if path.as_posix() == f"assets/{name}.json":
                return json.loads(data)
    raise ValueError("expected a bundled pattern-array or image-array example")


def _encode(spec: Spec) -> tuple[str, bool]:
    if isinstance(spec, str):
        return spec, True
    if not isinstance(spec, dict):
        raise ValueError("spec must be a version 1 object or a short generation prompt")
    return json.dumps(spec, ensure_ascii=False, allow_nan=False, separators=(",", ":")), False


def validate(spec: Spec, *, has_image: bool = False) -> None:
    """Check syntax and the image binding without reading an image or writing a file."""
    _validate_generation(*_encode(spec), has_image)


def generate(
    spec: Spec,
    *,
    image: str | PathLike[str] | bytes | None = None,
    output: str | PathLike[str] | None = None,
    input_sha256: str | None = None,
    limit: int = DEFAULT_LIMIT,
    oas_budget_bytes: int = LIMITS["default_oas_budget_bytes"],
) -> tuple[Layout, dict[str, Any]]:
    """Return a decoded layout and an independent JSON-ready generation report.

    Pass a v1 design dictionary or a short English or Chinese description.
    For one image element supply a local PNG/JPEG path or immutable encoded bytes.
    Row 0 is at the top. Origin is the lower-left edge of the local pixel grid.
    Light selects channel >= threshold and dark selects channel < threshold.

    Omit output for a preview. Repeat the request with its input_sha256 and a
    fresh .oas/.oasis path to publish the checked bytes without replacement.
    Limit bounds placements and placed shape/text records separately.
    """
    if any(type(n) is not int or not 0 < n < 2**63 for n in (limit, oas_budget_bytes)):
        raise ValueError("generation limits must be positive integers below 2**63")
    text, prompt = _encode(spec)
    if image is not None and not isinstance(image, bytes):
        _validate_generation(text, prompt, True)
        with Path(image).open("rb") as stream:
            image = stream.read(MAX_IMAGE_BYTES + 1)
    layout, data = _generate_oasis(
        text, prompt, image, (limit, oas_budget_bytes), output, input_sha256
    )
    report = json.loads(data)
    if output is not None:
        report["file"] = str(output)
    return layout, report
