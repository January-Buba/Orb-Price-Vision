from pathlib import Path
import base64
import json
import sys
import pytest
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workshop as w
import market_filter


def test_portrait_recognition():
    looks=json.loads((w.lexicon.ASSETS/"troop-looks.json").read_text(encoding="utf8"))
    for kind in ("card","round"):
        for name in list(looks)[::9]:
            raw=np.frombuffer(base64.b64decode(looks[name][kind]),dtype=np.uint8)
            rgb=np.stack([raw>>4,raw&15],axis=1).reshape(-1,28,3)*10+20
            found=w.identify(Image.fromarray(rgb).resize((112,len(rgb)*4),Image.Resampling.NEAREST))
            assert found and found[0]==name
    assert not w.identify(Image.new("RGB",(100,100)))


def test_army():
    t=w.data()["troops"][0]
    assert w.counters(t,5,50)==w.counters(t,5,50)
    assert all(n*troop["p"]<=50 for troop,n,*_ in w.counters(t,5,50))
    assert w.damage(dict(d=10,has=["fire"]),dict(weak=["fire"],kinds=[],has=[]))==20


def test_alias_import(tmp_path):
    p=tmp_path/"words.tsv"
    p.write_text("Chaos Orb\tхаоска\nChaos Orb\tcaos",encoding="utf8")
    aliases=market_filter.read_aliases(p)
    for word in ("хаоска","caos"):
        assert list(market_filter.select({"Currency":[("Chaos Orb",1)]},word,"∗",set(),False,(None,None),aliases))
    p.write_text("invalid",encoding="utf8")
    with pytest.raises(ValueError): market_filter.read_aliases(p)


def test_timer_pause():
    import game_log
    from unittest.mock import patch
    with patch.object(game_log.time,"monotonic",side_effect=[1,6,52,55]):
        session=game_log.Session()
        session.reset()
        session.toggle_pause()
        assert session.values()[0]=="00:00:05"
        session.toggle_pause()
        assert session.values()[0]=="00:00:08"


def test_localised_troops():
    for troop in w.data()["troops"]:
        assert w.russian()[troop["id"]]
