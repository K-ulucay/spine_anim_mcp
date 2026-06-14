"""
End-to-end pipeline orchestration.

import_and_animate(psd_path | spec, animations) ->
    <name>.json   (skeleton + animations)
    <name>.atlas  (texture atlas)
    <name>.png    (atlas page)

All file writes are idempotent: same inputs produce byte-identical outputs, and
existing unrelated files in the output dir are never touched.
"""
from __future__ import annotations

import os

from .psd.parser import parse_psd, parts_from_spec
from .spine.builder import build_project
from .spine.writer import write_json
from .anim.generators import GENERATORS, RigMap
from .atlas.writer import shelf_pack, write_atlas, compose_png


def _add_animations(project, rigmap: RigMap, requests: list[dict]) -> list[str]:
    """
    requests: list of {name|type, params?}. `type` selects a generator; the
    optional override `name` renames the produced animation.
    """
    added: list[str] = []
    for req in requests:
        gen_type = req.get("type") or req.get("name")
        if gen_type not in GENERATORS:
            raise ValueError(
                f"Unknown animation type '{gen_type}'. "
                f"Available: {sorted(GENERATORS)}"
            )
        params = req.get("params", {}) or {}
        anim = GENERATORS[gen_type](rigmap, **params)
        if "name" in req and req["name"]:
            anim.name = req["name"]
        project.animations[anim.name] = anim
        added.append(anim.name)
    return added


def build_atlas_files(project, parts, out_dir: str, name: str) -> tuple[str, str]:
    sizes = []
    for slot_atts in project.skin_attachments.values():
        for att_name, att in slot_atts.items():
            sizes.append((att_name, att.width, att.height))
    regions, pw, ph = shelf_pack(sizes)
    atlas_text = write_atlas(f"{name}.png", regions, pw, ph)
    atlas_path = os.path.join(out_dir, f"{name}.atlas")
    png_path = os.path.join(out_dir, f"{name}.png")
    with open(atlas_path, "w", encoding="utf-8") as f:
        f.write(atlas_text)
    compose_png(pw, ph, regions, None, png_path)
    return atlas_path, png_path


def run_pipeline(name: str, parts, canvas_w: int, canvas_h: int,
                 animations: list[dict], out_dir: str) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    project, rigmap = build_project(name, parts, canvas_w, canvas_h)
    added = _add_animations(project, rigmap, animations or [])

    json_text = write_json(project, validate_first=True)
    json_path = os.path.join(out_dir, f"{name}.json")
    with open(json_path, "w", encoding="utf-8") as f:
        f.write(json_text)

    atlas_path, png_path = build_atlas_files(project, parts, out_dir, name)

    return {
        "project_path": json_path,
        "atlas_path": atlas_path,
        "png_path": png_path,
        "animations": added,
        "bone_count": len(project.bones),
        "slot_count": len(project.slots),
    }


def import_and_animate(psd_path: str, animations: list[dict],
                       out_dir: str | None = None, name: str | None = None) -> dict:
    parts, cw, ch = parse_psd(psd_path)
    if not parts:
        raise ValueError(
            "No recognised body-part layers found in PSD. Layers must be named "
            "after roles (head, torso, arm_left, leg_right, ...)."
        )
    base = name or os.path.splitext(os.path.basename(psd_path))[0]
    out = out_dir or os.path.join(os.path.dirname(psd_path), f"{base}_spine")
    return run_pipeline(base, parts, cw, ch, animations, out)


def animate_from_spec(name: str, spec: list[dict], canvas_w: int, canvas_h: int,
                      animations: list[dict], out_dir: str) -> dict:
    """Spec-driven path (no PSD); used for PNG rigs and tests."""
    parts = parts_from_spec(spec, canvas_w, canvas_h)
    return run_pipeline(name, parts, canvas_w, canvas_h, animations, out_dir)
