"""
Draw a real stylized 2D side-view character (not rectangles) and split it into
convention-named body-part layers for the spine-anim-mcp pipeline.

Each part is drawn as an anatomically-shaped, shaded sprite on its own
transparent canvas, then placed at its anatomical position. The result reads as
an actual character so the rig and walk cycle are visually obvious.

Style: a simple flat-shaded adventurer (tunic + boots), side 3/4 view.
"""
import math
import os

from PIL import Image, ImageDraw, ImageFilter
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer

CANVAS_W, CANVAS_H = 512, 1024

# Palette
SKIN = (235, 190, 155, 255)
SKIN_SH = (205, 160, 128, 255)
TUNIC = (70, 120, 160, 255)
TUNIC_SH = (52, 95, 130, 255)
TUNIC_LT = (95, 150, 190, 255)
PANTS = (90, 80, 70, 255)
PANTS_SH = (68, 60, 52, 255)
BOOT = (60, 45, 38, 255)
BOOT_SH = (44, 32, 27, 255)
HAIR = (90, 60, 45, 255)
HAIR_LT = (120, 85, 65, 255)
OUTLINE = (30, 24, 22, 230)


def _canvas(w, h):
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def _outline_from_alpha(img, color=OUTLINE, width=3):
    """Add a soft dark outline by dilating the alpha edge."""
    alpha = img.split()[-1]
    edge = alpha.filter(ImageFilter.MaxFilter(width * 2 + 1))
    outline = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = Image.new("L", img.size, 0)
    # outline = dilated minus original
    from PIL import ImageChops
    ring = ImageChops.subtract(edge, alpha)
    outline.putalpha(ring)
    solid = Image.new("RGBA", img.size, color)
    solid.putalpha(ring)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out = Image.alpha_composite(out, solid)
    out = Image.alpha_composite(out, img)
    return out


def draw_head(w, h):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    # hair back
    d.ellipse([6, 4, w-6, h-18], fill=HAIR)
    # face
    d.ellipse([14, 20, w-10, h-6], fill=SKIN)
    # cheek shadow
    d.ellipse([w-34, 38, w-12, h-16], fill=SKIN_SH)
    # hair top fringe
    d.pieslice([6, 2, w-6, h-2], 180, 360, fill=HAIR)
    d.pieslice([10, 6, w-10, h-10], 195, 320, fill=HAIR_LT)
    # eye (facing right)
    d.ellipse([w-34, 46, w-26, 58], fill=(40, 40, 50, 255))
    # brow
    d.line([w-36, 42, w-24, 40], fill=HAIR, width=3)
    # mouth
    d.line([w-30, h-22, w-20, h-22], fill=SKIN_SH, width=2)
    return _outline_from_alpha(img)


def draw_neck(w, h):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 0, w-4, h], radius=6, fill=SKIN)
    d.rectangle([w-12, 0, w-4, h], fill=SKIN_SH)
    return _outline_from_alpha(img)


def draw_chest(w, h):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    # torso tunic top (shoulders wide, tapering)
    d.polygon([(8, 14), (w-8, 14), (w-16, h-6), (16, h-6)], fill=TUNIC)
    d.polygon([(w//2, 14), (w-8, 14), (w-16, h-6), (w//2, h-6)], fill=TUNIC_SH)
    # collar
    d.polygon([(w//2-16, 14), (w//2+16, 14), (w//2, 40)], fill=SKIN)
    # highlight
    d.line([(20, 26), (24, h-14)], fill=TUNIC_LT, width=4)
    return _outline_from_alpha(img)


def draw_torso(w, h):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8, 0, w-8, h-2], radius=14, fill=TUNIC)
    d.rounded_rectangle([w//2, 0, w-8, h-2], radius=14, fill=TUNIC_SH)
    # belt
    d.rectangle([6, h-20, w-6, h-6], fill=(50, 38, 30, 255))
    d.rectangle([w//2-8, h-20, w//2+8, h-6], fill=(150, 120, 70, 255))
    return _outline_from_alpha(img)


def draw_hip(w, h):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 0, w-6, h-4], radius=10, fill=PANTS)
    d.rounded_rectangle([w//2, 0, w-6, h-4], radius=10, fill=PANTS_SH)
    return _outline_from_alpha(img)


def draw_upper_arm(w, h, shaded=False):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    c = TUNIC_SH if shaded else TUNIC
    d.rounded_rectangle([4, 2, w-4, h-2], radius=min(w, h)//2 - 1, fill=c)
    if not shaded:
        d.line([(8, 8), (10, h-10)], fill=TUNIC_LT, width=3)
    return _outline_from_alpha(img)


def draw_lower_arm(w, h, shaded=False):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    c = SKIN_SH if shaded else SKIN
    d.rounded_rectangle([4, 2, w-4, h-2], radius=min(w, h)//2 - 1, fill=c)
    # sleeve cuff at top
    cuff = TUNIC_SH if shaded else TUNIC
    d.rounded_rectangle([2, 0, w-2, 16], radius=6, fill=cuff)
    return _outline_from_alpha(img)


def draw_hand(w, h, shaded=False):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    c = SKIN_SH if shaded else SKIN
    d.ellipse([2, 2, w-2, h-2], fill=c)
    return _outline_from_alpha(img)


def draw_upper_leg(w, h, shaded=False):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    c = PANTS_SH if shaded else PANTS
    d.rounded_rectangle([4, 2, w-4, h-2], radius=min(w, h)//2 - 1, fill=c)
    return _outline_from_alpha(img)


def draw_lower_leg(w, h, shaded=False):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    c = PANTS_SH if shaded else PANTS
    d.rounded_rectangle([5, 0, w-5, h-2], radius=min(w, h)//2 - 1, fill=c)
    return _outline_from_alpha(img)


def draw_foot(w, h, shaded=False):
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    c = BOOT_SH if shaded else BOOT
    # boot: ankle + forward toe
    d.rounded_rectangle([2, 0, w-14, h-2], radius=6, fill=c)
    d.rounded_rectangle([2, h-16, w-2, h-2], radius=7, fill=c)
    d.line([(4, h-4), (w-4, h-4)], fill=(20, 16, 14, 255), width=2)
    return _outline_from_alpha(img)


# (role, draw_fn, left, top, width, height). Back-to-front order.
# Parts OVERLAP at joints (~18-24px) so bending doesn't open gaps. Pivots in
# conventions.py sit at the top of each limb segment, inside the overlap zone.
PARTS = [
    ("arm_upper_right", lambda: draw_upper_arm(56, 160, shaded=True), 150, 296),
    ("arm_lower_right", lambda: draw_lower_arm(50, 162, shaded=True), 150, 430),
    ("hand_right",      lambda: draw_hand(46, 52, shaded=True),       150, 576),
    ("leg_upper_right", lambda: draw_upper_leg(64, 182, shaded=True), 212, 588),
    ("leg_lower_right", lambda: draw_lower_leg(56, 192, shaded=True), 216, 744),
    ("foot_right",      lambda: draw_foot(78, 52, shaded=True),       206, 922),

    ("hip",   lambda: draw_hip(108, 96),     202, 548),
    ("torso", lambda: draw_torso(116, 180),  198, 392),
    ("chest", lambda: draw_chest(132, 140),  190, 286),
    ("neck",  lambda: draw_neck(40, 62),     236, 242),
    ("head",  lambda: draw_head(104, 152),   204, 102),

    ("leg_upper_left", lambda: draw_upper_leg(66, 182), 236, 588),
    ("leg_lower_left", lambda: draw_lower_leg(58, 192), 244, 744),
    ("foot_left",      lambda: draw_foot(82, 52),       236, 922),
    ("arm_upper_left", lambda: draw_upper_arm(58, 160), 300, 296),
    ("arm_lower_left", lambda: draw_lower_arm(52, 162), 306, 430),
    ("hand_left",      lambda: draw_hand(48, 52),       312, 576),
]


def main(out_path="/home/claude/test_assets2/adventurer.psd"):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    psd = PSDImage.new(mode="RGBA", size=(CANVAS_W, CANVAS_H), color=(0, 0, 0, 0))

    # also composite a flat preview so we can SEE the character
    preview = Image.new("RGBA", (CANVAS_W, CANVAS_H), (235, 235, 240, 255))

    for role, fn, left, top in PARTS:
        sprite = fn()
        w, h = sprite.size
        layer = PixelLayer.frompil(sprite, psd, layer_name=role, top=top, left=left)
        psd.append(layer)
        layer.name = role
        preview.alpha_composite(sprite, (left, top))

    psd.save(out_path)
    preview.save(out_path.replace(".psd", "_flat.png"))
    print(f"Saved {out_path}")
    print(f"Saved flat preview {out_path.replace('.psd', '_flat.png')}")
    print(f"{len(PARTS)} layers, canvas {CANVAS_W}x{CANVAS_H}")


if __name__ == "__main__":
    main()
