"""Special stash tabs are recognised by where their items sit."""
from pathlib import Path
import sys
import numpy as np
import pytest
from PIL import Image,ImageEnhance
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import stash_layouts as sl
import stash_scan as ss

rng=np.random.default_rng(7)
NAMES=sorted({row[4] for rows in sl.LAYOUTS.values() for row in rows if row[4]})
ICONS={n:Image.fromarray(rng.integers(60,255,(6,6,3),dtype=np.uint8)).resize((72,72),Image.Resampling.BICUBIC) for n in NAMES}
MATRIX=np.stack([ss._to_vector(ICONS[n]) for n in NAMES])
COARSE=np.stack([ss._to_coarse_vector(ICONS[n]) for n in NAMES])


def tab_image(tab,size=(2560,1440),drop=0,owned=()):
    """Owned items are bright, the rest are the game's dim placeholders."""
    k=size[1]/1440
    img=Image.new("RGB",size,(12,11,10))
    for x,y,w,h,name in sl.LAYOUTS[tab]:
        if not name:
            continue
        icon=ICONS[name].resize((round(w*k),round(h*k)))
        if name not in owned:
            icon=ImageEnhance.Brightness(icon).enhance(.15)
        img.paste(icon,(round(x*k),round((y+drop)*k)))
    return img


def test_layout_data():
    assert set(sl.TITLES)==set(sl.LAYOUTS)
    for tab,rows in sl.LAYOUTS.items():
        known=[r[4] for r in rows if r[4]]
        assert len(set(known))==len(known),tab
        for x,y,w,h,_ in rows:
            assert 0<=x and x+w<=890 and 150<=y and y+h<=1080,tab
        for i,a in enumerate(rows):
            assert not any(ss._rect_overlap(a[:4],b[:4])>.1 for b in rows[i+1:]),(tab,a)


@pytest.mark.parametrize("tab",sl.LAYOUTS)
def test_every_tab_is_found(tab):
    for size,drop in (((2560,1440),0),((1920,1080),sl.FOLDER),((3840,2160),0)):
        assert sl.find(tab_image(tab,size,drop),NAMES,MATRIX)[0]==tab


def test_ordinary_tab_has_no_layout():
    noise=Image.fromarray(rng.integers(0,255,(36,64,3),dtype=np.uint8)).resize((2560,1440))
    assert sl.find(noise,NAMES,MATRIX) is None
    assert sl.find(Image.new("RGB",(2560,1440)),NAMES,MATRIX) is None


def test_scan_prices_owned_and_skips_placeholders(monkeypatch):
    monkeypatch.setattr(ss,"ocr_stack_counts",lambda cells,**_:[3]*len(cells))
    owned={"Breach Splinter","Shattered Triskelion"}
    img=tab_image("fragments",owned=owned)
    layout=sl.find(img,NAMES,MATRIX)
    # The 2x2 item is detected as four separate cells.
    loose=[(624+dx,358+dy,71,71) for dx in (0,71) for dy in (0,71)]
    result=sl.scan(img,layout,loose,NAMES,MATRIX,lambda n:2.0,coarse=COARSE)
    assert {m["name"]:m["count"] for m in result["slots"]}=={n:3 for n in owned}
    assert result["total_value"]==12 and not result["unrecognized_rects"]


def test_free_slot_uses_its_exact_place(monkeypatch):
    """The game lets any item into the bottom rows of the currency tab."""
    monkeypatch.setattr(ss,"ocr_stack_counts",lambda cells,**_:[1]*len(cells))
    img=tab_image("currency1")
    img.paste(ICONS["Breachstone"],(489,834))
    result=sl.scan(img,sl.find(img,NAMES,MATRIX),[(490,861,70,68)],NAMES,MATRIX,lambda n:1.0,coarse=COARSE)
    assert [(m["name"],m["rect"]) for m in result["slots"]]==[("Breachstone",(489,834,72,72))]


def test_gap_between_known_places_is_not_an_item(monkeypatch):
    monkeypatch.setattr(ss,"ocr_stack_counts",lambda cells,**_:[1]*len(cells))
    img=tab_image("currency1",owned={"Chance Shard","Artificer's Shard"})
    result=sl.scan(img,sl.find(img,NAMES,MATRIX),[(503,736,70,68)],NAMES,MATRIX,lambda n:1.0,coarse=COARSE)
    assert len(result["slots"])==2 and not result["unrecognized_rects"]


def test_moved_item_is_not_named_by_its_place():
    img=tab_image("fragments",owned={"Breachstone"})
    img.paste(ICONS["Simulacrum"],(203,430))  # another item where Breachstone belongs
    owned,_,unsure=sl.read(img,sl.find(img,NAMES,MATRIX)[1],NAMES,MATRIX)
    assert not owned and (203,430,72,72) in unsure
