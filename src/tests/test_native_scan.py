import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pytest
import native_scan
import stash_scan


def test_native_scan_equivalence():
    if not native_scan.scanner():
        pytest.skip("Optional native module missing")
    rng=np.random.default_rng(42)
    for h,w in ((1,1),(3,10),(40,53),(41,78),(125,107),(244,322)):
        for k in (1,3,5,11,15,23):
            for p in (0,.005,.05,.35,1):
                mask=rng.random((h,w))<p
                expected=stash_scan._label_components(stash_scan._binary_closing(mask,k)[::3,::3])
                assert native_scan.components(mask,k)==expected


def test_native_color_equivalence():
    if not native_scan.scanner():
        pytest.skip("Optional native module missing")
    for channels in (3,4):
        rgb=np.random.default_rng(42).integers(0,256,(520,551,channels),dtype=np.uint8)
        mask=stash_scan._slot_bg_mask_array(rgb)
        assert np.array_equal(native_scan.background(rgb),mask)
        ii=np.pad(mask.cumsum(0).cumsum(1),((1,0),(1,0)))
        assert np.array_equal(native_scan.background(rgb,True),ii)

def test_native_ritual_and_navy():
    from PIL import Image
    if not native_scan.scanner():
        pytest.skip("Optional native module missing")
    a=np.zeros((100,100,3),dtype=np.uint8)
    a[:10,:10,2]=33
    a[:10,10:20,2]=23
    a[:10,20:30,0]=55
    boxes=[(i,0,i+10,10) for i in range(0,40,10)]
    assert native_scan.occupied(Image.fromarray(a),boxes).tolist()==[True,True,True,False]
    expected=np.zeros((100,100),bool)
    expected[:10,:20]=True
    assert np.array_equal(native_scan.background(a,navy=True),expected)
    assert np.array_equal(native_scan.background(a,True,True),np.pad(expected.cumsum(0).cumsum(1),((1,0),(1,0))))


def test_mirror_confidence():
    assert not stash_scan.trusted_currency("Mirror of Kalandra",.74)
    assert stash_scan.trusted_currency("Mirror of Kalandra",.97)
    assert stash_scan.trusted_currency("Chaos Orb",.77)

def test_dim_reward_requires_shape_and_edges():
    from PIL import Image
    import panels
    rng=np.random.default_rng(2026)
    templates=[Image.fromarray(rng.integers(10,210,(32,32,3),dtype=np.uint8)) for _ in range(3)]
    matrix=np.stack([stash_scan._to_vector(t) for t in templates])
    faint=templates[1].convert("L").point(lambda x:x//3).convert("RGB")
    assert panels.dim_gear(faint,["a","b","c"],matrix,[0,1,2])[0]=="b"
    assert not panels.dim_gear(Image.new("RGB",(32,32),"black"),["a","b","c"],matrix,[0,1,2])


def test_integral_cache_keeps_only_last_two_frames(monkeypatch):
    from PIL import Image
    cache = {}
    monkeypatch.setattr(stash_scan, "_SLOT_BG_II_CACHE", cache)
    frames = [Image.new("RGB", (43, 7), (0, 0, b)) for b in (22, 23, 114, 115)]
    tables = [stash_scan._slot_bg_integral(frame)[0] for frame in frames]
    assert [table[-1, -1] for table in tables] == [0, 301, 301, 0]
    assert list(cache) == [id(frame) for frame in frames[-2:]]
    assert stash_scan._slot_bg_integral(frames[-2])[0] is tables[-2]


def test_empty_reward_panel_needs_no_integral(monkeypatch):
    from PIL import Image
    monkeypatch.setattr(stash_scan, "_slot_bg_integral",
                        lambda img: pytest.fail("No slots to refine"))
    assert stash_scan.detect_slots(Image.new("RGB", (640, 360)), include_unsnapped=True) == []


@pytest.mark.parametrize("channels", [3, 4])
def test_navy_integral_odd_rows(channels):
    if not native_scan.scanner():
        pytest.skip("Optional native module missing")
    rgb = np.random.default_rng(31).integers(0, 128, (37, 83, channels), dtype=np.uint8)
    r, g, b = rgb[:, :, :3].astype(np.int16).transpose(2, 0, 1)
    mask = (b > 22) & (b < 115) & (b-r > 14) & (b-g > 8) & (r < 48)
    assert np.array_equal(native_scan.background(rgb, navy=True), mask)
    expected = np.pad(mask.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    assert np.array_equal(native_scan.background(rgb, summed=True, navy=True), expected)


def test_repeated_panel_compares_every_mask_bit(monkeypatch):
    from PIL import Image
    from unittest.mock import Mock
    cache = {}
    monkeypatch.setattr(stash_scan, "_DETECT_CACHE", cache)
    components = Mock(wraps=native_scan.components)
    monkeypatch.setattr(native_scan, "components", components)
    img = Image.new("RGB", (640, 360))
    img.paste((8, 10, 38), (40, 90, 60, 110))
    slots = stash_scan.detect_slots(img)
    assert slots
    stash_scan.detect_slots(img, (0.6, 0, 1, 1))
    other = img.copy()
    other.putpixel((50, 100), (9, 10, 39))  # different RGB, same classification
    assert stash_scan.detect_slots(other) == slots
    assert components.call_count == 2

    changed = other.copy()
    changed.putpixel((50, 100), (0, 0, 0))
    stash_scan.detect_slots(changed)
    assert components.call_count == 3
    assert stash_scan.detect_slots(Image.new("RGB", img.size)) == []
    assert components.call_count == 4
    stash_scan.detect_slots(img, (0, 0, 1, 1))
    assert len(cache) == 2


def test_component_cache_releases_empty_screenshot(monkeypatch):
    import gc
    import weakref
    from PIL import Image
    monkeypatch.setattr(stash_scan, "_DETECT_CACHE", {})
    img = Image.new("RGB", (640, 360))
    ref = weakref.ref(img)
    assert not stash_scan.detect_slots(img)
    del img
    gc.collect()
    assert ref() is None


def test_snap_borders_and_ties():
    if not native_scan.scanner():
        pytest.skip("Optional native module missing")
    rng=np.random.default_rng(413)
    slots=[(0,0,20,20),(90,72,30,30),(14,32,50,45),(56,20,15,40)]
    for density in (0,.12,.4,.7,1):
        mask=rng.random((100,120))<density
        ii=np.pad(mask.cumsum(0).cumsum(1),((1,0),(1,0))).astype(np.int32)
        for radius in (3,7,12,16):
            assert native_scan.snap(ii,slots,radius)==stash_scan._snap_numpy(ii,100,120,slots,radius)


def test_integrals_do_not_hold_screenshot():
    import weakref, gc
    from PIL import Image
    image=Image.new("RGB",(800,600),"navy")
    ref=weakref.ref(image)
    stash_scan._navy_integral(image)
    stash_scan._slot_bg_integral(image)
    del image
    gc.collect()
    assert ref() is None
