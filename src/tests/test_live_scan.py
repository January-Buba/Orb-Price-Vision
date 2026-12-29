"""Foreground gating and reward pricing without reading the desktop."""
import sys
import pytest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import live_scan as live


def test_paper_count_and_position():
    img=Image.new("RGB",(2560,1440),(36,30,26))
    draw=ImageDraw.Draw(img)
    for i in range(6):
        draw.rectangle((110,250+i*63,770,301+i*63),fill=(191,175,145))
    right,height,centers=layout=live.parchment(img)
    assert len(centers)==6 and abs(right-770)<6
    factor=round(90/height)
    words=[("(2)",890,30,40,40),("Сфера превращения",300,30,420,40),
           ("Сфера усиления (3)",300,30+63*factor,460,40)]
    with patch.object(live.sc,"ocr_image_boxes",return_value=words):
        items=live.rune_prices(img,layout,{"Orb of Transmutation":.25,"Orb of Augmentation":2})
    assert [(m["count"],m["total"]) for m in items]==[(2,.5),(3,6)]


def test_coordinates_and_order():
    slots=[dict(rect=(20,50,100,200),total=1),dict(rect=(120,300,50,50),total=4)]
    assert [code for code,_ in live.rewards(slots,(20,50,50,50))]==["C6","A1"]


def test_reward_total_and_numeric_row_order():
    slots=[dict(name="A",rect=(0,y,20,20),total=2,count=3) for y in (90,10)]
    assert live.reward_total(slots)==4
    assert [code for code,_ in live.rewards(slots,(0,0,10,10))]==["A2","A10"]


def test_ticks_never_capture_even_when_active():
    app=SimpleNamespace(root=SimpleNamespace(after=lambda *args:1),
        cfg=dict(live_ritual=True,live_runes=True),ninja=SimpleNamespace(_cache=True))
    scan=live.LiveScan(app)
    with patch.object(live.ImageGrab,"grab") as grab, patch.object(live.desktop,"alt_held",return_value=False):
        for area in [None,(1,0,0,1920,1080),None]:
            with patch.object(live,"game_rect",return_value=area):
                scan.tick()
                scan.pause()
                scan.tick()
        grab.assert_not_called()
        assert scan.reader.last is None


def test_closed_panel_clears_and_same_frame_reuses_result():
    img=Image.new("RGB",(1280,720),"black")
    client=SimpleNamespace(_cache=SimpleNamespace(categories={}))
    reader=live.Analyzer()
    with patch.object(live,"parchment",return_value=(350,28,[60,92])), patch.object(live,"rune_prices",return_value=[{}]) as read:
        client._cache.rates={}
        first=reader.analyze(img,client)
        assert first and first is reader.analyze(img,client)
        assert read.call_count==1
    assert reader.analyze(img,client) is None
    assert reader.last is None



def test_ritual_can_be_switched_off():
    client=SimpleNamespace(_cache=SimpleNamespace(categories={}))
    with patch.object(live.panels,"ritual_grid") as grid:
        assert live.Analyzer().analyze(Image.new("RGB",(1280,720)),client,ritual=False) is None
        grid.assert_not_called()


def test_runes_can_be_switched_off():
    client=SimpleNamespace(_cache=SimpleNamespace(categories={}))
    with patch.object(live.panels,"ritual_grid",return_value=None) as grid, patch.object(live,"parchment") as paper:
        assert live.Analyzer().analyze(Image.new("RGB",(1280,720)),client,runes=False) is None
        grid.assert_called_once()
        paper.assert_not_called()


def test_render_identity_ignores_classifier_noise_but_tracks_prices():
    item=dict(name="Orb",count=2,total=1.5,rect=(10,20,30,40),score=.88)
    def key(**changes):
        return live.visual_key(("ritual",None,[dict(item,**changes)],{"exalted":300}))
    assert key()==key(score=.89)
    assert key()!=key(total=1.6)
    assert key()!=key(rect=(20,30,30,40))


def test_one_missed_frame_does_not_blink():
    slot=lambda name,y:dict(name=name,count=1,total=1.,rect=(0,y,50,50))
    window=lambda *slots:("ritual",(0,0,50,50),list(slots),{})
    omen,belt=slot("Omen",0),slot("Belt",50)
    drawn=[]
    view=SimpleNamespace(win=None,table=None,render=lambda app,area,r:drawn.append([m["name"] for m in r[2]]),hide=lambda:drawn.append(None))
    app=SimpleNamespace(root=SimpleNamespace(after=lambda *a:1),cfg={"live_ritual":True,"live_runes":True},ninja=SimpleNamespace(_cache=True),
                        labels=SimpleNamespace(win=None,hide=lambda:None),_scanning=True,_stash_scanning=False,_busy=False)
    scan=live.LiveScan(app)
    scan.view=view
    area=(1,0,0,1920,1080)
    def frame(result):
        scan.pending.put((scan.epoch,result))
        scan.tick()
    with patch.object(live,"game_rect",return_value=area):
        scan.tick()
        both=window(omen,belt)
        for result in (both,window(belt),window(omen,belt),window(belt)):
            frame(result)
        assert drawn==[["Omen","Belt"]]
        frame(window(belt))  # gone twice in a row: really taken
        assert drawn[1:]==[["Belt"]]
        frame(window(slot("Other",0)))  # a reroll shows at once
        frame(None)
        assert drawn[2:]==[["Other"],None]


def test_own_windows_are_hidden_only_for_the_grab():
    calls=[]
    with patch.object(live.desktop,"own_windows",return_value=[5]) as own, \
         patch.object(live.desktop.u,"SetWindowDisplayAffinity",side_effect=lambda h,v:calls.append((h,v))):
        try:
            with live.desktop.hidden_from_capture((0,0,9,9)):
                assert calls==[(5,0x11)]
                raise OSError
        except OSError:
            pass
    own.assert_called_once_with((0,0,9,9))
    assert calls==[(5,0x11),(5,0)]


@pytest.mark.parametrize("ritual,expedition",[(True,False),(False,True),(True,True)])
def test_click_opens_once_and_next_click_clears(ritual,expedition):
    from unittest.mock import Mock
    from contextlib import nullcontext
    cfg=dict(auto_ritual=ritual,auto_expedition=expedition,live_ritual=True,live_runes=True)
    app=SimpleNamespace(root=SimpleNamespace(after=lambda *a:1,winfo_ismapped=lambda:False),cfg=cfg,
        ninja=SimpleNamespace(_cache=True),labels=Mock(bar=None),_busy=False,_scanning=False,_stash_scanning=False)
    area=(1,0,0,1280,720)
    scan=live.LiveScan(app)
    scan.view=Mock()
    reward=("ritual",(0,0,50,50),[dict(name="Orb",count=1,total=1.,rect=(0,0,50,50))],{})
    scan.reader.analyze=Mock(return_value=reward)
    with patch.object(live,"game_rect",return_value=area),patch.object(live.desktop,"game_active",return_value=True),patch.object(live.desktop,"alt_held",return_value=False),patch.object(live.desktop,"hidden_from_capture",return_value=nullcontext()),patch.object(live.ImageGrab,"grab",return_value=Image.new("RGB",(1280,720))) as grab,patch.object(live.time,"monotonic",return_value=4.) as clock:
        scan.tick()
        scan.on_click(300,220,True)
        scan.tick()
        grab.assert_not_called()
        clock.return_value=4.5
        scan.tick()
        scan.thread.join(2)
        scan.tick()
        assert scan.shown==reward
        assert scan.reader.analyze.call_args.args[2:]==(ritual,)
        assert scan.reader.analyze.call_args.kwargs==dict(runes=expedition,expedition=expedition)
        for _ in range(10):scan.tick()
        grab.assert_called_once()
        scan.on_click(450,40,True)
        scan.tick()
        assert scan.shown is None
        scan.view.hide.assert_called_once()
        scan.pause()
        clock.return_value=5.
        scan.tick()
        grab.assert_called_once()


def test_expedition_header_and_items():
    from unittest.mock import Mock
    img=Image.new("RGB",(1280,720))
    draw=ImageDraw.Draw(img)
    draw.rectangle((123,36,320,58),fill=(240,190,84))
    reader=live.Analyzer()
    reader.templates=("Standard",([],None,None,{}))
    client=SimpleNamespace(league="Standard",_cache=Mock(rates={}))
    with patch.object(live.sc,"ocr_image",return_value=["Тайник"]) as read,patch.object(live.icons,"scan_reward_window",return_value={"slots":[dict(name="Orb")]}) as scan:
        assert reader.analyze(img,client,False,False,True) is None
        scan.assert_not_called()
        read.return_value=["Экспедиция"]
        assert reader.analyze(img,client,False,False,True)[0]=="expedition"
        scan.assert_called_once()


def test_auto_off_by_default():
    import preferences
    assert not live.automatic(preferences.clean({}))
    for key in ("auto_ritual","auto_expedition"):
        assert live.automatic(preferences.clean({key:True}))


@pytest.mark.parametrize("vendor,runes",[(True,False),(False,True),(False,False),(True,True)])
def test_legacy_expedition_settings(vendor,runes):
    import preferences
    cfg=preferences.clean(dict(auto_ritual=False,auto_expedition=vendor,auto_runes=runes))
    assert "auto_runes" not in cfg
    assert cfg["auto_expedition"] is (vendor or runes)
    assert not cfg["auto_ritual"]
    cfg["auto_expedition"]=False
    assert not live.automatic(preferences.clean(cfg))
