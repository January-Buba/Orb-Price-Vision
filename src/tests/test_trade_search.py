from pathlib import Path
import base64
import gzip
import json
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import trade_search as trade

RU="""Класс предмета: Кольца
Редкость: Редкий
Пламя
Золотое кольцо
--------
Уровень предмета: 82
--------
+12% к сопротивлению огню (собственное)
--------
+100(95-110) к максимуму здоровья
+35% к сопротивлению огню
Неизвестный мод 51
Добавляет от 5 до 15 урона от огня к атакам"""

EN="""Item Class: Rings
Rarity: Rare
Ember
Gold Ring
--------
Item Level: 80
--------
+95 to maximum Life
+41% to Fire Resistance
--------
Note: ~price 1.5 divine"""


def test_bilingual_trade():
    own,_=trade.offer(RU)
    other,price=trade.offer(EN)
    assert price=="1.5 divine"
    mods=trade.modifiers(own)
    assert [m.key for m in mods]==["implicit.stat_3372524247","explicit.stat_3299347043",
                                   "explicit.stat_3372524247","","explicit.stat_1573130764"]
    assert mods[-1].value==10
    key=mods[1].key
    assert not trade.matches(own,other,{key:100},True)
    assert trade.matches(own,other,{key:90},True)
    other.base_type="Sapphire Ring"
    assert not trade.matches(own,other,{key:90},True)
    assert trade.matches(own,other,{key:90},False)
    assert trade.estimate([price,"10 chaos"],{"chaos":20},{})[0]==1


def test_search_contains_only_selected_data():
    own,_=trade.offer(RU)
    url=trade.search_url("League / A",own,{"explicit.stat_3299347043":90})
    assert url.startswith(trade.SITE+"League%20%2F%20A/")
    query=json.loads(gzip.decompress(base64.urlsafe_b64decode(url.split("/")[-1]+"===")))
    assert query["type"]=="Gold Ring"
    assert "name" not in query
    assert query["stats"]==[{"type":"and","filters":[{"id":"explicit.stat_3299347043","value":{"min":90}}]}]
    with pytest.raises(ValueError):
        trade.search_url("Standard",own,{"wrong":1})


@pytest.mark.parametrize("value",["-3","nan","inf","", "1e90"])
def test_minimum(value):
    with pytest.raises(ValueError):
        trade.limits({"example":value})


def test_magic_and_unknown():
    item,_=trade.offer(EN.replace("Rare","Magic").replace("Ember\n",""))
    assert not trade.base(item)
    assert trade.category(item)=="accessory.ring"
    with pytest.raises(ValueError):
        trade.offer(RU+"\n--------\nНеопознано")
    assert not trade.modifiers(trade.offer(EN.replace("maximum Life","maximum Life (rune)"))[0])[0].key


def test_bulk_page_import_and_filtering():
    own,_=trade.offer(RU)
    row={"base":"Gold Ring","name":"Flame","price":"~ 10","currency":"Chaos Orb",
         "mods":["+91 to maximum Life","+44% to Fire Resistance"],"implicit":[]}
    rows=[row,row,dict(row,base="Sapphire Ring"),dict(row,rarity="Magic"),
          dict(row,price="0"),dict(row,currency="Mirror"),dict(row,currency="Divine Orb",name="A",price="2")]
    got=trade.from_page(own,rows,True)
    assert len(got)==2
    assert trade.matches(own,got[0][0],{"explicit.stat_3299347043":90},True)
    assert not trade.matches(own,got[0][0],{"explicit.stat_3299347043":100},True)
    assert trade.estimate([price for _,price in got],{"chaos":20},{})==(1.25,[.5,2])
    assert not trade.from_page(own,[{},None,dict(row,price="2 / 3")],True)


def test_preset_keeps_top_three_and_excludes_implicit():
    item,_=trade.offer(RU+"\n+50 к максимуму маны\n+33% к сопротивлению холоду")
    keys=trade.suggested(item)
    assert len(keys)==3 and "explicit.stat_3299347043" in keys
    assert all(k.startswith("explicit.") for k in keys)


def test_price_units():
    assert trade.listing_price("~ 2,5","Божественная сфера")=="2.5 divine"
    assert trade.listing_price("2","CurrencyExalted.webp")=="2 exalted"
    assert trade.listing_price("10 хаос","")=="10 chaos"
    assert trade.listing_price("1","")==None


def test_tame_beast():
    item,_=trade.offer("""Класс предмета: Камни умений
Редкость: Камень
Приручение зверя
--------
Уровень: 18
Качество: +20%
Гнёзда: G-G-G
--------
Осквернено""")
    assert item.name=="Tame Beast" and item.gem_level==18
    url=trade.search_url("Standard",item,{})
    q=json.loads(gzip.decompress(base64.urlsafe_b64decode(url.split("/")[-1]+"===")))
    assert q["type"]=="Tame Beast"
    assert q["filters"]["misc_filters"]["filters"]=={"gem_level":{"min":18,"max":18},"gem_sockets":{"min":3},"corrupted":{"option":"true"}}
    assert q["filters"]["type_filters"]["filters"]=={"quality":{"min":20}}
    row=dict(base="Tame Beast",price="2",currency="chaos",properties="Level: 18\nQuality: +20%\nSockets: G-G-G\nCorrupted")
    other=trade.from_page(item,[row],True)[0][0]
    assert trade.matches(item,other,{},True)
    other.gem_level=17
    assert not trade.matches(item,other,{},True)


def test_unique_and_drop_guide():
    import reward_info
    from types import SimpleNamespace
    item,_=trade.offer(EN.replace("Rare","Unique").replace("Ember","Andvarius"))
    url=trade.search_url("Standard",item,{})
    q=json.loads(gzip.decompress(base64.urlsafe_b64decode(url.split("/")[-1]+"===")))
    assert q["name"]=="Andvarius" and q["type"]=="Gold Ring"
    item2,_=trade.offer(item.raw.replace("Andvarius","Other"))
    assert not trade.matches(item,item2,{},False)
    result=reward_info.guide("An Audience with the King",SimpleNamespace(lookup=lambda n:2 if n=="Ingenuity" else None,rates={}),False)
    assert "The King in the Mists" in result and "Ingenuity" in result


def test_equipment_properties_and_query():
    item,_=trade.offer("""Класс предмета: Луки
Редкость: Редкий
Гроза
Test Bow
--------
Физический урон: 100-200
Урон от стихий: 10–20, 20-30
Атак в секунду: 1,50
Шанс критического удара: 6,5%
--------
Уровень предмета: 82""")
    props={m.key:m.value for m in trade.equipment(item)}
    assert props=={"prop.pdps":225,"prop.edps":60,"prop.dps":285,"prop.aps":1.5,"prop.crit":6.5}
    assert trade.suggested(item)=={"prop.dps"}
    url=trade.search_url("Standard",item,{"prop.dps":275})
    q=json.loads(gzip.decompress(base64.urlsafe_b64decode(url.split("/")[-1]+"===")))
    assert q["filters"]["equipment_filters"]["filters"]=={"dps":{"min":275}}
    assert "stats" not in q
    row=dict(base="Test Bow",properties="Physical Damage: 100-200\nAttacks per Second: 1.5",price="2",currency="chaos")
    other=trade.from_page(item,[row],True)[0][0]
    assert trade.matches(item,other,{"prop.dps":225},True)
    assert not trade.matches(item,other,{"prop.dps":226},True)


def test_defences_and_mods():
    item,_=trade.offer(EN.replace("Item Level:", "Armour: 200 (augmented)\nEnergy Shield: 40\nItem Level:"))
    key="explicit.stat_3299347043"
    url=trade.search_url("Standard",item,{"prop.ar":175,"prop.es":35,key:90})
    q=json.loads(gzip.decompress(base64.urlsafe_b64decode(url.split("/")[-1]+"===")))
    assert q["filters"]["equipment_filters"]["filters"]=={"ar":{"min":175},"es":{"min":35}}
    assert q["stats"][0]["filters"]==[{"id":key,"value":{"min":90}}]


def test_market_band():
    item,_=trade.offer(EN)
    def row(seller,price):
        return dict(base="Gold Ring",name="A",price=str(price),currency="Divine Orb",seller=seller)
    rows=[row(1,1),row(1,50),row(2,.05),row(3,2),row(4,3),row(5,4),dict(row(6,500),gone=True)]
    offers=trade.from_page(item,rows,True)
    assert len(offers)==6
    assert trade.market_range(offers,{},{})==trade.MarketRange(1,2.5,4,4,1,1.75,3.25,1)
    offers=trade.from_page(item,[row(i,2) for i in range(1,9)],True)
    assert trade.market_range(offers,{},{}).confidence==2
    assert trade.market_range([(item,"100 chaos"),(item,"2 divine")],{"chaos":25},{}).middle==3
    assert trade.market_range([(item,"2 chaos")],{},{}) is None


TABLET='Класс предмета: Плитки\nРедкость: Редкий\nЖуткая печать\nПлитка Бездны\n--------\nУровень предмета: 80\n--------\nДобавляет Бездны на карту\nОсталось зарядов - 5\n--------\n17% увеличение редкости монстров на карте\n10% увеличение эффективности монстров\nБездны на карте с увеличенным на 15% шансом могут привести к Глубинам Бездны\nБездны на карте порождают увеличенное на 25% количество монстров\n'

def test_tablet_profiles_and_browser():
    item=trade.parse_item(TABLET)
    keys,_,bounds=trade.profile(item,"exact")
    assert len(keys)==4
    assert sorted(bounds.values())==[(10,10),(15,15),(17,17),(25,25)]
    quick=trade.profile(item,"quick")[0]
    broad=trade.profile(item,"broad")[0]
    assert broad < quick < keys
    url=trade.search_url("Standard",item,{k:b[0] for k,b in bounds.items()},maximums={k:b[1] for k,b in bounds.items()})
    payload=json.loads(gzip.decompress(base64.urlsafe_b64decode(url.split("/")[-1]+"===")))
    stats=payload["stats"][0]["filters"]
    assert {s["id"] for s in stats}==keys
    assert all(s["value"]["min"]==s["value"]["max"] for s in stats)


BREACH_TABLET='Класс предмета: Плитки\nРедкость: Редкий\nПечать разрыва\nПлитка Разлома\n--------\nУровень предмета: 80\n--------\nДобавляет Потусторонний Разлом на карту\nОсталось зарядов - 8\n--------\n12% увеличение редкости находимых на карте предметов\n32% увеличение количества волшебных монстров на карте\n20% увеличение эффективности редких монстров Разлома на карте\nДары утробы на карте с 26% шансом могут выпасть на один уровень выше\n'

def test_ru_breach_tablet():
    item=trade.parse_item(BREACH_TABLET)
    assert trade.category(item)=="map.tablet" and item.base_type=="Breach Tablet"
    assert trade.profile(item,"exact")[2]=={
        "explicit.stat_2306002879":(12,12),"explicit.stat_3873704640":(32,32),
        "explicit.stat_2895378479":(20,20),"explicit.stat_2889272422":(26,26)}


def test_boot_speed_beats_unrelated_rolls_in_quick_and_broad():
    item=trade.parse_item("""Item Class: Boots
Rarity: Rare
Iron March
Iron Greaves
--------
Item Level: 80
--------
+120 to maximum Life
+41% to Fire Resistance
+40% to Cold Resistance
30% increased Movement Speed""")
    for mode in ("quick","broad"):
        assert "explicit.stat_2250533757" in trade.profile(item,mode)[0]


def test_ru_decimal_roll_and_unique_slider():
    from trade_hud import roll_range
    line="+99,5(90,5-100,5) к максимуму здоровья"
    assert roll_range(line)==(90.5,100.5)
    assert roll_range("5(6-7)") is None
    assert roll_range("2(1-5) - 7(6-8)") is None
    item=trade.offer(RU.replace("+100(95-110) к максимуму здоровья",line))[0]
    mod=next(m for m in trade.filters_for(item) if m.key=="explicit.stat_3299347043")
    assert mod.value==99.5 and mod.ceiling==100.5
