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


def market_review(quotes,rates=None):
    """Only compare different sellers of the same base and corruption state."""
    from statistics import median
    from trade_search import MarketRange
    import strategy
    rates=rates or {}
    exchange={"div":1,"ex":rates.get("exalted"),"chaos":rates.get("chaos")}
    units={q.price.split()[1] for q in quotes}
    convert=len(units)>1 and all(type(exchange.get(k)) in (int,float) and
                                   math.isfinite(exchange[k]) and exchange[k]>0 for k in units)
    groups={}
    rows=[]
    for i,q in enumerate(quotes):
        if q.listing_seller is None:continue
        amount,unit=q.price.split()
        price=float(amount)
        if not math.isfinite(price) or price<=0:continue
        if convert:
            price/=exchange[unit]
            unit="div"
        key=(getattr(q,"base",""),getattr(q,"corrupted",False),unit)
        sellers=groups.setdefault(key,{})
        sellers[q.listing_seller]=min(sellers.get(q.listing_seller,price),price)
        rows.append((i,key,q.listing_seller,price))
    warnings={}
    for i,key,seller,price in rows:
        peers=sorted(v for s,v in groups[key].items() if s!=seller)
        if len(peers)<4:continue
        mid=median(peers)
        # A divided market is not a reliable basis for a warning.
        if peers[len(peers)//4]<.7*mid or peers[(len(peers)-1)*3//4]>1.6*mid:continue
        if price<.7*mid:
            warnings[i]=(round(100*(1-price/mid)),mid,key[2],len(peers))
    sales=[]
    for key in groups:
        clean={}
        for i,k,seller,value in rows:
            if k==key and i not in warnings:
                clean[seller]=min(clean.get(seller,value),value)
        if len(clean)<4:continue
        band=MarketRange(*strategy.execute("range",dict(values=list(clean.values()),anonymous=False)))
        if band.confidence and band.used>=4:
            sales.append((key,band))
    return warnings,sorted(sales,key=lambda entry:-entry[1].used)


def cheap(quotes,rates=None):
    warnings,_=market_review(quotes,rates)
    return {i:info[0] for i,info in warnings.items()}
