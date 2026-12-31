"""Rank loaded listings by observed rolls. No extra network calls."""
import math

import trade_search as trade


def _stats(item):
    if item.rarity != "Rare" or item.unidentified:
        return {}
    return {m.key: m for m in trade.filters_for(item)
            if m.key.startswith(("explicit.", "prop.")) and m.value > 0}


def drivers(item):
    return trade.comparable_rolls(item, _stats(item), 5)


def matches(item,quotes):
    """Same base, same corruption, at least two comparable positive rolls."""
    target = _stats(item)
    mods = trade.comparable_rolls(item, target, 5)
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
        ratios = [trade.roll_similarity(m, target, values) for m in mods]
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
    if len(units) == 1:
        unit = next(iter(units))
        rates = {"chaos": 1, "exalted": 1,unit:1}
    else:
        unit = "div"
        for currency in units - {"div"}:
            rate = rates.get("exalted" if currency == "ex" else currency)
            if type(rate) not in (int, float) or not math.isfinite(rate) or rate <= 0:
                return None
    band = trade.market_range(offers, rates, {}, trim_summary=True)
    if not band or band.used < 4 or band.confidence == 0:
        return None
    return band, unit


def price_side(quote, band, unit, rates):
    """Compare an ask to the retained range without hiding any listings."""
    if quote.listing_seller is None:
        return 0
    amount, currency = quote.price.split()
    if currency == unit:
        value = float(amount)
    elif unit == "div":
        try:
            value = (float(amount)/rates[currency] if currency in rates and rates[currency]>0
                     else trade.estimate([quote.price], rates, {})[0])
        except ValueError:
            return 0
    else:
        return 0
    return band.position(value)
