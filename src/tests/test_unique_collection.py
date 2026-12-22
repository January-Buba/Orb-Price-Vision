"""Unique Collection tab: printed card names priced, ??? ignored.

Regression for Pierre image-30eddcfb (2026-12-20): Coat of Red
card (printed header name) got no pill, stash total <0.01 ex;
the two unowned "???" cards must stay unpriced. OCR is mocked
with word boxes at the screenshot's coordinates (1904x797, the
3440x1440 frame scaled) — no OCR engine needed anywhere.
Run:  python -m pytest tests/test_unique_collection.py
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
for _mod in ("keyboard", "tkinter"):
    sys.modules.setdefault(_mod, types.ModuleType(_mod))

from PIL import Image  # noqa: E402

from screen_scan import (merge_printed_unique_matches,  # noqa: E402
                         unique_collection_crop_image,
                         unique_collection_matches, unique_name_index)

CATEGORIES = {
    "Currency": [("Divine Orb", 1.0), ("Chaos Orb", 0.04)],
    "UniqueArmours": [("Coat of Red", 0.5), ("Coat of Red", 0.6)],
    "UniqueAccessories": [("Headhunter", 400.0)],
    "UniqueWeapons": [("Trade", 9.9)],  # trap: tab label word
}
# Remove the trap from the real index expectations below by using
# a clean copy for match tests; the trap only proves tab labels
# outside/inside the crop are handled by geometry, see test.
CLEAN = {k: list(v) for k, v in CATEGORIES.items()}
CLEAN["UniqueWeapons"] = [("Widowhail", 2.0)]

W, H = 1904, 797  # image-30eddcfb size


def fake_ocr_factory(img, orig_boxes):
    """ocr_fn returning boxes in enhanced-crop coordinates, given
    word boxes in original screenshot coordinates."""
    _crop, ox, oy, scale = unique_collection_crop_image(img)

    def ocr_fn(crop_img):
        return [(t, (x - ox) * scale, (y - oy) * scale,
                 w * scale, h * scale)
                for t, x, y, w, h in orig_boxes]
    return ocr_fn


# Word boxes read off image-30eddcfb: ??? headers at x~72/198,
# COAT OF RED centred on the third card (x~282-400), header row
# y~297; category "0%" labels above; next-row ??? at y~513.
SCREENSHOT_BOXES = [
    ("0%", 60, 120, 20, 10), ("0%", 130, 120, 20, 10),
    ("???", 72, 297, 24, 11),
    ("???", 198, 297, 24, 11),
    ("COAT", 305, 297, 30, 11),
    ("OF", 339, 297, 14, 11),
    ("RED", 357, 297, 22, 11),
    ("???", 72, 513, 24, 11),
    ("???", 198, 513, 24, 11),
    ("???", 329, 513, 24, 11),
]


def test_unique_index_only_uniques_cheapest():
    index = unique_name_index(CATEGORIES)
    assert index["Coat of Red"] == 0.5
    assert index["Headhunter"] == 400.0
    assert "Divine Orb" not in index
    assert "Chaos Orb" not in index


def test_coat_of_red_priced_question_marks_ignored():
    img = Image.new("RGB", (W, H), (20, 16, 12))
    matches = unique_collection_matches(
        img, CLEAN, ocr_fn=fake_ocr_factory(img, SCREENSHOT_BOXES))
    assert [m["name"] for m in matches] == ["Coat of Red"], matches
    m = matches[0]
    assert m["count"] == 1 and m["total"] == 0.5
    x, y, w, h = m["rect"]
    # Pierre (image-f41ebb88): pill top-right inside the card
    # but UNDER the name header on the dark area, never over
    # the name / mid-card. Header glyph centre y~302, header
    # band bottom ~310, pill top ~323 on this geometry.
    pill_right = x + w + 2
    pill_top = y + h - 1 - 28
    assert 390 <= pill_right < 401, m["rect"]
    assert 315 <= pill_top <= 330, m["rect"]


def test_real_screenshot_with_mock_ocr():
    shot = Path.home() / "workspace/user/media_library/image" \
        / "image-30eddcfb.png"
    if not shot.exists():
        return  # repo checkout without Pierre's screenshot
    img = Image.open(shot).convert("RGB")
    assert img.size == (W, H)
    matches = unique_collection_matches(
        img, CLEAN, ocr_fn=fake_ocr_factory(img, SCREENSHOT_BOXES))
    assert [m["name"] for m in matches] == ["Coat of Red"], matches
    # Crop geometry: panel-width, below tab row, above search box.
    crop, ox, oy, scale = unique_collection_crop_image(img)
    assert ox == 0 and oy == int(H * 0.105)
    assert crop.width <= int(H * 0.58) * 2 + 2


def test_adjacent_owned_cards_both_pill():
    img = Image.new("RGB", (W, H), (20, 16, 12))
    boxes = [
        ("HEADHUNTER", 45, 297, 82, 11),      # card 1
        ("???", 198, 297, 24, 11),            # card 2 unowned
        ("COAT", 305, 297, 30, 11),           # card 3
        ("OF", 339, 297, 14, 11),
        ("RED", 357, 297, 22, 11),
    ]
    matches = unique_collection_matches(
        img, CLEAN, ocr_fn=fake_ocr_factory(img, boxes))
    assert [m["name"] for m in matches] == ["Headhunter",
                                            "Coat of Red"], matches
    rights = sorted(m["rect"][0] + m["rect"][2] for m in matches)
    assert rights[0] < 170 < rights[1]  # separate card columns


def test_same_unique_two_rows_two_pills():
    img = Image.new("RGB", (W, H), (20, 16, 12))
    boxes = [b for b in SCREENSHOT_BOXES if b[0] != "???"]
    boxes += [("COAT", 305, 513, 30, 11), ("OF", 339, 513, 14, 11),
              ("RED", 357, 513, 22, 11)]
    matches = unique_collection_matches(
        img, CLEAN, ocr_fn=fake_ocr_factory(img, boxes))
    assert len(matches) == 2, matches
    # Each row's pill anchors under ITS card header:
    # second-row header y~513, pill top ~539.
    tops = sorted(m["rect"][1] + m["rect"][3] - 1 - 28
                  for m in matches)
    assert 315 <= tops[0] <= 330, tops
    assert 531 <= tops[1] <= 546, tops
    result = merge_printed_unique_matches(None, matches)
    assert result["matches"] == [{"name": "Coat of Red", "count": 2,
                                  "unit_value": 0.5, "total": 1.0}]
    assert len(result["slots"]) == 2
    assert result["total_value"] == 1.0


def test_merge_creates_result_and_dedupes_icon():
    printed = [{"name": "Coat of Red", "count": 1,
                "unit_value": 0.5, "total": 0.5,
                "rect": (305, 297, 96, 38)}]
    created = merge_printed_unique_matches(None, printed)
    assert created["total_value"] == 0.5
    assert created["slots"][0]["name"] == "Coat of Red"
    # Icon pass already priced it: no double pill/total.
    existing = {"matches": [{"name": "Coat of Red", "count": 1,
                             "unit_value": 0.5, "total": 0.5}],
                "slots": [{"name": "Coat of Red", "count": 1,
                           "unit_value": 0.5, "total": 0.5,
                           "rect": (300, 320, 90, 90)}],
                "unrecognized_rects": [], "occupied_cells": 1,
                "unmatched_cells": 0, "total_value": 0.5}
    merged = merge_printed_unique_matches(existing, printed)
    assert len(merged["slots"]) == 1
    assert merged["total_value"] == 0.5
    # Printed anchor wins the rect (Beira mid-card icon pill,
    # image-61e17a9c): icon rect (300,320) replaced.
    assert merged["slots"][0]["rect"] == printed[0]["rect"]
    assert merge_printed_unique_matches(None, []) is None


def test_no_uniques_no_matches():
    img = Image.new("RGB", (W, H), (20, 16, 12))
    assert unique_collection_matches(
        img, {"Currency": [("Divine Orb", 1.0)]},
        ocr_fn=lambda crop: [("DIVINE", 10, 10, 50, 12)]) == []


def test_beira_pill_under_header():
    """image-61e17a9c: Beira card x~172-306, header centre
    y~260 (1918x802), pill was mid-card y~382. Printed anchor
    must land top-right under the header (pill top ~280)."""
    img = Image.new("RGB", (1918, 802), (20, 16, 12))
    cats = {"UniqueCharms": [("Beira's Anguish", 0.044)]}
    boxes = [("BEIRA'S", 205, 254, 42, 11),
             ("ANGUISH", 251, 254, 42, 11)]
    matches = unique_collection_matches(
        img, cats, ocr_fn=fake_ocr_factory(img, boxes))
    assert [m["name"] for m in matches] == ["Beira's Anguish"]
    x, y, w, h = matches[0]["rect"]
    pill_right, pill_top = x + w + 2, y + h - 1 - 28
    assert 285 <= pill_right <= 306, matches[0]["rect"]
    assert 272 <= pill_top <= 292, matches[0]["rect"]


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("All unique-collection tests passed.")
