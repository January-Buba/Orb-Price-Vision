"""Which currency buys or sells an item best, by the average rates of poe.ninja."""
import math
import re
import time
import urllib.parse
from price_sources import _http_json, TradeUnavailable
from price_floor import per_divine

KEEP=600     # seconds; poe.ninja itself caches the page for ten minutes
THIN=20      # divines traded: below this the rate of a pair says little
_seen={}


def slug(name):
    return re.sub(r"[^a-z0-9:]+","-",re.sub("['\u2019]","",name.lower())).strip("-")


def pairs(league,category,name):
    """[(currency, how much of it one item costs, divines traded)]"""
    key=league,name
    if key in _seen and time.monotonic()-_seen[key][0]<KEEP:
        return _seen[key][1]
    data,_=_http_json("https://poe.ninja/poe2/api/economy/exchange/current/details?"+
                      urllib.parse.urlencode({"league":league,"type":category,"id":slug(name)}),timeout=10)
    try:
        found=[({"divine":"div","exalted":"ex"}.get(p["id"],p["id"]),float(p["rate"]),float(p.get("volumePrimaryValue") or 0)) for p in data["pairs"]]
    except (KeyError,TypeError,ValueError) as exc:
        raise TradeUnavailable("Invalid pairs") from exc
    found=[p for p in found if p[0] in ("div","ex","chaos") and math.isfinite(p[1]) and p[1]>0 and math.isfinite(p[2])]
    _seen[key]=time.monotonic(),found
    return found


def ways(found,rates):
    """Pairs from the cheapest, all in divines; over is how much dearer than the cheapest busy pair."""
    rows=[dict(currency=c,rate=rate,cost=rate/per_divine(c,rates),volume=volume,thin=volume<THIN)
          for c,rate,volume in found if per_divine(c,rates)]
    rows.sort(key=lambda r:(r["thin"],r["cost"]))
    for row in rows:
        row["over"]=row["cost"]/rows[0]["cost"]-1
    return rows
