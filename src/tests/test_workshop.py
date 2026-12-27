from pathlib import Path
import base64
import json
import sys
import pytest
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workshop as w
from price_sources import NinjaPrices


def test_filter_export(tmp_path):
    p=NinjaPrices("Standard",fetched_at=100,rates={"chaos":20},
                  categories={"Currency":[("Chaos Orb",.05),("Divine Orb",1)],"Unique":[("Example",3)]})
    text,n=w.filter_rules(p,"2","chaos",35,now=200)
    assert n==1 and '"Divine Orb"' in text and "Example" not in text
    source=tmp_path/"a.filter"
    source.write_bytes(b"Show\r\n")
    with pytest.raises(FileExistsError): w.export_filter(source,source,text)
    w.export_filter(source,tmp_path/"b.filter",text)
    w.export_filter(tmp_path/"b.filter",tmp_path/"c.filter",text)
    assert source.read_bytes()==b"Show\r\n"
    assert (tmp_path/"c.filter").read_text().count(w.BEGIN)==1
    with pytest.raises(ValueError,match="old"): w.filter_rules(p,"2","chaos",35,now=4000)


def test_rolls():
    ds=w.data()
    rows,_=w.roll_pool("Gold Ring",80)
    assert sum(p for _,p in rows)==pytest.approx(1)
    i=rows[0][0]
    m=ds["mods"][i]
    more,_=w.roll_pool("Gold Ring",80,True,[i])
    assert more and all(ds["mods"][k]["t"]!=m["t"] for k,_ in more)
    with pytest.raises(ValueError): w.roll_pool("Gold Ring",80,False,[i,i])
    wrong=next(k for k in range(len(ds["mods"])) if k not in dict(ds["pools"][ds["bases"]["Gold Ring"]["p"]]["normal"]))
    with pytest.raises(ValueError): w.roll_pool("Gold Ring",80,False,[wrong])
    assert all(ds["mods"][k]["l"]<=10 for k,_ in w.roll_pool("Gold Ring",10)[0])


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


def test_campaign():
    progress={}
    w.toggle_zone(progress,"a","G1_1")
    assert w.campaign_rows(progress["a"],True)[0][0]["id"]!="G1_1"
    assert w.campaign_rows(progress.get("b",[]),True)[0][0]["id"]=="G1_1"
    w.toggle_zone(progress,"a","G1_1")
    assert progress["a"]==[]


def test_stash():
    m=dict(name="Chaos Orb",count=2,total=.1,rect=(1,2,3,4))
    rows=w.snapshot(dict(slots=[m]),dict(slots=[dict(m,total=.2)]))
    assert [r[0] for r in w.search_stash(rows,"хаоса orb")]==[1,0]
    assert w.snapshot(None,None)==()


def test_alias_import(tmp_path):
    p=tmp_path/"words.tsv"
    p.write_text("Chaos Orb\tхаоска\nChaos Orb\tcaos",encoding="utf8")
    aliases=w.market_filter.read_aliases(p)
    for word in ("хаоска","caos"):
        assert list(w.market_filter.select({"Currency":[("Chaos Orb",1)]},word,"∗",set(),False,(None,None),aliases))
    p.write_text("invalid",encoding="utf8")
    with pytest.raises(ValueError): w.market_filter.read_aliases(p)


def test_timer_pause_and_history(tmp_path):
    import game_log
    from overlay import LootTracker
    from unittest.mock import patch
    with patch.object(game_log.time,"monotonic",side_effect=[1,6,52,55]):
        session=game_log.Session()
        session.toggle_pause()
        assert session.values()[0]=="00:00:05"
        session.toggle_pause()
        assert session.values()[0]=="00:00:08"
    path=tmp_path/"history.json"
    loot=LootTracker(path)
    loot.add("A",3)
    loot.new_map()
    loot.undo_last()
    saved=LootTracker(path)
    assert saved.maps[0]["divine"]==0 and not saved.entries


def test_localised_data_and_valid_pools():
    for zone in w.data()["guide"]["areas"]:
        assert len(w.russian()[zone["id"]])==2
    for troop in w.data()["troops"]:
        assert w.russian()[troop["id"]]
    for base,spec in w.data()["bases"].items():
        if spec["k"]=="Coin": continue
        rows,_=w.roll_pool(base,80,True)
        if rows:
            assert sum(p for _,p in rows)==pytest.approx(1)
