"""Profile- and league-specific watchlist snapshots, in Divine Orbs."""
import math
import storage


def series_path(profile,league):
    return storage.HOME/("trends-"+storage.key(profile+"|"+league)+".json")


def capture(profile,league,stars,prices):
    """One real observation per hour per favourite. Do not invent missing days."""
    if not prices or league!=prices.league or not prices.fetched_at:return
    path=series_path(profile,league)
    prior=storage.read(path,{})
    result={}
    stamp=int(prices.fetched_at)
    for name in stars:
        key=storage.key(name)
        points=prior.get(key,[])
        value=prices.lookup(name)
        if not isinstance(points,list):points=[]
        rows=[p for p in points if isinstance(p,list) and len(p)==2 and type(p[0]) is int
              and p[0]>=stamp-30*86400 and type(p[1]) in (int,float) and 0<p[1]<1e20]
        if value and math.isfinite(value) and value>0 and (not rows or stamp>=rows[-1][0]):
            if rows and rows[-1][0]//3600==stamp//3600:rows.pop()
            rows.append([stamp,value])
        if rows:result[key]=rows[-721:]
    if result!=prior:storage.write(path,result)


def history(profile,league,name,days,now):
    points=storage.read(series_path(profile,league),{}).get(storage.key(name),[])
    if not isinstance(points,list):return []
    return [(x[0],x[1]) for x in points if isinstance(x,list) and len(x)==2 and
            type(x[0]) is int and now-days*86400<=x[0]<=now and type(x[1]) in (int,float) and 0<x[1]<1e20]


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
