"""v8 local fixes (Pierre 2026-12-21): Ritual ghost + Augment header
slot-background guard, gem third-row gap-fill + LEVEL label wins,
flicker (keep+mask old pills), Runeshape left column, Sovereign
Alloy mixed-pitch missing-row recovery, Favours lock header."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay, screen_scan, stash_scan as ss
from PIL import Image

def test_mask_pill_rects_erases_pill():
    img = Image.new("RGB", (200, 100), (20, 16, 12))
    for x in range(50, 110):
        for y in range(40, 60):
            img.putpixel((x, y), (255, 215, 94))  # gold pill text
    out = overlay.mask_pill_rects(img, [(48, 38, 112, 62)])
    assert out.getpixel((80, 50)) == (20, 16, 12)
    assert overlay.mask_pill_rects(img, []) is img

def test_smart_scan_keeps_labels():
    src = open(os.path.join(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))),
        "overlay.py")).read()
    smart = src[src.index("def smart_scan"):src.index("def _smart_worker")]
    assert "labels.hide()" not in smart
    assert "mask_pill_rects" in src

def test_missing_row_mixed_pitch_alloy():
    # Runeshape b77f3998: centres pitch 81 (rune rows) then 60
    # (compact), Sovereign Alloy row at 342 dropped by OCR.
    centres = [180, 261, 423, 504, 564, 624, 684]
    rows = [{"name": "x", "rect": (300, c - 10, 200, 20)}
            for c in centres]
    got = screen_scan.missing_printed_row_centers(rows)
    assert any(abs(g - 342) < 2 for g in got), got

def test_printed_left_column():
    rows = [{"name": n, "count": 1, "unit_value": 0.1, "total": 0.1,
             "source": "name", "rect": (322, 180 + i * 81, 224, 27)}
            for i, n in enumerate(["Perfect Chaos Orb",
                                   "Sovereign Alloy"])]
    specs = overlay.label_specs(
        overlay.ctrlf_label_slots(rows, [], 1920, 1080),
        {"chaos": 27.7}, highlight_best=True)
    assert len({sp[0] for sp in specs}) == 1
    assert specs[0][0] > 546 and specs[0][5] == "left", specs

def test_slot_bg_guard_values():
    # Guard threshold sits between measured header/ghost
    # fractions (<=0.102) and real slots (>=0.16): the constant
    # is exercised end-to-end by screenshot scans; here we pin
    # the helper on synthetic navy vs brown cells.
    navy = Image.new("RGB", (60, 60), (10, 10, 40))
    brown = Image.new("RGB", (60, 60), (30, 25, 20))
    assert ss._slot_bg_fraction(navy, (0, 0, 52, 50)) > 0.12
    assert ss._slot_bg_fraction(brown, (0, 0, 52, 50)) < 0.12

if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
