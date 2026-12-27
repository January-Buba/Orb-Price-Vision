"""Offline data and calculations for the Tools page. No game input."""
from functools import lru_cache
import base64
import json
import math

import lexicon


@lru_cache(maxsize=1)
def data():
    return json.loads((lexicon.ASSETS/"craft-data.json").read_text(encoding="utf8"))


@lru_cache(maxsize=1)
def russian():
    return json.loads((lexicon.ASSETS/"tools-ru.json").read_text(encoding="utf8"))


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


def ranged(troop):
    # The December data omits this flag on the upgraded Ezomyte bow unit.
    return bool(troop.get("ranged") or troop.get("id")=="Ezomyte/GuardArcherUpgrade")


def damage(attacker,defender):
    traits=attacker["has"]
    amount=attacker["d"]*(2 if "twice" in traits else 1)
    for element in ("fire","cold","lightning"):
        if element in traits:
            if element in defender.get("weak",[]): amount*=2
            if element in defender.get("strong",[]): amount*=.5
    for kind in defender["kinds"]:
        if "vs"+kind in traits: amount*=2
    if ranged(attacker) and "shield" in defender["has"]: amount*=.25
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
