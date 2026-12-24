"""Fixed slot layouts of the special stash tabs (Essence, Fragment...).

These tabs keep every item in its own place, so the place names the item and
the icon only has to confirm it. Positions are for a 1440 px high game and
scale with height; most come from Exile UI (assets/EXILE-UI-LICENSE.txt).
A slot without a name takes any item: only its position is known."""
import json
import numpy as np
import stash_scan as s
from lexicon import ASSETS
from panels import _summary

LAYOUTS=json.loads((ASSETS/"stash_layouts.json").read_text(encoding="utf-8"))
TITLES={"abyss":("Бездна","Abyss"),"breach":("Разлом","Breach"),"currency1":("Валюта","Currency"),
        "delirium":("Делириум","Delirium"),"essences":("Эссенции","Essence"),"expedition":("Экспедиция","Expedition"),
        "fragments":("Фрагменты","Fragment"),"idols":("Идолы","Idols"),"ritual":("Ритуал","Ritual"),
        "runes1":("Руны 1","Runes 1"),"runes2":("Руны 2","Runes 2"),"soulcores":("Ядра душ","Soul Cores")}
FOLDER=47  # a tab inside a folder sits this much lower
CONFIRM=.6  # below the usual .75: the place already names the item


def _rects(img,tab,drop,by_name):
    k=img.height/1440
    return [((round(x*k),round((y+drop)*k),round(w*k),round(h*k)),name)
            for x,y,w,h,name in LAYOUTS[tab] if name is None or name in by_name]


def _crops(img,rects):
    return [img.crop((x,y,x+w,y+h)) for x,y,w,h in rects]


def find(img,names,matrix):
    """(tab, [(rect, name)]) for the open special tab, or None.

    Empty slots count too: the game draws their item dimmed."""
    by_name={str(n):i for i,n in enumerate(names)}
    options=[(tab,_rects(img,tab,drop,by_name)) for tab in LAYOUTS for drop in (0,FOLDER)]
    vectors=s._full_vectors(_crops(img,[r for _,slots in options for r,name in slots if name]))
    best,start=(0,None),0
    for tab,slots in options:
        known=[by_name[name] for _,name in slots if name]
        part=vectors[start:start+len(known)]
        start+=len(known)
        if len(known)<5:
            continue
        hits=int(((part*matrix[known]).sum(1)>.5).sum())
        if hits>=max(5,.3*len(known)):
            best=max(best,(hits/len(known),(tab,slots)),key=lambda v:v[0])
    return best[1]


def read(img,slots,names,matrix):
    """Split slots into owned [(rect, name, score, crop)], empty rects and
    the rest, which the ordinary matcher has to look at."""
    by_name={str(n):i for i,n in enumerate(names)}
    step=max(1,round(img.height/360))
    owned,empty,unsure=[],[],[]
    for (x,y,w,h),name in slots:
        if name is None:
            continue
        tries=[(x+dx,y+dy,w,h) for dy in (0,-step,step) for dx in (0,-step,step)]
        crops=_crops(img,tries)
        scores=s._full_vectors(crops)@matrix.T
        at=int(scores[:,by_name[name]].argmax())
        score=float(scores[at,by_name[name]])
        if s._ghost_dim(crops[0],name):
            empty.append((x,y,w,h))
        # A clearly better match means the game moved the item: do not trust the place.
        elif score<CONFIRM or scores[at].max()>max(s.MATCH_THRESHOLD,score+.1):
            unsure.append((x,y,w,h))
        else:
            owned.append((tries[at],name,score,crops[at]))
    return owned,empty,unsure


def scan(img,layout,slots,names,matrix,lookup,**options):
    """scan_slots for a special tab: known places first, ordinary matching for the rest."""
    tab,places=layout
    owned,empty,unsure=read(img,places,names,matrix)
    print(f"[layout] {tab}: owned={len(owned)} empty={len(empty)} unsure={len(unsure)}")
    rects=[r for r,*_ in owned]
    free=[r for r,name in places if name is None]
    # Detected cells come first, except where the exact place is known.
    known=free+rects+empty
    slots=free+[r for r in slots if not any(s._rect_overlap(r,f)>.2 for f in known)]
    extra=[r for r in unsure if not any(s._rect_overlap(r,o)>.6 for o in slots)]
    rest=s.scan_slots(img,list(slots)+extra,names,matrix,lookup,skip_rects=rects+empty,**options)
    units=[lookup(name) for _,name,*_ in owned]
    order=sorted((i for i,u in enumerate(units) if u),key=lambda i:-units[i])
    # The number has the same size on big items: read it in a one-cell corner.
    cell=round(img.height/20)
    counts=s.ocr_stack_counts([crop.crop((0,0,min(cell,crop.width),min(cell,crop.height))) for *_,crop in owned],priority=order)
    found=[dict(rect=rect,name=name,count=count,unit_value=unit,total=(unit or 0)*count,
                score=score,unique=False,inferred=False)
           for (rect,name,score,_),unit,count in zip(owned,units,counts)]
    clear=lambda r:not any(s._rect_overlap(r,o)>.45 for o in rects)
    result=_summary(found+[m for m in rest["slots"] if clear(m["rect"])])
    result["unrecognized_rects"]=[r for r in rest["unrecognized_rects"] if clear(r)]
    result["unmatched_cells"]=len(result["unrecognized_rects"])
    result["occupied_cells"]+=result["unmatched_cells"]
    return result
