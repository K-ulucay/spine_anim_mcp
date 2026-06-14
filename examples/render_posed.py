"""
Sprite-based pose renderer.

Like verify_render but instead of drawing boxes it pastes each part's actual
sprite (cut from the source PSD) at its FK-solved world position and rotation.
This produces a real posed character image for any animation frame.
"""
import json
import math
import sys
import os

from PIL import Image
from psd_tools import PSDImage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_render import solve_fk  # reuse the FK solver


def load_sprites(psd_path):
    """role -> (PIL image, left, top) from the source PSD."""
    psd = PSDImage.open(psd_path)
    sprites = {}
    for layer in psd:
        img = layer.composite()
        bbox = layer.bbox
        sprites[layer.name] = (img.convert("RGBA"), bbox[0], bbox[1])
    return sprites


def render_posed(data, sprites, anim_name, t, out_path,
                 canvas=(512, 1024), bg=(238, 238, 243, 255)):
    W, H = canvas
    out = Image.new("RGBA", (W, H), bg)

    world = solve_fk(data, anim_name, t)
    skin = data["skins"][0]["attachments"]
    slot_bone = {s["name"]: s["bone"] for s in data["slots"]}

    # draw in slot order (back to front)
    for slot in data["slots"]:
        slot_name = slot["name"]
        bone = slot_bone[slot_name]
        if bone not in world or slot_name not in skin:
            continue
        wx, wy, wr = world[bone]
        att = list(skin[slot_name].values())[0]
        ox, oy = att.get("x", 0), att.get("y", 0)

        sprite, sl, st = sprites.get(slot_name, (None, 0, 0))
        if sprite is None:
            continue

        # rotate sprite by world rotation (Spine +ccw; PIL rotate is +ccw too)
        rotated = sprite.rotate(wr, expand=True, resample=Image.BICUBIC)

        # world position of attachment center (y-up), then to image (y-down)
        rad = math.radians(wr)
        cx = wx + ox * math.cos(rad) - oy * math.sin(rad)
        cy = wy + ox * math.sin(rad) + oy * math.cos(rad)
        ix = cx - rotated.width / 2
        iy = (H - cy) - rotated.height / 2
        out.alpha_composite(rotated, (int(round(ix)), int(round(iy))))

    out.save(out_path)
    return out_path


if __name__ == "__main__":
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    psd = os.path.join(here, "adventurer", "adventurer.psd")
    js = os.path.join(here, "adventurer", "adventurer.json")
    data = json.load(open(js))
    sprites = load_sprites(psd)
    out_dir = os.path.join(here, "adventurer")

    jobs = {
        "walk": [0.0, 0.25, 0.5, 0.75],
        "idle": [0.0, 1.0],
        "run":  [0.0, 0.3],
        "jump": [0.16, 0.5],
        "attack": [0.15, 0.24],
    }
    made = []
    for anim, times in jobs.items():
        for t in times:
            p = os.path.join(out_dir, f"posed_{anim}_{t:.2f}.png")
            render_posed(data, sprites, anim, t, p)
            made.append(p)
    print("rendered", len(made))
