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
