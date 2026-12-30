from dataclasses import replace
import pytest
import storage
import trade_search as trade
import affix_prices as prices
from item_parser import parse_item
from guest_trade import Quote

ITEM=parse_item("""Item Class: Rings
Rarity: Rare
Doom Song
Gold Ring
--------
Item Level: 80
--------
+100 to maximum Life
+35% to Fire Resistance
+25% to Cold Resistance""")


def offer(i,amount,life=100,unit="chaos"):
    return Quote(f"{amount} {unit}",i,"Private Name","Gold Ring",80,
                 (f"+{life} to maximum Life","+35% to Fire Resistance","+25% to Cold Resistance"),(),())


def batch():
    return [offer(i,x,100 if i<4 else 60) for i,x in enumerate([20,22,21,24,10,9,11,12])]


def test_cohorts_and_filters(tmp_path,monkeypatch):
    monkeypatch.setattr(storage,"HOME",tmp_path)
    prices.record("L",ITEM,batch()+[offer(0,200)])
    rows=prices.history("L",ITEM)
    effect,=prices.effects(ITEM,rows)
    assert effect.counts==(4,4) and (effect.strong,effect.weak)==(21.5,10.5)
    assert "Life" in effect.mod.line
    assert effect.mod.key in prices.recommend(ITEM,[effect])
    assert "pseudo.pseudo_total_resistance" in prices.recommend(ITEM,[])
    assert not prices.history("Other",ITEM)
    assert not prices.history("L",replace(ITEM,corrupted=True))
    assert not prices.history("L",replace(ITEM,base_type="Iron Ring"))
    for f in tmp_path.iterdir():
        assert b"Private Name" not in f.read_bytes()


def test_no_pooling():
    for rows in [batch()[:6],batch()[:4]+[offer(i,10,55,"div") for i in range(4,8)],
                 batch()[:4]+[offer(4,x,60) for x in range(10,15)],
                 batch()[:4]+[replace(q,explicit=q.explicit[:1]) for q in batch()[4:]]]:
        assert not prices.effects(ITEM,prices.samples("L",ITEM,rows))


def test_history_limits(tmp_path,monkeypatch):
    monkeypatch.setattr(storage,"HOME",tmp_path)
    now=1700000000
    monkeypatch.setattr(prices.time,"time",lambda:now)
    prices.record("L",ITEM,batch())
    now+=100
    prices.record("L",ITEM,batch()[::-1])
    assert len(prices.history("L",ITEM))==1
    now+=8*86400
    assert not prices.estimate("L",ITEM)
    assert prices.history("L",ITEM)
    now+=23*86400
    assert not prices.history("L",ITEM)


def test_sale_tiers_and_flag():
    from price_watch import market_review
    rows=[offer(i,x) for i,x in enumerate([1,10,12,14,16,18])]
    warnings,sales=market_review(rows+[offer(2,100)])
    assert warnings=={0:(93,14,"chaos",5)}
    key,band=sales[0]
    assert key[2]=="chaos" and band.used==5
    assert (band.quick,band.middle)==(12,14)
    assert not market_review(rows[:3]*8)[1]
    assert not market_review([offer(None,10)]*8)[1]
    assert not market_review([offer(i,x) for i,x in enumerate([1,1,1,100,100,100])])[1]


def test_cross_currency_requires_rates():
    from price_watch import market_review
    rows=[offer(0,3)]+[offer(i,1,unit="div") for i in range(1,5)]
    assert not market_review(rows)[0]
    warnings,sales=market_review(rows,{"chaos":20})
    assert warnings=={0:(85,1,"div",4)}
    assert sales[0][1].middle==1
    assert not market_review(rows[:4]+[replace(rows[4],base="Iron Ring")],{"chaos":20})[0]
    assert not market_review(rows[:4]+[replace(rows[4],corrupted=True)],{"chaos":20})[0]


def test_comparison_includes_both_cohorts():
    target=next(m for m in prices.drivers(ITEM) if "Life" in m.line)
    limits=prices.comparison_filters(ITEM,target.key)
    assert limits[target.key]==(45,115)
    assert len(limits)==3
    assert trade.search_query(ITEM,{k:lo for k,(lo,hi) in limits.items()},True,
                              maximums={k:hi for k,(lo,hi) in limits.items()})
    assert not prices.comparison_filters(ITEM,"unknown")
