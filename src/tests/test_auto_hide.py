"""Unit tests for Ctrl+F auto-hide (click-only by default;
timeout opt-in via label_timeout_enabled).

Pure logic + fake-root Overlay state machine; runs anywhere
(keyboard/tkinter stubbed, same pattern as test_stash_scan).

Run:  python -m pytest tests/test_auto_hide.py   (or plain python)
"""
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
for _mod in ("keyboard", "tkinter"):
    sys.modules.setdefault(_mod, types.ModuleType(_mod))

import overlay  # noqa: E402


def test_settings_defaults_and_validation():
    # Click-only by default: no timeout.
    assert overlay.auto_hide_settings({}) == (0.0, True)
    # Legacy config: previously shipped 10 is ignored without the
    # opt-in flag, so updating never restores the timer.
    assert overlay.auto_hide_settings(
        {"label_timeout_seconds": 10}) == (0.0, True)
    assert overlay.auto_hide_settings(
        {"label_timeout_seconds": 2.5}) == (0.0, True)
    assert overlay.auto_hide_settings(
        {"label_timeout_enabled": False,
         "label_timeout_seconds": 10}) == (0.0, True)
    assert overlay.auto_hide_settings(
        {"hide_on_click": False}) == (0.0, False)
    # Opt-in timeout.
    on = {"label_timeout_enabled": True}
    assert overlay.auto_hide_settings(on) == (10.0, True)
    assert overlay.auto_hide_settings(
        {**on, "label_timeout_seconds": 2.5}) == (2.5, True)
    assert overlay.auto_hide_settings(
        {**on, "label_timeout_seconds": 0}) == (0.0, True)
    assert overlay.auto_hide_settings(
        {**on, "label_timeout_seconds": -5}) == (0.0, True)
    assert overlay.auto_hide_settings(
        {**on, "label_timeout_seconds": "soon"}) == (10.0, True)
    assert overlay.auto_hide_settings(
        {**on, "label_timeout_seconds": float("nan")}) == (10.0, True)


def test_should_hide_on_click():
    bounds = (100, 100, 300, 200)  # panel x/y/w/h
    # Not armed -> never hide.
    assert not overlay.should_hide_on_click(100.0, None, 0, 0, bounds)
    # Grace period: click right after showing is ignored.
    assert not overlay.should_hide_on_click(100.1, 100.0, 0, 0, bounds)
    assert not overlay.should_hide_on_click(100.29, 100.0, 0, 0, bounds)
    # After grace, outside panel -> hide (stash tab swap click).
    assert overlay.should_hide_on_click(100.31, 100.0, 0, 0, bounds)
    assert overlay.should_hide_on_click(105.0, 100.0, 999, 999, bounds)
    # Inside panel -> no hide (buttons/drag keep working), edges incl.
    assert not overlay.should_hide_on_click(105.0, 100.0, 100, 100, bounds)
    assert not overlay.should_hide_on_click(105.0, 100.0, 250, 200, bounds)
    assert not overlay.should_hide_on_click(105.0, 100.0, 399, 299, bounds)
    # Just outside the panel edges -> hide.
    assert overlay.should_hide_on_click(105.0, 100.0, 400, 200, bounds)
    assert overlay.should_hide_on_click(105.0, 100.0, 250, 300, bounds)
    # No known bounds -> any post-grace click hides.
    assert overlay.should_hide_on_click(105.0, 100.0, 250, 200, None)


class FakeRoot:
    def __init__(self):
        self.scheduled = {}   # after_id -> (ms, callback)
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

    def hide(self):
        self.hidden += 1


def make_overlay(cfg=None):
    ov = overlay.Overlay.__new__(overlay.Overlay)
    ov.cfg = cfg or {}
    ov.root = FakeRoot()
    ov.labels = FakeLabels()
    ov._auto_hide_token = 0
    ov._auto_hide_armed_at = None
    ov._auto_hide_after_id = None
    ov._panel_bounds = (100, 100, 300, 200)
    return ov


def test_arm_default_click_only_no_timer():
    # Default and legacy-10 configs arm click-hide with NO timer:
    # results stay until a click (or Esc).
    for cfg in (None, {"label_timeout_seconds": 10}):
        ov = make_overlay(cfg)
        ov._arm_auto_hide()
        assert ov._auto_hide_armed_at is not None
        assert ov.root.scheduled == {}
        ov.root.run_due()
        assert ov.root.withdrawn == 0 and ov.labels.hidden == 0
        assert ov._auto_hide_armed_at is not None


def test_arm_opt_in_timeout_hides_labels_and_panel():
    ov = make_overlay({"label_timeout_enabled": True,
                       "label_timeout_seconds": 10})
    ov._arm_auto_hide()
    assert ov._auto_hide_armed_at is not None
    (ms, _cb), = ov.root.scheduled.values()
    assert ms == 10_000
    ov.root.run_due()  # timer fires
    assert ov.root.withdrawn == 1 and ov.labels.hidden == 1
    assert ov._auto_hide_armed_at is None


def test_timeout_zero_means_no_timer_but_click_still_armed():
    ov = make_overlay({"label_timeout_seconds": 0})
    ov._arm_auto_hide()
    assert ov.root.scheduled == {}
    assert ov._auto_hide_armed_at is not None


def test_rearm_resets_timer_and_stale_expiry_is_noop():
    ov = make_overlay({"label_timeout_enabled": True,
                       "label_timeout_seconds": 10})
    ov._arm_auto_hide()
    first_id = ov._auto_hide_after_id
    stale_token = ov._auto_hide_token
    ov._arm_auto_hide()  # new scan resets
    assert first_id in ov.root.cancelled
    ov._auto_hide_expired(stale_token)  # old timer callback
    assert ov.root.withdrawn == 0
    assert ov._auto_hide_armed_at is not None


def test_click_outside_hides_inside_and_grace_do_not():
    ov = make_overlay()
    ov._arm_auto_hide()
    # Grace period: immediate click ignored, nothing scheduled.
    ov._on_global_click(0, 0)
    assert ov.root.withdrawn == 0
    # Backdate past grace.
    ov._auto_hide_armed_at = time.monotonic() - 1.0
    # Click inside panel: ignored (buttons still work).
    ov._on_global_click(250, 200)
    assert ov.root.withdrawn == 0
    # Click outside (stash tab): schedules hide on main thread.
    ov._on_global_click(50, 50)
    ov.root.run_due()
    assert ov.root.withdrawn == 1 and ov.labels.hidden == 1
    # Further clicks do nothing once hidden/disarmed.
    ov._on_global_click(50, 50)
    ov.root.run_due()
    assert ov.root.withdrawn == 1


def test_hide_disarms_timer():
    ov = make_overlay({"label_timeout_enabled": True,
                       "label_timeout_seconds": 10})
    ov._arm_auto_hide()
    timer_id = ov._auto_hide_after_id
    ov.hide()  # Esc path
    assert timer_id in ov.root.cancelled
    assert ov._auto_hide_armed_at is None
    assert ov.root.withdrawn == 1 and ov.labels.hidden == 1


def test_click_watcher_noop_off_windows():
    if sys.platform == "win32":
        return  # real hook; exercised on Pierre's PC
    watcher = overlay.GlobalClickWatcher(lambda x, y: None)
    assert watcher.start() is False


def test_side_buttons_do_not_hide_labels():
    # Left, right and middle only: side buttons are often push-to-talk.
    assert overlay.GlobalClickWatcher._DOWN_MESSAGES == (0x0201, 0x0204, 0x0207)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"{name} PASS")


def test_dismissed_scan_never_repaints(monkeypatch):
    import threading
    ov=make_overlay()
    ov._scan_token=object()
    monkeypatch.setattr(threading.current_thread(),"opv_scan",ov._scan_token,raising=False)
    ov._show_scan_results([],[],[],"","")
    ov.hide()
    ov.root.run_due()
    assert ov._scan_token is None and ov._auto_hide_armed_at is None
    assert ov.labels.hidden==1


def test_manual_click_clears_both_surfaces_even_during_grace(monkeypatch):
    import live_scan
    ov=make_overlay({"live_ritual":True,"live_runes":False})
    ov._scan_token=object()
    ov.live=live_scan.LiveScan(ov)
    ov.live.shown=("ritual",None,[],{})
    ov.live.view=FakeLabels()
    ov._arm_auto_hide()
    monkeypatch.setattr(live_scan.desktop,"alt_held",lambda:False)
    monkeypatch.setattr(live_scan.desktop,"game_active",lambda:True)
    ov._on_global_click(810,84)
    ov.live.accept_click((1,0,0,1280,720))
    assert ov.labels.hidden==ov.live.view.hidden==1
    assert ov._scan_token is None and ov.live.shown is None
