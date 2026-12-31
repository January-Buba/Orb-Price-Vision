from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import affix_prices
import guest_trade
import trade_search as trade
from price_sources import NinjaPrices
from trade_hud import TradeHUD,price_groups
from test_guest_trade import listing

BOOTS="""Item Class: Boots
Rarity: Rare
Test
Rich Slippers
--------
Evasion Rating: 254
--------
Item Level: 83
--------
30% increased Movement Speed
+36 to maximum Life
+20% to Fire Resistance
+22% to Lightning Resistance
+26% to Chaos Resistance"""


def test_live_standard_first_page_regression():
    data=[listing(1,"alch" if i<6 else "chance",str(i)) for i in range(10)]
    rows=guest_trade.parse_rows(data)
    assert len(rows)==10
    assert price_groups(rows,{})==[("1 alch",6),("1 chance",4)]
    prices=NinjaPrices("Standard",by_name={"orb of alchemy":(.01,"Currency"),"orb of chance":(.02,"Currency")})
    rates=guest_trade.market_rates(prices)
    assert rates["alch"]==100 and rates["chance"]==50
    assert price_groups(rows,rates)==[("0.01 div",10)]
    assert [r.price for r in rows]==["1 alch"]*6+["1 chance"]*4


@pytest.mark.parametrize("item_class",["Boots","Сапоги","Ботинки"])
def test_smart_boot_search(item_class):
    item=trade.offer(BOOTS.replace("Boots",item_class))[0]
    assert not trade.exact_base(item)
    keys=affix_prices.recommend(item,[])
    assert keys=={"prop.ev","explicit.stat_2250533757","pseudo.pseudo_total_elemental_resistance","explicit.stat_2923486259"}
    hud=SimpleNamespace(overrides={},simulated={},item=item,profile="quick",percent=SimpleNamespace(get=lambda:90))
    values={m.key:TradeHUD.bounds(hud,m)[0] for m in trade.filters_for(item) if m.key in keys}
    q=trade.search_query(item,values,False,**TradeHUD.default_options(hud))
    assert "type" not in q and "name" not in q
    assert q["filters"]["type_filters"]["filters"]=={"rarity":{"option":"nonunique"},"category":{"option":"armour.boots"}}
    assert q["filters"]["misc_filters"]["filters"]["corrupted"]=={"option":"false"}
    assert values["explicit.stat_2250533757"]==30
    exact=trade.search_query(item,{},trade.exact_base(item,"exact"))
    assert exact["type"]=="Rich Slippers"


def test_relax_keeps_price_and_seller_options():
    hud=SimpleNamespace(pending=False,selected={"roll"},simulated={"roll":3},overrides={"roll":(3,5)},
        options={"status":"online","price_max":25},exact=True,invalidate=Mock(),start=Mock())
    TradeHUD.relax_stats(hud)
    assert not hud.selected and not hud.overrides and not hud.simulated
    assert hud.exact and hud.options=={"status":"online","price_max":25}
    hud.start.assert_called_once_with()


def test_normal_base():
    item=trade.offer("Item Class: Rings\nRarity: Normal\nGold Ring\n--------\nItem Level: 80")[0]
    query=trade.search_query(item,{},trade.exact_base(item))
    assert query["type"]=="Gold Ring"
    assert query["filters"]["type_filters"]["filters"]["rarity"]["option"]=="normal"


@pytest.mark.parametrize("name",["Богатые тапочки","Богатые тапочки скорости","Quick Luxurious Slippers of Speed"])
def test_magic_exact_base(name):
    item=trade.offer(f"Класс предмета: Сапоги\nРедкость: Волшебный\n{name}\n--------\nУровень предмета: 81")[0]
    assert not trade.exact_base(item) and trade.exact_base(item,"exact")
    assert trade.search_query(item,{},True)["type"]=="Luxurious Slippers"
    assert "type" not in trade.search_query(item,{},False)
