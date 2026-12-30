from types import SimpleNamespace
import affix_prices
import price_watch
from trade_hud import TradeHUD
from test_prices213 import ITEM, offer, batch


def test_separated_cluster():
    rows=[offer(i,x) for i,x in enumerate([1,2,2,10,11,12,13,14])]
    warnings,sales=price_watch.market_review(rows)
    assert set(warnings)=={0,1,2}
    assert warnings[1][1:]==(12,"chaos",5)
    assert sales[0][1].used==5
    hud=SimpleNamespace(t=lambda ru,en:ru,app=SimpleNamespace(local=str))
    assert TradeHUD.sale_text(hud,sales[0])=="Быстро 11 chaos  ·  Выгодно 13 chaos"
    assert not price_watch.market_review(rows[:3]*5+rows[3:6])[0]
    assert not price_watch.market_review([offer(i,x) for i,x in enumerate([1,2,2,2,10,11,12,13])])[0]


def test_auto_independent_rolls():
    evidence=affix_prices.effects(ITEM,affix_prices.samples("L",ITEM,batch()))
    assert affix_prices.recommend(ITEM,evidence)=={evidence[0].mod.key,"pseudo.pseudo_total_resistance"}


def test_offline_reference_and_metrics(tmp_path,monkeypatch):
    import market_history as history
    import storage
    from trade_search import MarketRange
    monkeypatch.setattr(storage,"HOME",tmp_path)
    now=1800000000
    for i,mid in enumerate([20,22,21,1,80]):
        band=MarketRange(mid,mid,mid,6,2,mid,mid,0,mid/2,mid+1)
        history.record("a",[("chaos",band)],now-900*(4-i),partial=i==4)
    points=history.timeline("a",now=now)["chaos"]
    assert (points[-1].minimum,points[-1].average)==(40,81)
    assert history.local_reference(points,now)==(20.5,4)
    assert not history.local_reference(points[:2],now)
    assert not history.local_reference(points,now+history.DAY+1)
    assert not history.timeline("b",now=now)
