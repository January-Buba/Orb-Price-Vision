from unittest.mock import patch
import game_log
import temple


def test_temple_hud_edges_do_not_blend_with_colour_key():
    import strategy
    from PIL import Image
    road=temple.road_art([(temple.road_segments(20,20,14,6)[0],"#65caff")],9)[2]
    for image in [road,strategy.icon("generator").resize((36,36)),
                  strategy.icon("commander").resize((43,43))]:
        original=image.tobytes()
        icon=temple.hud_art(image,"#101320")
        assert image.tobytes()==original
        assert set(icon.getchannel("A").get_flattened_data())=={0,255}
        key=Image.new("RGBA",icon.size,"#ff00ff")
        rendered=Image.alpha_composite(key,icon)
        assert icon.getpixel((0,0))[3]==0
        for rgba,pixel in zip(icon.get_flattened_data(),rendered.get_flattened_data()):
            assert pixel==(rgba if rgba[3] else (255,0,255,255))


def test_wait_for_character():
    with patch.object(game_log.time,"monotonic",return_value=100) as clock:
        session=game_log.Session()
        clock.return_value=900
        session.toggle_pause()
        session.advance()
        assert session.values()==("00:00:00","—")
        assert session.paused is None
        session.reset()
        clock.return_value=905
        session.enter(("MapHive",7))
        assert session.values()==("00:00:05","#1")
        session.stop()
        clock.return_value=5000
        assert session.values()==("00:00:00","—")


def test_seamless_road():
    lines=[]
    for i in range(3):
        lines.extend((s,"#70caff") for s in temple.road_segments(i*24,-i*24,12.84,5))
    x,y,img=temple.road_art(lines,9)
    for i in range(49):
        r,g,b,a=img.getpixel((i-x,-i-y))
        assert a>240 and b>110


def test_bends_and_branches():
    for mask in range(1,16):
        lines=temple.road_segments(0,0,10,mask)
        endpoints={p for line in lines for p in (line[0],line[-1])}
        for i,(dx,dy) in enumerate(temple.DIRECTIONS):
            assert ((dx*10,dy*10) in endpoints)==bool(mask&(1<<i))


def test_temple_cards_show_exact_turn_and_no_fake_exit():
    assert temple.road_segments(0,0,10,6)==[[(10,10),(0,0),(-10,10)]]
    assert temple.road_segments(0,0,10,0)==[]
