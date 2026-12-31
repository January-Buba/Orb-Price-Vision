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
    from trade_search import MarketRange
    import strategy
    rates=rates or {}
    exchange={**rates,"div":1,"ex":rates.get("exalted"),"chaos":rates.get("chaos")}
    units={q.price.split()[1] for q in quotes}
    convert=len(units)>1 and all(type(exchange.get(k)) in (int,float) and
                                   math.isfinite(exchange[k]) and exchange[k]>0 for k in units)
    groups={}
    sellers={}
    prices={}
    for i,q in enumerate(quotes):
        if q.listing_seller is None:continue
        amount,unit=q.price.split()
        price=float(amount)
        if not math.isfinite(price) or price<=0:continue
        if convert:
            price/=exchange[unit]
            unit="div"
        if not math.isfinite(price) or price<=0:continue
        key=(getattr(q,"base",""),getattr(q,"corrupted",False),unit)
        seller=sellers.setdefault(q.listing_seller,len(sellers))
        groups.setdefault(key,[]).append((i,seller,price))
        prices[i]=price
    warnings={}
    sales=[]
    if not groups:return warnings,sales
    result=strategy.execute("review",{"groups":list(groups.values()),
                                      "known_base":[bool(k[0]) for k in groups]})
    for key,(flags,values) in zip(groups,result,strict=True):
        for i,mid,n in flags:
            warnings[i]=(round(100*(1-prices[i]/mid)),mid,key[2],n)
        if values:
            band=MarketRange(*values)
            if band.confidence and band.used>=4:sales.append((key,band))
    return warnings,sorted(sales,key=lambda entry:-entry[1].used)


def cheap(quotes,rates=None):
    warnings,_=market_review(quotes,rates)
    return {i:info[0] for i,info in warnings.items()}
