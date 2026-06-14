"""
End-to-end pipeline test using a synthetic humanoid spec (no real PSD needed).
Builds a 18-bone rig, generates every animation, writes files, and re-loads the
JSON to assert structural correctness.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from spine_anim_mcp.pipeline import animate_from_spec  # noqa: E402
from spine_anim_mcp.spine.writer import validate, SpineValidationError  # noqa: E402
from spine_anim_mcp.spine.schema import SpineProject  # noqa: E402


# A full humanoid, layers positioned roughly anatomically on a 512x1024 canvas.
HUMANOID_SPEC = [
    {"role": "leg_lower_right", "left": 250, "top": 760, "width": 60, "height": 180},
    {"role": "leg_upper_right", "left": 250, "top": 600, "width": 70, "height": 180},
    {"role": "leg_lower_left", "left": 210, "top": 760, "width": 60, "height": 180},
    {"role": "leg_upper_left", "left": 200, "top": 600, "width": 70, "height": 180},
    {"role": "hip", "left": 210, "top": 560, "width": 100, "height": 80},
    {"role": "torso", "left": 205, "top": 400, "width": 110, "height": 180},
    {"role": "chest", "left": 200, "top": 300, "width": 120, "height": 120},
    {"role": "arm_lower_right", "left": 330, "top": 420, "width": 50, "height": 150},
    {"role": "arm_upper_right", "left": 315, "top": 300, "width": 55, "height": 140},
    {"role": "arm_lower_left", "left": 140, "top": 420, "width": 50, "height": 150},
    {"role": "arm_upper_left", "left": 150, "top": 300, "width": 55, "height": 140},
    {"role": "neck", "left": 240, "top": 250, "width": 40, "height": 60},
    {"role": "head", "left": 215, "top": 120, "width": 90, "height": 140},
    {"role": "hand_right", "left": 335, "top": 560, "width": 45, "height": 50},
    {"role": "hand_left", "left": 135, "top": 560, "width": 45, "height": 50},
]

ANIM_REQUESTS = [
    {"type": "idle"},
    {"type": "walk"},
    {"type": "run"},
    {"type": "jump"},
    {"type": "attack", "params": {"hand": "right"}},
    {"type": "hit"},
]


def test_full_pipeline(tmp_dir="/tmp/spine_out"):
    result = animate_from_spec(
        name="hero", spec=HUMANOID_SPEC,
        canvas_w=512, canvas_h=1024,
        animations=ANIM_REQUESTS, out_dir=tmp_dir,
    )
    print("Pipeline result:")
    for k, v in result.items():
        print(f"  {k}: {v}")

    # Files exist
    for key in ("project_path", "atlas_path", "png_path"):
        assert os.path.exists(result[key]), f"missing {key}"

    # JSON parses and has the expected shape
    with open(result["project_path"], encoding="utf-8") as f:
        data = json.load(f)

    assert "skeleton" in data and data["skeleton"]["spine"].startswith("4.2")
    assert len(data["bones"]) == 18, f"expected 18 bones, got {len(data['bones'])}"
    assert len(data["slots"]) == len(HUMANOID_SPEC)
    assert set(data["animations"].keys()) == {
        "idle", "walk", "run", "jump", "attack", "hit"
    }

    # Root is first and parentless
    assert data["bones"][0]["name"] == "root"
    assert "parent" not in data["bones"][0]

    # Every bone parent appears earlier (topological order)
    seen = set()
    for b in data["bones"]:
        if "parent" in b:
            assert b["parent"] in seen, f"{b['name']} before parent {b['parent']}"
        seen.add(b["name"])

    # Walk has antiphase legs: left & right upper-leg first rotate values
    # should have opposite sign at some sampled frame.
    walk = data["animations"]["walk"]["bones"]
    lul = walk["leg_upper_left"]["rotate"]
    lur = walk["leg_upper_right"]["rotate"]
    mid = len(lul) // 4
    assert lul[mid]["value"] * lur[mid]["value"] <= 0, "legs not in antiphase"

    print("\nAll assertions passed.")
    return result


def test_validation_catches_bad_rig():
    bad = SpineProject(name="bad", bones=[], slots=[])
    try:
        validate(bad)
    except SpineValidationError as e:
        print(f"Validation correctly rejected empty rig: {e}")
        return
    raise AssertionError("validator did not catch missing root")


if __name__ == "__main__":
    test_full_pipeline()
    test_validation_catches_bad_rig()
    print("\n=== TESTS PASSED ===")
