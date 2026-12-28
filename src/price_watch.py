"""Profile- and league-specific watchlist snapshots, in Divine Orbs."""
import math
import storage


def changed(profile,league,stars,prices,threshold):
    if not prices or prices.league!=league or not threshold:
        return []
    path=storage.HOME/("watch-"+storage.key(profile+"|"+league)+".json")
    previous=storage.read(path,{})
    saved={}
    alerts=[]
    for name in sorted(stars):
        old=previous.get(name)
        price=prices.lookup(name)
        valid=type(old) in (float,int) and math.isfinite(old) and old>0
        if not price or not math.isfinite(price) or price<=0:
            if valid:saved[name]=old
            continue
        if valid:
            delta=100*(price/old-1)
            if abs(delta)+1e-8<threshold:
                saved[name]=old
                continue
            alerts.append((name,delta,price))
        saved[name]=price
    if saved!=previous:
        storage.write(path,saved)
    return sorted(alerts,key=lambda x:-abs(x[1]))


def cheap(quotes):
    """Compare against other sellers in the same currency, never against own duplicates."""
    import statistics
    groups={}
    for q in quotes:
        if not q.listing_seller:continue
        price,unit=q.price.split()
        sellers=groups.setdefault(unit,{})
        sellers[q.listing_seller]=min(sellers.get(q.listing_seller,float("inf")),float(price))
    result={}
    for i,q in enumerate(quotes):
        price,unit=q.price.split()
        peers=[v for seller,v in groups.get(unit,{}).items() if seller!=q.listing_seller]
        if len(peers)<4 or not q.listing_seller:continue
        ratio=float(price)/statistics.median(peers)
        if ratio<.7:result[i]=round(100*(1-ratio))
    return result
