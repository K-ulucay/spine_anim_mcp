"""
Generate a test PSD whose layers follow the spine-anim-mcp naming convention.

Each body part is a distinct, flat-colored PixelLayer named exactly after its
canonical role (head, neck, chest, torso, hip, arm_upper_left, ...). Parts are
laid out anatomically on a 512x1024 canvas, drawn back-to-front so PSD layer
order == draw order. No real art — solid rounded rectangles — which is exactly
what's needed to validate the rig + animation pipeline (pivots, y-flip, cycles).
"""
from PIL import Image, ImageDraw
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer
from psd_tools.constants import ColorMode

CANVAS_W, CANVAS_H = 512, 1024

# (role, left, top, width, height, RGBA fill). Order = back-to-front draw order.
# Back layers first (arms/legs behind torso), front layers last (head on top).
PARTS = [
    # back arm/leg (character's right side, screen-left, drawn behind body)
    ("arm_upper_right", 150, 300, 55, 140, (120, 90, 200, 255)),
    ("arm_lower_right", 145, 430, 50, 150, (140, 110, 220, 255)),
    ("hand_right",      138, 575, 45, 50,  (160, 130, 235, 255)),
    ("leg_upper_right", 205, 600, 70, 175, (60, 110, 180, 255)),
    ("leg_lower_right", 210, 765, 60, 180, (80, 130, 200, 255)),
    ("foot_right",      198, 935, 80, 40,  (100, 150, 215, 255)),
    # core, back to front
    ("hip",   206, 555, 100, 85,  (90, 90, 100, 255)),
    ("torso", 201, 400, 110, 165, (200, 80, 80, 255)),
    ("chest", 196, 295, 120, 120, (220, 95, 95, 255)),
    ("neck",  236, 248, 40, 55,   (235, 200, 175, 255)),
    ("head",  211, 110, 90, 145,  (245, 210, 185, 255)),
    # front arm/leg (character's left side, screen-right, drawn in front)
    ("leg_upper_left", 240, 600, 70, 175, (70, 130, 210, 255)),
    ("leg_lower_left", 250, 765, 60, 180, (90, 150, 225, 255)),
    ("foot_left",      238, 935, 80, 40,  (110, 170, 235, 255)),
    ("arm_upper_left", 310, 300, 55, 140, (150, 110, 230, 255)),
    ("arm_lower_left", 320, 430, 50, 150, (170, 130, 245, 255)),
    ("hand_left",      327, 575, 45, 50,  (190, 150, 255, 255)),
]


def rounded_part(w, h, fill, radius=12):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = min(radius, w // 2, h // 2)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=fill,
                        outline=(0, 0, 0, 90), width=2)
    return img


def main(out_path="/home/claude/test_assets/hero.psd"):
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    psd = PSDImage.new(mode="RGBA", size=(CANVAS_W, CANVAS_H),
                       color=(0, 0, 0, 0))

    for role, left, top, w, h, fill in PARTS:
        part_img = rounded_part(w, h, fill)
        layer = PixelLayer.frompil(part_img, psd, layer_name=role,
                                   top=top, left=left)
        psd.append(layer)
        # frompil's layer_name isn't persisted in this psd-tools version;
        # set the name explicitly after appending so it round-trips on save.
        layer.name = role

    psd.save(out_path)
    print(f"Saved {out_path}")
    print(f"Canvas: {CANVAS_W}x{CANVAS_H}, {len(PARTS)} named layers")

    # Verify by re-opening and listing layers as the parser will see them.
    reopened = PSDImage.open(out_path)
    print("\nLayers (top of stack first):")
    for layer in reopened:
        bbox = layer.bbox
        print(f"  {layer.name:18s} visible={layer.is_visible()} bbox={bbox}")


if __name__ == "__main__":
    main()
