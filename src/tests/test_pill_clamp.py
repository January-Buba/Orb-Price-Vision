"""Pills clamp fully on-screen (Ritual left-edge clip 2026-12-21)."""
import sys, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
for _m in ("keyboard", "tkinter"):
    sys.modules.setdefault(_m, types.ModuleType(_m))
from overlay import clamp_pill_left

def test_clamp():
    assert clamp_pill_left(-30, 80, 3440) == 2
    assert clamp_pill_left(100, 80, 3440) == 100
    assert clamp_pill_left(3400, 80, 3440) == 3358
    assert clamp_pill_left(0, 80, 1920) == 2
