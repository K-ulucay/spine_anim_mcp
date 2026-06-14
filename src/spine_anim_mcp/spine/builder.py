"""
Build a SpineProject skeleton from resolved PSD part layers.

Coordinate systems
------------------
PSD: origin top-left, +y DOWN.
Spine: origin bottom-left (skeleton origin at the feet, conventionally), +y UP.
We flip y when converting. The skeleton root sits at (0,0); every bone is placed
in WORLD space first (from its part's pivot), then converted to a LOCAL transform
relative to its parent so the JSON stores parent-relative offsets as Spine expects.
"""
from __future__ import annotations

from ..psd.conventions import (
    HIERARCHY, PARENT_OF, PIVOT_FRACTION, PartLayer,
)
from ..anim.generators import RigMap
from ..spine.schema import (
    Bone, RegionAttachment, Slot, SpineProject,
)


def _pivot_world(part: PartLayer, canvas_h: int) -> tuple[float, float]:
    """World-space pivot point of a part, in Spine coords (+y up)."""
    fx, fy = PIVOT_FRACTION[part.role]
    px = part.left + fx * part.width
    # PSD y down -> Spine y up
    py_psd = part.top + (1.0 - fy) * part.height
    py = canvas_h - py_psd
    return px, py


def build_project(name: str, parts: list[PartLayer],
                  canvas_w: int, canvas_h: int) -> tuple[SpineProject, RigMap]:
    by_role = {p.role: p for p in parts}

    # World pivot per present role. Absent intermediate bones are synthesised
    # at the midpoint between their nearest present ancestor and descendant.
    world: dict[str, tuple[float, float]] = {}
    for role, part in by_role.items():
        world[role] = _pivot_world(part, canvas_h)

    # Ensure structural bones exist even if no art layer is provided.
    for role, _parent in HIERARCHY:
        if role in world:
            continue
        if role == "root":
            world["root"] = (canvas_w / 2.0, 0.0)
        elif role in by_role:
            world[role] = _pivot_world(by_role[role], canvas_h)
        # else: synthesise lazily below once parents resolved.

    # Synthesise any still-missing bone at its parent's position (a zero-length
    # passthrough bone). This keeps the hierarchy intact for animation.
    for role, parent in HIERARCHY:
        if role not in world:
            p = parent
            while p is not None and p not in world:
                p = PARENT_OF.get(p)
            world[role] = world.get(p, (canvas_w / 2.0, 0.0))

    # Convert world pivots to local (parent-relative) transforms.
    bones: list[Bone] = []
    for role, parent in HIERARCHY:
        wx, wy = world[role]
        if parent is None:
            lx, ly = wx, wy
        else:
            pwx, pwy = world[parent]
            lx, ly = wx - pwx, wy - pwy
        bones.append(Bone(name=role, parent=parent, x=round(lx, 3),
                          y=round(ly, 3)))

    # Slots + region attachments, in PSD draw order (z ascending = back to front).
    slots: list[Slot] = []
    skin: dict[str, dict[str, RegionAttachment]] = {}
    for part in sorted(parts, key=lambda p: p.z):
        slot_name = part.role
        slots.append(Slot(name=slot_name, bone=part.role,
                          attachment=part.role))
        # Attachment is centered on the part; offset from bone pivot to part center.
        cx = part.left + part.width / 2.0
        cy_psd = part.top + part.height / 2.0
        cy = canvas_h - cy_psd
        bwx, bwy = world[part.role]
        att = RegionAttachment(
            name=part.role,
            x=round(cx - bwx, 3),
            y=round(cy - bwy, 3),
            width=part.width,
            height=part.height,
        )
        skin.setdefault(slot_name, {})[part.role] = att

    project = SpineProject(name=name, bones=bones, slots=slots,
                           skin_attachments=skin)

    # Rest world pivots and segment lengths, for IK-based generators.
    rest = {role: (round(world[role][0], 3), round(world[role][1], 3))
            for role, _ in HIERARCHY}
    import math as _math

    def _seg_len(a: str, b: str) -> float:
        ax, ay = world[a]
        bx, by = world[b]
        return _math.hypot(bx - ax, by - ay)

    lengths: dict[str, float] = {}
    for upper, lower, foot in (
        ("leg_upper_left", "leg_lower_left", "foot_left"),
        ("leg_upper_right", "leg_lower_right", "foot_right"),
    ):
        lengths[upper] = _seg_len(upper, lower)
        lengths[lower] = _seg_len(lower, foot)

    rigmap = RigMap(roles={role: role for role, _ in HIERARCHY},
                    rest=rest, lengths=lengths)
    return project, rigmap
