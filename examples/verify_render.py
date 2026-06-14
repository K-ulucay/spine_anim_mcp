"""
Headless skeleton verifier.

Loads a generated Spine 4.2 JSON, solves forward kinematics for a given
animation at a given time, and renders bones + attachment boxes to a PNG.
This is how we sanity-check the rig and animations WITHOUT the Spine editor:
if the limbs hang from the right joints and the walk pose looks like a walk,
the coordinate conversion and pivots are correct.
"""
import json
import math
import sys

from PIL import Image, ImageDraw


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sample_timeline(frames, t, kind):
    """Linear-sample a timeline at time t. Returns dict of channel->value."""
    if not frames:
        return {}
    if t <= frames[0]["time"]:
        f = frames[0]
    elif t >= frames[-1]["time"]:
        f = frames[-1]
    else:
        f = frames[0]
        for i in range(len(frames) - 1):
            a, b = frames[i], frames[i + 1]
            if a["time"] <= t <= b["time"]:
                span = b["time"] - a["time"]
                u = 0.0 if span == 0 else (t - a["time"]) / span
                if a.get("curve") == "stepped":
                    u = 0.0
                out = {}
                if kind == "rotate":
                    out["value"] = a.get("value", 0) + u * (b.get("value", 0) - a.get("value", 0))
                else:
                    out["x"] = a.get("x", 0) + u * (b.get("x", 0) - a.get("x", 0))
                    out["y"] = a.get("y", 0) + u * (b.get("y", 0) - a.get("y", 0))
                return out
        f = frames[-1]
    if kind == "rotate":
        return {"value": f.get("value", 0)}
    return {"x": f.get("x", 0), "y": f.get("y", 0)}


def solve_fk(data, anim_name, t):
    """Return dict bone_name -> (world_x, world_y, world_rot_deg)."""
    bones = data["bones"]
    anim = data.get("animations", {}).get(anim_name, {}).get("bones", {})

    world = {}
    for b in bones:
        name = b["name"]
        lx = b.get("x", 0.0)
        ly = b.get("y", 0.0)
        lrot = b.get("rotation", 0.0)

        # apply animation deltas
        tl = anim.get(name, {})
        if "rotate" in tl:
            lrot += sample_timeline(tl["rotate"], t, "rotate").get("value", 0)
        if "translate" in tl:
            tr = sample_timeline(tl["translate"], t, "translate")
            lx += tr.get("x", 0)
            ly += tr.get("y", 0)

        parent = b.get("parent")
        if parent is None:
            wx, wy, wr = lx, ly, lrot
        else:
            pwx, pwy, pwr = world[parent]
            rad = math.radians(pwr)
            wx = pwx + lx * math.cos(rad) - ly * math.sin(rad)
            wy = pwy + lx * math.sin(rad) + ly * math.cos(rad)
            wr = pwr + lrot
        world[name] = (wx, wy, wr)
    return world


def render(data, anim_name, t, out_path, canvas=(512, 1024)):
    W, H = canvas
    img = Image.new("RGBA", (W, H), (24, 26, 32, 255))
    d = ImageDraw.Draw(img)

    # ground line
    d.line([(0, H - 40), (W, H - 40)], fill=(60, 64, 72, 255), width=1)

    world = solve_fk(data, anim_name, t)

    # spine world origin: skeleton (0,0) is at root local; we drew parts in a
    # canvas where y-up from bottom. Convert world (y-up) to image (y-down).
    def to_img(wx, wy):
        return (wx, H - wy)

    # draw attachment boxes (from default skin) at each slot's bone
    skin = data["skins"][0]["attachments"]
    slot_bone = {s["name"]: s["bone"] for s in data["slots"]}
    for slot_name, atts in skin.items():
        bone = slot_bone.get(slot_name)
        if bone not in world:
            continue
        wx, wy, wr = world[bone]
        for att_name, att in atts.items():
            aw, ah = att["width"], att["height"]
            ox, oy = att.get("x", 0), att.get("y", 0)
            # offset rotated into world
            rad = math.radians(wr)
            cx = wx + ox * math.cos(rad) - oy * math.sin(rad)
            cy = wy + ox * math.sin(rad) + oy * math.cos(rad)
            # draw rotated rectangle (4 corners)
            corners = []
            for sx, sy in [(-aw/2, -ah/2), (aw/2, -ah/2), (aw/2, ah/2), (-aw/2, ah/2)]:
                px = cx + sx * math.cos(rad) - sy * math.sin(rad)
                py = cy + sx * math.sin(rad) + sy * math.cos(rad)
                corners.append(to_img(px, py))
            d.polygon(corners, outline=(120, 180, 240, 255), width=2)

    # draw bones as joints + connectors
    for b in data["bones"]:
        name = b["name"]
        wx, wy, wr = world[name]
        parent = b.get("parent")
        if parent and parent in world:
            pwx, pwy, _ = world[parent]
            d.line([to_img(pwx, pwy), to_img(wx, wy)], fill=(220, 120, 90, 255), width=2)
        jx, jy = to_img(wx, wy)
        d.ellipse([jx-3, jy-3, jx+3, jy+3], fill=(250, 210, 90, 255))

    d.text((10, 10), f"{anim_name}  t={t:.2f}s", fill=(230, 230, 230, 255))
    img.save(out_path)
    return out_path


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/test_assets/hero_spine/hero.json"
    data = load(path)
    # render a few key frames per animation into a contact sheet
    jobs = [
        ("idle", [0.0, 0.5, 1.0]),
        ("walk", [0.0, 0.25, 0.5, 0.75]),
        ("jump", [0.0, 0.16, 0.5, 0.74]),
        ("attack", [0.0, 0.15, 0.24, 0.4]),
    ]
    paths = []
    for anim, times in jobs:
        for t in times:
            p = f"/home/claude/test_assets/render_{anim}_{t:.2f}.png"
            render(data, anim, t, p)
            paths.append(p)
    print("rendered", len(paths), "frames")
    for p in paths:
        print(" ", p)
