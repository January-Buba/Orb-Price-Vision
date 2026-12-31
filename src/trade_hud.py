"""In-game price check. All Tk operations run on the overlay thread."""
from bisect import bisect_left
import re
import threading
import time
import math
import tkinter as tk
from queue import SimpleQueue
import theme
import market_history
import affix_prices
import rare_advisor
import price_watch
import trade_search as trade
from guest_trade import market,Unavailable,message,market_rates
from orb_prices import game_text,price_text
from price_sources import format_price

def price_bands(quotes,rates):
    groups={}
    for q in quotes:
        groups.setdefault(q.price.split()[1],[]).append((q,q.price))
    if len(groups)>1 and all(unit=="div" or rates.get("exalted" if unit=="ex" else unit) for unit in groups):
        band=trade.market_range([(q,q.price) for q in quotes],rates,{})
        return [(band,lambda value:format_price(value,rates))]
    result=[]
    for unit,offers in groups.items():
        band=trade.market_range(offers,{"chaos":1,"exalted":1,unit:1},{})
        result.append((band,lambda value,unit=unit:f"{value:.4g} {unit}"))
    return result

def price_groups(quotes,rates):
    return [(show(band.middle),band.used) for band,show in price_bands(quotes,rates)]

def unique_quotes(names,prices):
    # A base can match several uniques. Unknown prices are never zero-valued offers.
    rows=[(name,prices.lookup(name) if prices else None) for name in dict.fromkeys(names)]
    rows.sort(key=lambda pair:(pair[1] is None,pair[1],pair[0]))
    return rows

def roll_range(line):
    """Only show a slider for an unambiguous single roll in advanced item text."""
    matches=re.findall(r"(\d+(?:[.,]\d+)?)\((\d+(?:[.,]\d+)?)-(\d+(?:[.,]\d+)?)\)",line)
    if len(matches)==1:
        value,lo,hi=(float(v.replace(",",".")) for v in matches[0])
        if lo<=value<=hi and lo<hi<=1e7:return lo,hi
    return None


class TradeHUD:
    """One view per copied item. Queries and pagination only follow user actions."""
    def __init__(self,app,item):
        self.app,self.item=app,item
        self.league=app.cfg["league"]
        self.t=app.tr
        self.ru=app.cfg["lang"]=="ru"
        self.mini=False
        self.diff=None
        self.profile="quick"
        self.auto=app.cfg["network"] and app.cfg["guest_trade"]
        self.size=min(12,app.cfg["size"])
        self.mods=trade.filters_for(item)
        self.smart=item.rarity in ("Rare","Magic") and not item.unidentified
        self.observations=affix_prices.history(self.league,item) if self.smart else []
        self.evidence=affix_prices.effects(item,self.observations) if self.observations else []
        self.defaults=trade.suggested(item) if item.rarity!="Unique" else set()
        if self.smart:
            self.defaults=affix_prices.recommend(item,self.evidence)
        self.comparing=None
        self.reviewed=None
        self.warnings={}
        self.sales=[]
        self.mods.sort(key=lambda m:(m.key not in self.defaults,not m.key,not m.key.startswith("pseudo.")))
        self.batch=()
        self.history_key=None
        self.pending=False
        self.cached=False
        self.page=0
        self.notice=""
        self.prices=app.ninja._cache
        if self.prices and self.prices.league!=self.league:
            self.prices=None
        self.simulated={}
        self.baseline=None
        self.retry_at=0
        self.options=self.default_options()
        self.overrides={}
        self.scale=min(2.5,max(.7,app.root.winfo_fpixels("1i")/96))
        self.width=round(510*self.scale)
        self.per_page=10
        self.collapsed=False
        self.zero_matches=False
        self.hidden_mods=False
        self.show_tags=True

    def default_options(self):
        if self.item.rarity in ("Normal","Rare","Magic") and not self.item.corrupted and trade.category(self.item)!="map.tablet":
            return {"corrupted":False}
        return {}

    def open(self):
        title=self.app.item_title(self.item.display_name)
        self.app.show(title[:53],"",draw=self.draw,icon_name=self.item.name,trade_view=self)

    def alive(self):
        return self.app._trade_view is self and self.app.cfg["league"]==self.league

    def row(self,bg=None):
        frame=tk.Frame(self.parent,bg=bg or theme.SIDE)
        frame.pack(fill="x",pady=1 if self.app.cfg["compact"] else 2)
        return frame

    def label(self,parent,text,color=None,bold=False,**layout):
        w=tk.Label(parent,text=text,anchor="w",bg=parent["bg"],fg=color or theme.INK,
                   font=("Segoe UI",self.size-1,"bold" if bold else "normal"))
        w.pack(**layout)
        return w

    def button(self,parent,text,fn,active=False,side="left",**kw):
        w=tk.Button(parent,text=text,command=fn,bg=theme.ACCENT if active else theme.FIELD,
            fg=theme.BG if active else theme.INK,font=("Segoe UI Semibold",self.size-1),
            cursor="hand2",bd=0,relief="flat",activebackground=theme.GLOW,
            activeforeground=theme.BG,padx=6 if self.app.cfg["compact"] else 9,pady=2 if self.app.cfg["compact"] else 5,takefocus=False)
        theme.style_action(w,active)
        w.pack(side=side,padx=2,**kw)
        return w

    def clear(self,scroll=False):
        if self.viewport is not None and self.viewport.winfo_exists():
            self.scroll_y=self.viewport.canvasy(0)
        self.viewport=None
        self.parent=self.host
        for w in self.host.winfo_children():
            w.destroy()
        tk.Frame(self.host,bg=theme.LINE,width=self.width,height=1).pack(fill="x")
        if scroll:
            height=min(round(860*self.scale),max(200,self.host.winfo_screenheight()-round(175*self.scale)))
            frame=tk.Frame(self.host,bg=theme.SIDE)
            frame.pack(fill="x")
            c=self.viewport=tk.Canvas(frame,width=self.width,height=height,bg=theme.SIDE,
                highlightthickness=0,yscrollincrement=max(1,round(16*self.scale)))
            slider=tk.Canvas(frame,width=7,highlightthickness=0,bg=theme.SIDE,cursor="hand2")
            def thumb(lo,hi):
                h=slider.winfo_height()
                slider.delete("all")
                slider.create_rectangle(1,float(lo)*h,6,float(hi)*h,fill=theme.DIM,outline="")
            def drag(event):
                lo,hi=c.yview()
                c.yview_moveto(event.y/max(1,slider.winfo_height())-(hi-lo)/2)
            slider.bind("<Button-1>",drag)
            slider.bind("<B1-Motion>",drag)
            slider.bind("<Configure>",lambda e:thumb(*c.yview()))
            slider.pack(side="right",fill="y")
            c.configure(yscrollcommand=thumb)
            c.pack(side="left",fill="both",expand=True)
            body=self.parent=tk.Frame(c,bg=theme.SIDE)
            c.create_window(0,0,anchor="nw",window=body,width=self.width)
            def layout(event):
                if event.height==getattr(c,"body_height",0):return
                c.body_height=event.height
                c.configure(scrollregion=c.bbox("all"),height=min(height,event.height))
                c.yview_moveto(self.scroll_y/max(1,event.height))
            body.bind("<Configure>",layout)
            def wheel(event):
                if str(event.widget).startswith(str(frame)+"."):
                    c.yview_scroll(-int(event.delta/120)*3,"units")
                    return "break"
            root=self.host.winfo_toplevel()
            binding=root.bind("<MouseWheel>",wheel,add="+")
            c.bind("<Destroy>",lambda event:root.unbind("<MouseWheel>",binding))

        def reposition():
            if self.alive() and self.app.root.winfo_ismapped():
                from desktop import place
                root=self.app.root
                place(root,[root.winfo_x(),root.winfo_y()])
                self.app._update_panel_bounds()
        self.parent.after_idle(reposition)

    def draw(self,parent):
        self.host=self.parent=parent
        self.viewport=None
        self.scroll_y=0
        self.chart=(7,None,"median")
        self.analog_page=0
        self.percent=tk.IntVar(parent,90)
        self.exact=trade.exact_base(self.item)
        self.selected={m.key for m in self.mods if m.key in self.defaults}
        if self.item.unidentified:
            self.unknown()
        elif self.auto:
            self.start()
        else:
            self.notice=self.t("Автопоиск отключён. Поиск отправит фильтры на рынок.",
                               "Auto-search off. Search will send filters to trade.")
            self.home()

    def pager(self,n,offset,size,go):
        if n<=size:
            return
        bar=self.row()
        self.button(bar,"‹",lambda:go((offset-size) if offset else ((n-1)//size)*size))
        self.label(bar,f"{offset+1} – {min(n,offset+size)}  /  {n}",theme.SOFT,side="left",padx=8)
        self.button(bar,"›",lambda:go(offset+size if offset+size<n else 0))
        return bar

    def unknown(self,offset=0):
        self.clear()
        t=self.t
        variants=unique_quotes(trade.candidates(self.item),self.prices)
        priced=[value for _,value in variants if value is not None]
        self.label(self.row(),t("Неопознанный предмет","Unidentified item"),theme.ACCENT,True,side="left")
        self.label(self.row(),t("Возможные варианты по базе · точное имя неизвестно","Possible base matches · exact name unknown")
                   if variants else t("В справочнике нет вариантов для этой базы","No known variants for this base"),theme.SOFT,side="left")
        if variants:
            bar=self.row(theme.PANEL)
            self.label(bar,t("С ценой","Priced")+f"  {len(priced)} / {len(variants)}",theme.SOFT,side="left",padx=8,pady=6)
            if priced:
                bounds=[priced[0]] if priced[0]==priced[-1] else [priced[0],priced[-1]]
                span=" – ".join(self.app.local(format_price(p,self.prices.rates)) for p in bounds)
                self.label(bar,span,theme.MINT,True,side="right",padx=8)
        for i,(name,price) in enumerate(variants[offset:offset+7]):
            self.line(self.parent,self.app.item_title(name),
                      format_price(price,self.prices.rates) if price else "—",i,
                      lambda name=name:self.variant(name))
        self.pager(len(variants),offset,7,self.unknown)

    def variant(self,name):
        from dataclasses import replace
        copy=replace(self.item,name=name,unidentified=False,raw="",explicit_mods=[],implicit_mods=[])
        view=TradeHUD(self.app,copy)
        view.origin=self
        view.open()

    def line(self,parent,title,price,index,fn=None,status="",age=""):
        bg=theme.PANEL if index%2==0 else theme.SIDE
        c=tk.Canvas(parent,width=self.width,height=round((24 if status else 34)*self.scale),bg=bg,highlightthickness=0)
        c.pack(fill="x")
        y=round((12 if status else 17)*self.scale)
        def text(x,caption,color):
            c.create_text(round(x*self.scale),y,anchor="w",text=caption,fill=color,font=("Segoe UI",self.size-1))
        if status:
            color={"online":theme.MINT,"afk":"#dfa2ec","offline":theme.SOFT}.get(status,theme.DIM)
            text(272,"●",color)
            level,quality,seller,discount=title
            text(151,level,theme.INK)
            text(217,quality,theme.SOFT)
            text(398,seller,theme.INK)
            if discount:text(442,f"−{discount}%",theme.VIOLET)
            text(286,age,theme.SOFT)
        else:
            text(10,title[:37],theme.ACCENT if not fn else theme.INK)
        shown=game_text(self.app,price)
        if self.ru:
            amount,sep,unit=price.partition(" ")
            short={"chance":"удачи","alch":"алх.","regal":"цар.","vaal":"ваал","aug":"усил.","transmute":"превр.","annul":"отм."}
            if unit in short:shown=amount+sep+short[unit]
        price_text(c,round(10*self.scale) if status else self.width-round((32 if fn else 12)*self.scale),y,text=shown,
                   font=("Segoe UI",self.size-1 if status else self.size,"bold"),anchor="w" if status else "e",fill=theme.INK)
        if fn:
            text(492,"›",theme.ACCENT)
            c.config(cursor="hand2")
            c.bind("<Button-1>",lambda e:fn())
            c.bind("<Enter>",lambda e:c.config(bg=theme.HOVER))
            c.bind("<Leave>",lambda e:c.config(bg=bg))

    def valuation(self,band,show):
        t=self.t
        px=lambda x:round(x*self.scale)
        c=tk.Canvas(self.results,width=self.width,height=px(64),bg=theme.PANEL,highlightthickness=0)
        c.pack(fill="x",pady=(0,3))
        c.create_rectangle(px(170),0,px(340),px(64),fill=theme.SELECT,outline="")
        c.create_line(px(170),1,px(340),1,fill=theme.ACCENT,width=2)
        columns=((t("Минимум","Minimum"),band.minimum),
                 (t("Оценка · медиана","Estimate · median"),band.middle),
                 (t("Средняя","Average"),band.average))
        for i,(label,value) in enumerate(columns):
            x=px(85+170*i)
            color=(theme.MINT,theme.ACCENT,"#c0abff")[i] if band.actionable else (theme.ACCENT if i==1 else theme.SOFT)
            c.create_text(x,px(16),text=label,font=("Segoe UI",self.size-2),fill=color)
            for size in range(self.size+(2 if i==1 else 0),6,-1):
                group=price_text(c,x,px(42),text=game_text(self.app,show(value)) if value is not None else "—",
                    font=("Segoe UI",size,"bold"),anchor="center",fill=color if band.actionable else theme.INK)
                left,_,right,_=c.bbox(group)
                if right-left<=px(160) or size==7:
                    break
                c.delete(group)

    def query_key(self):
        minimums,maximums={},{}
        for m in self.mods:
            if m.key in self.selected:
                lo,hi=self.bounds(m)
                if lo is not None:minimums[m.key]=lo
                if hi is not None:maximums[m.key]=hi
        options=dict(self.options)
        if maximums:options["maximums"]=maximums
        try:
            key=market_history.series(self.league,trade.search_query(self.item,minimums,self.exact,**options))
        except ValueError:
            key=None
        return key

    def fallback(self):
        if self.batch:
            if self.cached and self.notice:self.label(self.results,self.t("Предыдущая выборка","Previous sample"),theme.SOFT,padx=6)
            return
        if self.pending:return
        t=self.t
        key=self.history_key or self.query_key()
        saved=market_history.latest(key)
        series=market_history.timeline(key,7) if saved else {}
        for unit,stamp,median,count,*extra in saved:
            baseline=market_history.local_reference(series.get(unit,[]))
            if baseline:
                value,n=baseline
                self.label(self.results,t("Офлайн · ориентир за 24 ч","Offline · 24h reference")+
                           f" ≈ {value:.4g} {unit} · "+t("замеров ","samples ")+str(n),theme.MINT,True,padx=6)
            date=time.strftime("%d.%m %H:%M",time.localtime(stamp))
            self.label(self.results,t("История · те же фильтры","History · same filters")+f"  {date}  ·  {count}",theme.SOFT,padx=6)
            band=trade.MarketRange(median,median,median,count,0,median,median,0,*extra)
            self.valuation(band,lambda v:f"{v:.4g} {unit}")
        if saved:return
        similar=affix_prices.estimate(self.league,self.item)
        if similar:
            band,unit,stamp,mods=similar
            date=time.strftime("%d.%m %H:%M",time.localtime(stamp))
            scope=t("класс","class") if self.item.rarity=="Magic" else t("база","base")
            self.label(self.results,t("Офлайн · похожие свойства","Offline · similar rolls")+
                       f" · {scope} · {date} · {band.used}",theme.VIOLET,padx=6)
            self.valuation(band,lambda v:f"{v:.4g} {unit}")
            for m in mods:
                line=trade.translated_stat(m.line,m.key) if self.ru and m.key.startswith("explicit.") else m.line
                self.label(self.results,"≈ "+line[:60],theme.SOFT,padx=6)
            return
        if self.prices and self.item.rarity in ("Unique","Gem","Currency"):
            price=self.prices.lookup(self.item.market_name)
            if price:
                self.label(self.results,t("Оценка · кеш poe.ninja  ","Estimate · poe.ninja cache  ")+
                           self.app.local(format_price(price,self.prices.rates)),theme.ACCENT,True,padx=6)
                return
        self.label(self.results,t("Нет данных для оценки · нет сохранённых цен по этим фильтрам",
                                  "No estimate · no saved prices for these filters"),theme.SOFT,padx=6)

    def trend(self):
        name=self.item.market_name
        if not self.prices or self.item.rarity not in ("Unique","Gem","Currency"):
            return
        value=self.prices.lookup(name)
        if not value:
            return
        bar=self.row(theme.PANEL)
        self.label(bar,"poe.ninja   "+self.app.local(format_price(value,self.prices.rates)),
                   theme.SOFT,side="left",padx=8,pady=4)
        points=self.prices.trends.get(name.lower(),[])
        samples=[(i,p) for i,p in enumerate(points) if p is not None]
        if len(samples)<2:
            return
        vals=[p for _,p in samples]
        color=theme.MINT if vals[-1]>=0 else "#ff96b0"
        self.label(bar,self.t("7 дн. ","7 days ")+f"{vals[-1]:+.1f}%",color,side="right",padx=8)
        c=tk.Canvas(bar,width=108,height=30,highlightthickness=0,bg=theme.PANEL)
        c.pack(side="right")
        span=max(vals)-min(vals)
        prev=None
        for i,p in samples:
            x,y=4+100*i/(len(points)-1),15 if span==0 else 25-20*(p-min(vals))/span
            if prev and i==prev[0]+1:
                c.create_line(*prev[1:],x,y,fill=color,width=2)
            c.create_oval(x-2,y-2,x+2,y+2,fill=color,outline="")
            prev=i,x,y

    def pin(self):
        scope=(self.app.cfg["profile"],self.league)
        if getattr(self.app,"pin_scope",None)!=scope:
            self.app.pin_scope=scope
            self.app.price_pins=[]
        if self.batch:
            bands=price_bands(self.batch,market_rates(self.prices))
            title=self.app.item_title(self.item.display_name)
            estimate=" / ".join(show(b.middle) for b,show in bands)
            stats=" · ".join(m.line for m in self.mods if m.key in self.selected)
            row=title,estimate,stats
            pins=self.app.price_pins
            if row in pins:pins.remove(row)
            pins.insert(0,row)
            del pins[4:]
        self.pins()

    def pins(self):
        t=self.t
        self.clear()
        bar=self.row()
        self.button(bar,t("‹ Рынок","‹ Market"),self.home)
        self.label(bar,t("Сравнение · до четырёх оценок","Compare · up to four estimates"),theme.VIOLET,True,side="left",padx=8)
        def remove(i):
            self.app.price_pins.pop(i)
            self.pins()
        for i,(name,price,stats) in enumerate(self.app.price_pins):
            row=self.row(theme.PANEL)
            self.button(row,"×",lambda i=i:remove(i),side="right")
            self.label(row,self.app.local(price),theme.MINT,True,side="right",padx=6)
            self.label(row,name[:32],theme.INK,True,side="left",padx=6)
            self.label(self.row(),stats or "—",theme.SOFT,fill="x",padx=6).config(wraplength=self.width-20)
        self.label(self.row(),t("Снимки цен этой сессии · без автообновления","Session snapshots · no automatic refresh"),theme.SOFT,padx=6)

    def toggle_mini(self):
        self.mini=not self.mini
        self.home()

    def without(self,m):
        # Use the same query and first-page depth. Never mutate the active results.
        if self.pending:return
        t=self.t
        self.pending=True
        self.diff=t("Сравниваем…","Comparing…")
        self.home()
        low,high={},{}
        for mod in self.mods:
            if mod.key in self.selected and mod.key!=m.key:
                lo,hi=self.bounds(mod)
                if lo is not None:low[mod.key]=lo
                if hi is not None:high[mod.key]=hi
        queue=SimpleQueue()
        def run():
            try:
                batch,_=market.find(self.league,self.item,low,self.exact,maximums=high,**self.options)
                queue.put(batch)
            except Unavailable as e:queue.put(e)
            except Exception:queue.put(Unavailable("offline"))
        def poll():
            if not self.alive():return
            if queue.empty():
                self.app.root.after(70,poll)
                return
            self.pending=False
            batch=queue.get()
            if isinstance(batch,Unavailable):
                self.diff=message(batch,t)
            else:
                changes=[]
                for unit in ("div","ex","chaos"):
                    pairs=[]
                    for group in (self.batch,batch):
                        offers=[(q,q.price) for q in group if q.price.split()[1]==unit and q.listing_seller]
                        band=trade.market_range(offers,{"chaos":1,"exalted":1,unit:1},{})
                        if band and band.used>=4:pairs.append(band.middle)
                    if len(pairs)==2:
                        a,b=pairs
                        changes.append(f"{a:g} → {b:g} {unit} ({b/a-1:+.0%})")
                self.diff=t("Без фильтра ","Without filter ")+m.line[:35]+" · "+(" / ".join(changes) or t("мало общих данных","insufficient common data"))
            self.home()
        threading.Thread(target=run,daemon=True).start()
        self.app.root.after(70,poll)

    def review(self):
        if self.reviewed is self.batch:return
        self.reviewed=self.batch
        self.warnings,self.sales=price_watch.market_review(self.batch,market_rates(self.prices))
        if self.comparing:
            self.sales=[]
            self.warnings={}
        self.sales=[(key,band) for key,band in self.sales if key[1]==self.item.corrupted and
                    (not trade.base(self.item) or key[0]==trade.base(self.item))]

    def sale_text(self,entry):
        (_,_,unit),band=entry
        show=lambda value:self.app.local(f"{value:.4g} {unit}")
        quick=self.t("Быстро ","Quick ")+show(band.quick)
        if not band.actionable:
            return self.t("Ориентир ","Reference ")+show(band.middle)
        return quick+self.t("  ·  Выгодно ","  ·  Patient ")+show(band.patient)

    def insights(self):

        t=self.t
        head=self.row()

        self.label(head,t("Разбор цены","Price breakdown"),theme.ACCENT,True,side="left",padx=5)
        def note(text,color=theme.SOFT):
            self.label(self.row(),text,color,padx=6,fill="x").config(wraplength=self.width-24)
        self.review()
        if self.sales:
            for entry in self.sales[:2]:
                note(self.app.item_title(entry[0][0])+" · "+self.sale_text(entry)+f"  (n={entry[1].used})",theme.MINT)
            note(t("Быстро — 25-й процентиль, выгодно — 75-й. Продажа по верхней цене может занять больше времени. Учитываем по одному лоту продавца без отмеченных заниженных цен.",
                   "Quick uses the lower quartile. Patient uses the upper quartile and can take longer. One offer per seller, excluding flagged low prices."))
            if getattr(self.batch,"total",0)>len(self.batch):
                note(t("Загружена только часть рынка. Первые лоты могут занижать оценку.",
                       "Partial market sample. First listings can skew low."),theme.VIOLET)
        elif self.comparing:
            note(t("Выборка расширена для сравнения. Вернитесь в «Авто» для оценки продажи.",
                   "Comparison ranges are wider. Return to Auto for sale guidance."))
        elif self.batch:
            note(t("Для продажи нужны близкие цены хотя бы четырёх продавцов на одной базе.",
                   "Sale guidance needs consistent prices from at least four sellers on the same base."))
        if self.warnings:
            note(t("⚠ Подозрительно низких цен · ","⚠ Unusually low offers · ")+str(len(self.warnings))+
                 t(". Проверяем отдельные лоты и группы цен с большим разрывом. Низкая цена сама по себе не доказывает манипуляцию.",". Single offers and separated low clusters are checked. Low prices alone do not prove manipulation."),theme.VIOLET)
        if not self.smart:return
        note(t("Локальная история за 30 дней · выборок ","Local history over 30 days · samples ")+str(len(self.observations)),theme.ACCENT)
        if self.item.rarity=="Magic" and not self.exact:
            note(t("Магические предметы сравниваются по классу. Базы могут различаться.",
                   "Magic items are grouped by class. Bases may differ."))
        if self.evidence:
            note(t("Медианы для слабого и близкого к вашему значения при похожих других свойствах. Это разница цен объявлений, а не гарантированная надбавка.",
                   "Median asks for weaker vs similar rolls, matching other stats. The gap is not a guaranteed premium."))
            for effect in self.evidence[:3]:
                m=effect.mod
                title=trade.translated_stat(m.line,m.key) if self.ru and m.key.startswith("explicit.") else m.line
                date=time.strftime("%d.%m",time.localtime(effect.stamp))
                note(title,theme.INK)
                low,high=effect.weak,effect.strong
                price=self.app.local(f"{low:.4g} {effect.unit}")+" → "+self.app.local(f"{high:.4g} {effect.unit}")
                note(f"{price}   ·   {effect.ratio-1:+.0%}   ·   {effect.counts[1]} / {effect.counts[0]}   ·   {date}",theme.MINT if high>=low else theme.VIOLET)
        else:
            note(t("Для сравнения нужны по три продавца со слабым и близким значением свойства. Расширьте поиск или загрузите ещё объявления.",
                   "Requires at least three sellers in each roll group. Broaden filters or load more listings."))
        suggested=affix_prices.recommend(self.item,self.evidence)
        if suggested:
            note(t("Автоподбор · от 90%","Auto filters · minimum 90%"),theme.ACCENT)
            for m in self.mods:
                if m.key in suggested:
                    note(trade.translated_stat(m.line,m.key) if self.ru and m.key.startswith("explicit.") else m.line,theme.INK)
            choices=self.row()
            self.button(choices,t("Применить фильтры","Apply filters"),lambda:self.apply_auto(suggested),True)
            if len(affix_prices.drivers(self.item))>=2:
                self.button(choices,t("Сравнить свойство","Compare a stat"),self.compare_menu)

    def compare_menu(self):
        self.clear()
        t=self.t
        self.button(self.row(),t("‹ Разбор цены","‹ Breakdown"),self.home)
        self.label(self.row(),t("Выберите свойство для сравнения","Choose a stat to compare"),theme.ACCENT,True,padx=6)
        self.label(self.row(),t("Диапазон свойства расширится до 45–115%. До двух других свойств останутся в пределах 80–125%. Проверьте фильтры и нажмите «Найти цены».",
            "The chosen roll will span 45–115%. Up to two other stats stay within 80–125%. Review the filters, then select Find prices."),theme.SOFT,padx=6).config(wraplength=self.width-24)
        for m in affix_prices.drivers(self.item):
            title=trade.translated_stat(m.line,m.key) if self.ru and m.key.startswith("explicit.") else m.line
            self.button(self.row(),title,lambda key=m.key:self.prepare_comparison(key)).config(wraplength=self.width-40)

    def prepare_comparison(self,key):
        bounds=affix_prices.comparison_filters(self.item,key)
        if not bounds:return
        self.profile=None
        self.baseline=None
        self.simulated.clear()
        self.selected=set(bounds)
        self.overrides=bounds
        self.exact=trade.exact_base(self.item)
        self.mods.sort(key=lambda m:(m.key!=key,m.key not in bounds))
        self.invalidate()
        self.comparing=key
        self.notice=self.t("Сравнение · проверьте диапазоны и нажмите «Найти цены»","Compare · review ranges and select Find prices")
        self.home()

    def apply_auto(self,keys):
        self.collapsed=False
        self.profile="quick"
        self.baseline=None
        self.selected=set(keys)
        self.simulated.clear()
        self.overrides.clear()
        self.percent.set(90)
        self.mods.sort(key=lambda m:m.key not in self.selected)
        self.invalidate()
        self.home()

    def home(self):
        from guest_trade import age,activity
        self.clear(scroll=not self.mini)
        t=self.t
        bar=self.row()
        if hasattr(self,"origin"):
            self.button(bar,t("‹ Варианты","‹ Variants"),self.origin.open)
        from market_art import thumbnail
        self.art=thumbnail(bar,self.item.market_name,round(25*self.scale))
        if not self.art:
            from orbit_icons import glyph
            self.art=glyph(bar,0xE8EC if self.item.rarity=="Rare" else 0xECA5,19,theme.VIOLET)
        tk.Label(bar,image=self.art,bg=bar["bg"]).pack(side="left")
        self.label(bar,t("Рынок","Trade"),theme.ACCENT,True,side="left",padx=6)
        if not self.pending:
            if not self.mini:
                self.button(bar,"⋯",self.filter_menu).config(pady=2)
            self.button(bar,t("Полный","Full") if self.mini else t("Мини","Mini"),self.toggle_mini).config(pady=2)
            if self.batch:self.button(bar,t("+ Сравнить","+ Compare"),self.pin).config(pady=2)
            elif getattr(self.app,"pin_scope",None)==(self.app.cfg["profile"],self.league) and self.app.price_pins:
                self.button(bar,t("Сравнить","Compare"),self.pins).config(pady=2)
        self.review()
        if self.mini:
            self.results=self.row()
            if self.notice:self.label(self.results,self.notice,theme.SOFT,padx=5)
            self.fallback()
            for band,show in price_bands(self.batch,market_rates(self.prices)):
                self.valuation(band,show)
            if len(self.sales)==1 and (trade.base(self.item) or len({q.base for q in self.batch})==1):self.label(self.results,self.sale_text(self.sales[0]),theme.MINT,padx=6)
            if not self.pending:self.button(self.row(),t("Найти цены","Find prices"),self.start,True)
            return

        self.label(bar,self.app.league_title(self.league),theme.SOFT,side="right",padx=6)
        modes=self.row()
        for key,ru,en in (("quick","Быстрая цена","Quick price"),("exact","Точное совпадение","Exact match"),("broad","Шире −10%","Broad −10%")):
            if key=="quick" and self.smart:ru,en="Авто","Auto"
            b=self.button(modes,t(ru,en),lambda k=key:self.choose_profile(k),self.profile==key)
            if self.pending:b.config(state="disabled")
        if trade.combined_resists(self.item,self.mods):
            b=self.button(modes,t("Σ Сопр.","Σ Res."),lambda:self.choose_profile("resists"),self.profile=="resists")
            if self.pending:b.config(state="disabled")
        self.item_controls()
        if self.mods and not self.collapsed:
            self.inline_stats()
        if not self.selected and self.batch:self.trend()
        bar=self.row()

        self.button(bar,t("Торговля ↗","Trade ↗"),self.open_site).config(padx=5)
        for key,title in [(None,t("Выкуп","Buyout")),("online",t("В сети","Online")),("any",t("Все","Any"))]:
            self.button(bar,title,lambda k=key:self.set_option("status",k),self.options.get("status")==key).config(padx=5)

        if not self.history_key and not self.pending:
            self.history_key=self.query_key()

        self.button(bar,t("Найти цены","Find prices"),self.start,True,side="right").config(padx=6)
        if self.pending:
            for w in bar.winfo_children():w.config(state="disabled")
        data=self.batch
        sellers,fresh=activity(data)
        summary=t("Лоты","Listings")+f"  {len(data)} / {getattr(data,'total',len(data)) or len(data)}"
        if sellers:summary+=t("   ·   Продавцы ","   ·   Sellers ")+str(sellers)
        if fresh is not None:summary+=t("   ·   За 24 ч ","   ·   Last 24h ")+str(fresh)
        if self.cached:summary+=t("  ·  кеш","  ·  cache")
        info=self.row()
        if self.zero_matches and self.selected and not self.pending:
            self.button(info,t("Искать без свойств","Search without stats"),self.relax_stats,side="right").config(pady=1)
        if not self.pending:
            if self.page:
                self.button(info,"‹",lambda:self.browse(max(0,self.page-self.per_page)),side="right").config(pady=1)
            if self.page+self.per_page<len(data):
                self.button(info,"›",lambda:self.browse(self.page+self.per_page),side="right").config(pady=1)
            elif getattr(data,"remaining",0):
                self.button(info,"+10",lambda:self.start(True),side="right").config(pady=1)
        if self.page:
            summary=f"{self.page+1}–{min(self.page+self.per_page,len(data))}   ·   "+summary
        self.summary=self.label(info,self.notice or summary,theme.MINT,True,side="left",padx=5)
        self.summary.config(wraplength=self.width-round(155*self.scale),justify="left")
        if self.retry_at and self.notice and not self.pending:self.countdown(self.summary)
        if self.warnings:
            self.label(self.row(),t("⚠ Ниже медианы других продавцов · проверьте лот","⚠ Below other sellers · verify listing"),theme.VIOLET,padx=6)
        if self.diff:
            self.label(self.row(),self.diff,theme.MINT,padx=6).config(wraplength=self.width-15)
        self.results=tk.Frame(self.parent,bg=theme.SIDE)
        self.results.pack(fill="x")
        rates=market_rates(self.prices)
        self.fallback()
        bands=price_bands(data,rates)
        if len(bands)>1:
            self.label(self.results,t("Нет общего курса · оценки по валютам","No common rate · estimates by currency"),theme.SOFT,padx=5)
        for band,show in sorted(bands,key=lambda pair:-pair[0].used):
            self.valuation(band,show)
            if band.used:
                partial=getattr(data,"total",len(data))>len(data)
                status=t(("Низкая","Средняя","Высокая"),("Low","Medium","High"))[band.confidence]
                status=t("Часть рынка","Partial sample") if partial else t("Надёжность ","Confidence ")+status.lower()
                caption=t("Учтено ","Used ")+str(band.used)+"   ·   "+status
                if band.excluded:caption+=t("   ·   Выбросы ","   ·   Outliers ")+str(band.excluded)

                self.label(self.results,caption,theme.SOFT,fill="x",padx=5)
        if data:
            head=tk.Canvas(self.results,width=self.width,height=round(25*self.scale),bg=theme.SIDE,highlightthickness=0)
            head.pack(fill="x")
            for x,label in ((10,t("Цена ↑","Price ↑")),(151,"iLvl"),(217,t("Кач.","Q%")),
                            (286,t("Выставлено","Listed")),(398,t("Продавец","Seller"))):
                head.create_text(round(x*self.scale),round(12*self.scale),anchor="w",
                                 text=label,fill=theme.SOFT,font=("Segoe UI",self.size-1))
        deals={i:d[0] for i,d in self.warnings.items()}
        for i,q in enumerate(data[self.page:self.page+self.per_page]):
            prop=next((x for x in q.properties if x.lower().startswith(("quality:","качество:"))),"")
            quality=re.search(r"[0-9]+%",prop)
            seller=f"#{q.listing_seller}" if q.listing_seller else "—"
            name=(str(q.level or "—"),quality[0] if quality else "—",seller,deals.get(self.page+i))
            self.line(self.results,name,q.price,i+1,lambda q=q:self.detail(q),q.status,age(q.indexed,self.ru))

    def show_analogs(self,offset):
        self.analog_page=offset
        self.home()

    def roll_preview(self):
        t=self.t

        bar=self.row()

        self.label(bar,t("Потенциал свойств","Roll potential"),theme.VIOLET,True,side="left",padx=8)
        def note(text):
            self.label(self.row(),text,theme.SOFT,padx=6,fill="x").config(wraplength=self.width-24,justify="left")
        if self.item.corrupted or re.search(r"(?im)^(mirrored|отражено|отзеркалено)$",self.item.raw):
            note(t("Осквернённый или отражённый предмет. Обычное изменение свойств ограничено.",
                   "Corrupted or mirrored item. Normal modifications are restricted."))
            return
        mods=[m for m in self.mods if m.key.startswith("explicit.") and m.ceiling is not None]
        if not mods:
            note(t("Не указаны диапазоны. Скопируйте расширенное описание предмета для анализа.",
                   "Ranges unavailable. Copy advanced item information for this analysis."))
            return
        note(t("Верхняя граница текущего тира. Изменения других свойств и расходы не учтены.",
               "Upper limit of this tier. Other rolls and costs are not modelled."))
        def preview(m):
            self.simulated[m.key]=m.ceiling
            self.selected.add(m.key)
            self.overrides.pop(m.key,None)
            self.invalidate()
            self.home()
        for m in sorted(mods,key=lambda m:m.ceiling-m.value,reverse=True)[:8]:
            row=self.row(theme.PANEL)
            if not m.maximum:
                self.button(row,t("В модель","Model"),lambda m=m:preview(m),side="right")
            self.label(row,"MAX" if m.maximum else f"{m.value:g} → {m.ceiling:g}",
                       theme.MINT if m.maximum else theme.ACCENT,True,side="right",padx=6)
            self.label(row,m.line,side="left",padx=5).config(wraplength=int(self.width*.53),justify="left")

    def rare_analysis(self,offset=0):

        t=self.t
        bar=self.row()

        self.label(bar,t("Анализ редкого предмета","Rare item analysis"),theme.VIOLET,True,side="left",padx=8)

        mods=rare_advisor.drivers(self.item)
        def note(text,color=theme.SOFT):
            self.label(self.row(),text,color,padx=6,fill="x").config(wraplength=self.width-24,justify="left")
        if len(mods)<2 or not trade.base(self.item):
            note(t("Нужны известная база и хотя бы два распознанных положительных свойства.",
                   "A known base and at least two positive recognised stats are required."))
            return
        note(t("Ключевые свойства по типу вещи","Key stats by item type"),theme.ACCENT)
        for i,m in enumerate(mods):
            title=trade.translated_stat(m.line,m.key) if self.ru and m.key.startswith("explicit.") else m.line
            note(f"{i+1}   {title}",theme.INK if i<2 else theme.SOFT)
        affixes=[m for m in self.mods if m.affix]
        if affixes:
            p=sum(m.affix=="P" for m in affixes)
            note(t("Строки префиксов / суффиксов","Prefix / suffix lines")+f"  {p} / {len(affixes)-p}")
        if self.item.corrupted:
            note(t("Осквернено · проверьте ограничения крафта","Corrupted · check crafting restrictions"))
        elif any(not m.maximum and re.search(r"\d\(\d+[-]",m.line) for m in mods):
            note(t("Есть запас значений · проверьте диапазоны перед крафтом","Rolls have headroom · review ranges before crafting"),theme.VIOLET)
        if not self.batch:
            note(t("Выполните поиск на вкладке рынка.","Run a market search first."))
            return
        if getattr(self,"analysis_batch",None) is not self.batch:
            self.analogs=rare_advisor.matches(self.item,self.batch)
            self.analysis_batch=self.batch
        rows=self.analogs
        note(t("Сходство от 75% · та же база и состояние осквернения",
               "75%+ similarity · same base and corruption"),theme.ACCENT)
        note(t("Похожих лотов","Similar listings")+f"  {len(rows)} / {len(self.batch)}"+
             t("   ·   Сходство по значениям свойств","   ·   Roll similarity"))
        rates = market_rates(self.prices)
        advice = rare_advisor.guidance(rows, rates)
        if advice:
            band,unit=advice
            self.results=tk.Frame(self.parent,bg=theme.SIDE)
            self.results.pack(fill="x")
            self.valuation(band,lambda v:f"{v:g} {unit}")
            if getattr(self.batch,"total",len(self.batch))>len(self.batch):
                note(t("Часть рынка · первые страницы могут занижать цену.",
                       "Partial sample · early pages can skew low."))
            unit_name={"ex":t("возв.","ex"),"chaos":t("хаос","chaos"),"div":t("бож.","div")}.get(unit,unit)
            note(t("Ориентир для продажи","Suggested ask")+f"   {band.middle:g} {unit_name}   ·   "+
                 t("Продавцов","Sellers")+f"  {band.used}",theme.MINT)
        else:
            note(t("Мало сопоставимых цен. Загрузите ещё лоты или расширьте поиск.",
                   "Insufficient comparable prices. Load more listings or broaden the query."))
        for i,(score,count,q) in enumerate(rows[offset:offset+4]):
            side = rare_advisor.price_side(q, band, unit, rates) if advice else 0
            marker = {0: "", -1: "↓ ", 1: "↑ "}[side]
            name=f"{marker}{score:.0%}    ·    {count}/{len(mods)}    ·    iLvl {q.level or '—'}"
            self.line(self.parent,name,q.price,i,lambda q=q:self.detail(q,analysis_page=offset))
        self.pager(len(rows),offset,4,self.show_analogs)
        if advice:
            note(t("Цена ↓ ниже / ↑ выше ", "Ask ↓ below / ↑ above ") +
                 f"{band.low:g}–{band.high:g} {unit_name}" +
                 t("  ·  Выбросы ", "  ·  Outliers ") + str(band.excluded))
        else:
            note(t("Учитываются загруженные объявления. Сходство не гарантирует продажу.",
                   "Based on loaded asking prices. Similarity does not guarantee a sale."))

    def change_chart(self,days,unit,metric):
        self.chart=(days,unit,metric)
        self.home()

    def history(self,days=7,unit=None,metric="median"):

        t=self.t
        bar=self.row()

        self.label(bar,t("История цен","Price history"),theme.ACCENT,True,side="left",padx=8)
        for n,title in [(30,t("30 д","30d")),(7,t("7 д","7d")),(1,t("24 ч","24h"))]:
            self.button(bar,title,lambda n=n:self.change_chart(n,unit,metric),days==n,side="right")
        now = int(time.time())
        groups = market_history.timeline(self.history_key, now=now)
        if not groups:
            self.label(self.row(),t("Нет сохранённых цен за 30 дней","No saved prices in 30 days"),padx=6)
            return
        if unit not in groups:
            unit=max(groups,key=lambda u:groups[u][-1].stamp)
        bar=self.row()
        labels={"div":t("Бож.","div"),"chaos":t("Хаос","chaos"),"ex":t("Возв.","ex")}
        for u in groups:
            self.button(bar,labels.get(u,u),lambda u=u:self.change_chart(days,u,metric),u==unit)
        controls=self.row()
        for field,title in [("minimum",t("Минимум","Minimum")),("median",t("Медиана","Median")),("average",t("Средняя","Average"))]:
            self.button(controls,title,lambda f=field:self.change_chart(days,unit,f),metric==field)
        def price(point):
            return getattr(point,metric)
        points = [p for p in groups[unit] if p.stamp >= now - days * market_history.DAY and price(p) is not None]
        if not points:
            self.label(bar,t("Нет данных за период","No samples in this period"),side="right",padx=6)
            return
        if len(points)>1:
            change=(price(points[-1])/price(points[0])-1)*100
            self.label(bar,f"{change:+.1f}%  "+t("от первой точки","since first sample"),theme.ACCENT,True,side="right",padx=8)
        else:
            self.label(bar,t("Первая точка","First sample"),theme.SOFT,side="right",padx=8)
        px=lambda v:round(v*self.scale)
        c=tk.Canvas(self.parent,width=self.width,height=px(160),bg=theme.PANEL,highlightthickness=0)
        c.pack(fill="x")
        values=[price(p) for p in points]
        low,high=min(values),max(values)
        left,right=px(76),self.width-px(16)
        def y(v):
            return px(72 if low==high else 124-104*(v-low)/(high-low))
        for value in sorted({low,(low+high)/2,high}):
            c.create_line(left,y(value),right,y(value),fill=theme.LINE)
            c.create_text(left-px(6),y(value),text=f"{value:.5g}",anchor="e",fill=theme.SOFT)
        span=days*86400
        for frac,anchor in [(0,"w"),(.5,"center"),(1,"e")]:
            stamp=now-(1-frac)*span
            c.create_text(left+(right-left)*frac,px(144),anchor=anchor,fill=theme.SOFT,
                          text=time.strftime("%H:%M" if days==1 else "%d.%m",time.localtime(stamp)))
        coords = [(right - (now - p.stamp) / span * (right - left), y(price(p)))
                  for p in points]
        for i in range(1, len(coords)):
            gap = points[i].stamp // 900 - points[i-1].stamp // 900 > 1
            c.create_line(*coords[i-1], *coords[i], fill=theme.SOFT if gap else theme.ACCENT,
                          width=px(2), dash=(3, 5) if gap else ())
        for x,h in coords:
            c.create_oval(x-3,h-3,x+3,h+3,fill=theme.ACCENT,outline="")
        info = self.label(self.row(), "", theme.INK, True, padx=6)
        delta = self.label(self.row(), "", theme.SOFT, True, padx=6)
        quality = self.label(self.row(), "", theme.SOFT, padx=6)
        for label in (info, delta, quality):
            label.config(wraplength=self.width - px(16))

        def date(point):
            return time.strftime("%d.%m %H:%M", time.localtime(point.stamp))

        def show(i):
            point = points[i]
            x,h=coords[i]
            c.delete("cursor")
            c.create_oval(x-5,h-5,x+5,h+5,outline=theme.INK,width=2,tags="cursor")
            info.config(text=f"{date(point)}   ·   {price(point):g} {labels.get(unit, unit)}   ·   " +
                        t("Учтено", "Sample size") + f" {point.count}")
            if i == 0:
                delta.config(text=t("Первая точка периода", "First sample in period"), fg=theme.SOFT)
                quality.config(text="")
                return
            previous = points[i-1]
            change = (price(point)/price(previous)-1)*100
            if change == 0:
                movement, color = t("Без изменений", "Unchanged"), theme.SOFT
            else:
                arrow, color = ("↑", theme.MINT) if change > 0 else ("↓", theme.VIOLET)
                percent = "<0.1" if abs(change) < .1 else f"{abs(change):.1f}"
                movement = f"{arrow} {percent}%"
            delta.config(text=t("Было", "Previous") + f" {date(previous)}   ·   " +
                         f"{price(previous):g} {labels.get(unit, unit)}   ·   {movement}", fg=color)
            level = point.reliability(previous)
            levels = t(("низкая", "средняя", "высокая"), ("low", "medium", "high"))
            confidence = levels[level] if level is not None else t("нет данных", "unknown")
            caption = t("Надёжность сравнения", "Comparison confidence") + " · " + confidence
            if point.partial or previous.partial:
                caption += t(" · часть рынка", " · partial sample")
            quality.config(text=caption)

        last = len(points) - 1
        xs = [x for x, _ in coords]
        selected = last

        def hover(event):
            nonlocal selected
            i = min(last, bisect_left(xs, event.x)) if event else last
            if event and i and event.x - xs[i-1] < xs[i] - event.x:
                i -= 1
            if i != selected:
                show(i)
                selected = i

        show(last)
        c.bind("<Motion>", hover)
        c.bind("<Leave>", lambda e: hover(None))
        self.label(self.row(), t("Первая страница · пунктир — пропуски",
                                 "First page · dashed lines mark gaps"), theme.SOFT, padx=6)

    def countdown(self,label):
        if not self.alive() or not label.winfo_exists():return
        left=math.ceil(self.retry_at-time.monotonic())
        if left<=0:
            label.config(text=self.t("Можно повторить поиск","Search available again"))
            self.notice=""
            return
        label.config(text=self.t("Лимит рынка · повторите через ","Trade limit · retry in ")+f"{left//60}:{left%60:02}")
        label.after(1000,lambda:self.countdown(label))

    def choose_profile(self,key):
        if self.pending:return
        self.collapsed=False
        self.profile=key
        self.baseline=None
        self.simulated.clear()
        self.exact=trade.exact_base(self.item,key)
        self.selected,percent,self.overrides=trade.profile(self.item,key)
        if key=="quick" and self.smart:
            self.selected=affix_prices.recommend(self.item,self.evidence)
        self.percent.set(percent)
        self.invalidate()
        if self.auto:self.start()
        else:self.home()

    def open_site(self):
        import webbrowser
        minimums,maximums={},{}
        for m in self.mods:
            if m.key not in self.selected:continue
            lo,hi=self.bounds(m)
            if lo is not None:minimums[m.key]=lo
            if hi is not None:maximums[m.key]=hi
        try:
            url=trade.search_url(self.league,self.item,minimums,self.exact,maximums=maximums,**self.options)
        except ValueError:
            self.notice=self.t("Проверьте фильтры","Check filters")
            self.home()
            return
        webbrowser.open(url)

    def browse(self,offset):
        self.page=offset
        self.home()

    def detail(self,q,offset=0,analysis_page=None):
        from guest_trade import age,activity
        self.clear()
        t=self.t
        bar=self.row()
        if analysis_page is None:
            self.button(bar,t("‹ Лоты","‹ Listings"),self.home)
        else:
            self.button(bar,t("‹ Анализ","‹ Analysis"),self.home)
        self.label(bar,self.app.item_title(q.base)[:32],theme.ACCENT,True,side="left",padx=8)
        status={"online":t("В сети","Online"),"offline":t("Не в сети","Offline"),
                "afk":t("Отошёл","AFK"),"unknown":"—"}[q.status]
        self.line(self.parent,f"{status}  ·  {age(q.indexed,self.ru)}  ·  iLvl {q.level or '—'}",q.price,0)
        warning=next((self.warnings[i] for i,row in enumerate(self.batch) if row is q and i in self.warnings),None)
        if warning:
            discount,mid,unit,count=warning
            self.label(self.row(),t("⚠ Ниже на ","⚠ Lower by ")+f"{discount}%"+t(" · медиана "," · median ")+
                self.app.local(f"{mid:.4g} {unit}")+t(" · других продавцов "," · other sellers ")+str(count),theme.VIOLET,padx=5)
        own={m.key:m.value for m in self.mods if m.key}
        parsed=trade.from_page(self.item,[q.row()],False)
        other=trade.filters_for(parsed[0][0]) if parsed else []
        theirs={m.key:m.value for m in other if m.key}
        rows=[]
        keys=self.selected if analysis_page is None else {m.key for m in rare_advisor.drivers(self.item)}
        if analysis_page is not None and "prop.dps" in keys:
            keys.update(("prop.pdps", "prop.edps"))
        for m in self.mods:
            if m.key in keys:
                v=theirs.get(m.key)
                diff=f"{v:g} ({v-m.value:+g})" if v is not None else "—"
                rows.append((m.line,diff,theme.MINT if v is not None and v>=m.value else theme.SOFT))
        for line,key,tier in q.rolls:
            name=trade.translated_stat(line,key) if self.ru else line
            if tier:
                tier=re.sub(r"[PSGT]?(\d+)",r"T\1",tier)
            rows.append((name,tier,theme.ACCENT if key in own else theme.SOFT))
        for line in q.properties:
            rows.append((line,"",theme.SOFT))
        if q.tiers and not any(r[2] for r in q.rolls):
            rows.extend((name,tier,theme.SOFT) for name,tier in q.tiers)
        self.label(self.row(),t("Ваши свойства → лот (разница)   ·   ниже свойства лота",
                                "Your stats → listing (difference)   ·   listing stats below"),theme.SOFT,side="left")
        for i,(line,value,color) in enumerate(rows[offset:offset+9]):
            bar=self.row(theme.PANEL if i%2==0 else theme.SIDE)
            self.label(bar,value,color,True,side="right",padx=6)
            self.label(bar,line,theme.INK,side="left",padx=5).config(wraplength=int(self.width*.73),justify="left")
        self.pager(len(rows),offset,9,lambda i:self.detail(q,i,analysis_page))
    def invalidate(self):
        self.comparing=None
        self.diff=None
        self.retry_at=0
        self.batch=()
        self.history_key=None
        self.page=0
        self.cached=False
        self.zero_matches=False
        self.notice=self.t("Параметры изменены","Filters changed")

    def bounds(self,m):
        if m.key in self.overrides:return self.overrides[m.key]
        value=self.simulated.get(m.key,m.value)
        pct=self.percent.get()
        if self.profile=="quick" and trade.category(self.item)=="armour.boots" and pct==90:
            if m.key=="explicit.stat_2250533757":return value,None
            if m.key in ("prop.ev","prop.es","prop.ar"):return math.floor(value*.95),None
        minimum=value*pct/100
        return (math.floor(minimum) if value>=10 and value==int(value) else round(minimum,2)),None

    def relax_stats(self):
        if self.pending:return
        self.selected.clear()
        self.simulated.clear()
        self.overrides.clear()
        self.baseline=None
        self.profile=None
        self.invalidate()
        self.start()

    def set_option(self,key,value):
        if self.pending:return
        if value is None:self.options.pop(key,None)
        else:self.options[key]=value
        self.invalidate()
        self.home()

    def item_controls(self):
        t=self.t
        def switch(attr):
            if self.pending:return
            setattr(self,attr,not getattr(self,attr))
            if attr=="exact":
                self.profile=None
                self.invalidate()
            self.home()
        item=self.item
        category=trade.category(item)
        bar=self.row(theme.PANEL)
        base=self.app.item_title(trade.market_base(item) or item.base_type)
        title=(t("База","Base")+" · "+base if self.exact else
               t("Категория","Category")+" · "+(item.item_class or base))
        if category and trade.market_base(item) and item.rarity in ("Rare","Normal","Magic"):
            self.button(bar,title[:34],lambda:switch("exact")).config(pady=2)
        else:
            self.label(bar,title[:34],theme.INK,True,side="left",padx=6)
        if item.rarity not in ("Gem","Unique"):
            state=self.options.get("corrupted")
            caption={None:t("Оскв. · любое","Corruption · any"),False:t("Не осквернён","Not corrupted"),True:t("Осквернён","Corrupted")}[state]
            self.button(bar,caption,lambda:self.set_option("corrupted",{None:False,False:True,True:None}[state]),side="right").config(pady=2)
        if item.rarity!="Gem":
            bar=self.row()
            for key,caption,value in [("ilvl","iLvl",item.item_level),("quality",t("Кач.","Quality"),item.quality),("runes",t("Гнёзда","Sockets"),trade.sockets(item))]:
                if not value:continue
                active=key in self.options
                self.button(bar,caption+(" ≥ " if active else " · ")+str(self.options.get(key,value)),
                            lambda k=key,v=value:self.set_option(k,None if k in self.options else v),active).config(pady=1)
            n=sum(bool(m.key) for m in self.mods)
            self.label(bar,f"{len(self.selected)} / {n} "+t("свойств","stats"),theme.SOFT,side="right",padx=6)
        if not self.mods:return
        bar=self.row()
        hidden=sum(not m.key for m in self.mods)
        self.button(bar,t("Развернуть","Expand") if self.collapsed else t("Свернуть","Collapse"),lambda:switch("collapsed")).config(pady=1)
        if hidden:
            self.button(bar,t("Скрытые","Hidden")+f" · {hidden}",lambda:switch("hidden_mods"),self.hidden_mods).config(pady=1)
        self.button(bar,t("Типы модов","Mod tags"),lambda:switch("show_tags"),self.show_tags,side="right").config(pady=1)
        if self.pending:
            for w in bar.winfo_children():w.config(state="disabled")

    def inline_stats(self):
        t=self.t
        def changed():
            self.profile=None
            self.invalidate()
            self.home()
        def toggle(key):
            if self.pending:return
            if self.overrides.get(key)==(None,None):
                self.overrides.pop(key)
            self.selected.symmetric_difference_update({key})
            changed()
        def preset(v):
            self.percent.set(v)
            self.overrides.clear()
            changed()
        bar=self.row()
        def select_all():
            if self.pending:return
            if self.selected:self.selected.clear()
            else:self.selected.update(m.key for m in self.mods if m.key)
            self.overrides={k:v for k,v in self.overrides.items() if v!=(None,None)}
            changed()
        self.button(bar,t("Снять все","Clear all") if self.selected else t("Выбрать все","Select all"),select_all).config(pady=2)
        for pct in (80,90,100):
            self.button(bar,str(pct)+"%",lambda p=pct:preset(p),self.percent.get()==pct and not self.overrides).config(padx=5,pady=2)
        self.button(bar,t("Сброс","Reset"),self.reset,side="right").config(padx=6,pady=2)

        if self.pending:
            for w in bar.winfo_children():
                if isinstance(w,tk.Button):w.config(state="disabled")
        def set_value(m,i,v):
            if self.pending:return
            low,high=self.bounds(m)
            low,high=(low,v) if i else (v,high)
            self.overrides[m.key]=(low,high)
            if low is None and high is None:
                self.selected.discard(m.key)
            else:
                self.selected.add(m.key)
            changed()
        for m in sorted(self.mods,key=lambda m:(m.key not in self.selected,not m.key.startswith("prop."))):
            if not m.key and not self.hidden_mods:continue
            active=m.key in self.selected
            bar=self.row(theme.SELECT if active else theme.PANEL)
            if not m.key:
                self.label(bar,"—  "+m.line[:55],theme.SOFT,side="left",padx=5)
                continue
            for i in (1,0):
                value=self.bounds(m)[i]
                title=("≤ " if i else "≥ ")+(f"{value:g}" if value is not None else "—")
                def edit(m=m,i=i):
                    cur=self.bounds(m)[i]
                    self.number(m.line,m.value if cur is None else cur,
                                lambda v:set_value(m,i,v),self.home)
                btn=self.button(bar,title,edit,side="right")
                btn.config(width=7,padx=3,pady=2,state="disabled" if self.pending else "normal")
                btn.bind("<Button-3>",lambda e,m=m,i=i:set_value(m,i,None))
                def adjust(e,m=m,i=i):
                    cur=self.bounds(m)[i]
                    if e.delta:
                        set_value(m,i,max(0,round((m.value if cur is None else cur)+(1 if e.delta>0 else -1),2)))
                    return "break"
                btn.bind("<MouseWheel>",adjust)
            if self.show_tags:
                kind=m.key.partition(".")[0]
                tags={"implicit":"собств.","explicit":"явн.","prop":"база","rune":"руна","pseudo":"сумма","fractured":"раскол","enchant":"чары","crafted":"крафт"}
                tag=tags.get(kind,kind) if self.ru else kind
                self.label(bar,tag,theme.SOFT,side="right",padx=2).config(font=("Segoe UI",self.size-3))
            if m.tier or m.affix:
                prefix={"P":t("Пр ","P "),"S":t("Суф ","S ")}.get(m.affix,"")
                tier=self.label(bar,prefix+m.tier,theme.MINT,True,side="left",padx=4)
                tier.config(bg=theme.FIELD,padx=4,pady=2,cursor="arrow" if self.pending else "hand2")
                tier.bind("<Button-1>",lambda e,k=m.key:toggle(k))
            caption=trade.translated_stat(m.line,m.key) if self.ru and "(" not in m.line else m.line
            if self.ru and m.key.startswith("prop."):
                for code,label in trade.PROPERTIES.values():
                    if m.key=="prop."+code:
                        caption=f"{label}   {m.value:g}"
                        break
            if self.ru and m.key.startswith("pseudo."):
                caption=caption.replace("Elemental resistance","Сопротивление стихиям").replace("Resistance","Все сопротивления").replace("Attributes","Характеристики")
            title=("☑  " if active else "☐  ")+("MAX " if m.maximum else "")+caption
            if m.key in self.simulated:
                title+=f" → {self.simulated[m.key]:g}"
            w=self.label(bar,title,theme.MINT if m.maximum else theme.VIOLET if m.tier=="T1" else theme.ACCENT if active else theme.INK,side="left",padx=5)
            w.pack_configure(fill="both",expand=True)
            w.config(wraplength=max(115,self.width-round((285 if m.tier else 245)*self.scale)),justify="left",cursor="arrow" if self.pending else "hand2")
            w.bind("<Button-1>",lambda e=None,k=m.key:toggle(k))
            def simulate(event,m=m):
                if self.pending:return
                def save(v):
                    if v is None:self.simulated.pop(m.key,None)
                    else:
                        self.simulated[m.key]=v
                        self.selected.add(m.key)
                    self.overrides.pop(m.key,None)
                    changed()
                self.number(m.line,self.simulated.get(m.key,m.value),save,self.home)
            w.bind("<Button-3>",simulate)
            limits=roll_range(m.line) if self.item.rarity=="Unique" else None
            if limits:
                lo,hi=limits
                rail=tk.Scale(self.row(),from_=lo,to=hi,resolution=1 if lo.is_integer() and hi.is_integer() and float(m.value).is_integer() else .01,
                    orient="horizontal",bg=theme.PANEL,fg=theme.INK,troughcolor=theme.FIELD,
                    highlightthickness=0,bd=0,width=6,sliderlength=12,showvalue=False)
                current=self.bounds(m)[0]
                rail.set(m.value if current is None else current)
                rail.pack(fill="x",padx=8)
                rail.bind("<ButtonRelease-1>",lambda e,m=m,r=rail:set_value(m,0,r.get()))
                if self.pending:rail.config(state="disabled")

    def comparison(self):
        # A model is comparable only with the same base, currency, settings and selected rolls.
        if not self.batch:return None
        currencies={q.price.split()[1] for q in self.batch}
        if len(currencies)!=1:return None
        band=price_bands(self.batch,{})[0][0]
        if not band.confidence:return None
        return (self.exact,self.options.copy(),frozenset(self.selected),self.percent.get(),
                next(iter(currencies)),self.overrides.copy(),band.middle)

    def model_delta(self):
        if not self.simulated or not self.baseline:return ""
        current=self.comparison()
        if not current or current[:-2]!=self.baseline[:-2] or current[-2]!=self.baseline[-2]:return ""
        if self.simulated.keys() & self.overrides.keys():return ""
        delta=100*(current[-1]/self.baseline[-1]-1)
        return self.t("   ·   Медиана ","   ·   Median ")+f"{delta:+.1f}%"

    def model(self):

        t=self.t
        bar=self.row()

        self.button(bar,t("Найти цены","Find prices"),self.start,True,side="right").config(padx=6)
        self.label(self.row(),t("Модель · задайте значения для поиска аналогов",
                                "Model · change values for a hypothetical search"),theme.ACCENT,True,side="left")
        self.label(self.row(),t("Порог применяется к модели. Очистите поле для отмены.",
                                "Threshold applies to model values. Clear a value to undo."),theme.SOFT,side="left")
        mods=[m for m in self.mods if m.key]
        def save(key,value):
            if value is None:
                self.simulated.pop(key,None)
            else:
                self.simulated[key]=value
                self.selected.add(key)
            self.overrides.pop(key,None)
            self.invalidate()
            self.home()
        for mod in mods:

            row=self.row(theme.PANEL)
            if mod.key in self.selected and self.batch and not self.simulated and len(self.batch)<=10 and not self.mini:
                self.button(row,t("Без","Omit"),lambda m=mod:self.without(m),side="right")
            self.button(row,f"{self.simulated.get(mod.key,mod.value):g}",
                        lambda m=mod:self.number(m.line,self.simulated.get(m.key,m.value),
                        lambda v:save(m.key,v),self.home),mod.key in self.simulated,side="right").config(width=8)
            self.label(row,mod.line,side="left",padx=5).config(wraplength=int(self.width*.7),justify="left")

    def reset(self):
        self.collapsed=False
        self.profile="quick"
        self.baseline=None
        self.simulated.clear()
        self.selected=set(self.defaults)
        self.overrides.clear()
        self.percent.set(90)
        self.options=self.default_options()
        self.exact=trade.exact_base(self.item)
        self.invalidate()
        self.home()

    def number(self,title,initial,save,back,integer=False):
        self.clear()
        t=self.t
        self.button(self.row(),t("‹ Отмена","‹ Cancel"),back)
        self.label(self.row(),title,theme.SOFT,side="left").config(wraplength=self.width-10)
        value=tk.StringVar(self.parent,"" if initial is None else f"{initial:g}")
        self.label(self.row(theme.PANEL),"",theme.ACCENT,True,side="left",padx=12,pady=6).config(
            textvariable=value,font=("Segoe UI",18,"bold"))
        fresh=True
        def enter(key):
            nonlocal fresh
            old=value.get()
            if key=="⌫":
                text=old[:-1]
            elif key=="×":
                text=""
            else:
                text=("" if fresh else old)+key
            if len(text)<=9 and text.count(".")<=1 and not (integer and "." in text):
                value.set(text)
                fresh=False
        for keys in ("789","456","123","×0⌫"):
            bar=self.row()
            for key in keys:
                self.button(bar,key,lambda k=key:enter(k),expand=True,fill="x")
        bar=self.row()
        if not integer:
            self.button(bar,",",lambda:enter("."))
        def accept():
            raw=value.get()
            if raw==".":
                return
            save((int(raw) if integer else float(raw)) if raw else None)
        self.button(bar,t("Без границы","Clear"),lambda:save(None))
        self.button(bar,t("Готово","Apply"),accept,True,side="right")

    def filter_menu(self):
        # Advanced filters are opt-in. Changing one returns to the quote.
        self.clear(scroll=True)
        self.button(self.row(),self.t("‹ Рынок","‹ Market"),self.home)
        self.settings()

    def settings(self):

        t=self.t
        bar=self.row()
        self.label(bar,t("Условия поиска","Search options"),theme.ACCENT,True,side="left",padx=5)
        self.button(bar,t("Найти цены","Find prices"),self.start,True,side="right").config(padx=6)
        change=self.set_option
        def choose(title,key,choices):
            bar=self.row()
            self.label(bar,title,theme.SOFT,side="left",padx=5)
            for value,caption in reversed(choices):
                self.button(bar,caption,lambda v=value:change(key,v),self.options.get(key)==value,side="right")
        choose(t("Тип","Type"),"status",[(None,t("Выкуп","Buyout")),("available",t("Доступны","Available")),("online",t("В сети","Online")),("any",t("Все","Any"))])
        choose(t("Давность","Listed"),"indexed",[(None,"∞"),("1day",t("1 д","1d")),("3days",t("3 д","3d")),("1week",t("7 д","7d"))])
        if self.item.rarity not in ("Gem","Unique"):
            choose(t("Осквернение","Corrupted"),"corrupted",[(None,"—"),(True,t("Да","Yes")),(False,t("Нет","No"))])
        choose(t("Цена","Price"),"currency",[(None,t("Все","Any")),("exalted","Ex"),("chaos","C"),("divine","Div")])
        fields=[("price_min",t("Цена от","Price from")),("price_max",t("Цена до","Price to"))]
        if self.item.rarity!="Gem":
            fields.extend([("ilvl",t("Уровень предмета от","Minimum item level")),
                           ("quality",t("Качество от","Minimum quality")),("runes",t("Гнёзда для рун от","Minimum rune sockets"))])
        for key,title in fields:
            bar=self.row(theme.PANEL)
            self.label(bar,title,side="left",padx=6)
            self.button(bar,str(self.options.get(key,"—")),lambda k=key,l=title:self.number(
                l,self.options.get(k),lambda v:change(k,v),self.home,k not in ("price_min","price_max")),side="right").config(width=9)

    def start(self,more=False):
        if self.pending or not self.alive():
            return
        if not more:
            self.analog_page=0
            self.scroll_y=0
            if self.viewport is not None:self.viewport.yview_moveto(0)
        t=self.t
        minimums,maximums={},{}
        for m in self.mods:
            if m.key in self.selected:
                lo,hi=self.bounds(m)
                if lo is not None:
                    minimums[m.key]=lo
                if hi is not None:
                    maximums[m.key]=hi
                if lo is not None and hi is not None and hi<lo:
                    self.notice=t("Минимум выше максимума","Minimum exceeds maximum")
                    self.home()
                    return
        self.diff=None
        options=dict(self.options)
        if maximums:
            options["maximums"]=maximums
        if more:
            options["more"]=True
        else:
            try:
                query=trade.search_query(self.item,minimums,self.exact,**options)
                self.history_key=market_history.series(self.league,query)
            except ValueError:
                self.history_key=None
        key=self.history_key
        league,item=self.league,self.item
        self.pending=True
        self.notice=t("Поиск предложений…","Searching listings…")
        self.home()
        queue=SimpleQueue()
        def run():
            try:
                result=market.find(league,item,minimums,self.exact,**options)
                batch,cached=result
                if key and batch and not cached:
                    try:
                        if not more:
                            groups = {}
                            for q in batch:
                                groups.setdefault(q.price.split()[1], []).append(q)
                            bands = [(unit, price_bands(rows, {})[0][0]) for unit, rows in groups.items()]
                            partial = getattr(batch, "total", 0) > len(batch) or bool(getattr(batch, "remaining", 0))
                            market_history.record(key, bands, partial=partial)
                        affix_prices.record(league,item,batch)
                    except Exception:
                        import logging
                        logging.warning("Could not save market history")
                queue.put(result)
            except Unavailable as e:
                queue.put(e)
            except Exception:
                queue.put(Unavailable("offline"))
        def poll():
            if not self.alive():
                return
            if queue.empty():
                self.app.root.after(70,poll)
                return
            self.pending=False
            self.finish(queue.get(),more)
        threading.Thread(target=run,daemon=True).start()
        self.app.root.after(70,poll)

    def finish(self,result,more=False):
        self.retry_at=0
        self.zero_matches=False
        if isinstance(result,Unavailable):
            if result.reason=="limit":self.retry_at=time.monotonic()+result.delay
            self.notice=message(result,self.t)
            if self.batch:self.cached=True
        else:
            old=len(self.batch)
            self.batch,self.cached=result
            if self.smart and self.batch:
                self.observations=affix_prices.history(self.league,self.item)
                self.evidence=affix_prices.effects(self.item,self.observations)
                if self.comparing:self.evidence.sort(key=lambda e:e.mod.key!=self.comparing)
            self.page=old//self.per_page*self.per_page if more and len(self.batch)>old else 0
            if not self.simulated:
                self.baseline=self.comparison()
            self.zero_matches=not self.batch and not getattr(self.batch,"total",0)
            self.notice="" if self.batch else (
                self.t("Нет лотов · ослабьте фильтры","No listings · relax filters") if self.zero_matches else
                self.t("Нет цен в первой выборке · загрузите ещё","No priced results on this page · load more"))
        self.home()
