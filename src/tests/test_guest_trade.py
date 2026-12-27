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

