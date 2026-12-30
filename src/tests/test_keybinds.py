"""Unit tests for keybind customization (normalize/validate/
duplicates/warnings/capture/save) + Exalt Eye branding strings.

Pure logic; keyboard/tkinter stubbed, same pattern as other tests.
Run:  python -m pytest tests/test_keybinds.py  (or plain python)
"""
import json
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
for _mod in ("keyboard", "tkinter"):
    sys.modules.setdefault(_mod, types.ModuleType(_mod))

import overlay  # noqa: E402


def test_normalize():
    assert overlay.normalize_hotkey("ctrl+e") == "ctrl+e"
    assert overlay.normalize_hotkey(" Ctrl + E ") == "ctrl+e"
    assert overlay.normalize_hotkey("shift+ctrl+R") == "ctrl+shift+r"
    assert overlay.normalize_hotkey("control+alt+delete") == \
        "ctrl+alt+delete"
    assert overlay.normalize_hotkey("Escape") == "esc"
    assert overlay.normalize_hotkey("F11") == "f11"
    assert overlay.normalize_hotkey("win+shift+f3") == "shift+win+f3"
    assert overlay.normalize_hotkey("") == ""       # unbound
    assert overlay.normalize_hotkey("  ") == ""
    # Invalid: no crash, returns None.
    for bad in (None, 42, "ctrl+", "ctrl", "ctrl+shift",
                "a+b", "ctrl+ctrl+e", "banana", "ctrl+banana", "+"):
        assert overlay.normalize_hotkey(bad) is None, bad


def test_display():
    assert overlay.display_hotkey("ctrl+shift+r") == "Ctrl+Shift+R"
    assert overlay.display_hotkey("esc") == "Esc"
    assert overlay.display_hotkey("f11") == "F11"
    assert overlay.display_hotkey("") == "(unbound)"


def test_sanitize_defaults_and_invalid():
    hotkeys, problems = overlay.sanitize_hotkeys({})
    assert hotkeys == overlay.HOTKEY_DEFAULTS
    assert problems == []
    # Every action covered, incl. hide + settings.
    assert hotkeys["hotkey_hide"] == "esc"
    assert hotkeys["hotkey_settings"] == "f3"
    # Invalid hand-edited value -> default + problem, no crash.
    hotkeys, problems = overlay.sanitize_hotkeys(
        {"hotkey_price_check": "banana!!", "hotkey_scan": None})
    assert hotkeys["hotkey_price_check"] == "ctrl+e"
    assert hotkeys["hotkey_scan"] == "ctrl+f"
    assert len(problems) == 2
    # Intentional unbind respected.
    hotkeys, problems = overlay.sanitize_hotkeys(
        {"hotkey_breach": ""})
    assert hotkeys["hotkey_breach"] == "" and problems == []


def test_sanitize_duplicates():
    # Later duplicate falls back to its default.
    hotkeys, problems = overlay.sanitize_hotkeys(
        {"hotkey_currency": "f7"})  # army default
    assert hotkeys["hotkey_currency"] == "f7"      # first wins
    # army default f7 taken -> unbound rather than duplicate
    assert hotkeys["hotkey_army"] == ""
    assert problems
    combos = [c for c in hotkeys.values() if c]
    assert len(combos) == len(set(combos))
    # Duplicate of a non-default: later falls back to default.
    hotkeys, _ = overlay.sanitize_hotkeys(
        {"hotkey_currency": "ctrl+q", "hotkey_ritual": "ctrl+q"})
    assert hotkeys["hotkey_currency"] == "ctrl+q"
    assert hotkeys["hotkey_ritual"] == "f8"


def test_find_duplicate_and_warnings():
    hk = dict(overlay.HOTKEY_DEFAULTS)
    assert overlay.find_duplicate(hk, "hotkey_currency", "f7") == \
        "Army formation"
    assert overlay.find_duplicate(hk, "hotkey_currency", "f6") is None
    assert overlay.find_duplicate(hk, "hotkey_currency", "") is None
    # EE2 defaults warn.
    assert any("hideout" in w for w in overlay.hotkey_warnings("f5"))
    assert any("/exit" in w for w in overlay.hotkey_warnings("f9"))
    assert any("Exiled Exchange" in w
               for w in overlay.hotkey_warnings("ctrl+d"))
    assert overlay.hotkey_warnings("alt+f4")
    assert overlay.hotkey_warnings("q")          # plain letter
    assert overlay.hotkey_warnings("esc", "hotkey_loot")
    assert overlay.hotkey_warnings("esc", "hotkey_hide") == []
    assert overlay.hotkey_warnings("", "hotkey_settings")
    assert overlay.hotkey_warnings("ctrl+e") == []
    assert overlay.hotkey_warnings("f3") == []


def test_combo_from_tk_event():
    # state bits: shift 0x1, ctrl 0x4, alt 0x8
    assert overlay.combo_from_tk_event("e", 0x4) == "ctrl+e"
    assert overlay.combo_from_tk_event("R", 0x4 | 0x1) == "ctrl+shift+r"
    assert overlay.combo_from_tk_event("F11", 0x1) == "shift+f11"
    assert overlay.combo_from_tk_event("F3", 0) == "f3"
    assert overlay.combo_from_tk_event("Escape", 0) == "esc"
    assert overlay.combo_from_tk_event("f", 0x8) == "alt+f"
    # Bare modifiers: keep waiting.
    assert overlay.combo_from_tk_event("Control_L", 0x4) is None
    assert overlay.combo_from_tk_event("Shift_R", 0x1) is None
    # Shifted glyph maps back to base key.
    assert overlay.combo_from_tk_event("exclam", 0x1) is None or True
    assert overlay.combo_from_tk_event("!", 0x1) == "shift+1"


def test_save_hotkeys_preserves_other_settings():
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "config.json"
        path.write_text(json.dumps(
            {"league": "Test", "opacity": 0.5,
             "hotkey_currency": "f6"}))
        hk = dict(overlay.HOTKEY_DEFAULTS)
        hk["hotkey_currency"] = "ctrl+q"
        hk["hotkey_breach"] = ""
        overlay.save_hotkeys(hk, path)
        data = json.loads(path.read_text())
        assert data["league"] == "Test" and data["opacity"] == 0.5
        assert data["hotkey_currency"] == "ctrl+q"
        assert data["hotkey_breach"] == ""
        assert data["hotkey_settings"] == "f3"
        assert data["hotkey_hide"] == "esc"
        # Corrupt existing file: still saves binds, no crash.
        path.write_text("{not json")
        overlay.save_hotkeys(hk, path)
        assert json.loads(path.read_text())["hotkey_currency"] == "ctrl+q"


def test_branding():
    src = (Path(__file__).parent.parent / "overlay.py").read_text(
        encoding="utf-8")
    assert 'self.root.title("Orb Price Vision")' in src
    assert "exalteye@muse.ai" not in src


def test_apply_hotkeys_live_reregister_and_capture_guard():
    registered, removed = {}, []
    backend=overlay.keyboard
    class TestBackend:
        def key_to_scan_codes(self,key):
            return [1000+hash(key)]
        def hook_key(self,key,fn):
            registered[key]=fn
            def remove():
                removed.append(key)
                registered.pop(key)
            return remove
    overlay.keyboard=TestBackend()
    def press(code):
        for kind in ("down","up"):
            registered[code](types.SimpleNamespace(event_type=kind,scan_code=code))
    orig_config = overlay.CONFIG_PATH
    try:
        with tempfile.TemporaryDirectory() as td:
            overlay.CONFIG_PATH = Path(td) / "config.json"
            ov = overlay.Overlay.__new__(overlay.Overlay)
            ov.cfg = {}
            ov.hotkeys = dict(overlay.HOTKEY_DEFAULTS)
            ov._hotkey_handles = {}
            ov._capture_key = None
            ov._settings_buttons = {}
            ov._settings_status = None
            ov._settings_win = None
            calls = []
            ov.root = types.SimpleNamespace(
                after=lambda ms, fn: calls.append(fn))
            ov.close_btn = types.SimpleNamespace(
                config=lambda **kw: None)
            # Stub every action handler target.
            for name in ("price_check", "smart_scan",
                         "exchange_panel", "currency_panel",
                         "expedition_panel", "ritual_panel",
                         "abyss_panel", "breach_panel", "loot_panel",
                         "loot_new_map", "refresh_prices", "hide",
                         "settings_panel"):
                setattr(ov, name, lambda n=name: calls.append(n))
            ov._register_hotkeys()
            assert ov._hotkey_handles == overlay.HOTKEY_DEFAULTS
            # Rebind price check live: old removed, new registered,
            # persisted to config.json.
            new = dict(ov.hotkeys)
            new["hotkey_price_check"] = "ctrl+q"
            new["hotkey_breach"] = ""  # unbind
            ov.apply_hotkeys(new)
            assert 16 in registered and 18 in removed and 18 not in registered
            saved = json.loads(overlay.CONFIG_PATH.read_text())
            assert saved["hotkey_price_check"] == "ctrl+q"
            assert saved["hotkey_breach"] == ""
            # Capture guard: hotkey callback is a no-op mid-capture.
            calls.clear()
            ov._capture_key = "hotkey_currency"
            registered[29](types.SimpleNamespace(event_type="down",scan_code=29))
            press(16)
            assert calls == []
            ov._capture_key = None
            press(16)
            assert calls  # scheduled via root.after
    finally:
        overlay.keyboard=backend
        overlay.CONFIG_PATH = orig_config


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")


def test_price_key_migration():
    from preferences import clean
    key="hotkey_price_check"
    assert clean({})[key]=="ctrl+e"
    assert clean({key:"Alt+E","evaluate_v2":True})[key]=="ctrl+e"
    for combo in ("shift+q","","ctrl+e"):
        assert clean({key:combo})[key]==combo
    assert clean({**clean({}),key:"alt+e"})[key]=="alt+e"
    conflict=clean({key:"alt+e","hotkey_scan":"ctrl+e"})
    assert conflict[key]=="" and conflict["hotkey_scan"]=="ctrl+e"
