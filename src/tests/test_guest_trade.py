from pathlib import Path
import sys
import json
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import guest_trade as guest
from trade_search import offer
from trade_hud import price_groups,price_bands

SAMPLE="Item Class: Rings\nRarity: Rare\nMy secret name\nGold Ring\n--------\nItem Level: 80\n--------\n+40 to maximum Life"
ITEM=offer(SAMPLE)[0]


def listing(amount=2,unit="chaos",seller="Seller"):
    return {"item":{"baseType":"Gold Ring","ilvl":82,"explicitMods":["+50 to maximum Life"]},
            "listing":{"account":{"name":seller},"price":{"amount":amount,"currency":unit}}}


def test_public_search_and_cache(monkeypatch):
    client=guest.PublicTrade()
    calls=[]
    def request(kind,path,body=None):
        calls.append((kind,path,body))
        if kind=="search":
            return {"result":["a"+str(i) for i in range(18)],"id":"query_1"}
        return {"result":[None,listing(),listing(4),listing(7,"unknown")]}
    monkeypatch.setattr(client,"request",request)
    rows,cached=client.find("Temp League",ITEM,{"explicit.stat_3299347043":36},True)
    assert not cached and len(rows)==2
    assert "Seller" not in repr(rows) and rows[0].listing_seller==rows[1].listing_seller
    assert rows[0].row()["price"]=="2"
    assert client.find("Temp League",ITEM,{"explicit.stat_3299347043":36},True)==(rows,True)
    assert len(calls)==2 and calls[0][1]=="search/poe2/Temp%20League"
    assert calls[1][1]=="fetch/a0,a1,a2,a3,a4,a5,a6,a7,a8,a9?query=query_1"
    assert b"secret" not in calls[0][2]
    payload=json.loads(calls[0][2])
    assert payload["query"]["stats"][0]["filters"][0]["value"]=={"min":36}
    assert payload["sort"]=={"price":"asc"}


def test_missing_rates_and_currency_groups():
    rows=guest.parse_rows([listing(1,"exalted"),listing(5,"divine","b"),listing(3,"exalted","c")])
    assert price_groups(rows,{})==[("2 ex",2),("5 div",1)]
    assert price_groups(rows,{"exalted":300,"chaos":25})==[("3.0 ex",3)]
    assert not guest.parse_rows([None,listing(-1),listing(float("nan")),listing(0)])


def test_hud_band_uses_cheapest_per_seller_and_discards_extreme_low():
    rows=guest.parse_rows([listing(1),listing(12,"chaos","b"),listing(99,"chaos","b"),
                           listing(14,"chaos","c"),listing(16,"chaos","d")])
    (band,show),=price_bands(rows,{})
    assert (band.low,band.middle,band.high,band.used)==(12,14,16,3)
    assert show(band.middle)=="14 chaos"


def test_hud_band_currency_labels_remain_independent():
    rows=guest.parse_rows([listing(1,"exalted"),listing(2,"divine","b")])
    assert [show(b.low) for b,show in price_bands(rows,{})]==["1 ex","2 div"]


def test_quota_windows():
    assert guest.cooldown({"x-rate-limit-ip":"5:10:60,15:60:300","x-rate-limit-ip-state":"4:10:0,15:60:0"})==60
    assert guest.cooldown({"x-rate-limit-ip":"5:10:60","x-rate-limit-ip-state":"3:10:23"})==23


@pytest.mark.parametrize("status,reason",[(429,"limit"),(403,"access"),(401,"access"),(302,"access"),(502,"offline")])
def test_no_retry_or_login(status,reason,monkeypatch):
    from unittest.mock import MagicMock
    conn=MagicMock()
    response=conn.getresponse.return_value
    response.status=status
    response.getheaders.return_value=[("Retry-After","45"),("X-Rate-Limit-Ip","600:21600:3600"),
                                      ("X-Rate-Limit-Ip-State","600:21600:0")]
    monkeypatch.setattr(guest.http.client,"HTTPSConnection",lambda *a,**kw:conn)
    monkeypatch.setattr(guest,"tls_context",lambda:None)
    client=guest.PublicTrade()
    with pytest.raises(guest.Unavailable) as exc:
        client.find("Standard",ITEM,{},True)
    assert exc.value.reason==reason
    if status==429:
        assert exc.value.delay==45
        with pytest.raises(guest.Unavailable):
            client.find("Standard",ITEM,{},True)
    assert conn.request.call_count==1 and conn.close.called
    headers=conn.request.call_args.args[3]
    assert not {"Authorization","Cookie"} & headers.keys()


def test_no_results(monkeypatch):
    client=guest.PublicTrade()
    monkeypatch.setattr(client,"request",lambda *args:{"result":[]})
    assert client.find("Standard",ITEM,{},True)==((),False)



def test_sale_quartiles_exclude_both_tails_but_keep_original_offers():
    rows=guest.parse_rows([listing(x,"chaos",str(n)) for n,x in enumerate([1,12,14,16,19,21,24,27,32,350])])
    (band,show),=price_bands(rows,{})
    assert len(rows)==10 and band.used==8 and band.excluded==2
    assert band.actionable
    assert (band.quick,band.middle,band.patient)==(15.5,20,24.75)
    assert show(band.middle)=="20 chaos"


@pytest.mark.parametrize("values",[[12,14,18],[1,1,100,100],[20]*8])
def test_no_sale_tiers_for_sparse_split_or_flat_samples(values):
    rows=guest.parse_rows([listing(x,"chaos",str(n)) for n,x in enumerate(values)])
    (band,_),=price_bands(rows,{})
    assert not band.actionable
    assert band.used==len(values)


def test_one_seller_across_currencies_and_unknown_dates():
    rows=guest.parse_rows([listing(2,"divine","A"),listing(20,"chaos","A"),listing(2,"divine","B")])
    (band,_),=price_bands(rows,{"chaos":20,"exalted":300})
    assert band.used==2 and band.middle==1.5
    assert guest.activity(rows)==(2,None)


def test_activity_counts_loaded_rows_only():
    from datetime import datetime,timezone
    rows=[]
    for when in ["2026-01-02T10:01:00Z","2026-01-02T10:00:00Z","unknown"]:
        row=listing()
        row["listing"]["indexed"]=when
        rows.append(row)
    assert guest.activity(guest.parse_rows(rows),datetime(2026,1,3,10,tzinfo=timezone.utc))==(1,1)


def test_model_requires_comparable_baseline():
    from trade_hud import TradeHUD
    from types import SimpleNamespace
    def samples(x):
        return guest.parse_rows([listing(x,"chaos",str(i)) for i in range(5)])
    view=TradeHUD.__new__(TradeHUD)
    view.t=lambda ru,en:en
    view.batch=samples(10)
    view.percent=SimpleNamespace(get=lambda:90)
    view.options={}
    view.selected={"life"}
    view.exact=True
    view.overrides={}
    view.baseline=view.comparison()
    view.batch=samples(15)
    view.simulated={"life":110}
    assert "+50.0%" in view.model_delta()
    view.options["status"]="online"
    assert not view.model_delta()
    view.options.clear()
    view.selected.add("extra")
    assert not view.model_delta()
