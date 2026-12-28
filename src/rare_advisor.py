"""Rank loaded listings by observed rolls. No extra network calls."""
import trade_search as trade


def drivers(item):
    if item.rarity!="Rare" or item.unidentified:
        return []
    by_key={}
    for m in trade.filters_for(item):
        if m.key.startswith(("explicit.","prop.")) and m.value>0:
            by_key[m.key]=m
    return sorted(by_key.values(),key=lambda m:trade.priority(item,m),reverse=True)[:5]


def matches(item,quotes):
    """Same base, same corruption, at least two comparable positive rolls."""
    mods=drivers(item)
    if len(mods)<2 or not trade.base(item):
        return []
    weights=[trade.priority(item,m) for m in mods]
    result=[]
    for q in quotes:
        if q.corrupted!=item.corrupted:
            continue
        parsed=trade.from_page(item,[q.row()],True)
        if not parsed:
            continue
        values={m.key:m.value for m in trade.filters_for(parsed[0][0]) if m.key and m.value>0}
        ratios=[min(v,m.value)/max(v,m.value) if (v:=values.get(m.key)) else 0 for m in mods]
        score=sum(w*r for w,r in zip(weights,ratios))/sum(weights)
        count=sum(r>=.8 for r in ratios)
        if count>=2 and score>=.75 and min(ratios[:2])>=.75:
            result.append((score,count,q))
    return sorted(result,key=lambda r:r[0],reverse=True)


def guidance(rows,rates):
    """Only make a price suggestion from known, distinct sellers in comparable units."""
    offers=[(q,q.price) for _,_,q in rows if q.listing_seller is not None]
    if len({q.listing_seller for q,_ in offers})<4:
        return None
    units={p.split()[1] for _,p in offers}
    if len(units)==1:
        unit=next(iter(units))
        band=trade.market_range(offers,{"chaos":1,"exalted":1},{})
    else:
        if not all(u=="div" or rates.get("exalted" if u=="ex" else u) for u in units):
            return None
        unit="div"
        band=trade.market_range(offers,rates,{})
    if not band or band.used<4 or band.confidence==0:
        return None
    return band,unit
