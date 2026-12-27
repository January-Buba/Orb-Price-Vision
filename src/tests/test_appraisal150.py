from pathlib import Path
import sys
import json
from datetime import datetime,timezone
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import trade_search as t
import guest_trade as g
from price_sources import NinjaPrices

RU="""Класс предмета: Кольца
Редкость: Редкий
Пламя
Золотое кольцо
--------
Уровень предмета: 77
--------
+10% к сопротивлению огню (собственное)
--------
{ Суффикс "Пример" (Уровень: 3) }
+33(30-40)% к сопротивлению холоду
+9 ко всем характеристикам
+15 к максимуму здоровья (руна)"""
ITEM=t.offer(RU)[0]
TOTAL="pseudo.pseudo_total_elemental_resistance"


def test_advanced():
    mods={m.key:m for m in t.filters_for(ITEM)}
    assert mods[TOTAL].value==43
    assert mods["pseudo.pseudo_total_attributes"].value==27
    assert mods["explicit.stat_4220027924"].tier=="T3"
    assert mods["rune.stat_3299347043"].value==15
    q=t.search_query(ITEM,{TOTAL:30},maximums={TOTAL:45},ilvl=60,runes=2,corrupted=False,
                     indexed="1week",status="online",price_max=10,currency="divine")
    assert q["stats"][0]["filters"][0]["value"]==dict(min=30,max=45)
    assert q["filters"]["trade_filters"]["filters"]["price"]==dict(max=10,option="divine")
    assert q["filters"]["equipment_filters"]["filters"]["rune_sockets"]=={"min":2}
    for options in (dict(maximums={TOTAL:20}),dict(status="x"),dict(ilvl=-1),dict(currency="x"),dict(maximums={"unknown":4})):
        with pytest.raises(ValueError):
            t.search_query(ITEM,{TOTAL:30},**options)


def test_unknown_quotes_keep_missing_prices_separate():
    from trade_hud import unique_quotes
    from types import SimpleNamespace
    prices=SimpleNamespace(lookup={"A":4,"B":2}.get)
    assert unique_quotes(["A","B","C","A"],prices)==[("B",2),("A",4),("C",None)]
    assert unique_quotes(["A"],None)==[("A",None)]


def test_unknown_unique():
    item=t.parse_item("Класс предмета: Кольца\nРедкость: Уникальный\nЗолотое кольцо\n--------\nНеопознано")
    assert item.unidentified and "Andvarius" in t.candidates(item) and len(t.candidates(item))>=3


def test_structured():
    row={"item":{"name":"A","baseType":"Gold Ring","ilvl":76,
         "explicitMods":[{"description":"+29% to [Resistances|Fire Resistance]",
                          "hash":"stat.explicit.stat_3372524247","mods":[{"tier":"S4"}]}]},
         "listing":{"indexed":"2026-03-01T22:00:00Z","account":{"name":"abc","online":{"status":"afk"}},"price":{"amount":2,"currency":"divine"}}}
    q=g.parse_rows([row])[0]
    assert q.status=="afk" and q.rolls[0][2]=="S4"
    assert g.age(q.indexed,True,datetime(2026,3,2,tzinfo=timezone.utc))=="2 ч"
    assert "огню" in t.translated_stat(*q.rolls[0][:2])
    item=t.from_page(ITEM,[q.row()],True)[0][0]
    assert item.item_level==76 and t.matches(ITEM,item,{TOTAL:29},True)


def test_paging(monkeypatch):
    client=g.PublicTrade()
    calls=[]
    def request(kind,path,body=None):
        calls.append(path)
        if kind=="search":
            return {"result":[str(i) for i in range(13)],"id":"q","total":40}
        return {"result":[dict(item={"baseType":"Gold Ring"},listing={"price":{"amount":2,"currency":"chaos"},"account":{"name":"a"}})
                          for _ in path.split("/")[1].split("?")[0].split(",")]}
    monkeypatch.setattr(client,"request",request)
    first,_=client.find("Standard",ITEM,{},True)
    assert len(first)==10 and first.remaining==3
    more,_=client.find("Standard",ITEM,{},True,more=True)
    assert more.total==40 and len(more)==13 and not more.remaining
    assert all(q.listing_seller==1 for q in more)
    assert calls[-1]=="fetch/10,11,12?query=q" and len(calls)==3
    with pytest.raises(g.Unavailable):
        client.find("Hardcore",ITEM,{},True,more=True)


def test_trend():
    p=NinjaPrices("Standard")
    p.trend("Ring",{"sparkLine":{"data":[None,0,3,-4.5]}})
    assert p.trends["ring"]==[None,0,3,-4.5]



@pytest.mark.parametrize("kind,base,expected",[("Rings","Gold Ring","2144192055"),("Boots","Grand Cuisses","53045048")])
def test_local_property_resolution(kind,base,expected):
    item=t.offer(f"Item Class: {kind}\nRarity: Rare\nExample\n{base}\n--------\nItem Level: 80\n--------\n+153 to Evasion Rating")[0]
    mod=t.filters_for(item)[0]
    assert mod.key=="explicit.stat_"+expected
    assert "уклонен" in t.translated_stat(mod.line,mod.key)


def test_tame_beast_and_unique_with_extended_options():
    gem=t.offer("Класс предмета: Камни умений\nРедкость: Камень\nПриручение зверя\n--------\nУровень: 18\nКачество: +20%")[0]
    query=t.search_query(gem,{},indexed="1day",status="online",currency="chaos")
    assert query["type"]=="Tame Beast" and query["status"]["option"]=="online"
    assert query["filters"]["misc_filters"]["filters"]["gem_level"]=={"min":18,"max":18}
    chosen=t.offer("Item Class: Rings\nRarity: Unique\nAndvarius\nGold Ring\n--------\nItem Level: 80")[0]
    query=t.search_query(chosen,{},ilvl=65,price_max=5,currency="divine")
    assert query["name"]=="Andvarius" and query["type"]=="Gold Ring"
    assert query["filters"]["type_filters"]["filters"]["ilvl"]=={"min":65}


def test_quota_remaining_has_priority():
    headers={"x-rate-limit-ip":"600:21600:3600","x-rate-limit-ip-state":"601:21600:121"}
    assert g.cooldown(headers,include_windows=False)==121
    assert g.cooldown(headers)==21600
