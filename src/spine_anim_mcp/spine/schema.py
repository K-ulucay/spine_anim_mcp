"""
Spine 4.2 data model.

This is the single source of truth for what a valid Spine 4.2 project looks like.
Everything else in the pipeline produces instances of these models, and the writer
serialises them to the exact JSON shape that spine-runtimes 4.2 (and spine-unity 4.2)
expects.

Reference: Esoteric Software Spine 4.2 JSON export format.
Field names and nesting MUST match the runtime reader exactly — do not rename.
"""
from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Skeleton structure (bones / slots / attachments)
# ---------------------------------------------------------------------------

class Bone(BaseModel):
    name: str
    parent: Optional[str] = None
    # Local transform relative to parent.
    x: float = 0.0
    y: float = 0.0
    rotation: float = 0.0
    scaleX: float = 1.0
    scaleY: float = 1.0
    shearX: float = 0.0
    shearY: float = 0.0
    length: float = 0.0
    # Spine 4.2 inherit modes: "normal" | "onlyTranslation" |
    # "noRotationOrReflection" | "noScale" | "noScaleOrReflection"
    inherit: str = "normal"

    def to_json(self) -> dict:
        d: dict = {"name": self.name}
        if self.parent is not None:
            d["parent"] = self.parent
        for key in ("x", "y", "rotation", "scaleX", "scaleY",
                    "shearX", "shearY", "length"):
            val = getattr(self, key)
            # Spine omits default values to keep files small; defaults are
            # 0 for translate/rotate/shear/length and 1 for scale.
            default = 1.0 if key in ("scaleX", "scaleY") else 0.0
            if val != default:
                d[key] = round(val, 4)
        if self.inherit != "normal":
            d["inherit"] = self.inherit
        return d


class Slot(BaseModel):
    name: str
    bone: str
    attachment: Optional[str] = None
    # Tint color, 8-char RGBA hex without '#'. Default white opaque.
    color: str = "ffffffff"
    # "normal" | "additive" | "multiply" | "screen"
    blend: str = "normal"

    def to_json(self) -> dict:
        d: dict = {"name": self.name, "bone": self.bone}
        if self.attachment is not None:
            d["attachment"] = self.attachment
        if self.color != "ffffffff":
            d["color"] = self.color
        if self.blend != "normal":
            d["blend"] = self.blend
        return d


class RegionAttachment(BaseModel):
    """A simple rectangular image attachment placed on a slot."""
    name: str                 # attachment name (usually == region/image name)
    path: Optional[str] = None  # atlas region name if different from `name`
    x: float = 0.0            # offset from bone origin
    y: float = 0.0
    rotation: float = 0.0
    scaleX: float = 1.0
    scaleY: float = 1.0
    width: int = 0
    height: int = 0

    def to_json(self) -> dict:
        d: dict = {}
        if self.path is not None and self.path != self.name:
            d["path"] = self.path
        for key in ("x", "y", "rotation", "scaleX", "scaleY"):
            val = getattr(self, key)
            default = 1.0 if key in ("scaleX", "scaleY") else 0.0
            if val != default:
                d[key] = round(val, 4)
        d["width"] = self.width
        d["height"] = self.height
        return d


# ---------------------------------------------------------------------------
# Animation timelines
# ---------------------------------------------------------------------------

class Keyframe(BaseModel):
    """
    One keyframe on a bone timeline.

    `time` is in seconds. `curve` controls interpolation INTO the NEXT frame:
      - None        -> linear
      - "stepped"   -> hold value until next frame
      - [c1,c2,c3,c4] -> bezier control points (Spine packs these inline)
    For simplicity and correctness we support "linear" and "stepped" plus
    a single shorthand "curve": <name> that the builder expands to bezier.
    """
    time: float
    value: Optional[float] = None      # for rotate timelines
    x: Optional[float] = None          # for translate/scale timelines
    y: Optional[float] = None
    curve: Optional[object] = None     # None | "stepped" | [c1,c2,c3,c4]


class BoneTimeline(BaseModel):
    """All timelines belonging to a single bone within one animation."""
    bone: str
    rotate: list[Keyframe] = Field(default_factory=list)
    translate: list[Keyframe] = Field(default_factory=list)
    scale: list[Keyframe] = Field(default_factory=list)

    def _frames_json(self, frames: list[Keyframe], kind: str) -> list[dict]:
        out: list[dict] = []
        for kf in frames:
            entry: dict = {"time": round(kf.time, 5)}
            if kind == "rotate":
                entry["value"] = round(kf.value or 0.0, 4)
            else:  # translate / scale
                if kf.x is not None:
                    entry["x"] = round(kf.x, 4)
                if kf.y is not None:
                    entry["y"] = round(kf.y, 4)
            if kf.curve == "stepped":
                entry["curve"] = "stepped"
            elif isinstance(kf.curve, list):
                entry["curve"] = kf.curve
            out.append(entry)
        return out

    def to_json(self) -> dict:
        d: dict = {}
        if self.rotate:
            d["rotate"] = self._frames_json(self.rotate, "rotate")
        if self.translate:
            d["translate"] = self._frames_json(self.translate, "translate")
        if self.scale:
            d["scale"] = self._frames_json(self.scale, "scale")
        return d


class Animation(BaseModel):
    name: str
    bones: list[BoneTimeline] = Field(default_factory=list)

    def to_json(self) -> dict:
        bones_obj: dict = {}
        for bt in self.bones:
            tl = bt.to_json()
            if tl:
                bones_obj[bt.bone] = tl
        d: dict = {}
        if bones_obj:
            d["bones"] = bones_obj
        return d


# ---------------------------------------------------------------------------
# Top-level project
# ---------------------------------------------------------------------------

class SpineProject(BaseModel):
    name: str
    bones: list[Bone] = Field(default_factory=list)
    slots: list[Slot] = Field(default_factory=list)
    # skin -> slot -> attachment_name -> RegionAttachment
    skin_attachments: dict[str, dict[str, RegionAttachment]] = Field(
        default_factory=dict
    )
    animations: dict[str, Animation] = Field(default_factory=dict)
    spine_version: str = "4.2.00"
    images_path: str = "./images/"

    def to_json(self) -> dict:
        skeleton = {
            "spine": self.spine_version,
            "images": self.images_path,
            "audio": "",
        }
        bones = [b.to_json() for b in self.bones]
        slots = [s.to_json() for s in self.slots]

        # default skin
        default_skin_attachments: dict = {}
        for slot_name, atts in self.skin_attachments.items():
            slot_obj: dict = {}
            for att_name, att in atts.items():
                slot_obj[att_name] = att.to_json()
            default_skin_attachments[slot_name] = slot_obj

        skins = [{
            "name": "default",
            "attachments": default_skin_attachments,
        }]

        animations = {
            name: anim.to_json() for name, anim in self.animations.items()
        }

        return {
            "skeleton": skeleton,
            "bones": bones,
            "slots": slots,
            "skins": skins,
            "animations": animations,
        }
