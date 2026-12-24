"""Synthetic panels only. Do not ship player screenshots."""
from pathlib import Path
import sys
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import panels


def test_inventory_with_blue_scenery():
    frame=Image.new("RGB",(1920,1080),(32,35,48))
    draw=ImageDraw.Draw(frame)
    draw.rectangle((1320,590,1370,640),fill=(6,8,36))
    assert not panels.stash_evidence(frame)
    assert panels.ritual_grid(frame) is None
    draw.rectangle((92,240,142,290),fill=(6,8,36))
    assert panels.stash_evidence(frame)


def test_favours_at_two_aspect_ratios():
    for width in (2560,3440):
        frame=Image.new("RGB",(width,1440),(32,29,25))
        draw=ImageDraw.Draw(frame)
        x,y=width//3-420,350
        draw.rectangle((x+270,175,x+570,225),fill=(237,203,127))
        draw.rectangle((x+125,249,x+715,333),fill="black")
        assert panels.ritual_grid(frame) is None
        draw.rectangle((x,y,x+840,y+700),fill=(6,6,6))
        for i in range(13):
            draw.line((x+i*70,y,x+i*70,y+700),fill=(78,53,24),width=2)
        for i in range(11):
            draw.line((x,y+i*70,x+840,y+i*70),fill=(78,53,24),width=2)
        grid=panels.ritual_grid(frame)
        assert grid and all(abs(a-b)<2 for a,b in zip(grid,(x,y,70,70)))


def test_plain_stash_tab_is_not_ritual():
    # Same 70 px cells and a gold plate centred above them, but at the top of the screen.
    for width in (2560,3440):
        frame=Image.new("RGB",(width,1440),(32,29,25))
        draw=ImageDraw.Draw(frame)
        draw.rectangle(panels.title_boxes(frame.size)["stash"],fill=(237,203,127))
        x,y=25,174
        draw.rectangle((x,y,x+840,y+840),fill=(6,6,6))
        for i in range(13):
            draw.line((x+i*70,y,x+i*70,y+840),fill=(78,53,24),width=2)
            draw.line((x,y+i*70,x+840,y+i*70),fill=(78,53,24),width=2)
        assert panels.ritual_grid(frame) is None


def test_costs_use_market_and_stack():
    slots=[]
    panels._add(slots,(0,0,70,70),"Breach Splinter",.8,lambda n:.002,494)
    panels._add(slots,(80,0,70,70),"Missing",.9,lambda n:None)
    result=panels._summary(slots)
    assert len(result["matches"])==1
    assert result["total_value"]==.988
