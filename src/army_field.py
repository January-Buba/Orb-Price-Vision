"""One-shot deployment aid. Coordinates adapted from Affixsmith screen.ts (MIT)."""
from dataclasses import dataclass
from functools import lru_cache
import logging
import math
import copy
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


@lru_cache(None)
def templates():
    import base64,json
    from lexicon import ASSETS
    raw=json.loads((ASSETS/"troop-looks.json").read_text(encoding="utf8"))
    data=bytearray(digits().astype("<f4").tobytes())
    for kind in ("card","round"):
        for t in raw.values():
            for n in base64.b64decode(t[kind]):
                data.extend((n>>4,n&15))
    troops={t["id"]:t for t in workshop.data()["troops"]}
    return [troops[k] for k in raw],bytes(data)


def scan(img):
    import strategy
    k=1 if abs(img.height-1440)<=2 else img.height/1440
    frame=img if img.mode=="RGB" else img.convert("RGB")
    if k!=1:
        frame=frame.resize((round(img.width/k),1440),Image.Resampling.BILINEAR)
    troops,models=templates()
    pixels=frame.filter(ImageFilter.BoxBlur(1)).tobytes()+frame.convert("L").tobytes()+models
    result=strategy.execute("army",dict(w=frame.width,h=frame.height,n=len(troops)),pixels)
    if result:
        return tuple([Stack(troops[r[0]],*r[1:]) if r else None for r in team] for team in result)


SIEGE=-2


def siege_position(img):
    """The siege engine always occupies rear slot seven. Coordinates in the 1440p field."""
    k=img.height/1440
    def region(box):
        return img.crop(tuple(round(v*k) for v in box)).convert("RGB")
    # Luminance signature of the engine card, excluding its placement tick.
    ref=np.array([[85,97,100,98,100,98,99,112,119,111],
                  [84,103,106,107,75,69,76,101,125,115],
                  [80,96,95,105,72,59,59,107,115,111],
                  [76,88,88,91,71,71,44,102,114,111],
                  [69,85,82,59,50,52,49,89,101,102],
                  [63,74,60,54,44,65,58,82,86,83],
                  [50,52,59,49,41,61,55,79,79,70],
                  [44,46,51,35,37,60,51,65,63,61],
                  [27,29,26,24,28,34,32,29,36,27]],float)
    def signature(a):
        a=a.copy();a[:3,7:]=a[:3,:7].mean(1,keepdims=True)
        v=a-a.mean(1,keepdims=True)
        v[:3,7:]=0
        return v/max(1,np.linalg.norm(v))
    card=np.asarray(region((6,1080,126,1190)).convert("L").resize((10,9)),float)
    if (signature(ref)*signature(card)).sum()<.78:
        return None
    return 6


def analyse(frame,auto,cfg=None):
    import strategy,mission
    teams=scan(frame)
    anchor=None
    if teams:
        siege=siege_position(frame)
        for unit in teams[1]:
            if unit and not unit.count:
                k=frame.height/1440
                x,y=unit.x,unit.y
                patch=frame.crop(tuple(round(a*k) for a in (x,y+52,x+61,y+96)))
                g=np.asarray(patch.convert("L").resize((61,44)))
                peaks=np.flatnonzero((g[:18,12:48]>175).sum(1)>=33)
                if len(peaks):
                    top=peaks[0]+2
                    unit.count=mission.number(g[top:top+23,11:58])
    else:
        result=mission.scan(frame)
        if not result:return None,None,None,None
        teams,siege,anchor=result
    return calculate(teams,siege,anchor,auto,cfg)


def calculate(teams,siege,anchor,auto,cfg=None):
    import strategy
    # No enemy markers means no reliable translation for the deployment grid.
    if not all(any(side) for side in teams):
        return None,None,None,None
    teams=tuple(list(side)+[None]*(8-len(side)) for side in teams)
    if (auto or anchor) and all(s and s.count for s in sum(teams,[])):
        cfg=cfg or {}
        pool=cfg.get("army_reserve",{})
        reserve=[Stack(u,0,0,pool[u["id"]]) for u in workshop.data()["troops"]
                 if type(pool.get(u["id"])) is int and 0<pool[u["id"]]<=9999][:32]
        stats=strategy.battle(teams,siege,reserve)
        if reserve:
            teams=(teams[0]+reserve,teams[1])
        return teams,stats["order"],stats,anchor
    return teams,plan(*teams,siege),None,anchor


def plan(own,enemy,siege=None):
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
        if lane+4==siege:
            value+=min(3,2*strength(a)/max(1,threat))+(1 if not workshop.ranged(a.troop) else -1)
        return value

    @lru_cache(None)
    def solve(lane,mask):
        if lane==4:
            return (0,()) if mask.bit_count()==max(0,available.bit_count()-7) * int(siege is not None) else (-math.inf,())
        choices=[i for i in range(8) if mask>>i&1]+[-1]
        best=(-math.inf,())
        for front in choices:
            for back in choices:
                if lane+4==siege and back>=0:continue
                if back>=0 and (front<0 or front==back): continue
                rest=mask
                for i in (front,back):
                    if i>=0: rest^=1<<i
                if rest.bit_count()>2*(3-lane)+int(siege is not None): continue
                tail,arrangement=solve(lane+1,rest)
                value=score(lane,front,back)+tail
                if value>best[0]:
                    best=value,((front,back),)+arrangement
        return best
    pairs=solve(0,available)[1]
    order=[pair[r] for r in range(2) for pair in pairs]
    if siege is not None:order[siege]=SIEGE
    return order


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


@lru_cache(maxsize=128)
def portrait(key,size):
    from PIL import ImageDraw
    troops,data=templates()
    index=next((i for i,troop in enumerate(troops) if troop["id"]==key),None)
    if index is None:return
    start=12000+len(troops)*28*16*3+index*28*28*3
    rgb=np.frombuffer(data,np.uint8,28*28*3,start).reshape(28,28,3)*17
    image=Image.fromarray(rgb).resize((size,size),Image.Resampling.LANCZOS)
    mask=Image.new("L",image.size)
    ImageDraw.Draw(mask).ellipse((0,0,size-1,size-1),fill=255)
    image.putalpha(mask)
    return image


def advice(t,teams,plan):
    """Compare direct opponents on the most exposed lane, at equal power."""
    own,foes=teams
    slots=[i for i,j in enumerate(plan["order"]) if j>=0]
    if not slots:return ""
    i=max(slots,key=lambda i:(plan["wiped"][i],plan["health_lost"][i]))
    if plan["health_lost"][i]<.01:
        return t("Значимых потерь в модели нет","No significant simulated losses")
    unit=own[plan["order"][i]]
    enemy=foes[i%4]
    budget=min(9999,unit.count*unit.troop["p"])
    rows=workshop.counters(enemy.troop,enemy.count,budget)
    def name(u):return t(workshop.russian().get(u["id"],u["n"]),u["n"])
    tip=t("Усилить №","Reinforce #")+str(i+1)+" · "+name(unit.troop)
    current=next((a/b for u,n,a,b in rows if u==unit.troop),None)
    if rows and current and rows[0][2]/rows[0][3]<current:
        tip+=t(" · против "," · vs ")+name(enemy.troop)+t(" попробуйте "," try ")+name(rows[0][0])
    return tip


def comparison(t,plan):
    return plan_title(t,plan["mode"])+f"   {plan['win']:.0%}  /  {plan['lost']:.0%}"


def draw(app,area,teams,order,stats=None,anchor=None,view=None):
    _,ox,oy,width,height=area
    labels=view or app.labels
    labels.live_geometry=ox,oy,width,height
    try:
        labels.draw([])
    finally:
        del labels.live_geometry
    c=labels.canvas
    c.delete("all")
    c.army_images=[]
    k=height/1440
    t=app.tr
    own,foes=teams
    def badge(x,y,text,color,size=19,anchor="center"):
        theme.hud_badge(c,round(k*x),round(k*y),text,color,size,anchor,k)
    for rank,threat in enumerate((stats or {}).get("threats",[]),1):
        target=foes[threat["slot"]]
        color=theme.ACCENT if rank==1 else theme.VIOLET
        if anchor:
            pitch=foes[1].x-foes[0].x
            badge((target.x-.33*pitch)/k,(target.y-.51*pitch)/k,"!"+str(rank),color,15)
        else:
            badge(target.x+30,target.y+109,t("Угроза ","Threat ")+str(rank),color,16)
    if anchor:
        x,y=anchor
        text=(t("Победы в модели","Simulated wins")+f"  {stats['win']:.0%}" if stats else
              t("Проверьте численность","Check counts"))
        if SIEGE in order:text+=t("  ·  Орудие №7","  ·  Siege #7")
        badge(x/k,y/k,text,theme.MINT if stats else theme.SOFT,17,"w")
        if stats and stats.get("guard_win") is not None:
            badge(x/k,y/k+34,guard_text(t,stats),theme.VIOLET,16,"w")
        if stats:
            pick=next((p for p in stats.get("plans",[]) if p["mode"]=="reserve"),None)
            if pick:
                badge(x/k,y/k+68,t("С резервом","With reserves")+f"  {pick['win']:.0%}",theme.ACCENT,16,"w")
                incoming=[own[j] for j in pick["order"] if j>=8]
                outgoing=[own[stats["order"][slot]] for slot,j in enumerate(pick["order"]) if j>=8]
                for n,(old,new) in enumerate(zip(outgoing,incoming)):
                    def caption(u):
                        return t(workshop.russian().get(u.troop["id"],u.troop["n"]),u.troop["n"])+f" ×{u.count}"
                    badge(x/k,y/k+102+32*n,caption(old)+" → "+caption(new),theme.INK,14,"w")
        return
    places=targets(foes,width/k/2)
    if SIEGE in order:
        index=order.index(SIEGE)
        badge(*places[index],f"{index+1}   "+t("Осадное орудие","Siege engine"),theme.VIOLET,18)
        badge(70,1094,str(index+1),theme.VIOLET,22)
    if SIEGE in order or any(i>=8 for i in order):
        for j,unit in enumerate(own[:8]):
            if unit and j not in order:
                badge(unit.x+60,unit.y+20,t("Запас","Reserve"),theme.SOFT,16)
    for i,source in enumerate(order):
        if source<0: continue
        unit=own[source]
        color=theme.ACCENT if i<4 else theme.MINT
        name=t(workshop.russian()[unit.troop["id"]],unit.troop["n"])
        if len(name)>19: name=name[:18]+"…"
        if source<8:badge(unit.x+20,unit.y+20,str(i+1),color,22)
        else:
            name=t("Резерв · ","Reserve · ")+name
            color=theme.VIOLET
        x,y=places[i]
        from PIL import ImageTk
        image=portrait(unit.troop["id"],max(24,round(46*k)))
        if image is not None:
            c.army_images.append(ImageTk.PhotoImage(image,master=c))
            c.create_image(round(k*x),round(k*(y-36)),image=c.army_images[-1])
        badge(x,y,f"{i+1}   {name}  ×{unit.count or '?'}",color,16)
        if stats and "wiped" in stats:
            loss=stats["health_lost"][i]
            risk=stats["wiped"][i]
            badge(x,y+29,t("ОЗ −","HP −")+f"{loss:.0%}"+t(" · гибель "," · wipe ")+f"{risk:.0%}",
                  theme.VIOLET if risk>=.5 else theme.SOFT,14)
    n,m=sum(map(bool,own[:8])),sum(map(bool,foes))
    badge(30,40,t("Расстановка","Formation")+f"    {n}/8  ·  {m}/8",theme.ACCENT,22,"w")
    badge(30,84,t("1–4  Передний ряд     5–8  Задний ряд","1–4  Front     5–8  Back"),theme.INK,17,"w")
    unknown=any(s and not s.count for s in own+foes)
    if stats:
        badge(30,125,t("Победы в модели","Simulated wins")+f"  {stats['win']:.0%}    "+
              t("Потери мощи","Power lost")+f"  {stats['lost']:.1%}",theme.MINT,17,"w")
        if stats.get("mode"):
            detail=guard_text(t,stats) if stats.get("guard_win") is not None else t("модель, не гарантия","model only")
            badge(30,162,plan_title(t,stats["mode"])+"  ·  "+detail,theme.VIOLET,16,"w")
        plans=stats.get("plans",[])
        if plans:
            badge(30,288,t("План · победы / потери мощи","Plan · wins / power lost"),theme.SOFT,16,"w")
            for j,p in enumerate(plans):
                badge(30,325+j*35,comparison(t,p),theme.MINT if stats["mode"]==p["mode"] else theme.INK,16,"w")
        if "wiped" in stats:
            tip=advice(t,teams,stats)
            for j,part in enumerate(tip.split(" · ",1)):
                badge(30,525+j*32,part,theme.ACCENT,15,"w")
    elif n<8 or m<8 or unknown:
        badge(30,125,t("Расчёт по видимым отрядам","Visible stacks only"),theme.SOFT,16,"w")
    if unknown:
        badge(30,164,t("?  Численность неизвестна","?  Unknown count"),theme.SOFT,16,"w")


def guard_text(t,stats):
    return t("Победы с уцелевшим отрядом №3","Wins with slot 3 surviving")+f"  {stats['guard_win']:.0%}"


def plan_title(t,mode):
    return {"win":t("К победе","Win rate"),"save":t("Беречь армию","Limit losses"),
            "reserve":t("С резервом","Reserves"),
            "guard":t("Прикрытие","Guard"),
            "cards":t("Как на картах","Card order")}[mode]


def controls(app,area,temple_mode,teams=None,stats=None):
    from dashboard import button
    import desktop,preferences,tkinter as tk
    from live_scan import game_rect
    t=app.tr
    _,x,y,w,h=area
    win=tk.Toplevel(app.root,bg=theme.PANEL,padx=5,pady=4)
    app.labels.strategy_bar=win
    win.withdraw()
    win.overrideredirect(True)
    win.attributes("-toolwindow",True)
    panel="temple" if temple_mode else "army"
    win.attributes("-topmost",True,"-alpha",app.cfg.get("panel_alpha",{}).get(panel,100)/100)
    if panel not in app.cfg.get("pinned",[]):
        grip=tk.Label(win,text="⠿",fg=theme.VIOLET,bg=theme.PANEL,cursor="fleur",font=("Segoe UI",15))
        grip.pack(side="left",padx=4)
        def start(e):
            grip.delta=e.x_root-win.winfo_x(),e.y_root-win.winfo_y()
        def move(e):
            dx,dy=grip.delta
            left=max(x,min(e.x_root-dx,x+w-win.winfo_reqwidth()))
            top=max(y,min(e.y_root-dy,y+h-win.winfo_reqheight()))
            win.geometry(f"+{left}+{top}")
            app.cfg[panel+"_pos"]=[(left-x)/w,(top-y)/h]
        grip.bind("<Button-1>",start)
        grip.bind("<B1-Motion>",move)
        grip.bind("<ButtonRelease-1>",lambda e:preferences.save(app.cfg))
    def refresh():
        if game_rect()==area:
            request(app,temple_mode)
    button(win,t("Скан + расчёт","Scan + plan"),refresh,True)
    if not temple_mode:
        def caption():
            return t("Авторасчёт · вкл","Simulation · on") if app.cfg["army_auto"] else t("Быстрый подбор","Quick plan")
        def toggle():
            app.cfg["army_auto"]=not app.cfg["army_auto"]
            preferences.save(app.cfg)
            refresh()
        auto=button(win,caption(),toggle)
        auto.config(fg=theme.MINT if app.cfg["army_auto"] else theme.INK)
        if stats and stats.get("plans"):
            choices=stats["plans"]
            def switch():
                if game_rect()!=area:return
                selector.index=(selector.index+1)%len(choices)
                plan=choices[selector.index]
                selector.config(text=plan_title(t,plan["mode"])+"  ↻")
                draw(app,area,teams,plan["order"],dict(plan,plans=choices))
            selector=button(win,plan_title(t,choices[0]["mode"])+"  ↻",switch)
            selector.config(width=18)
            selector.index=0
    else:
        import temple
        def cycle():
            app.cfg["temple_goal"]=temple.next_goal(app.cfg["temple_goal"])
            preferences.save(app.cfg)
            refresh()
        button(win,temple.title(t,app.cfg["temple_goal"]),cycle)
    button(win,"×",app.hide)
    win.update_idletasks()
    left=x+(w-win.winfo_reqwidth()-18 if temple_mode else 18)
    top=y+round(h*(.30 if temple_mode else .14))
    if app.cfg.get(panel+"_pos"):
        fx,fy=app.cfg[panel+"_pos"]
        left=x+max(0,min(round(fx*w),w-win.winfo_reqwidth()))
        top=y+max(0,min(round(fy*h),h-win.winfo_reqheight()))
    win.geometry(f"+{left}+{top}")
    desktop.transparent(win,False)
    win.deiconify()
    win.update_idletasks()
    desktop.transparent(win,False)


def request(app,temple_mode=False):
    """One focused game window. Only one scan can be in flight, even after Esc."""
    from live_scan import game_rect
    import strategy,desktop,time
    area=game_rect()
    if not area or app._busy or app._scanning or app._stash_scanning or getattr(app,"_army_reading",False):
        return
    app.hide()
    token=object()
    app._army_job=token
    app._temple_job=token if temple_mode else None
    if hasattr(app,"live"): app.live.pause()
    if hasattr(app,"watch"): app.watch.pause(1.5)
    stop=time.monotonic()+30
    def tick():
        if app._army_job is not token:return
        if game_rect()!=area or time.monotonic()>stop:
            app.hide()
            return
        app.root.after(150,tick)
    def finish(teams,order,stats,error,anchor,pool):
        app._army_reading=False
        if app._army_job is not token:return
        if game_rect()!=area:
            app.hide()
            return
        if error:
            app.hide()
            app.show("Orb Price Vision",app.tr("Ошибка расчёта. См. vision.log.","Calculation failed. See vision.log."),auto_hide=True)
            return
        if pool:
            import preferences
            app.cfg["army_reserve"]=pool
            preferences.save(app.cfg)
            app.hide()
            app.show(app.tr("Войска в резерве","Reserve troops"),
                     app.tr("Распознано отрядов","Stacks recognised")+f" · {len(pool)}"+
                     app.tr("  ·  Проверьте в разделе «Армия»","  ·  Review in Army"),auto_hide=True)
            return
        if not teams:
            if temple_mode:
                app.show(app.tr("Храм","Temple"),app.tr("Откройте пульт Храма и покажите все карты.","Open the Temple console with all cards visible."),auto_hide=True)
            else:
                app.show(app.tr("Армия","Army"),app.tr("Откройте карту с обеими армиями или поле боя.","Open the mission with both armies visible or the deployment field."),auto_hide=True)
            return
        if temple_mode:
            import temple
            app.temple_seen=teams
            app.temple_draft=copy_state=copy.deepcopy(teams)
            update=getattr(app,"update_temple",None)
            if update:update(copy_state,order)
            if app.cfg.get("auto_temple") and hasattr(app,"live"):
                # Hand a successful manual scan back to the periodic scanner.
                # Otherwise the 30s army timeout hides the board and mutes rescans.
                live=app.live
                live.area=area
                live.temple_muted=False
                live.temple_due=time.monotonic()+1.25
                live.view.table=None
                temple.draw(app,area,teams,order,live.view)
                live.shown=("temple",teams,order)
                app._army_job=app._temple_job=None
                controls(app,area,True,teams,stats)
                return
            temple.draw(app,area,teams,order)
        else:
            app.last_deployment=(teams,order,stats)
            draw(app,area,teams,order,stats,anchor)
            if anchor:
                app.live.watch_mission(area,teams,manual=True)
                app.root.after(150,tick)
                return
        controls(app,area,temple_mode,teams,stats)
        app.root.after(150,tick)
    def worker():
        teams=order=stats=anchor=pool=None
        error=False
        try:
            if app._army_job is token and game_rect()==area:
                _,x,y,w,h=area
                box=x,y,x+w,y+h
                with desktop.hidden_from_capture(box):
                    frame=ImageGrab.grab(bbox=box,all_screens=True,include_layered_windows=False)
                if game_rect()==area and app._army_job is token:
                    if temple_mode:
                        import temple
                        teams=strategy.scan(frame)
                        if teams:
                            temple.configure(app,teams)
                            order=strategy.route(teams)
                    else:
                        import mission
                        pool=mission.reserve(frame)
                        if not pool:
                            teams,order,stats,anchor=analyse(frame,app.cfg["army_auto"],app.cfg)
        except Exception:
            error=True
            logging.exception("Temple analysis" if temple_mode else "Army analysis")
        app.root.after(0,lambda:finish(teams,order,stats,error,anchor,pool))
    def launch():
        app._army_reading=True
        app.root.after(85,lambda:threading.Thread(target=worker,daemon=True,name="opv-strategy").start())
    launch()
