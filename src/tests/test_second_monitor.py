import os, sys
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import screen_scan

def test_env_bbox_second_monitor():
    with mock.patch.dict(os.environ, {"EXALT_EYE_MONITOR_BBOX": "3440,0,1920,1080"}):
        assert screen_scan._env_monitor_bbox() == (3440, 0, 5360, 1080)

def test_env_bbox_negative_origin():
    with mock.patch.dict(os.environ, {"EXALT_EYE_MONITOR_BBOX": "-1920,0,1920,1080"}):
        assert screen_scan._env_monitor_bbox() == (-1920, 0, 0, 1080)

def test_capture_uses_bbox_and_origin():
    from PIL import Image, ImageGrab
    seen = {}
    def fake_grab(bbox=None, all_screens=False):
        seen.update(bbox=bbox, all_screens=all_screens)
        return Image.new("RGB", (1920, 1080))
    with mock.patch.object(ImageGrab, "grab", fake_grab), \
         mock.patch.dict(os.environ, {"EXALT_EYE_MONITOR_BBOX": "3440,0,1920,1080"}):
        img = screen_scan.capture_screen()
    assert img.size == (1920, 1080)
    assert seen == {"bbox": (3440, 0, 5360, 1080), "all_screens": True}
    assert screen_scan.capture_origin() == (3440, 0, 1920, 1080)

def test_1080_geometry_scale():
    import stash_scan
    scale = 1080 / stash_scan._REF_H
    assert scale == 0.75
    assert stash_scan.REWARD_GEOMETRY[0] * scale == 54.0

if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            f(); print("ok", n)
