"""Offline data and calculations for the Tools page. No game input."""
from functools import lru_cache
import base64
import json
import math
from pathlib import Path
import statistics
import time

import lexicon
import market_filter


@lru_cache(maxsize=1)
def data():
    return json.loads((lexicon.ASSETS/"craft-data.json").read_text(encoding="utf8"))


@lru_cache(maxsize=1)
def russian():
    return json.loads((lexicon.ASSETS/"tools-ru.json").read_text(encoding="utf8"))


def snapshot(stash,inventory):
    return tuple((source,m["name"],m["count"],m["total"],tuple(m["rect"]))
                 for source,result in enumerate((stash,inventory)) if result
                 for m in result.get("slots",[]) if m.get("name") and m.get("rect")
                 and m.get("total") is not None and m.get("count") is not None)


def search_stash(rows,query):
    words=lexicon.fold(query).split()
    return sorted((r for r in rows if all(w in market_filter.search_text(r[1]) for w in words)),
                  key=lambda r:-r[3])


BEGIN="# Orb Price Vision begin"
END="# Orb Price Vision end"


def fresh(prices,now=None):
    age=(time.time() if now is None else now)-prices.fetched_at
    if not prices.fetched_at or not 0<=age<=3600:
        raise ValueError("old")


def filter_rules(prices,minimum,unit,size,now=None):
    fresh(prices,now)
    threshold,_=market_filter.bounds(minimum,"",unit,prices.rates)
    if threshold is None:
        raise ValueError("number")
    if not 18<=size<=45:
        raise ValueError("size")
    # Market variants and unique names are not valid drop base types.
    allowed=set(data()["currencies"])
    names=sorted({n for group,items in prices.categories.items() if not group.startswith("Unique")
                  for n,value in items if n in allowed and value>=threshold
                  and not any(c in n for c in '"\r\n')})
    if not names:
        raise ValueError("empty")
    blocks=[]
    for i in range(0,len(names),8):
        bases=" ".join('"'+n+'"' for n in names[i:i+8])
        blocks.append(f"Show\n    BaseType == {bases}\n    SetFontSize {size}\n"
                      "    SetBorderColor 125 218 255 255\n    SetTextColor 232 248 255 255")
    return "\n\n".join(blocks),len(names)


def export_filter(source,dest,rules):
    dest=Path(dest)
    if dest.suffix.lower()!=".filter" or not rules.strip() or BEGIN in rules or END in rules:
        raise ValueError("filter")
    original=Path(source).read_text(encoding="utf-8-sig") if source else ""
    if BEGIN in original or END in original:
        if original.count(BEGIN)!=1 or original.count(END)!=1 or not original.startswith(BEGIN+"\n"):
            raise ValueError("filter")
        original=original.split(END,1)[1].lstrip("\r\n")
    with dest.open("x",encoding="utf8",newline="\n") as f:
        f.write(BEGIN+"\n"+rules.strip()+"\n"+END+"\n\n"+original)


def roll_pool(base,level,magic=False,existing=()):
    ds=data()
    spec=ds["bases"][base]
    if not 1<=level<=100:
        raise ValueError("level")
    if spec["k"]=="Coin" or not magic and spec["k"] in ("LifeFlask","ManaFlask","UtilityFlask"):
        raise ValueError("rarity")
    slots=1 if magic else 2 if spec["k"]=="Jewel" else 3
    free={"p":slots,"s":slots}
    pool=dict(ds["pools"][spec["p"]]["normal"])
    blocked=set()
    for i in existing:
        if i not in pool:
            raise ValueError("base")
        mod=ds["mods"][i]
        free[mod["t"]]-=1
        if mod["l"]>level or free[mod["t"]]<0 or blocked.intersection(mod["g"]):
            raise ValueError("conflict")
        blocked.update(mod["g"])
    known=[w for w in pool.values() if w>0]
    fallback=statistics.median(known) if known else 1
    available=[]
    for i,w in pool.items():
        m=ds["mods"][i]
        if i not in existing and m["l"]<=level and free[m["t"]] and not blocked.intersection(m["g"]):
            available.append((i,w or fallback,not w))
    total=sum(w for _,w,_ in available)
    return sorted(((i,w/total) for i,w,_ in available),key=lambda r:-r[1]),any(a for _,_,a in available)


@lru_cache(maxsize=2)
def portraits(kind):
    import numpy as np
    raw=json.loads((lexicon.ASSETS/"troop-looks.json").read_text(encoding="utf8"))
    h=16 if kind=="card" else 28
    yy,xx=np.mgrid[:h,:28]
    mask=((xx-13.5)**2+(yy-13.5)**2<12**2) if h==28 else ((xx>1)&(xx<26)&(yy>0)&(yy<15))
    vectors=[]
    for entry in raw.values():
        packed=np.frombuffer(base64.b64decode(entry[kind]),dtype=np.uint8)
        rgb=np.stack([packed>>4,packed&15],axis=1).reshape(h,28,3).astype(float)
        vectors.append(rgb[mask].ravel())
    matrix=np.array(vectors)
    matrix-=matrix.mean(axis=1,keepdims=True)
    matrix/=np.maximum(1,np.linalg.norm(matrix,axis=1,keepdims=True))
    return list(raw),mask,matrix


def identify(image):
    """Match one tightly cropped card or round portrait. Reject ambiguous crops."""
    import numpy as np
    from PIL import Image
    kind="card" if image.width/image.height>1.35 else "round"
    ids,mask,templates=portraits(kind)
    pixels=np.asarray(image.convert("RGB").resize((28,len(mask)),Image.Resampling.BOX),float)[mask].ravel()
    pixels-=pixels.mean()
    scores=templates@(pixels/max(1,np.linalg.norm(pixels)))
    first,second=np.argsort(scores)[-2:][::-1]
    if scores[first]<.67 or scores[first]-scores[second]<.035:
        return None
    return ids[first],float(scores[first])


def damage(attacker,defender):
    traits=attacker["has"]
    amount=attacker["d"]*(2 if "twice" in traits else 1)
    for element in ("fire","cold","lightning"):
        if element in traits:
            if element in defender.get("weak",[]): amount*=2
            if element in defender.get("strong",[]): amount*=.5
    for kind in defender["kinds"]:
        if "vs"+kind in traits: amount*=2
    if attacker.get("ranged") and "shield" in defender["has"]: amount*=.25
    if "sturdy" in defender["has"] and not set(traits).intersection(("fire","cold","lightning")):
        amount*=.5
    return amount


def counters(enemy,amount,budget):
    if not 1<=amount<=9999 or not 1<=budget<=9999:
        raise ValueError("count")
    rows=[]
    for troop in data()["troops"]:
        count=budget//troop["p"]
        hit=damage(troop,enemy)*count
        if not hit: continue
        taken=damage(enemy,troop)*amount
        need=math.ceil(enemy["l"]*amount/hit)
        survive=math.ceil(troop["l"]*count/taken) if taken else math.inf
        rows.append((troop,count,need,survive))
    return sorted(rows,key=lambda a:(a[2]/a[3],a[2],a[0]["n"]))


def campaign_rows(done,missing=False):
    guide=data()["guide"]
    route=set(guide["order"])
    return [(a,a["id"] in route) for a in guide["areas"] if not missing or a["id"] not in done]


def toggle_zone(progress,character,zone):
    if not character.strip() or zone not in {a["id"] for a in data()["guide"]["areas"]}:
        raise ValueError("zone")
    done=set(progress.get(character,[]))
    done.symmetric_difference_update([zone])
    progress[character]=sorted(done)

