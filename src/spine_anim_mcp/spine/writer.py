"""
Serialise a SpineProject to Spine 4.2 JSON and validate structural invariants
that the runtime reader assumes. Catching these here turns a silent runtime
import failure into a clear, actionable error at generation time.
"""
from __future__ import annotations

import json

from ..spine.schema import SpineProject


class SpineValidationError(ValueError):
    pass


def validate(project: SpineProject) -> None:
    bone_names = {b.name for b in project.bones}

    # 1. Exactly one root (parentless) bone, and it should be named "root".
    roots = [b for b in project.bones if b.parent is None]
    if len(roots) == 0:
        raise SpineValidationError("Skeleton has no root bone (a parentless bone is required).")
    if len(roots) > 1:
        names = ", ".join(b.name for b in roots)
        raise SpineValidationError(f"Skeleton has multiple root bones: {names}. Exactly one is allowed.")

    # 2. Every parent reference must resolve, and must appear before the child.
    seen: set[str] = set()
    for b in project.bones:
        if b.parent is not None and b.parent not in bone_names:
            raise SpineValidationError(f"Bone '{b.name}' references missing parent '{b.parent}'.")
        if b.parent is not None and b.parent not in seen:
            raise SpineValidationError(
                f"Bone '{b.name}' appears before its parent '{b.parent}'. "
                "Bones must be topologically ordered (parents first)."
            )
        seen.add(b.name)

    # 3. No duplicate bone names.
    if len(bone_names) != len(project.bones):
        raise SpineValidationError("Duplicate bone names detected.")

    # 4. Every slot's bone must exist.
    slot_names = set()
    for s in project.slots:
        if s.bone not in bone_names:
            raise SpineValidationError(f"Slot '{s.name}' references missing bone '{s.bone}'.")
        slot_names.add(s.name)

    # 5. Skin attachments must target existing slots.
    for slot_name in project.skin_attachments:
        if slot_name not in slot_names:
            raise SpineValidationError(
                f"Default skin references attachment for unknown slot '{slot_name}'."
            )

    # 6. Animation timelines must target existing bones, and keyframe times
    #    must be non-negative and monotonically increasing per timeline.
    for anim_name, anim in project.animations.items():
        for bt in anim.bones:
            if bt.bone not in bone_names:
                raise SpineValidationError(
                    f"Animation '{anim_name}' targets missing bone '{bt.bone}'."
                )
            for kind, frames in (("rotate", bt.rotate),
                                 ("translate", bt.translate),
                                 ("scale", bt.scale)):
                last = -1.0
                for kf in frames:
                    if kf.time < 0:
                        raise SpineValidationError(
                            f"Animation '{anim_name}' bone '{bt.bone}' {kind} "
                            f"has negative time {kf.time}."
                        )
                    if kf.time < last:
                        raise SpineValidationError(
                            f"Animation '{anim_name}' bone '{bt.bone}' {kind} "
                            f"keyframes out of order at t={kf.time}."
                        )
                    last = kf.time


def write_json(project: SpineProject, validate_first: bool = True) -> str:
    if validate_first:
        validate(project)
    return json.dumps(project.to_json(), indent=2, ensure_ascii=False)
