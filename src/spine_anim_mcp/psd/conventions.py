"""
Rig conventions.

Defines the canonical humanoid bone hierarchy, how PSD layer names map to
bone roles, and where each bone pivots. Generators consume the role map; the
PSD parser consumes the name aliases.
"""
from __future__ import annotations

from dataclasses import dataclass


# Canonical hierarchy: (role, parent_role). Parents always precede children
# so the emitted bone list is already topologically ordered.
HIERARCHY: list[tuple[str, str | None]] = [
    ("root", None),
    ("hip", "root"),
    ("torso", "hip"),
    ("chest", "torso"),
    ("neck", "chest"),
    ("head", "neck"),
    ("arm_upper_left", "chest"),
    ("arm_lower_left", "arm_upper_left"),
    ("hand_left", "arm_lower_left"),
    ("arm_upper_right", "chest"),
    ("arm_lower_right", "arm_upper_right"),
    ("hand_right", "arm_lower_right"),
    ("leg_upper_left", "hip"),
    ("leg_lower_left", "leg_upper_left"),
    ("foot_left", "leg_lower_left"),
    ("leg_upper_right", "hip"),
    ("leg_lower_right", "leg_upper_right"),
    ("foot_right", "leg_lower_right"),
]

PARENT_OF = {role: parent for role, parent in HIERARCHY}
ALL_ROLES = [role for role, _ in HIERARCHY]


# Layer-name aliases -> canonical role. Lowercased, separators normalised to '_'.
# Accepts common artist naming: "Left Arm", "arm_l", "upperarm.L", etc.
ALIASES: dict[str, str] = {}


def _register(role: str, *names: str) -> None:
    for n in names:
        ALIASES[n] = role


_register("head", "head", "face")
_register("neck", "neck")
_register("chest", "chest", "upper_body", "upperbody")
_register("torso", "torso", "body", "spine", "abdomen", "stomach")
_register("hip", "hip", "hips", "pelvis", "waist")

_register("arm_upper_left", "arm_upper_left", "upperarm_left", "upper_arm_left",
          "arm_l", "left_arm", "leftarm", "upperarm_l", "shoulder_left")
_register("arm_lower_left", "arm_lower_left", "forearm_left", "lower_arm_left",
          "forearm_l", "elbow_left")
_register("hand_left", "hand_left", "hand_l", "left_hand", "lefthand")

_register("arm_upper_right", "arm_upper_right", "upperarm_right",
          "upper_arm_right", "arm_r", "right_arm", "rightarm", "upperarm_r",
          "shoulder_right")
_register("arm_lower_right", "arm_lower_right", "forearm_right",
          "lower_arm_right", "forearm_r", "elbow_right")
_register("hand_right", "hand_right", "hand_r", "right_hand", "righthand")

_register("leg_upper_left", "leg_upper_left", "thigh_left", "upper_leg_left",
          "leg_l", "left_leg", "leftleg", "thigh_l")
_register("leg_lower_left", "leg_lower_left", "shin_left", "calf_left",
          "lower_leg_left", "shin_l", "knee_left")
_register("foot_left", "foot_left", "foot_l", "left_foot", "leftfoot")

_register("leg_upper_right", "leg_upper_right", "thigh_right",
          "upper_leg_right", "leg_r", "right_leg", "rightleg", "thigh_r")
_register("leg_lower_right", "leg_lower_right", "shin_right", "calf_right",
          "lower_leg_right", "shin_r", "knee_right")
_register("foot_right", "foot_right", "foot_r", "right_foot", "rightfoot")


def normalise(layer_name: str) -> str:
    s = layer_name.strip().lower()
    for ch in (" ", "-", ".", "/"):
        s = s.replace(ch, "_")
    while "__" in s:
        s = s.replace("__", "_")
    return s.strip("_")


def role_for_layer(layer_name: str) -> str | None:
    """Resolve a PSD layer name to a canonical role, or None if unrecognised."""
    return ALIASES.get(normalise(layer_name))


# Pivot side: where the bone rotates from, expressed as a fraction of the part's
# bounding box. (0.5, 0.0) means bottom-center; (0.5, 1.0) top-center, etc.
# Limbs pivot at the joint that attaches to the parent.
PIVOT_FRACTION: dict[str, tuple[float, float]] = {
    "root": (0.5, 0.0),
    "hip": (0.5, 0.5),
    "torso": (0.5, 0.0),       # pivots at the waist
    "chest": (0.5, 0.0),
    "neck": (0.5, 0.0),
    "head": (0.5, 0.0),        # pivots at the neck join
    "arm_upper_left": (0.5, 1.0),   # pivots at the shoulder
    "arm_lower_left": (0.5, 1.0),   # pivots at the elbow
    "hand_left": (0.5, 1.0),
    "arm_upper_right": (0.5, 1.0),
    "arm_lower_right": (0.5, 1.0),
    "hand_right": (0.5, 1.0),
    "leg_upper_left": (0.5, 1.0),   # pivots at the hip
    "leg_lower_left": (0.5, 1.0),   # pivots at the knee
    "foot_left": (0.5, 1.0),        # ankle drawn at top-center of boot sprite
    "leg_upper_right": (0.5, 1.0),
    "leg_lower_right": (0.5, 1.0),
    "foot_right": (0.5, 1.0),
}


@dataclass
class PartLayer:
    """A flattened PSD layer resolved to a role, with pixel bounds."""
    role: str
    name: str          # original layer name
    left: int
    top: int
    width: int
    height: int
    z: int             # draw order index (lower = behind)
