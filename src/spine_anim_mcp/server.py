"""
MCP server for Spine 4.2 procedural animation.

Exposes tools:
  - import_psd_to_spine(psd_path, out_dir?, name?, animations?)
  - animate_existing(skeleton_json_path, animations, out_dir?)
  - list_animation_types()
  - describe_animation_type(type)

The animation engine is deterministic and parameter-driven. `animations` is a
list of {type, name?, params?} requests. See list_animation_types() for the
catalog and each generator's tunable parameters.
"""
from __future__ import annotations

import json
import os

from mcp.server.fastmcp import FastMCP

from .pipeline import import_and_animate, run_pipeline
from .psd.parser import parse_psd
from .anim.generators import GENERATORS, RigMap
from .spine.builder import build_project
from .spine.writer import write_json, validate


mcp = FastMCP("spine-anim")


# Human-readable parameter docs for each generator.
PARAM_DOCS = {
    "idle": {"duration": "cycle seconds (default 2.0)",
             "breath_amp": "vertical breathing px (2.0)",
             "sway_amp": "head sway degrees (1.0)"},
    "walk": {"duration": "cycle seconds (1.0)", "stride": "leg swing deg (28)",
             "arm_swing": "arm swing deg (22)", "bob": "vertical bob px (3)"},
    "run": {"duration": "cycle seconds (0.6)", "stride": "leg swing deg (45)",
            "arm_swing": "arm swing deg (40)", "bob": "bob px (7)",
            "lean": "forward lean deg (8)"},
    "jump": {"duration": "total seconds (0.9)", "crouch": "dip px (18)",
             "rise": "airborne px (40)"},
    "attack": {"duration": "total seconds (0.5)", "windup": "wind-up deg (35)",
               "swing": "strike deg (80)", "hand": "'right' or 'left'"},
    "hit": {"duration": "total seconds (0.35)", "knockback": "recoil px (14)"},
}


@mcp.tool()
def list_animation_types() -> str:
    """List the procedural animation types this server can generate."""
    return json.dumps(sorted(GENERATORS.keys()))


@mcp.tool()
def describe_animation_type(type: str) -> str:
    """Return the tunable parameters and defaults for one animation type."""
    if type not in PARAM_DOCS:
        return json.dumps({"error": f"unknown type '{type}'",
                           "available": sorted(GENERATORS)})
    return json.dumps({"type": type, "params": PARAM_DOCS[type]}, indent=2)


@mcp.tool()
def import_psd_to_spine(psd_path: str, animations: list | None = None,
                        out_dir: str | None = None,
                        name: str | None = None) -> str:
    """
    Convert a layered PSD into a Spine 4.2 project and generate animations.

    psd_path:   path to a .psd whose layers are named after body roles
                (head, torso, arm_left, leg_right, ...).
    animations: list of {type, name?, params?}. If omitted, generates a
                default set: idle + walk.
    Returns JSON with project_path, atlas_path, png_path, animations.
    """
    if animations is None:
        animations = [{"type": "idle"}, {"type": "walk"}]
    result = import_and_animate(psd_path, animations, out_dir, name)
    return json.dumps(result, indent=2)


@mcp.tool()
def animate_existing(skeleton_json_path: str, animations: list,
                     out_dir: str | None = None) -> str:
    """
    Add procedural animations to an EXISTING Spine 4.2 skeleton JSON.

    The skeleton's bones are auto-mapped to canonical roles by name. Bones whose
    names already follow the role convention (head, leg_upper_left, ...) map
    directly; others are ignored by the generators.
    Returns JSON with the updated project path and the animations added.
    """
    from .spine.schema import SpineProject, Bone, Slot
    from .psd.conventions import role_for_layer
    from .anim.generators import ROLE_BONES

    with open(skeleton_json_path, encoding="utf-8") as f:
        data = json.load(f)

    bones = [Bone(name=b["name"], parent=b.get("parent"),
                  x=b.get("x", 0.0), y=b.get("y", 0.0),
                  rotation=b.get("rotation", 0.0)) for b in data.get("bones", [])]
    slots = [Slot(name=s["name"], bone=s["bone"],
                  attachment=s.get("attachment")) for s in data.get("slots", [])]
    project = SpineProject(name=os.path.splitext(
        os.path.basename(skeleton_json_path))[0], bones=bones, slots=slots)

    # Map existing bone names -> roles for the generators.
    role_set = set(ROLE_BONES)
    roles: dict[str, str] = {}
    for b in bones:
        r = role_for_layer(b.name) or (b.name if b.name in role_set else None)
        if r:
            roles[r] = b.name
    rigmap = RigMap(roles=roles)

    added = []
    for req in animations:
        gen_type = req.get("type") or req.get("name")
        if gen_type not in GENERATORS:
            return json.dumps({"error": f"unknown type '{gen_type}'"})
        anim = GENERATORS[gen_type](rigmap, **(req.get("params") or {}))
        if req.get("name"):
            anim.name = req["name"]
        project.animations[anim.name] = anim
        added.append(anim.name)

    out = out_dir or os.path.dirname(skeleton_json_path)
    os.makedirs(out, exist_ok=True)
    out_path = os.path.join(out, f"{project.name}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(write_json(project, validate_first=True))
    return json.dumps({"project_path": out_path, "animations": added}, indent=2)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
