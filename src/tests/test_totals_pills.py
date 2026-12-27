"""Unit tests for labels-only scan results + total-worth pills.

Pure layout + fake-root Overlay state machine; runs anywhere
(keyboard/tkinter stubbed, same pattern as test_auto_hide).

Run:  python -m pytest tests/test_totals_pills.py   (or plain python)
"""
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
for _mod in ("keyboard", "tkinter"):
    sys.modules.setdefault(_mod, types.ModuleType(_mod))

import overlay  # noqa: E402

RATES = {"chaos": 21.7, "exalted": 307.6}


def test_default_config_is_labels_only():
    assert overlay.DEFAULT_CONFIG["show_scan_panel"] is False


def test_total_pill_specs_bottom_of_each_panel():
    stash = {"total_value": 15.03,
             "slots": [{"rect": (100, 200, 70, 70)},
                       {"rect": (800, 900, 70, 70)}],
             "unrecognized_rects": []}
    inv = {"total_value": 0.22,
           "slots": [{"rect": (2600, 800, 70, 70)},
                     {"rect": (3300, 1100, 70, 70)}],
           "unrecognized_rects": [(2600, 1100, 70, 70)]}
    specs = overlay.total_pill_specs(
        [("Stash", stash, (0.13, 0.78), "stash"),
         ("Inventory", inv, (0.82, 0.86), "gold")],
        (3440, 1440), RATES)
    # Stash: fixed anchor just below the panel's yellow bottom
    # border (~0.70h), centered under the panel, same for every
    # tab type regardless of slots (Pierre 2026-12-20
    # image-44aa7ba7: 0.832h hid the highlight-search text).
    assert specs[0] == (int(0.304 * 1440), int(0.725 * 1440),
                        "Stash: 15.03 div", None)
    # Inventory: right of the gold counter, center width-467 so
    # the pill's left edge clears the gold digits
    # (image-44aa7ba7), box center 1176.5 on the gold row, below
    # the grid bottom (1138) so no slot is covered. Style:
    # 15pt font in a fixed 40px box (39px coordinate span, inclusive rect) — same height as the gold
    # counter box (border y1157..1196 on Pierre's screenshot).
    assert specs[1][0] == 3440 - 467 and specs[1][1] == 1176.5
    assert specs[1][3] == (15, 39.0)
    assert specs[1][2].startswith("Inventory: ")


def test_total_pill_specs_fallback_and_clamp():
    specs = overlay.total_pill_specs(
        [("Stash", None, (0.13, 0.78), "stash"),
         ("Inventory", {"total_value": 2.0, "slots": [],
                        "unrecognized_rects": []}, (0.82, 0.86),
          "gold")],
        (3440, 1440), RATES)
    # Stash anchor is fixed, slots or not.
    assert specs[0][0] == int(0.304 * 1440)
    assert specs[0][1] == int(0.725 * 1440)
    # Gold placement is a fixed anchor, slots or not.
    assert specs[1][0] == 3440 - 467 and specs[1][1] == 1176.5
    assert specs[0][2].startswith("Stash: ")
    assert specs[1][2] == "Inventory: 2 div"
    # Slots hard against the bottom edge clamp on-screen.
    low = {"total_value": 1.0, "slots": [{"rect": (10, 1400, 70, 70)}],
           "unrecognized_rects": []}
    (x, y, _text, _style), = overlay.total_pill_specs(
        [("Stash", low, (0.13, 0.74))], (3440, 1440), RATES)
    assert x == 90 and y == 1440 - 12



def test_total_pill_shows_ex_equivalent_screenshot_regression():
    # Pierre 2026-12-20 Expedition tab: pills 6.1+7.6+9.7+3.0 ex and
    # 1.9+7.8 chaos, total pill read "Stash: 12 chaos" and looked
    # wrong (26.4 ex of pills > 12). At live rates (~334 ex and
    # 25.3 chaos per div) 1 chaos ~= 13.2 ex, so the sum really is
    # ~11.7 chaos ~= 154 ex. Total must show both denominations.
    rates = {"chaos": 25.3, "exalted": 334.1}
    total_div = 26.4 / rates["exalted"] + 9.7 / rates["chaos"]
    stash = {"total_value": total_div, "slots": [], "unrecognized_rects": []}
    (x, y, text, style), = overlay.total_pill_specs(
        [("Stash", stash, (0.13, 0.78))], (3440, 1440), rates)
    assert text == "Stash: 12 chaos \u00b7 154 ex", text
    # >= 1 div and < 1 chaos totals stay single-denomination.
    for value, want in [(2.0, "Stash: 2 div"),
                        (5 / rates["exalted"], "Stash: 5.0 ex")]:
        stash = {"total_value": value, "slots": [], "unrecognized_rects": []}
        (_, _, text, _), = overlay.total_pill_specs(
            [("Stash", stash, (0.13, 0.78))], (3440, 1440), rates)
        assert text == want, text

class FakeRoot:
    def __init__(self):
        self.scheduled = {}
        self.cancelled = []
        self.withdrawn = 0
        self._next = 0

    def after(self, ms, callback):
        self._next += 1
        self.scheduled[self._next] = (ms, callback)
        return self._next

    def after_cancel(self, after_id):
        self.cancelled.append(after_id)
        self.scheduled.pop(after_id, None)

    def withdraw(self):
        self.withdrawn += 1

    def run_due(self):
        callbacks = [cb for _ms, cb in self.scheduled.values()]
        self.scheduled.clear()
        for cb in callbacks:
            cb()


class FakeLabels:
    def __init__(self):
        self.hidden = 0
        self.drawn = []

    def hide(self):
        self.hidden += 1

    def draw(self, specs, unrecognized=(), totals=(), frames=()):
        self.drawn.append((specs, unrecognized, totals))


def make_overlay(cfg=None):
    ov = overlay.Overlay.__new__(overlay.Overlay)
    ov.cfg = cfg or {}
    ov.root = FakeRoot()
    ov.labels = FakeLabels()
    ov._auto_hide_token = 0
    ov._auto_hide_armed_at = None
    ov._auto_hide_after_id = None
    ov._panel_bounds = (100, 100, 300, 200)
    ov.shown = []
    ov.show = lambda title, body, **kw: ov.shown.append((title, body, kw))
    return ov


def test_labels_only_draws_pills_arms_hide_no_panel():
    ov = make_overlay()  # show_scan_panel absent -> default off
    totals = [(485, 1004, "Stash: 15.03 div"),
              (2985, 1204, "Inventory: 0.22 div")]
    ov._show_scan_results([("spec",)], [], totals, "Stash scan", "body")
    ov.root.run_due()  # run the scheduled draw; it arms click-hide
    assert ov.shown == []                      # no big panel
    assert ov.labels.drawn == [([("spec",)], [], totals)]
    assert ov._panel_bounds is None            # any click hides
    assert ov._auto_hide_armed_at is not None
    # Click-only by default: no timeout timer is pending, results stay.
    assert ov.root.scheduled == {}
    ov.root.run_due()
    assert ov.labels.hidden == 0
    # A click past the grace period clears labels + pills.
    ov._auto_hide_armed_at = time.monotonic() - 1.0
    ov._on_global_click(250, 200)
    ov.root.run_due()
    assert ov.labels.hidden == 1


def test_labels_only_click_and_esc_hide_pills():
    ov = make_overlay()
    ov._show_scan_results([], [], [(100, 100, "Stash: 1.00 div")],
                          "Stash scan", "body")
    # Run only the draw callback (click-hide armed, no timer).
    draw_id = min(ov.root.scheduled)
    _ms, draw_cb = ov.root.scheduled.pop(draw_id)
    draw_cb()
    assert ov._auto_hide_armed_at is not None
    ov._auto_hide_armed_at = time.monotonic() - 1.0  # past grace
    ov._on_global_click(250, 200)  # would be inside old panel bounds
    ov.root.run_due()
    assert ov.labels.hidden == 1 and ov._auto_hide_armed_at is None
    # Esc path (hide) also clears pills.
    ov._show_scan_results([], [], [(100, 100, "Stash: 1.00 div")],
                          "Stash scan", "body")
    draw_id = min(ov.root.scheduled)
    _ms, draw_cb = ov.root.scheduled.pop(draw_id)
    draw_cb()
    ov.hide()
    assert ov.labels.hidden == 2


def test_show_scan_panel_true_opens_panel_and_pills():
    ov = make_overlay({"show_scan_panel": True})
    totals = [(485, 1004, "Stash: 15.03 div")]
    ov._show_scan_results([], [], totals, "Stash scan", "the body")
    assert ov.shown == [("Stash scan", "the body",
                         {"auto_hide": True})]
    ov.root.run_due()
    assert ov.labels.drawn == [([], [], totals)]


def test_progress_silent_when_labels_only():
    ov = make_overlay()
    ov._progress("Stash scan", "Scanning…")
    assert ov.shown == []
    ov2 = make_overlay({"show_scan_panel": True})
    ov2._progress("Stash scan", "Scanning…")
    assert ov2.shown == [("Stash scan", "Scanning…", {})]


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"{name} PASS")
