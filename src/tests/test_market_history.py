from types import SimpleNamespace
import market_history as history
import trade_search as trade
from item_parser import parse_item


def test_separate_series():
    stats=[{"id":"a","value":{"min":30}},{"id":"b","value":{"min":5}}]
    def make(league="Standard"):
        return history.series(league,{"stats":[{"type":"and","filters":stats}]})
    key=make()
    stats.reverse()
    assert key==make() and key!=make("Hardcore")
    stats[0]["value"]["min"]=6
    assert key!=make()


def test_samples(tmp_path,monkeypatch):
    monkeypatch.setattr(history.storage,"HOME",tmp_path)
    now=history.DAY*40
    key=history.series("private",{"name":"secret item"})
    def band(value):
        return SimpleNamespace(middle=value,used=4)
    history.record(key,[("ex",band(5)),("chaos",band(2))],now)
    history.record(key,[("ex",band(10))],now+30)
    history.record(key,[("ex",band(15))],now+900)
    assert history.lookup(key,now=now+900)=={
        "ex":[(now+30,10,4),(now+900,15,4)],"chaos":[(now,2,4)]}
    assert not history.lookup(key,1,now+2*history.DAY)
    assert not history.lookup("other",now=now+900)
    path=tmp_path/"market-history.json"
    assert "secret item" not in path.read_text()
    history.record(key,[("ex",band(7))],now+31*history.DAY)
    assert len(history.storage.read(path,[]))==1
    path.write_text("[null,1,{}]")
    assert history.lookup(key)=={}


def test_rare_combined_filter():
    item=parse_item("""Item Class: Rings
Rarity: Rare
Doom Song
Gold Ring
--------
Item Level: 80
--------
+100 to maximum Life
+35% to Fire Resistance
+25% to Cold Resistance""")
    assert trade.combined_resists(item,trade.filters_for(item))
    keys,pct,overrides=trade.profile(item,"resists")
    assert keys=={"explicit.stat_3299347043","pseudo.pseudo_total_resistance"}
    assert pct==90 and not overrides
    query=trade.search_query(item,{m.key:m.value*pct/100 for m in trade.filters_for(item) if m.key in keys})
    assert {"id":"pseudo.pseudo_total_resistance","value":{"min":54}} in query["stats"][0]["filters"]


def test_price_summary_history(tmp_path,monkeypatch):
    monkeypatch.setattr(history.storage,"HOME",tmp_path)
    offers=[(SimpleNamespace(listing_seller=s),f"{v} div") for s,v in zip("aabcd",[2,3,4,6,40])]
    band=trade.market_range(offers,{},{})
    assert (band.minimum,band.average,band.middle)==(2,13,4)
    history.record("one",[("div",band)],now=100)
    assert history.latest("one",101)==[["div",100,4,3,2,13]]
    assert not history.latest("two",101)
    assert not history.latest("one",101+7*history.DAY)
