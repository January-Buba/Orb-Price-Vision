"""Offline comparisons within one real market page. No seller IDs on disk."""
from statistics import median, fmean
import json
import sqlite3
import logging
from contextlib import closing
from dataclasses import dataclass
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


def samples(league,item,batch):
    key=group(league,item)
    if not key:return []
    units={}
    for q in batch:
        if q.listing_seller is None or q.corrupted!=item.corrupted:continue
        amount,unit=q.price.split()
        if unit not in ("chaos","ex","div") or not 0<float(amount)<1e20:continue
        parsed=trade.from_page(item,[q.row()],True)
        if not parsed:continue
        values={k:m.value for k,m in stats(parsed[0][0]).items()}
        if len(values)>=2:
            sellers=units.setdefault(unit,{})
            old=sellers.get(q.listing_seller)
            if not old or float(amount)<old[0]:
                sellers[q.listing_seller]=[float(amount),values]
    now=int(time.time())
    return [[key,now,u,list(rows.values())[:40]] for u,rows in units.items() if len(rows)>=3]


def record(league,item,batch):
    new=samples(league,item,batch)
    if not new:return
    now=new[0][1]
    with _lock:
        # Keep the existing short-term offline cache compatible with 2.12.
        storage.write(storage.HOME/"affix-prices.json",(pages(now)+new)[-96:])
        with closing(sqlite3.connect(storage.HOME/"affix-history.sqlite3",timeout=.4)) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS samples (scope TEXT, stamp INTEGER, unit TEXT, payload TEXT, PRIMARY KEY(scope,unit,payload))")
            db.execute("CREATE INDEX IF NOT EXISTS recent ON samples(scope,stamp DESC)")
            for scope,stamp,unit,rows in new:
                payload=json.dumps(sorted(rows,key=lambda r:(r[0],sorted(r[1].items()))),sort_keys=True,separators=(",",":"),allow_nan=False)
                db.execute("INSERT OR REPLACE INTO samples VALUES(?,?,?,?)",(scope,stamp,unit,payload))
            db.execute("DELETE FROM samples WHERE stamp < ?",(now-30*86400,))
            db.execute("DELETE FROM samples WHERE rowid IN (SELECT rowid FROM samples ORDER BY stamp DESC,rowid DESC LIMIT -1 OFFSET 1200)")


def history(league,item,days=30):
    key=group(league,item)
    if not key:return []
    now=int(time.time())
    path=storage.HOME/"affix-history.sqlite3"
    found=[]
    if path.exists():
        try:
            with closing(sqlite3.connect(path,timeout=.05)) as db:
                rows=db.execute("SELECT stamp,unit,payload FROM samples WHERE scope=? AND stamp BETWEEN ? AND ? ORDER BY stamp DESC,rowid DESC LIMIT 48",
                                (key,now-days*86400,now))
                for stamp,unit,payload in rows:
                    data=json.loads(payload)
                    if unit in ("chaos","ex","div") and isinstance(data,list):
                        found.append([key,stamp,unit,data])
        except (sqlite3.Error,ValueError,TypeError):
            logging.warning("Could not read local affix history")
    if not found:
        # Older installations may still have samples in the JSON file only.
        found.extend(row for row in pages(now) if row[0]==key and row[1]>=now-days*86400)
    return sorted(found,key=lambda row:-row[1])[:48]


def valid_rows(rows):
    for row in rows[:40]:
        if not isinstance(row,list) or len(row)!=2:continue
        price,values=row
        if type(price) not in (int,float) or not 0<price<1e20 or not isinstance(values,dict):continue
        yield price,{k:v for k,v in values.items() if type(v) in (int,float) and 0<v<1e12}


@dataclass(frozen=True)
class Effect:
    mod:object
    unit:str
    stamp:int
    strong:float
    weak:float
    counts:tuple

    @property
    def ratio(self):
        return self.strong/self.weak


def drivers(item):
    return sorted(stats(item).values(),key=lambda m:trade.priority(item,m),reverse=True)[:6]


def comparison_filters(item,key):
    """Include both buckets in a single user-initiated search."""
    mods=drivers(item)
    target=next((m for m in mods if m.key==key),None)
    if target is None or len(mods)<2:return {}
    bounds={key:(round(target.value*.45,2),round(target.value*1.15,2))}
    for m in [m for m in mods if m.key!=key][:2]:
        bounds[m.key]=(round(m.value*.8,2),round(m.value*1.25,2))
    return bounds


def effects(item,observations):
    """Compare two cohorts within one page. Never pool seller IDs across searches."""
    mods=drivers(item)
    if len(mods)<2:return []
    result={}
    for _,stamp,unit,rows in observations:
        if len(rows)<6:continue
        sample=list(valid_rows(rows))
        for mod in mods:
            if mod.key in result:continue
            # Hold up to two other high-priority properties close to the target.
            controls=[m for m in mods if m.key!=mod.key][:2]
            strong,weak=[],[]
            for price,values in sample:
                if not all(.8<=values.get(m.key,0)/m.value<=1.25 for m in controls):continue
                roll=values.get(mod.key)
                if roll is None:continue
                if .9<=roll/mod.value<=1.15:strong.append(price)
                elif .45<=roll/mod.value<.8:weak.append(price)
            if min(len(strong),len(weak))<3:continue
            # Do not present a premium based on divided price clusters.
            if any(sum(.5*mid<=x<=2*mid for x in bucket)<.7*len(bucket)
                   for bucket in (strong,weak) for mid in [median(bucket)]):continue
            result[mod.key]=Effect(mod,unit,stamp,median(strong),median(weak),(len(strong),len(weak)))
        if len(result)==len(mods):break
    return sorted(result.values(),key=lambda e:e.ratio,reverse=True)


def recommend(item,evidence):
    """Choose a compact set of meaningful filters, letting observed premiums rank first."""
    if item.rarity not in ("Rare","Magic") or item.unidentified:return set()
    mods=stats(item)
    # Reserve one slot per independent signal. Avoid double-counting DPS
    # or requiring specific elements when the combined roll is enough.
    premiums={e.mod.key:e.ratio for e in evidence if e.mod.key in mods}
    resist=trade.ELEMENTS.keys() | {"2923486259"}
    combine=trade.combined_resists(item,trade.filters_for(item))
    ranked={}
    for m in trade.comparable_rolls(item,mods,len(mods)):
        key=m.key
        ratio=premiums.get(key,1)
        if ratio < .85:continue
        if combine and key.partition("stat_")[2] in resist:
            key="pseudo.pseudo_total_resistance"
        score=(ratio>=1.15,ratio if ratio>=1.15 else 1,trade.priority(item,m))
        ranked[key]=max(score,ranked.get(key,score))
    if trade.category(item)=="armour.boots" and combine:
        # Keep chaos separate: a high fire roll does not replace chaos resistance.
        elemental=[k for k in mods if k.partition("stat_")[2] in trade.ELEMENTS]
        chaos="explicit.stat_2923486259"
        if len(elemental)>=2 and chaos in mods:
            total=ranked.pop("pseudo.pseudo_total_resistance",None)
            if total:
                ranked["pseudo.pseudo_total_elemental_resistance"]=total
                ranked[chaos]=(False,1,trade.priority(item,mods[chaos]))
    chosen=sorted(ranked,key=ranked.get,reverse=True)[:4 if trade.category(item)=="armour.boots" else 3]
    return set(chosen)


def estimate(league,item):
    key=group(league,item)
    if not key:return
    target = stats(item)
    mods = trade.comparable_rolls(item, target, 3)
    if len(mods)<2:return
    for k,stamp,unit,rows in history(league,item,7):
        if k!=key:continue
        prices=[]
        for price,values in valid_rows(rows):
            if all(trade.roll_similarity(m, target, values) >= .8 for m in mods):
                prices.append(price)
        if len(prices)>=3:
            mid=median(prices)
            band=trade.MarketRange(min(prices),mid,max(prices),len(prices),0,mid,mid,0,min(prices),fmean(prices))
            return band,unit,stamp,mods
