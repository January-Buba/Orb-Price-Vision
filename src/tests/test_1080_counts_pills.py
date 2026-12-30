"""1080p second monitor: stack counts + pill scale (2026-12-21).

Pierre's 1920x1080 shot: 68x Transmutation labelled unit price,
481x Exalted 1.0 ex, stash total 1.11 div — digit templates are
1440p glyphs and correct 1080p digits score ~0.63, under the
0.75 bar. Small cells now use 0.60; OCR tiles scale to canonical
height; pill font/padding scale by height/1440.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import types
for _m in ("keyboard", "tkinter"):
    sys.modules.setdefault(_m, types.ModuleType(_m))

from PIL import Image
import numpy as np
import stash_scan as s
import overlay


def _cell_1080(digits, size=54):
    """Synthetic 1080p cell: template glyphs shrunk to ~7x11 ink."""
    templates = s._digit_templates()
    cell = Image.new("RGB", (size, size), (10, 10, 40))
    a = np.asarray(cell).copy()
    x = 4
    for ch in digits:
        glyph = Image.fromarray(
            (templates[int(ch)].reshape(16, 12) * 255).astype(np.uint8)
        ).resize((7, 11), Image.BILINEAR)
        g = np.asarray(glyph) > 90
        a[3:14, x:x + 7][g] = (240, 240, 240)
        x += 8
    return Image.fromarray(a)


def test_counts_1080():
    for digits in ("68", "481", "22", "8", "21", "35"):
        got = s.read_stack_count(_cell_1080(digits))
        assert got == int(digits), (digits, got)


def test_four_digit_stack_edge():
    for value in (1000, 1119, 1234, 2468, 4999, 5000):
        cell = _cell_1080(str(value))
        assert s.read_stack_count(cell) == value
        assert s._stack_crop(cell, "tl").size == (33, 18)
    cell = _cell_1080("111")
    cell.paste((240, 240, 240), (34, 3, 39, 14))
    assert s.read_stack_count(cell) == 111


def test_ocr_tile_canonical_height():
    crop = Image.new("RGB", (32, 18), (10, 10, 40))  # 1080p crop
    prepped = s._prep_count_crop(crop)
    assert prepped.height >= 88, prepped.size
    crop1440 = Image.new("RGB", (42, 22), (10, 10, 40))
    assert s._prep_count_crop(crop1440).size == (168, 88)


def test_pill_scale_1080():
    # Gold total style: font 15 -> 11 at 1080, box 39 -> 29.25.
    result = {"total_value": 1.0, "slots": []}
    specs = overlay.total_pill_specs(
        [("Inventory", result, (0.5, 0.5), "gold")],
        (1920, 1080), {"chaos": 27.6, "exalted": 350})
    font_size, box_h = specs[0][3]
    assert font_size == 11, specs
    assert abs(box_h - 29.25) < 0.01, specs
    # 1440p unchanged.
    specs = overlay.total_pill_specs(
        [("Inventory", result, (0.5, 0.5), "gold")],
        (3440, 1440), {"chaos": 27.6, "exalted": 350})
    assert specs[0][3][0] == 15, specs
    # Label pill padding parameter.
    assert overlay.label_pill_rect((10, 10, 50, 30), 54, pad=3) == \
        (7, 9, 57, 31)


if __name__ == "__main__":
    test_counts_1080()
    test_ocr_tile_canonical_height()
    test_pill_scale_1080()
    print("test_1080_counts_pills ok")
