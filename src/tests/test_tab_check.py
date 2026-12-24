"""Debug window check on synthetic frames."""
from pathlib import Path
import sys
from types import SimpleNamespace
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import overlay
import panels
import tab_check


def titles(stash=False,inventory=False):
    return {"stash":("STASH" if stash else "",stash),"inventory":("INVENTORY" if inventory else "",inventory)}


def cells(frame):
    frame=frame.copy()  # detect_slots caches by image object
    draw=ImageDraw.Draw(frame)
    for row in range(3):
        for col in range(5):
            x,y=40+col*80,200+row*80
            draw.rectangle((x,y,x+50,y+50),fill=(6,8,36))
    return frame


def probe(img):
    app=SimpleNamespace(ninja=SimpleNamespace(prices=lambda:None),
                        _left_panel_printed_matches=lambda *_:[])
    return overlay.Overlay._probe_window(app,img)


def test_stash_and_empty_frame(monkeypatch):
    monkeypatch.setattr(panels,"window_titles",lambda img:titles())
    frame=Image.new("RGB",(1920,1080),(32,29,25))
    result=probe(frame)
    assert result["mode"]=="reward" and not result["stash_slots"]
    frame=cells(frame)
    result=probe(frame)
    assert result["mode"]=="stash" and len(result["stash_slots"])>=12
    before=frame.tobytes()
    assert tab_check.annotate(frame,result).tobytes()!=before
    assert frame.tobytes()==before
    assert tab_check.report(frame,result,lambda ru,en:en)[0]=="Stash"


def test_ritual_report_and_box():
    result={"mode":"ritual","ritual":(300,200,50,50),"titles":titles()}
    frame=Image.new("RGB",(1920,1080))
    assert tab_check.annotate(frame,result).getbbox()
    assert tab_check.report(frame,result,lambda ru,en:en)[0]=="Ritual Favours"


def test_layout_is_drawn_and_named():
    rect=(100,300,72,72)
    result={"mode":"stash","titled":True,"titles":titles(stash=True),"stash_slots":[],"inv_grid":[],
            "printed":None,"layout":("fragments",[(rect,"Breach Splinter")]),"owned":[rect]}
    frame=Image.new("RGB",(2560,1440))
    assert tab_check.annotate(frame,result).getpixel((100,330))==(0x7C,0xFC,0x5A)
    text=tab_check.report(frame,result,lambda ru,en:en)[1]
    assert "Fragment" in text and "confirmed by place: 1" in text


def test_title_words():
    for text in ("STASH","STA.SH","TASH","ЅTASH","ТАЙНИК","TAЙHИK","Guild Stash","Тайник гильдии"):
        assert panels.title_matches("stash",text),text
    for text in ("INVENTORY","lNVENTORY","ИНВЕНТАРЬ"):
        assert panels.title_matches("inventory",text) and not panels.title_matches("stash",text)
    for text in ("","Favours","Trade","Торговля","Sell Items","Дары"):
        assert not panels.title_matches("stash",text) and not panels.title_matches("inventory",text)


def test_title_beats_cells(monkeypatch):
    empty=Image.new("RGB",(1920,1080),(32,29,25))
    monkeypatch.setattr(panels,"window_titles",lambda img:titles(stash=True,inventory=True))
    assert probe(empty)["mode"]=="stash"
    # Stash-like cells without the stash title are scenery or a vendor.
    monkeypatch.setattr(panels,"window_titles",lambda img:titles(inventory=True))
    assert probe(cells(empty))["mode"]=="inventory"


    # An unreadable gold plate on the left leaves the decision to the cells.
    monkeypatch.setattr(panels,"window_titles",lambda img:{**titles(inventory=True),"stash":("",None)})
    assert probe(cells(empty))["mode"]=="stash"


def test_unreadable_plate(monkeypatch):
    frame=Image.new("RGB",(1920,1080),(32,29,25))
    monkeypatch.setattr(panels.sc,"ocr_image",lambda img:[])
    assert panels.window_titles(frame)["stash"]==("",False)
    frame.paste((237,203,127),panels.title_boxes(frame.size)["stash"])
    assert panels.window_titles(frame)["stash"]==("",None)


def test_ocr_failure_falls_back(monkeypatch):
    def fail(*_):
        raise RuntimeError("no OCR")
    monkeypatch.setattr(panels.sc,"ocr_image",fail)
    assert probe(cells(Image.new("RGB",(1920,1080),(32,29,25))))["mode"]=="stash"


def test_inventory_uses_confirmed_grid_only(monkeypatch):
    """One or two items must not switch the scan to shifted loose cells."""
    import stash_scan
    frame=Image.new("RGB",(2560,1440),(6,6,6))
    ImageDraw.Draw(frame).rectangle((1700,800,1740,840),fill=(200,180,90))
    grid=[(1693+col*70,786+row*70,70,70) for row in range(5) for col in range(12)]
    monkeypatch.setattr(stash_scan,"detect_inventory_slots",lambda img:grid)
    monkeypatch.setattr(stash_scan,"detect_slots",lambda *_:(_ for _ in ()).throw(AssertionError("loose cells")))
    seen=[]
    monkeypatch.setattr(stash_scan,"scan_slots",lambda img,slots,*a,**k:seen.append(slots) or {"occupied_cells":1})
    assert stash_scan.scan_inventory(frame,[],None,None)=={"occupied_cells":1}
    assert seen==[grid] and stash_scan.occupied_slots(frame,grid)==[grid[0]]


def test_exact_grid_limits_alignment_shift():
    """A match 19 px away belongs to neighbouring cells (false Mirror on boots)."""
    import numpy as np
    import stash_scan as ss
    rng=np.random.default_rng(1)
    icons=[Image.fromarray(rng.integers(0,255,(7,7,3),dtype=np.uint8)).resize((70,70),Image.Resampling.BICUBIC) for _ in range(300)]
    names=[f"Orb {i}" for i in range(300)]
    meta=[{"name":n,"category":"Currency","w":1,"h":1} for n in names]
    matrix=np.stack([ss._to_vector(i) for i in icons])
    coarse=np.stack([ss._to_coarse_vector(i) for i in icons])
    def find(shift,reach):
        frame=Image.new("RGB",(2560,1440),(8,8,8))
        frame.paste(icons[5],(1700+shift,800))
        found=ss._refine_unmatched(frame,[(1700,800,70,70)],names,matrix,coarse,[],template_meta=meta,reach=reach)
        return found[0][2][0] if found else None
    assert find(19,24)=="Orb 5"
    assert find(19,8) is None
    assert find(5,8)=="Orb 5"
