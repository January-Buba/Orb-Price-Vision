"""Ritual Favours + Essence panel at 1920x1080 (Pierre 2026-12-21,
image-ff5f65bf / image-9aad6026): inventory columns inside 0.72w
stole reward matches/star, overlapping icon pills stacked, unique
bar tuned at 72px cells missed 54px-cell uniques, and the
Runeshape anchor cap dragged centered Essence pills over text."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay, stash_scan as ss

def test_essence_centered_anchor_not_capped():
    rows = [{"name": n, "count": 1, "unit_value": 0.01, "total": 0.01,
             "source": "name", "rect": (400, 340 + i * 30, 260, 20)}
            for i, n in enumerate(["Greater Essence of Sorcery",
                                   "Perfect Essence of the Mind"])]
    slots = overlay.ctrlf_label_slots(rows, [], 1920, 1080)
    # text right 660; pill left edge 660+7.5, NOT capped to 595
    assert all(s["rect"][0] == 681 for s in slots), slots

def test_runeshape_left_anchor_right_of_text():
    rows = [{"name": "Sovereign Alloy", "count": 1, "unit_value": 0.1,
             "total": 0.1, "source": "name", "rect": (322, 300, 224, 27)}]
    slots = overlay.ctrlf_label_slots(rows, [], 1920, 1080)
    assert slots[0]["rect"][0] == 546 + 21, slots

def test_inventory_columns_excluded_16_9():
    icons = [{"name": "Reward", "total": 1, "rect": (400, 600, 107, 161)},
             {"name": "InventoryItem", "total": 5, "rect": (1270, 640, 52, 52)}]
    names = [s["name"] for s in overlay.ctrlf_label_slots([], icons, 1920, 1080)]
    assert names == ["Reward"], names
    # ultrawide unchanged: 0.72w bound
    names = [s["name"] for s in overlay.ctrlf_label_slots([], icons, 3440, 1440)]
    assert "InventoryItem" in names, names

def test_overlapping_icon_pills_deduped():
    icons = [{"name": "A", "total": 1, "rect": (400, 600, 107, 161)},
             {"name": "B", "total": 2, "rect": (410, 610, 107, 161)}]
    slots = overlay.ctrlf_label_slots([], icons, 1920, 1080)
    assert [s["name"] for s in slots] == ["B"], slots

def test_unique_bar_relaxed_small_cells():
    thr54, mar54 = ss._unique_bar((2, 3), 54)
    thr72, mar72 = ss._unique_bar((2, 3), 72)
    assert thr54 < thr72 and mar54 < mar72
    assert ss._unique_bar((2, 3)) == (thr72, mar72)

def test_essence_centered_panel_is_printed():
    rows = [{"name": n, "rect": (400, 430 + i * 32, 260, 20)}
            for i, n in enumerate(["Greater Essence of Sorcery",
                                   "Greater Essence of Command",
                                   "Perfect Essence of the Mind",
                                   "Greater Essence of Haste"])]
    assert overlay.printed_panel_detected(rows, 1920)
    assert overlay.should_skip_reward_icon(rows, 1920)
