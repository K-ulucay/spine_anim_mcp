"""
Texture atlas writer (libgdx / Spine .atlas format).

Packs each part image into a single atlas page using a simple shelf packer
(good enough for character rigs with a handful of parts) and emits the matching
.atlas text file that spine-runtimes and spine-unity read.

If real per-part PNGs aren't available (e.g. synthetic test rigs), the packer
still emits a correct .atlas describing the regions and a placeholder page sized
to fit them, so downstream import is structurally valid.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class AtlasRegion:
    name: str
    x: int
    y: int
    width: int
    height: int


def shelf_pack(sizes: list[tuple[str, int, int]], padding: int = 2,
               max_width: int = 2048) -> tuple[list[AtlasRegion], int, int]:
    """
    Shelf-pack named (w,h) boxes. Returns (regions, page_w, page_h).
    Boxes are sorted by height descending for tighter shelves.
    """
    ordered = sorted(sizes, key=lambda s: s[2], reverse=True)
    regions: list[AtlasRegion] = []
    x = padding
    y = padding
    shelf_h = 0
    page_w = 0
    for name, w, h in ordered:
        if x + w + padding > max_width and x > padding:
            # new shelf
            y += shelf_h + padding
            x = padding
            shelf_h = 0
        regions.append(AtlasRegion(name=name, x=x, y=y, width=w, height=h))
        x += w + padding
        shelf_h = max(shelf_h, h)
        page_w = max(page_w, x)
    page_h = y + shelf_h + padding

    # round page dimensions up to next power of two (Spine/Unity friendly)
    def _p2(v: int) -> int:
        p = 1
        while p < v:
            p <<= 1
        return p
    return regions, _p2(page_w), _p2(page_h)


def write_atlas(page_name: str, regions: list[AtlasRegion],
                page_w: int, page_h: int) -> str:
    """Emit .atlas text describing one page."""
    lines = [
        page_name,
        f"size:{page_w},{page_h}",
        "filter:Linear,Linear",
        "pma:false",
    ]
    for r in regions:
        lines.append(r.name)
        lines.append(f"  bounds:{r.x},{r.y},{r.width},{r.height}")
    return "\n".join(lines) + "\n"


def compose_png(page_w: int, page_h: int, regions: list[AtlasRegion],
                images: dict[str, "object"] | None, out_path: str) -> None:
    """
    Compose the atlas page PNG. If `images` provides PIL Images per region
    name, they are pasted at their packed positions; otherwise a transparent
    page with labelled solid rectangles is written as a placeholder.
    """
    from PIL import Image, ImageDraw  # local import keeps Pillow optional

    page = Image.new("RGBA", (page_w, page_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(page)
    palette = [(220, 90, 90), (90, 160, 220), (110, 200, 120),
               (210, 180, 90), (170, 120, 210), (90, 200, 200)]
    for i, r in enumerate(regions):
        img = images.get(r.name) if images else None
        if img is not None:
            page.paste(img, (r.x, r.y), img if img.mode == "RGBA" else None)
        else:
            color = palette[i % len(palette)] + (180,)
            draw.rectangle([r.x, r.y, r.x + r.width - 1, r.y + r.height - 1],
                           fill=color)
    page.save(out_path)
