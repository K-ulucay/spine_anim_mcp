"""
PSD -> flat list of PartLayer.

Uses psd-tools when available. Each top-level (or named group) layer whose name
resolves to a known role becomes a PartLayer with pixel bounds and draw order.

A synthetic fallback (`parts_from_spec`) lets tests and PNG-based rigs run
without a real PSD, so the pipeline is exercisable end-to-end offline.
"""
from __future__ import annotations

from .conventions import role_for_layer, PartLayer


def parse_psd(psd_path: str) -> tuple[list[PartLayer], int, int]:
    """Parse a real .psd into (parts, canvas_w, canvas_h)."""
    try:
        from psd_tools import PSDImage  # type: ignore
    except ImportError as e:  # pragma: no cover
        raise RuntimeError(
            "psd-tools is required to parse .psd files. Install with "
            "`pip install psd-tools`."
        ) from e

    psd = PSDImage.open(psd_path)
    canvas_w, canvas_h = psd.width, psd.height
    parts: list[PartLayer] = []
    z = 0
    for layer in psd.descendants():
        if not layer.is_visible():
            continue
        role = role_for_layer(layer.name)
        if role is None:
            continue
        bbox = layer.bbox  # (left, top, right, bottom)
        if bbox is None:
            continue
        left, top, right, bottom = bbox
        parts.append(PartLayer(
            role=role, name=layer.name,
            left=int(left), top=int(top),
            width=int(right - left), height=int(bottom - top),
            z=z,
        ))
        z += 1
    return parts, canvas_w, canvas_h


def parts_from_spec(spec: list[dict], canvas_w: int,
                    canvas_h: int) -> list[PartLayer]:
    """
    Build parts from a plain spec (used by tests and PNG-rig workflows).
    Each dict: {role, left, top, width, height}. Draw order = list order.
    """
    parts: list[PartLayer] = []
    for z, item in enumerate(spec):
        parts.append(PartLayer(
            role=item["role"], name=item.get("name", item["role"]),
            left=item["left"], top=item["top"],
            width=item["width"], height=item["height"], z=z,
        ))
    return parts
