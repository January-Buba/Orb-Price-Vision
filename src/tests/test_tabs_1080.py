"""1080p tab regressions (Pierre 2026-12-21): Ritual ghost pill,
Skill gem last columns, Fragment sparse tab classification."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay, stash_scan as ss
from PIL import Image, ImageDraw

def test_small_cell_ghost_border_leak():
    # 52px ghost cell, offset crop: dim arc + bright border leak
    # (bright 0.006-0.01, p95 ~38) must read ghost; sparse real
    # omen (bright ~0.009, p95 68) must not.
    ghost = Image.new("RGB", (52, 50), (12, 14, 26))
    d = ImageDraw.Draw(ghost)
    d.arc([6, 6, 46, 46], 200, 340, fill=(52, 55, 66), width=3)
    d.line([0, 2, 14, 2], fill=(180, 160, 110), width=2)  # border leak
    _s, b, p = ss._cell_stats(ghost)
    assert p < 60, (b, p)
    assert ss._ghost_dim(ghost, "Omen of Gambling"), (b, p)
    sparse = Image.new("RGB", (52, 50), (16, 20, 58))
    d = ImageDraw.Draw(sparse)
    for x0, y0, x1, y1 in [(7, 36, 25, 10), (25, 10, 44, 21),
                           (14, 43, 40, 28)]:
        d.line([x0, y0, x1, y1], fill=(105, 115, 110), width=2)
    _s, b, p = ss._cell_stats(sparse)
    assert not ss._ghost_dim(sparse, "Omen of Amelioration"), (b, p)

def test_fragment_sparse_tab_is_stash():
    slots = [(86, 325, 52, 50), (-16, 862, 52, 50),
             (167, 912, 52, 50)]
    assert overlay.classify_smart_scan(
        slots, True, 1920, img_height=1080) == "stash"
    # Favours reward grid is inset: still reward with inventory.
    favours = [(200 + c * 54, 270 + r * 54, 52, 50)
               for r in range(4) for c in range(5)]
    assert overlay.classify_smart_scan(
        favours, True, 1920, img_height=1080) == "reward"
    # No inventory: sparse left slots stay reward/printed.
    assert overlay.classify_smart_scan(
        slots, False, 1920, img_height=1080) == "reward"

def test_gem_sweep_bound_covers_12_columns_1080():
    # Bound formula in _gem_grid_sweep: height-based, half-width cap.
    for w, h, last_center in [(1920, 1080, 583), (3440, 1440, 758),
                              (2560, 1440, 758)]:
        assert min(w * 0.52, h * 0.565) > last_center, (w, h)

def test_unique_card_pill_top_right_1080():
    from screen_scan import (unique_collection_crop_image,
                             unique_collection_matches)
    img = Image.new("RGB", (1919, 1079), (20, 16, 12))
    _c, ox, oy, scale = unique_collection_crop_image(img)
    boxes = [("THE", 38, 342, 28, 14), ("EVERLASTING", 70, 342, 88, 14),
             ("GAZE", 162, 342, 36, 14)]
    ocr = lambda c: [(t, (x - ox) * scale, (y - oy) * scale,
                      w * scale, h * scale) for t, x, y, w, h in boxes]
    cats = {"UniqueAccessories": [("The Everlasting Gaze", 0.01)]}
    m = unique_collection_matches(img, cats, ocr_fn=ocr)
    assert len(m) == 1, m
    x, y, w, h = m[0]["rect"]
    pill_right, pill_bottom = x + w + 2, y + h - 1
    # Card x32-215, header bottom ~365: pill right ~209,
    # top ~371 (bottom ~392 at 21px drawn height).
    assert 200 <= pill_right <= 212, m[0]["rect"]
    assert 385 <= pill_bottom <= 398, m[0]["rect"]
