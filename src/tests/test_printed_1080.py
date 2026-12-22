"""Runeshape printed pills at 1920x1080 (Pierre 2026-12-21 screenshot
image-3cc41f9d, 1599x899 scaled): book right edge ~576/1920, text
right ~546, pills landed at ~656 (outside book) and a row low.
Anchor/y offsets must scale by height/1440 and cap inside book."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import types
for _m in ('keyboard','tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay

def test_printed_anchor_1080_inside_book():
    rows = [{"name": n, "count": 1, "unit_value": 0.1, "total": 0.1,
             "source": "name", "rect": (322, 180 + i * 81, 224, 27)}
            for i, n in enumerate(["Perfect Orb of Transmutation",
                                   "Sovereign Alloy", "Perfect Exalted Orb"])]
    slots = overlay.ctrlf_label_slots(rows, [], 1920, 1080)
    specs = overlay.label_specs(slots, {"chaos": 27.7, "exalted": 330},
                                highlight_best=True)
    # text right 546; pill LEFT edge = 546 + 10*0.75, one column,
    # right of text, never growing back over it (2026-12-21)
    assert all(sp[0] == 1920 * 0.29 for sp in specs), specs  # capped inside book
    assert all(len(sp) > 5 and sp[5] == "left" for sp in specs), specs
    assert len({sp[0] for sp in specs}) == 1, specs  # one column
    # spec y = text centre + 22*0.75 = centre + 16.5 (was +22)
    for i, sp in enumerate(specs):
        centre = 180 + i * 81 + 13.5
        assert abs(sp[1] - (centre + 16.5)) < 1.5, (i, sp, centre)

def test_printed_anchor_1440_unchanged():
    rows = [{"name": "Farrul's Rune of the Chase", "count": 1,
             "unit_value": 0.1, "total": 0.1, "source": "name",
             "rect": (430, 190, 283, 36)}]
    specs = overlay.label_specs(
        overlay.ctrlf_label_slots(rows, [], 3440, 1440),
        {"chaos": 24.6, "exalted": 326}, highlight_best=True)
    assert specs[0][0] == 713 + 28, specs  # left edge right of text
    assert abs(specs[0][1] - (190 + 18 + 22)) < 0.01, specs

if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
