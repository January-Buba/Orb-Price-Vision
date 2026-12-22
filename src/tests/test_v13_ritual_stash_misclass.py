"""Ritual misclassified as stash (video 5420f9f): clipped duplicate
pills + Stash total in reward. Suspicious detection + label drop."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay

def slot(name, x, y=300, total=0.1):
    return {"name": name, "rect": (x, y, 52, 51),
            "unit_value": total, "total": total, "count": 1}

def test_suspicious_offscreen_and_duplicate():
    assert overlay.stash_result_suspicious(
        [slot("A", -16), slot("B", 300)], 1920)
    assert overlay.stash_result_suspicious(
        [slot("A", 10), slot("A", 320)], 1920)
    # Real stash: distinct names flush left, legit duplicate stacks
    # side by side in the panel.
    assert not overlay.stash_result_suspicious(
        [slot("A", 20), slot("B", 80), slot("A", 140)], 1920)
    assert not overlay.stash_result_suspicious([], 1920)

def test_label_specs_drops_clipped():
    specs = overlay.label_specs(
        [slot("A", -16), slot("A", 320), slot("B", 400)],
        {"chaos": 27.7})
    assert len(specs) == 2, specs
    assert all(s[0] > 0 for s in specs)
