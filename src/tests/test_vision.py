import time
import json
import pytest
import storage
from valuation import compare
from preferences import clean,imported
from overlay import LootTracker
from item_parser import parse_item
from price_sources import NinjaClient,TradeUnavailable,format_price


def test_local_median():
    middle,low=compare("3 div; 12 chaos; 10 ex; 0,1 div; 4; 5", {"exalted":100,"chaos":20})
    assert middle==1.8 and low==[.1,.1,.6,3,4]


@pytest.mark.parametrize("value",["", "0 div","1 chaos","3 unknown","nan","-1"])
def test_invalid_manual(value):
    with pytest.raises(ValueError):
        compare(value,{})


def test_ru_stack():
    item=parse_item("Класс предмета: Валюта\nРедкость: Валюта\nБожественная сфера\n--------\nРазмер стопки: 5/10")
    assert item.stack_size==5 and item.name=="Divine Orb"
    assert parse_item("Item Class: Currency") is None


def test_import(tmp_path):
    p=tmp_path/"путь с пробелами.json"
    storage.write(p,{"profile":"Карта","league":"Standard","network":True,"opacity":-1.0,
                    "position":[1],"poesessid":"no","size":55})
    cfg=imported(p,clean({}))
    assert cfg["profile"]=="Карта" and not cfg["network"] and cfg["position"]==[]
    assert cfg["size"]==18 and cfg["opacity"]==.4 and "poesessid" not in cfg
    p.write_text("[]")
    with pytest.raises(ValueError):
        imported(p,cfg)


def test_session_reopens(tmp_path):
    p=tmp_path/"Сессия 1.json"
    l=LootTracker(p)
    l.add("Test",1.3)
    l.new_map()
    l.add("Test2",.5)
    l=LootTracker(p)
    assert l.total_divine==1.8 and l.map_total_divine==.5
    storage.write(p,{"entries":[{}]})
    assert LootTracker(p).entries==[]


def test_offline_snapshot(tmp_path,monkeypatch):
    monkeypatch.setattr(storage,"HOME",tmp_path)
    c=NinjaClient("Test")
    c._fetch_all=lambda:{("exchange","Currency"):{"lines":[{"id":"test","primaryValue":2}]}}
    c.prices()
    c=NinjaClient("Test")
    c.enabled=False
    assert c.prices(force=True).lookup("TEST")==2
    other=NinjaClient("Other")
    other.enabled=False
    with pytest.raises(TradeUnavailable):
        other.prices()
    assert format_price(.2,{})=="0.2 div"


def test_api_down(tmp_path,monkeypatch):
    monkeypatch.setattr(storage,"HOME",tmp_path)
    c=NinjaClient("down")
    c._fetch_all=lambda:{}
    with pytest.raises(TradeUnavailable):
        c.refresh()
    assert c._backoff_until>time.time()
    with pytest.raises(TradeUnavailable):
        c.refresh()
