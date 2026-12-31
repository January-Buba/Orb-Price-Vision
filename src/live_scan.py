"""Foreground-only, input-triggered pricing for Ritual, Expedition and Runeshape."""
import logging
from opv_metrics import measure
import re
import threading
import theme
import time
from queue import SimpleQueue
import numpy as np
from PIL import Image,ImageGrab
from orb_prices import game_text,price_text
import desktop
import panels
import screen_scan as sc
import stash_scan as icons
from overlay import LabelOverlay,label_specs
from price_sources import format_price
from knob import Knob
import preferences
import price_floor

INTERVAL=.35
def automatic(cfg):
    return any(cfg.get(key,False) for key in ("auto_ritual","auto_expedition","auto_mission","auto_reserve","auto_temple"))


def expedition_panel(img):
    """Match the title, not a floating NPC name or a generic stash grid."""
    import strategy
    w,h=img.size
    for cx,cy in ((.309*h,.065*h),(.309*h,.14*h),(.5*w,.14*h),(.5*w,.065*h)):
        box=(round(cx-.147*h),round(cy-.023*h),round(cx+.147*h),round(cy+.023*h))
        header=img.crop(box).convert("RGB")
        if not strategy.execute("header",{},header.tobytes()):
            continue
        try:
            words=" ".join(sc.ocr_image(header.resize((600,96)))).casefold()
        except Exception:
            logging.debug("Expedition title OCR unavailable",exc_info=True)
            return False
        if re.search(r"экспедиц|expedition|ту[дж]+ен|туджин|\bрог\b|гвеннен|данниг|торг с|tujen|gwennen|dannig|\brog\b|haggling",words):
            return True
    return False



def runs(mask):
    return np.flatnonzero(np.diff(np.r_[False,mask,False])).reshape(-1,2)


def parchment(img):
    """Locate aligned cream rows separated by dark gutters before doing OCR."""
    w,h=img.size
    if min(w,h)<200:
        return
    step=max(1,round(h/540))
    a=np.asarray(img.resize((w//step,h//step),Image.Resampling.NEAREST),dtype=np.int16)[:,:,:3]
    r,g,b=a.transpose(2,0,1)
    paper=(r>151)&(g>128)&(b>95)&(r>b+14)&(r<b+82)&(g>b)
    rows=[]
    for y,z in runs(paper.sum(1)>h*.17/step):
        if not h*.016<(z-y)*step<h*.085:
            continue
        band=paper[y:z].mean(0)>.38
        active=np.convolve(band.astype(float),np.ones(7),mode="same")>=3
        for left,right in runs(active):
            if (right-left)*step>h*.17:
                rows.append((int(left*step),int(y*step),int(right*step),int(z*step)))
    best=[]
    for row in rows:
        l,t,r,b=row
        similar=[a for a in rows if abs(a[2]-r)<(b-t)*.65 and .55<(a[3]-a[1])/(b-t)<1.65]
        if len(similar)>len(best):
            best=similar
    if len(best)<2:
        return
    height=int(np.median([b-t for l,t,r,b in best]))
    right=int(np.median([r for l,t,r,b in best]))
    if not any(.92*height<j[1]-i[1]<1.8*height for i,j in zip(best,best[1:])):
        return
    return right,height,[(t+b)//2 for l,t,r,b in best]


def rune_prices(img,layout,index):
    right,height,centers=layout
    left=max(0,right-round(9.4*height))
    top=max(0,centers[0]-height//2)
    crop=img.crop((left,top,right,centers[-1]+height//2))
    factor=max(1,round(90/height))
    boxes=sc.ocr_image_boxes(crop.resize((crop.width*factor,crop.height*factor)),lossless=True)
    found=[]
    for cy in centers:
        words=sorted((x,text) for text,x,y,w,h in boxes
                     if abs(top+(y+h/2)/factor-cy)<height*.46)
        text=" ".join(word for _,word in words)
        count=re.search(r"\(\s*(\d{1,4})\s*\)\s*$",text)
        if count:
            text=text[:count.start()].strip()
        hits=sc.match_lines([text],index)
        if not hits:
            continue
        item=hits[0]
        name=item["name"]
        estimate=" (Level " in name and not re.search(r"\d",text)
        if estimate:
            base=name.split(" (Level ")[0]
            unit=min(v for n,v in index.items() if n.startswith(base+" (Level "))
        else:
            unit=item["unit_value"]
        qty=int(count[1]) if count else item["count"]
        found.append(dict(name=name,count=qty,unit_value=unit,total=qty*unit,
                          estimate=estimate,rect=(left,cy-height//2,right-left,height)))
    return found


def reward_total(slots):
    # Each recognised rectangle is one offer, even when several share a name.
    return sum(slot["total"] for slot in slots)


def rewards(slots,grid):
    x,y,dx,dy=grid
    rows=[]
    for slot in slots:
        l,t,_,_=slot["rect"]
        coord=chr(65+round((l-x)/dx))+str(1+round((t-y)/dy))
        rows.append((coord,slot))
    return sorted(rows,key=lambda a:(-a[1]["total"],a[0][0],int(a[0][1:])))


def vendor_rows(slots):
    # Number rows in reading order before sorting by stack value.
    ordered=sorted(slots,key=lambda s:(s["rect"][1],s["rect"][0]))
    return sorted([(str(i),item) for i,item in enumerate(ordered,1)],
                  key=lambda pair:-pair[1]["total"])


def repeat_enabled(cfg,shown):
    if not shown or not cfg.get("reward_refresh"):return False
    return cfg.get("auto_ritual" if shown[0]=="ritual" else "auto_expedition",False)


def game_rect():
    u=desktop.u
    hwnd=u.GetForegroundWindow()
    if not hwnd or not desktop.game_active() or u.IsIconic(hwnd):
        return
    cls=desktop.c.create_unicode_buffer(128)
    u.GetClassNameW(hwnd,cls,len(cls))
    if cls.value!="POEWindowClass":
        return
    rect=desktop.w.RECT()
    origin=desktop.w.POINT()
    if u.GetClientRect(hwnd,desktop.c.byref(rect)) and u.ClientToScreen(hwnd,desktop.c.byref(origin)):
        if rect.right>=640 and rect.bottom>=360:
            return hwnd,origin.x,origin.y,rect.right,rect.bottom


class Analyzer:
    def __init__(self):
        self.last=None
        self.templates=None
        self.price_cache=None
        self.retry=0

    def analyze(self,img,client,ritual=True,runes=True,expedition=False):
        with measure("rewards") as status:
            return self._analyze(img,client,ritual,runes,expedition,status)

    def _analyze(self,img,client,ritual,runes,expedition,status):
        price=client._cache
        if not price:
            return
        grid=panels.ritual_grid(img) if ritual else None
        if grid:
            x,y,dx,dy=grid
            region=(round(x),round(y),round(x+12*dx),round(y+10*dy))
            kind="ritual"
        else:
            layout=parchment(img) if runes else None
            if layout:
                right,height,centers=layout
                region=(max(0,right-10*height),centers[0]-height//2,right,centers[-1]+height//2)
                kind="runes"
            elif expedition and expedition_panel(img):
                region=(0,0,img.width,img.height)
                kind="expedition"
            else:
                self.last=None
                return
        # Cache only the fingerprint and the recognised rows, never screen pixels.
        key=(kind,region,hash(img.crop(region).tobytes()),id(price),sc.OCR_LANGUAGE)
        if self.last and self.last[0]==key:
            status['hit']=True
            return self.last[1]
        if kind!="runes":
            if not self.templates or self.templates[0]!=client.league:
                if time.monotonic()<self.retry:
                    return
                self.retry=time.monotonic()+15
                manifest=icons._load_manifest()
                if not manifest or manifest.get("league")!=client.league:
                    if not client.enabled:
                        return
                    manifest=icons.ensure_icons(client.league,stop=client.stop)
                self.templates=(client.league,icons.load_templates_with_meta(manifest))
            names,matrix,coarse,meta=self.templates[1]
            if grid:
                slots=panels.ritual_prices(img,grid,names,matrix,meta,price.lookup)["slots"]
            else:
                slots=icons.scan_reward_window(img,names,matrix,price.lookup,coarse=coarse,template_meta=meta)["slots"]
        else:
            if self.price_cache is not price:
                self.index=sc.build_name_index(price.categories)
                self.price_cache=price
            slots=rune_prices(img,layout,self.index)
        result=(kind,grid,slots,price.rates) if slots else None
        self.last=(key,result) if result else None
        return result



def visual_key(result):
    if not result:
        return None
    if result[0] in ("mission","temple"):return result
    kind,grid,slots,rates=result
    return (kind,tuple(sorted((m["name"],m["count"],m["total"],m["rect"],
                              m.get("estimate",False)) for m in slots)),
            rates.get("chaos"),rates.get("exalted"))


def only_lost(new,old):
    """Same window, nothing new or changed, but some items are gone."""
    if not old or new[0] in ("mission","temple") or new[0]!=old[0]:
        return False
    new,old=(set(visual_key(r)[1]) for r in (new,old))
    return new<old


class LiveView(LabelOverlay):
    currency=None
    table=None   # the reward table inside the game window: x, y, width, height

    def render(self,app,area,result):
        _,ox,oy,w,h=area
        kind,grid,slots,rates=result
        self.opacity=app.cfg.get("panel_alpha",{}).get("rewards",100)/100
        if self.win:self.win.attributes("-alpha",self.opacity)
        self.table=None
        if grid:
            slots=price_floor.over(slots,app.cfg["ritual_floor"],rates)
        scale=max(.7,min(1.6,h/1440))*app.cfg.get("ui_scale",100)/100
        glyphs=[]
        if app.cfg["stash_labels"]:
            if grid or kind=="expedition":
                glyphs=[(x,y,game_text(app,text),colour,max(8,round(10*scale)))
                        for x,y,text,colour in label_specs(slots,rates,True)]
            else:
                for item in slots:
                    x,y,width,height=item["rect"]
                    text=game_text(app,format_price(item["total"],rates))
                    if item["estimate"]:
                        text=app.tr("от ","from ")+text
                    glyphs.append((min(w-135*scale,x+width+12*scale),y+height*.72,text,
                                   theme.ACCENT,round(13*scale),"left"))
        self.live_geometry=(ox,oy,w,h)
        self.draw(glyphs)
        if not grid and (not app.cfg.get("expedition_list",True) or not slots):
            return
        c=self.canvas
        width=min(w-24,round(462*scale))
        if grid:
            x,y,dx,dy=grid
            left=round(min(w-width-12,x+13.3*dx))
            top=max(8,round(y-3.3*dy))
            rows=rewards(slots,grid)
        else:
            left=w-width-16 if sum(s["rect"][0] for s in slots)/len(slots)<w/2 else 16
            top=round(h*.12)
            rows=vendor_rows(slots)
        row_h=min(round(39*scale),max(18,(h-top-20)//(len(rows)+2)))
        limit=max(1,(h-top-20)//row_h-2)
        title=app.tr("Награды Ритуала","Ritual rewards") if grid else app.tr("Экспедиция · предложения","Expedition offers")
        if len(rows)>limit:
            title+=f"   {limit}/{len(rows)}"
        from market_art import thumbnail
        self.row_icons=[]
        rows=rows[:limit]
        height=(len(rows)+2)*row_h
        pos=app.cfg.get("ritual_pos" if grid else "expedition_pos")
        if pos:
            left=5+min(round(pos[0]*w),w-width-10)
            top=5+min(round(pos[1]*h),h-height-10)
        right=left+width
        bottom=top+height
        self.table=[left-5,top-5,width+10,height+10]
        def box(x0,y0,x1,y1,color):
            c.create_rectangle(x0,y0,x1,y1,fill=color,outline="",tags="table")
        def text(x,y,value,anchor="w",color=theme.INK,bold=False):
            return c.create_text(x,y,text=value,anchor=anchor,fill=color,tags="table",
                font=("Segoe UI",-min(row_h-4,round(15*scale)),"bold" if bold else "normal"))
        box(left-5,top-5,right+5,bottom+5,theme.BG)
        box(left,top,right,top+row_h,theme.SELECT)
        box(left,top,(left+right)/2,top+2,theme.ACCENT)
        box((left+right)/2,top,right,top+2,theme.VIOLET)
        text(left+14*scale,top+row_h/2,title,bold=True)
        text(right-14*scale,top+row_h/2,app.tr("Цена ↓","Price ↓"),"e",theme.ACCENT,True)
        box(left,bottom-row_h,right,bottom,theme.SELECT)
        text(left+14*scale,bottom-row_h/2,app.tr("Всего распознано","Total recognised")+f" · {len(slots)}",bold=True)
        price_text(c,right-9*scale,bottom-row_h/2,text=game_text(app,format_price(reward_total(slots),rates)),
                   anchor="e",font=("Segoe UI",-min(row_h-4,round(15*scale)),"bold"),fill=theme.MINT,tags="table")
        for i,(coord,item) in enumerate(rows):
            y0=top+row_h*(i+1)
            cy=y0+row_h/2
            box(left,y0,right,y0+row_h,theme.BEST if not i else theme.SIDE if i%2 else theme.PANEL)
            if not i:
                box(left,y0,left+3,y0+row_h,theme.MINT)
            box(left+8*scale,cy-row_h*.31,left+46*scale,cy+row_h*.31,theme.FIELD)
            text(left+27*scale,cy,coord,"center",theme.ACCENT,True)
            name=app.item_title(item["name"])
            if item["count"]>1 or item["name"].startswith("Omen of "):
                name=f'{item["count"]}× '+name
            icon=thumbnail(c,item["name"],max(12,row_h-6))
            if icon:
                self.row_icons.append(icon)
                c.create_image(left+66*scale,cy,image=icon,tags="table")
            name_id=text(left+(88 if icon else 56)*scale,cy,name,color=theme.MINT if not i else theme.INK)
            if rates.get("exalted"):
                amount=f'{item["total"]*rates["exalted"]:.2f}'
                if app.cfg["lang"]=="ru":
                    amount=amount.replace(".",",")
                value=game_text(app,amount+" ex")
            else:
                value=game_text(app,format_price(item["total"],rates))
            if item.get("estimate"):value="≈"+value
            price_id=price_text(c,right-9*scale,cy,text=value,anchor="e",tags="table",
                font=("Segoe UI",-min(row_h-4,round(15*scale)),"bold" if not i else "normal"),
                fill=theme.MINT if not i else theme.INK)
            while len(name)>3 and c.bbox(name_id)[2]>c.bbox(price_id)[0]-6:
                name=name[:-1]
                c.itemconfigure(name_id,text=name+"…")


class LiveScan:
    def __init__(self,app):
        self.app=app
        self.view=LiveView(app.root)
        self.reader=Analyzer()
        self.click=None
        self.request=None
        self.lock=threading.Lock()
        self.jobs=SimpleQueue()
        self.thread=None
        self.pending=SimpleQueue()
        self.busy=False
        self.shown=None
        self.missed=False
        self.candidate=None
        self.monitor=None
        self.temple_due=0
        self.temple_muted=False
        self.epoch=0
        self.area=None
        self.knob=Knob(app.root,self.rect,self.move_to,self.keep)
        self.token=app.root.after(500,self.tick)

    def rect(self):
        if self.shown and self.view.table:
            x,y,w,h=self.view.table
            return self.area[1]+x,self.area[2]+y,w,h

    def move_to(self,x,y):
        _,ox,oy,w,h=self.area
        table=self.view.table
        x,y=max(0,min(x-ox,w-table[2])),max(0,min(y-oy,h-table[3]))
        self.view.canvas.move("table",x-table[0],y-table[1])
        table[:2]=x,y
        return ox+x,oy+y

    def keep(self,x,y):
        _,ox,oy,w,h=self.area
        self.app.cfg["ritual_pos" if self.shown and self.shown[1] else "expedition_pos"]=[round((x-ox)/w,4),round((y-oy)/h,4)]
        preferences.save(self.app.cfg)

    def watch_mission(self,area,teams,manual=False):
        import mission
        if self.monitor:self.monitor.set()
        self.area=area
        stop=self.monitor=threading.Event()
        def dismiss():
            if self.monitor is stop:
                if manual:self.app.hide()
                else:self.pause()
        def check():
            while not stop.is_set():
                try:
                    if game_rect()!=area or not mission.visible(area,teams,ImageGrab.grab):
                        break
                except Exception:
                    logging.exception("Mission visibility")
                    break
                stop.wait(.12)
            if not stop.is_set():self.app.root.after(0,dismiss)
        threading.Thread(target=check,daemon=True,name="opv-map-watch").start()

    def clear(self):
        if self.monitor:
            self.monitor.set()
            self.monitor=None
        self.knob.hide()
        if self.shown is not None:
            if self.shown[0]=="temple" and getattr(getattr(self.app,"labels",None),"strategy_bar",None):
                self.app.labels.hide()
            self.view.hide()
            self.shown=None

    def pause(self):
        if self.shown and self.shown[0]=="temple":self.temple_muted=True
        self.candidate=None
        self.click=None
        self.request=None
        self.epoch+=1
        self.clear()

    def stop(self):
        self.app.root.after_cancel(self.token)
        self.pause()

    def on_click(self,x,y,left):
        # Mouse hook thread. Never wait for Tk or run image recognition here.
        cfg=self.app.cfg
        if not (self.monitor or getattr(self.app,"_army_reading",False) or self.shown or self.busy or self.request or self.click or getattr(self.app,"_scan_token",None)
                or automatic(cfg)):
            return
        if desktop.game_active():
            self.click=(x,y,left,time.monotonic())

    def accept_click(self,area):
        app=self.app
        x,y,left,when=self.click
        self.click=None
        if (self.monitor or getattr(app,"_army_reading",False)) and getattr(app,"_army_job",None) and not getattr(app,"_temple_job",None):
            app.hide()
            return
        if self.monitor:
            self.pause()
            if left and area and not desktop.alt_held() and automatic(app.cfg):
                self.request=(self.epoch,area,when+INTERVAL)
            return
        if not area or desktop.alt_held():return
        _,ox,oy,w,h=area
        if not (ox<=x<ox+w and oy<=y<oy+h):return
        for rect in (getattr(app,"_panel_bounds",None),app.bar_rect() if getattr(app.labels,"bar",None) else None):
            if rect and rect[0]<=x<rect[0]+rect[2] and rect[1]<=y<rect[1]+rect[3]:return
        if getattr(app,"_scan_token",None):
            # Keep persistent labels for item clicks, except near the game panel close controls.
            if not app.cfg.get("hide_on_click",True) and y-oy>.22*h and not self.shown:return
            app.hide()
        self.pause()
        self.temple_muted=False
        if left and automatic(app.cfg):
            self.request=(self.epoch,area,when+INTERVAL)

    def work(self,area,epoch,client,ritual,expedition,mission_cfg=None):
        result=None
        try:
            if game_rect()!=area or epoch!=self.epoch:return
            _,x,y,w,h=area
            box=(x,y,x+w,y+h)
            with desktop.hidden_from_capture(box):
                img=ImageGrab.grab(bbox=box,all_screens=True,include_layered_windows=False)
            if game_rect()==area and epoch==self.epoch:
                with self.lock:
                    if mission_cfg is not None:
                        if mission_cfg.get("auto_temple"):
                            import strategy,temple
                            state=strategy.scan(img)
                            if state:
                                temple.configure(self.app,state)
                                result=("temple",state,strategy.route(state))
                                return
                    if mission_cfg and (mission_cfg.get("auto_reserve") or mission_cfg.get("auto_mission")):
                        import mission,army_field
                        groups=list(mission.grids(np.asarray(img.convert("L"))))
                        found=mission.scan(img,groups) if mission_cfg.get("auto_mission") else None
                        if found:
                            result=("mission",army_field.calculate(*found,True,mission_cfg))
                        elif mission_cfg.get("auto_reserve") and mission.fortress(groups):
                            result=("reserve",mission.reserve(img,groups,strict=True))
                    if not result and (ritual or expedition) and client._cache:
                        result=self.reader.analyze(img.convert("RGB"),client,ritual,runes=expedition,expedition=expedition)
        except Exception:
            logging.exception("Reward window recognition")
        finally:
            self.pending.put((epoch,result))

    def frame(self,img):
        # Reuse the one Ctrl+F capture for the map, ritual and runes.
        area=game_rect()
        if not area:return False
        _,ox,oy,w,h=area
        x,y,_,_=sc.capture_origin()
        frame=img.crop((ox-x,oy-y,ox-x+w,oy-y+h))
        cfg=self.app.cfg
        if cfg["map_mods"] and cfg["map_area"] and hasattr(self.app,"watch"):
            import map_watch
            watcher=self.app.watch
            epoch=watcher.epoch
            mods=map_watch.read(frame.crop(map_watch.pixels(cfg["map_area"],w,h)))
            watcher.results.put((epoch,mods))
        if not self.app.ninja._cache or not (cfg["live_ritual"] or cfg["live_runes"]):return False
        epoch=self.epoch
        scan=getattr(threading.current_thread(),"opv_scan",None)
        with self.lock:
            result=self.reader.analyze(frame,self.app.ninja,cfg["live_ritual"],runes=cfg["live_runes"],expedition=cfg["live_runes"])
        if result and game_rect()==area:
            def render():
                if epoch!=self.epoch or game_rect()!=area or (scan and scan is not self.app._scan_token):return
                self.area=area
                self.shown=result
                self.view.render(self.app,area,result)
            self.app.root.after(0,render)
            return True
        return False

    def tick(self):
        app=self.app
        active=self.busy or not self.pending.empty() or self.request or self.click or self.shown or self.monitor or getattr(app,"_army_reading",False) or getattr(app,"_scanning",False) or getattr(app,"_stash_scanning",False)
        interval=125 if active or automatic(app.cfg) or getattr(app,"_scan_token",None) else 500
        self.token=app.root.after(interval,self.tick)
        manual=getattr(app,"_scan_token",None)
        enabled=app.cfg['live_ritual'] or app.cfg['live_runes'] or automatic(app.cfg)
        area=game_rect() if manual or self.monitor or getattr(app,"_army_reading",False) or app.cfg.get("auto_mission") or app.cfg.get("auto_reserve") or app.cfg.get("auto_temple") or (enabled and app.ninja._cache) else None
        if area!=self.area:
            old=self.area
            self.area=area
            self.temple_muted=False
            self.epoch+=1
            self.request=None
            self.clear()
            if manual and (old or not area):app.hide()
        if self.click:self.accept_click(area)
        periodic=False
        if (area and app.cfg.get("auto_temple") and not self.request and not self.busy
                and not manual and not getattr(app,"_army_job",None)
                and (not self.shown or self.shown[0]=="temple") and time.monotonic()>=self.temple_due):
            periodic=True
            self.request=(self.epoch,area,time.monotonic())
            self.temple_due=time.monotonic()+1.25
        if self.request:
            epoch,target,due=self.request
            now=time.monotonic()
            if epoch!=self.epoch or target!=area or now>due+1.5:
                self.request=None
            elif now>=due and not self.busy and not (app._scanning or app._stash_scanning or app._busy):
                self.request=None
                cfg=app.cfg
                ritual=cfg.get("auto_ritual",False)
                expedition=cfg.get("auto_expedition",False)
                if automatic(cfg) and not (getattr(app,"_army_job",None) or getattr(app,"_trade_view",None) or app.root.winfo_ismapped()):
                    if self.shown and self.knob.grip:
                        self.request=(self.epoch,area,now+.4)
                        return
                    self.busy=True
                    scan_cfg={"auto_temple":True} if periodic else dict(cfg)
                    self.thread=threading.Thread(target=self.work,args=(area,epoch,app.ninja,
                        ritual and not periodic,expedition and not periodic,scan_cfg),daemon=True)
                    self.thread.start()
        if not self.pending.empty():
            epoch,result=self.pending.get()
            self.busy=False
            if area and epoch==self.epoch:
                if result and result[0]=="temple":
                    if not app.cfg.get("auto_temple") or self.temple_muted:return
                    import temple
                    self.temple_due=time.monotonic()+1.25
                    if self.shown!=result or not self.view.win or not self.view.win.winfo_viewable():
                        if self.shown and self.shown[0]!="temple":self.clear()
                        _,state,plan=result
                        temple.sync_scan(app,state,plan)
                        self.view.table=None
                        temple.draw(app,area,state,plan,self.view)
                        self.shown=result
                    return
                self.temple_muted=False
                if result and result[0]=="reserve":
                    self.clear()
                    if not app.cfg.get("auto_reserve"):return
                    pool=result[1]
                    if pool and pool==self.candidate and pool!=app.cfg.get("army_reserve"):
                        app.cfg["army_reserve"]=pool
                        preferences.save(app.cfg)
                    self.candidate=pool
                    self.request=(self.epoch,area,time.monotonic()+1.5)
                    return
                self.candidate=None
                if not result:
                    self.clear()
                elif result[0]=="mission":
                    if not app.cfg.get("auto_mission"):return
                    if result!=self.shown:
                        import army_field
                        teams,order,stats,anchor=result[1]
                        self.view.table=None
                        app.last_deployment=(teams,order,stats)
                        army_field.draw(app,area,teams,order,stats,anchor,self.view)
                        self.watch_mission(area,teams)
                        self.shown=result
                    if not self.request:self.request=(self.epoch,area,time.monotonic()+1.5)
                    return
                elif result is self.shown or visual_key(result)==visual_key(self.shown):
                    self.missed=False
                elif self.knob.grip:
                    pass   # the table is in the player's hand
                elif only_lost(result,self.shown) and not self.missed:
                    # One bad frame (animated art, cursor on top) must not blink a price away.
                    self.missed=True
                else:
                    self.missed=False
                    app.labels.hide()
                    self.view.render(app,area,result)
                    self.shown=result
                if repeat_enabled(app.cfg,self.shown) and result and not self.request:
                    self.request=(self.epoch,area,time.monotonic()+1.5)
        self.knob.tick(desktop.alt_held() and "rewards" not in self.app.cfg.get("pinned",[]))
