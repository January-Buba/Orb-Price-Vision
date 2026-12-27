"""One-shot deployment aid. Coordinates adapted from Affixsmith screen.ts (MIT)."""
from dataclasses import dataclass
from functools import lru_cache
import logging
import math
import re
import threading
import numpy as np
from PIL import Image,ImageGrab,ImageFilter
import workshop
import theme


@dataclass
class Stack:
    troop: dict
    x: int
    y: int
    count: int | None = None


def anchors(center,own):
    for i in range(8):
        r,c=divmod(i,4)
        if own:
            yield 85+135*c,1210+117*r
        else:
            yield round(center-386+320.3*c+145.5*r),151+240*c-106*r


@lru_cache(maxsize=8)
def model(own,coarse,partial=False):
    ids,mask,templates=workshop.portraits("card" if own else "round")
    use=mask.copy()
    if own:
        # Keep the central artwork clear of quantity and selection corners.
        use[:9,:10]=False
        use[14:]=False
    if partial: use[:15]=False
    if coarse:
        use[::2,:]=False
        use[:,::2]=False
    templates=templates[:,np.repeat(use[mask],3)].astype(np.float32)
    templates-=templates.mean(1,keepdims=True)
    templates/=np.maximum(np.linalg.norm(templates,axis=1,keepdims=True),1e-8)
    y,x=np.where(use)
    w,h=(126,72) if own else (59,59)
    return ids,templates,(x+.5)*w/28,(y+.5)*h/len(mask)


def correlate(pixels,x,y,offsets,own,coarse):
    _,templates,xx,yy=model(own,coarse,not own and y<70)
    xs=x+offsets[:,0,None]+xx.astype(int)
    ys=y+offsets[:,1,None]+yy.astype(int)
    samples=pixels[ys.clip(0,pixels.shape[0]-1),xs.clip(0,pixels.shape[1]-1)]
    samples=samples.reshape(len(offsets),-1).astype(np.float32)
    samples-=samples.mean(1,keepdims=True)
    samples/=np.maximum(1,np.linalg.norm(samples,axis=1,keepdims=True))
    return samples@templates.T


def shifts(radius,step):
    return np.mgrid[-radius:radius+1:step,-radius:radius+1:step].reshape(2,-1).T


def locate(pixels,own,center):
    troops={t["id"]:t for t in workshop.data()["troops"]}
    ids=model(own,False)[0]
    points=list(anchors(center,own))
    offsets=shifts(40 if own else 32,4)
    coarse=np.array([correlate(pixels,x,y,offsets,own,True).max(1) for x,y in points])
    # A shared displacement prevents a random patch from moving a single tile.
    origin=offsets[np.maximum(0,coarse-.45).sum(0).argmax()]
    if coarse.max()<.48:
        return [None]*8
    fine=origin+shifts(6,1)
    result=[]
    for x,y in points:
        scores=correlate(pixels,x,y,fine,own,False)
        best=scores.max(axis=0)
        first,second=np.argsort(best)[-2:][::-1]
        if best[first]<(.65 if own else .55) or best[first]-best[second]<.055:
            result.append(None)
            continue
        dx,dy=fine[scores[:,first].argmax()]
        sx,sy=int(x+dx),int(y+dy)
        # A round portrait always has a dark numeric plaque underneath.
        if not own:
            plaque=pixels[sy+67:sy+85,sx+6:sx+53].max(axis=2)
            if plaque.size<600 or (plaque<60).mean()<.36 or (plaque>125).mean()<.022:
                result.append(None)
                continue
        result.append(Stack(troops[ids[first]],sx,sy))
    return result


def glyph(pixels,threshold):
    y,x=np.where(pixels>threshold)
    if not len(x): return None
    cut=pixels[y.min():y.max()+1,x.min():x.max()+1]
    a=np.asarray(Image.fromarray(cut).resize((10,15),Image.Resampling.BILINEAR),float).ravel()
    a-=a.mean()
    return a/max(1,np.linalg.norm(a))


@lru_cache(None)
def digits():
    import json
    from lexicon import ASSETS
    shapes=json.loads((ASSETS/"army-digits.json").read_text(encoding="utf8"))
    return np.array([glyph(np.array([int(c,36)*7 for c in ink],np.uint8).reshape(-1,w),100)
                     for _,w,ink in shapes])


def number(tile,own=False):
    a=np.asarray(tile.convert("L"))
    votes=[]
    for threshold in ((85,95,105,115,125,135) if own else (105,130,155,182)):
        on=(a>threshold).any(0)
        if not own:
            # Thin horizontal bridges can join neighbouring 4s.
            for l,r in np.flatnonzero(np.diff(np.r_[False,on,False].astype(int))).reshape(-1,2):
                if 20<=r-l<=30:
                    mid=(l+r)//2
                    col=mid-2+int((a[:,mid-2:mid+3]>threshold).sum(0).argmin())
                    if (a[:,col]>threshold).sum()<=2: on[col]=False
        edges=np.flatnonzero(np.diff(np.r_[False,on,False].astype(int)))
        text=""
        for left,right in edges.reshape(-1,2):
            part=a[:,left:right]
            y,_=np.where(part>threshold)
            if y.max()-y.min()<5: continue
            if right-left>16: break
            if right-left<=4:
                text+="1"
                continue
            score=(digits()@glyph(part,threshold)).reshape(2,10).max(0)
            first,second=np.argsort(score)[-2:][::-1]
            if score[first]<.43 or score[first]-score[second]<.055: break
            text+=str(first)
        else:
            if re.fullmatch(r"[1-9][0-9]{0,3}",text): votes.append(int(text))
    if votes:
        best=max(votes,key=votes.count)
        if votes.count(best)>=2 and votes.count(best)>len(votes)/2: return best
    return None


def read_counts(frame,stacks):
    for i,s in enumerate(stacks):
        if not s: continue
        x,y,w,h=(41,80,45,20) if i<8 else (5,66,49,21)
        s.count=number(frame.crop((s.x+x,s.y+y,s.x+x+w,s.y+y+h)),i<8)


def scan(img):
    k=1 if abs(img.height-1440)<=2 else img.height/1440
    frame=img.convert("RGB")
    if k!=1: frame=frame.resize((round(img.width/k),1440),Image.Resampling.BILINEAR)
    pixels=np.asarray(frame.filter(ImageFilter.BoxBlur(1)))
    center=frame.width/2
    own=locate(pixels,True,center)
    if not any(own): return None
    enemy=locate(pixels,False,center)
    if not any(enemy) and frame.width<2300:
        # A cropped right edge can shift the apparent centre of a 16:9 board.
        first=next((s.x-135*(i%4) for i,s in enumerate(own) if s),85)
        enemy=locate(pixels,False,1280+first-85)
    if not any(enemy): return None
    read_counts(frame,own+enemy)
    return own,enemy


def plan(own,enemy):
    """Maximise the sum of lane scores, using each visible stack exactly once."""
    available=sum(1<<i for i,t in enumerate(own) if t)
    from statistics import median
    typical=median([s.count for s in own+enemy if s and s.count] or [1])
    def strength(s):
        return math.sqrt((s.count or typical)*s.troop["p"])
    def matchup(a,b):
        forward=workshop.damage(a.troop,b.troop)/a.troop["d"]
        reverse=workshop.damage(b.troop,a.troop)/b.troop["d"]
        return math.log2(forward/reverse)
    @lru_cache(None)
    def score(lane,front,back):
        rivals=[s for s in (enemy[lane],enemy[lane+4]) if s]
        if front<0:
            return -20 if rivals else 0
        a=own[front]
        b=own[back] if back>=0 else None
        total=strength(a)+(strength(b) if b else 0)
        threat=sum(strength(s) for s in rivals)
        # Encourage covering dangerous lanes and keeping ranged units behind melee.
        value=4*min(threat,total)/max(1,threat) if rivals else -1
        value+=1.3 if not workshop.ranged(a.troop) else -2.5
        if b:
            value+=1.5 if workshop.ranged(b.troop) else -1.5
            value+=.5 if a.troop["l"]*(a.count or typical)>=b.troop["l"]*(b.count or typical) else 0
        for rival in rivals:
            value+=matchup(a,rival)+(matchup(b,rival)*.7 if b else 0)
        return value

    @lru_cache(None)
    def solve(lane,mask):
        if lane==4:
            return (0,()) if not mask else (-math.inf,())
        choices=[i for i in range(8) if mask>>i&1]+[-1]
        best=(-math.inf,())
        for front in choices:
            for back in choices:
                if back>=0 and (front<0 or front==back): continue
                rest=mask
                for i in (front,back):
                    if i>=0: rest^=1<<i
                if rest.bit_count()>2*(3-lane): continue
                tail,arrangement=solve(lane+1,rest)
                value=score(lane,front,back)+tail
                if value>best[0]:
                    best=value,((front,back),)+arrangement
        return best
    pairs=solve(0,available)[1]
    return [pair[r] for r in range(2) for pair in pairs]


def targets(foes,center):
    # Infer the deployment grid translation from the round enemy markers.
    from statistics import median
    dx,dy=[],[]
    for s,(x,y) in zip(foes,anchors(center,False)):
        if s:
            dx.append(s.x-x)
            dy.append(s.y-y)
    return [(center+median(dx)+(-602 if i<4 else -749)+320.3*(i%4),
             median(dy)+(457 if i<4 else 565.5)+240*(i%4)) for i in range(8)]


def draw(app,area,teams,order,stats=None):
    _,ox,oy,width,height=area
    labels=app.labels
    labels.live_geometry=ox,oy,width,height
    try:
        labels.draw([])
    finally:
        del labels.live_geometry
    c=labels.canvas
    k=height/1440
    t=app.tr
    own,foes=teams
    def badge(x,y,text,color,size=19,anchor="center"):
        item=c.create_text(round(k*x),round(k*y),text=text,fill=color,anchor=anchor,
                           font=("Segoe UI",-max(11,round(size*k)),"bold"))
        l,u,r,b=c.bbox(item)
        box=c.create_rectangle(l-7*k,u-3*k,r+7*k,b+3*k,fill=theme.BG,outline=color,width=max(1,round(k)))
        c.tag_lower(box,item)
    places=targets(foes,width/k/2)
    for i,source in enumerate(order):
        if source<0: continue
        unit=own[source]
        color=theme.ACCENT if i<4 else theme.MINT
        name=t(workshop.russian()[unit.troop["id"]],unit.troop["n"])
        if len(name)>19: name=name[:18]+"…"
        badge(unit.x+20,unit.y+20,str(i+1),color,22)
        x,y=places[i]
        badge(x,y,f"{i+1}   {name}  ×{unit.count or '?'}",color,16)
    n,m=sum(map(bool,own)),sum(map(bool,foes))
    badge(30,40,t("Расстановка","Formation")+f"    {n}/8  ·  {m}/8",theme.ACCENT,22,"w")
    badge(30,84,t("1–4  Передний ряд     5–8  Задний ряд","1–4  Front     5–8  Back"),theme.INK,17,"w")
    unknown=any(s and s.count is None for s in own+foes)
    if stats:
        badge(30,125,t("Победы в модели","Simulated wins")+f"  {stats['win']:.0%}    "+
              t("Потери мощи","Power lost")+f"  {stats['lost']:.1%}",theme.MINT,17,"w")
        if stats.get("first") is not None:
            target=foes[stats["first"]]
            badge(target.x+30,target.y+109,t("Приоритет","Focus"),theme.ACCENT,16)
    elif n<8 or m<8 or unknown:
        badge(30,125,t("Расчёт по видимым отрядам","Visible stacks only"),theme.SOFT,16,"w")
    if unknown:
        badge(30,164,t("?  Численность неизвестна","?  Unknown count"),theme.SOFT,16,"w")


def request(app,temple_mode=False):
    """Capture only the focused PoE client. Never click, place units or store the frame."""
    from live_scan import game_rect
    area=game_rect()
    if not area or app._busy or app._scanning or app._stash_scanning or getattr(app,"_army_reading",False):
        return
    app.hide()
    token=object()
    app._army_job=token
    app._army_reading=True
    if hasattr(app,"live"): app.live.pause()
    if hasattr(app,"watch"): app.watch.pause(1.5)

    def expire(remaining):
        if app._army_job is not token: return
        if not remaining or game_rect()!=area:
            app.hide()
            return
        app.root.after(200,lambda:expire(remaining-1))

    def finish(teams,order,stats):
        app._army_reading=False
        if app._army_job is not token or game_rect()!=area: return
        if temple_mode:
            import temple
            if not teams:
                app.show("Temple Boss Rush",app.tr("Откройте консоль Храма и покажите все карты.","Open the Temple console with all cards visible."),auto_hide=True)
                return
            app.temple_seen=teams
            temple.draw(app,area,teams,order)
            expire(150)
        elif teams:
            draw(app,area,teams,order,stats)
            expire(150)
        else:
            app.show(app.tr("Армия","Army"),app.tr(
                "Не удалось прочитать поле. Откройте расстановку до боя.\nНужны карточки слева внизу и значки противника.",
                "Open deployment before battle. Keep the bottom-left\ncards and the enemy portraits visible."),auto_hide=True)

    def worker():
        teams=order=stats=None
        try:
            if app._army_job is token and game_rect()==area:
                _,x,y,w,h=area
                frame=ImageGrab.grab(bbox=(x,y,x+w,y+h),all_screens=True,include_layered_windows=False)
                if game_rect()==area and app._army_job is token:
                    import strategy
                    if temple_mode:
                        seen=strategy.scan(frame)
                        if seen:
                            order=strategy.route(seen)
                            teams=seen
                    else:
                        teams=scan(frame)
                        if teams:
                            order=plan(*teams)
                            if all(s and s.count for s in sum(teams,[])):
                                stats=strategy.battle(teams)
                                order=stats["order"]
        except Exception:
            teams=None
            logging.exception("Temple analysis" if temple_mode else "Army analysis")
        app.root.after(0,lambda:finish(teams,order,stats))

    app.root.after(85,lambda:threading.Thread(target=worker,daemon=True,name="opv-army").start())
