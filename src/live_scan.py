"""Foreground-only live pricing for Runeshape Combinations and Ritual."""
import logging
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

INTERVAL=1.5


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

    def analyze(self,img,client,ritual=True,runes=True):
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
            if not layout:
                self.last=None
                return
            right,height,centers=layout
            region=(max(0,right-10*height),centers[0]-height//2,right,centers[-1]+height//2)
            kind="runes"
        # Cache only the fingerprint and the recognised rows, never screen pixels.
        key=(kind,region,hash(img.crop(region).tobytes()),id(price),sc.OCR_LANGUAGE)
        if self.last and self.last[0]==key:
            return self.last[1]
        if grid:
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
            names,matrix,_,meta=self.templates[1]
            slots=panels.ritual_prices(img,grid,names,matrix,meta,price.lookup)["slots"]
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
    kind,grid,slots,rates=result
    return (kind,tuple(sorted((m["name"],m["count"],m["total"],m["rect"],
                              m.get("estimate",False)) for m in slots)),
            rates.get("chaos"),rates.get("exalted"))


def only_lost(new,old):
    """Same window, nothing new or changed, but some items are gone."""
    if not old or new[0]!=old[0]:
        return False
    new,old=(set(visual_key(r)[1]) for r in (new,old))
    return new<old


class LiveView(LabelOverlay):
    currency=None
    table=None   # the reward table inside the game window: x, y, width, height

    def render(self,app,area,result):
        _,ox,oy,w,h=area
        kind,grid,slots,rates=result
        self.table=None
        if grid:
            slots=price_floor.over(slots,app.cfg["ritual_floor"],rates)
        scale=max(.7,min(1.6,h/1440))
        glyphs=[]
        if app.cfg["stash_labels"]:
            if grid:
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
        if not grid:
            return
        c=self.canvas
        x,y,dx,dy=grid
        width=round(462*scale)
        left=round(min(w-width-12,x+13.3*dx))
        top=max(8,round(y-3.3*dy))
        rows=rewards(slots,grid)
        row_h=min(round(39*scale),max(18,(h-top-20)//(len(rows)+2)))
        limit=max(1,(h-top-20)//row_h-2)
        title=app.tr("Награды Ритуала","Ritual rewards")
        if len(rows)>limit:
            title+=f"   {limit}/{len(rows)}"
        from market_art import thumbnail
        self.row_icons=[]
        rows=rows[:limit]
        height=(len(rows)+2)*row_h
        if app.cfg["ritual_pos"]:   # moved by the player
            left=5+min(round(app.cfg["ritual_pos"][0]*w),w-width-10)
            top=5+min(round(app.cfg["ritual_pos"][1]*h),h-height-10)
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
        box(left,top,right,top+2,theme.ACCENT)
        text(left+14*scale,top+row_h/2,title,bold=True)
        text(right-14*scale,top+row_h/2,app.tr("Цена ↓","Price ↓"),"e",theme.ACCENT,True)
        box(left,bottom-row_h,right,bottom,theme.SELECT)
        text(left+14*scale,bottom-row_h/2,app.tr("Всего распознано","Total recognised")+f" · {len(slots)}",bold=True)
        price_text(c,right-9*scale,bottom-row_h/2,text=game_text(app,format_price(reward_total(slots),rates)),
                   anchor="e",font=("Segoe UI",-min(row_h-4,round(15*scale)),"bold"),fill=theme.MINT)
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
                c.create_image(left+66*scale,cy,image=icon)
            name_id=text(left+(88 if icon else 56)*scale,cy,name,color=theme.MINT if not i else theme.INK)
            if rates.get("exalted"):
                amount=f'{item["total"]*rates["exalted"]:.2f}'
                if app.cfg["lang"]=="ru":
                    amount=amount.replace(".",",")
                value=game_text(app,amount+" ex")
            else:
                value=game_text(app,format_price(item["total"],rates))
            price_id=price_text(c,right-9*scale,cy,text=value,anchor="e",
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
        self.jobs=SimpleQueue()
        self.thread=None
        self.pending=SimpleQueue()
        self.busy=False
        self.shown=None
        self.missed=False
        self.due=0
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
        self.app.cfg["ritual_pos"]=[round((x-ox)/w,4),round((y-oy)/h,4)]
        preferences.save(self.app.cfg)

    def clear(self):
        self.knob.hide()
        if self.shown is not None:
            self.view.hide()
            self.shown=None

    def pause(self):
        self.epoch+=1
        self.clear()
        self.due=time.monotonic()+INTERVAL

    def stop(self):
        self.app.root.after_cancel(self.token)
        self.jobs.put(None)
        self.pause()

    def consume(self):
        # A daemon keeps shutdown responsive even during the first icon download.
        while (job:=self.jobs.get()) is not None:
            self.work(*job)

    def work(self,area,epoch,client):
        result=None
        try:
            if game_rect()==area and epoch==self.epoch:
                _,x,y,w,h=area
                box=(x,y,x+w,y+h)
                # Our own windows cover the icons and would hide them from the next scan.
                with desktop.hidden_from_capture(box):
                    img=ImageGrab.grab(bbox=box,all_screens=True,include_layered_windows=False)
                if game_rect()==area and epoch==self.epoch:
                    result=self.reader.analyze(img if img.mode=="RGB" else img.convert("RGB"),client,self.app.cfg["live_ritual"],self.app.cfg["live_runes"])
        except Exception:
            logging.exception("Live panel scan")
        finally:
            self.pending.put((epoch,result))

    def tick(self):
        app=self.app
        self.token=app.root.after(125,self.tick)
        area=game_rect() if (app.cfg["live_ritual"] or app.cfg["live_runes"]) and app.ninja._cache else None
        if area!=self.area:
            self.area=area
            self.epoch+=1
            self.clear()
            self.due=0
        if not self.pending.empty():
            epoch,result=self.pending.get()
            self.busy=False
            if area and epoch==self.epoch:
                if not result:
                    self.clear()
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
        self.knob.tick(desktop.alt_held())
        now=time.monotonic()
        if not area or self.busy or now<self.due or app._scanning or app._stash_scanning or app._busy:
            return
        self.busy=True
        self.due=now+INTERVAL
        if self.thread is None:
            self.thread=threading.Thread(target=self.consume,name="opv-scan",daemon=True)
            self.thread.start()
        self.jobs.put((area,self.epoch,app.ninja))

