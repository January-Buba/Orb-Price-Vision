"""Offline comparisons within one real market page. No seller IDs on disk."""
from statistics import median, fmean
import threading
import time
import storage
import trade_search as trade

_lock=threading.Lock()


def group(league,item):
    if item.rarity not in ("Rare","Magic") or item.unidentified:
        return None
    base=trade.base(item) if item.rarity=="Rare" else trade.category(item)
    if base and league:
        return storage.key(repr((league,base,item.rarity,item.corrupted)))


def stats(item):
    return {m.key:m for m in trade.filters_for(item)
            if m.key.startswith(("explicit.","prop.")) and m.value>0}


def pages(now):
    return [p for p in storage.read(storage.HOME/"affix-prices.json",[])
            if isinstance(p,list) and len(p)==4 and type(p[1]) is int
            and now-7*86400<=p[1]<=now and p[2] in ("chaos","ex","div")
            and isinstance(p[3],list)]


def record(league,item,batch):
    key=group(league,item)
    if not key:return
    units={}
    for q in batch:
        if q.listing_seller is None or q.corrupted!=item.corrupted:continue
        amount,unit=q.price.split()
        if unit not in ("chaos","ex","div") or not 0<float(amount)<1e20:continue
        parsed=trade.from_page(item,[q.row()],True)
        if not parsed:continue
        values={k:m.value for k,m in stats(parsed[0][0]).items()}
        if len(values)>=2:
            units.setdefault(unit,{}).setdefault(q.listing_seller,[float(amount),values])
    now=int(time.time())
    new=[[key,now,u,list(rows.values())[:40]] for u,rows in units.items() if len(rows)>=3]
    if new:
        with _lock:
            storage.write(storage.HOME/"affix-prices.json",(pages(now)+new)[-96:])


def estimate(league,item):
    key=group(league,item)
    if not key:return
    mods=sorted(stats(item).values(),key=lambda m:trade.priority(item,m),reverse=True)[:3]
    if len(mods)<2:return
    for k,stamp,unit,rows in reversed(pages(int(time.time()))):
        if k!=key:continue
        prices=[]
        for row in rows:
            if not isinstance(row,list) or len(row)!=2:continue
            price,values=row
            if type(price) not in (int,float) or not 0<price<1e20 or not isinstance(values,dict):continue
            if all(type(v:=values.get(m.key)) in (int,float) and .8*m.value<=v<=1.25*m.value for m in mods):
                prices.append(price)
        if len(prices)>=3:
            mid=median(prices)
            band=trade.MarketRange(min(prices),mid,max(prices),len(prices),0,mid,mid,0,min(prices),fmean(prices))
            return band,unit,stamp,mods
