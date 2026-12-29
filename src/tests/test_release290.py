from unittest.mock import patch
import game_log
import temple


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
