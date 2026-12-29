"""Bounded local history of first-page seller medians."""
import json
import math
import threading
import time
import storage

DAY=86400
LIMIT=2048
_lock=threading.Lock()


def series(league,query):
    # The order of AND filters has no effect on a search.
    groups=[dict(group,filters=sorted(group["filters"],key=lambda f:f["id"]))
            for group in query.get("stats",[])]
    return storage.key(json.dumps([league,dict(query,stats=groups)],sort_keys=True))


def _read(now):
    rows=storage.read(storage.HOME/"market-history.json",[])
    return [r for r in rows if isinstance(r,list) and len(r) in (5,7)
            and isinstance(r[0],str) and isinstance(r[1],str)
            and type(r[2]) is int and now-30*DAY<=r[2]<=now
            and type(r[3]) in (int,float) and 0<r[3]<1e20
            and type(r[4]) is int and r[4]>0
            and all(type(x) in (int,float) and 0<x<1e20 for x in r[5:])]


def record(key,bands,now=None):
    now=int(time.time() if now is None else now)
    points=[[key,unit,now,b.middle,b.used]+([b.minimum,b.average]
            if getattr(b,"minimum",None) and getattr(b,"average",None) else []) for unit,b in bands
            if b.used and math.isfinite(b.middle) and b.middle>0]
    if not points:
        return
    with _lock:
        rows=[r for r in _read(now) if not (
            r[2]//900==now//900 and any(r[:2]==p[:2] for p in points))]
        storage.write(storage.HOME/"market-history.json",(rows+points)[-LIMIT:])


def lookup(key,days=30,now=None):
    now=int(time.time() if now is None else now)
    groups={}
    for k,unit,stamp,value,count,*_ in _read(now):
        if k==key and stamp>=now-days*DAY:
            groups.setdefault(unit,[]).append((stamp,value,count))
    return groups

def latest(key,now=None):
    """Only reuse the latest matching league and query, at most seven days old."""
    now=int(time.time() if now is None else now)
    if not key:return []
    rows=[r for r in _read(now) if r[0]==key and r[2]>=now-7*DAY]
    stamp=max((r[2] for r in rows),default=None)
    return [r[1:] for r in rows if r[2]==stamp]
