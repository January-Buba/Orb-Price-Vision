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


def test_dim_accessory_with_seal():
    import numpy as np
    # Synthetic templates only. The lower right seal hides some of the design.
    image=Image.new("RGB",(32,32),(5,5,21))
    draw=ImageDraw.Draw(image)
    draw.ellipse((6,6,25,26),outline=(85,80,74),width=3)
    draw.rectangle((12,4,19,10),fill=(65,80,95))
    matrix=np.stack([np.asarray(img,dtype=np.float32).ravel()
                     for img in (image,image.transpose(Image.Transpose.ROTATE_90),image)])
    names=["Ring A","Ring B","Other"]
    draw.ellipse((21,21,30,30),outline=(95,90,90),width=2)
    assert panels.dim_accessory(image,names,matrix,[0,1],[0,1])[0]=="Ring A"
    assert panels.dim_accessory(image,names,matrix,[0,1],[0,1,2]) is None
    assert panels.dim_accessory(Image.new("RGB",(32,32)),names,matrix,[0,1],[0,1]) is None


def test_redeemable_rewards_ignore_seal_and_sockets():
    import numpy as np
    rng=np.random.default_rng(42)
    for w,h in [(1,1),(1,2),(2,1),(2,2),(2,3),(2,4)]:
        art=rng.integers(10,230,(32,32,3),dtype=np.uint8)
        refs=np.stack([art,art[::-1],art]).reshape(3,-1).astype(np.float32)
        covered=art.copy()
        if w*h>1:
            y,x=np.indices((32,32))
            covered[((x+.5)*w%32-16)**2+((y+.5)*h%32-16)**2<12**2]=0
        covered[32-14//h:,32-14//w:]=(250,190,65)
        crop=Image.fromarray(covered)
        assert panels.redemption_hit(crop,refs,[0,1],w,h)[0]==0
        assert panels.redemption_hit(crop,refs,[0,1,2],w,h) is None
        assert panels.redemption_hit(Image.new("RGB",(32,32)),refs,[0,1],w,h) is None
