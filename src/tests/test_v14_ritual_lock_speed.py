"""Ritual lock 4.9ex (video 97fb9ef): both header icons matched,
second-top grid estimate failed. + parallel unique footprints."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import stash_scan as ss

def slot(x, y, w=99, h=148):
    return {"name": "X", "rect": (x, y, w, h)}

def test_both_header_icons_dropped():
    matched = [slot(340, 152, 58, 117),   # coin icon
               slot(837, 152, 58, 117),   # hourglass lock
               slot(311, 273), slot(416, 273), slot(520, 273),
               slot(311, 430), slot(416, 430)]
    kept = ss._drop_header_icons(matched, 1080)
    assert len(kept) == 5, kept
    assert all(s["rect"][1] == 273 or s["rect"][1] == 430 for s in kept)

def test_top_row_gear_kept():
    matched = [slot(311, 273), slot(416, 273), slot(520, 273),
               slot(313, 736, 54, 54), slot(416, 430)]
    assert len(ss._drop_header_icons(matched, 1080)) == 5
