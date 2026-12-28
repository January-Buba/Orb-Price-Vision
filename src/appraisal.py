"""User-driven trade search. Keep copied offers only for the current item."""
import tkinter as tk
from tkinter import ttk,messagebox
import webbrowser
import threading
from queue import SimpleQueue
import theme
import trade_search as trade
from dashboard import label,button,field,row
from price_sources import format_price


def check(parent,text,var,command):
    w=tk.Checkbutton(parent,text=text,variable=var,command=command,font=("Segoe UI",10),
                     bg=parent["bg"],fg=theme.INK,activeforeground=theme.ACCENT,
                     activebackground=parent["bg"],selectcolor=theme.FIELD,anchor="w")
    w.pack(side="left",fill="x",expand=True)
    return w


class Appraisal:
    def __init__(self,app,item=None):
        self.app=app
        self.t=app.tr
        self.item=item
        self.offers=[]
        self.selected={}
        self.loading=False
        self.exact=tk.BooleanVar(value=bool(item and trade.base(item)))
        if item:
            suggested=trade.suggested(item)
            for mod in trade.filters_for(item):
                if mod.key:
                    self.selected[mod.key]=(tk.BooleanVar(value=mod.key in suggested),
                                            tk.StringVar(value=f"{mod.value:g}"),mod.value)

    def paste(self,own):
        try:
            item,price=trade.offer(self.app.root.clipboard_get())
        except (ValueError,tk.TclError):
            messagebox.showwarning(self.t("Оценка","Appraisal"),self.t(
                "Скопируйте камень или опознанный предмет снаряжения целиком, включая класс и редкость.",
                "Copy a gem or identified equipment including its class and rarity."),parent=self.app.win)
            return
        if own:
            self.app.open_appraisal(item)
            return
        self.add(item,price)

    def add(self,item,price):
        self.candidate=item
        self.price.set(price)
        self.refresh()

    def save(self):
        if not self.candidate:
            return
        price=self.price.get().strip()
        try:
            if ";" in price:
                raise ValueError()
            trade.estimate([price],self.rates(),self.app.units())
        except ValueError:
            self.summary.config(text=self.t("Проверьте курс и цену, например 2 div","Check rates and price, e.g. 2 div"))
            return
        self.offers=[(i,p) for i,p in self.offers if i.raw!=self.candidate.raw]
        self.offers.append((self.candidate,price))
        self.refresh()

    def rates(self):
        snapshot=self.app.ninja._cache
        return snapshot.rates if snapshot else {}

    def minimums(self):
        return trade.limits({k:v.get() for k,(active,v,_) in self.selected.items() if active.get()})

    def preset(self,ratio):
        for active,value,initial in self.selected.values():
            if active.get():
                value.set(f"{round(initial*ratio,2):g}")
        self.refresh()

    def search(self):
        try:
            url=trade.search_url(self.app.cfg["league"],self.item,self.minimums(),self.exact.get())
        except ValueError:
            self.summary.config(text=self.t("Проверьте базу и минимумы","Check base and minimums"))
            return
        webbrowser.open(url)

    def market(self):
        if self.loading:
            return
        exact=self.exact.get()
        import guest_trade
        league=self.app.cfg["league"]
        try:
            minimums=self.minimums()
            trade.search_query(self.item,minimums,exact)
        except ValueError:
            self.summary.config(text=self.t("Проверьте фильтры","Check filters"))
            return
        self.loading=True
        self.market_button.config(state="disabled")
        self.summary.config(text=self.t("Поиск объявлений…","Searching listings…"))
        queue=SimpleQueue()
        def run():
            try:
                quotes,_=guest_trade.market.find(league,self.item,minimums,exact)
                queue.put([q.row() for q in quotes])
            except guest_trade.Unavailable as error:
                queue.put(error)
            except Exception:
                queue.put(None)
        def done():
            if self.app.appraisal is not self:
                return
            if queue.empty():
                self.app.root.after(150,done)
                return
            self.loading=False
            rows=queue.get()
            fresh=trade.from_page(self.item,rows,exact)
            if isinstance(rows,list):
                # Page-local seller numbers are meaningful only within one import.
                self.offers=([(i,p) for i,p in self.offers if not i.from_listing]+fresh)[-100:]
                self.candidate=None
                self.price.set("")
            if fresh:
                self.candidate,first_price=fresh[0]
                self.price.set(first_price)
            if self.app.page==7:
                self.refresh()
                if isinstance(rows,guest_trade.Unavailable):
                    self.summary.config(text=guest_trade.message(rows,self.t))
                elif not fresh:
                    self.summary.config(text=self.t("Нет подходящих цен. Проверьте фильтры.",
                                                   "No matching prices. Check the filters."))
        threading.Thread(target=run,daemon=True).start()
        self.app.root.after(150,done)

    def refresh(self,*_):
        if not self.item:
            return
        t=self.t
        try:
            limits=self.minimums()
        except ValueError:
            self.summary.config(text=t("Введите неотрицательные минимумы","Use non-negative minimums"))
            self.search_button.config(state="disabled")
            self.market_button.config(state="disabled")
            return
        self.search_button.config(state="normal" if trade.base(self.item) or trade.category(self.item) else "disabled")
        self.market_button.config(state="disabled" if self.loading else self.search_button["state"])
        other={m.key:m.value for m in trade.filters_for(self.candidate) if m.key} if self.candidate else {}
        for key,w in self.deltas.items():
            value=other.get(key)
            diff=value-self.selected[key][2] if value is not None else None
            w.config(text="—" if diff is None else f"{value:g} ({diff:+g})",
                     fg=theme.SOFT if diff is None else theme.MINT if diff>=0 else theme.ACCENT)
        def eligible(item):
            return trade.matches(self.item,item,limits,self.exact.get())
        self.candidate_name.config(text=(self.app.item_title(self.candidate.display_name)+
            (t("  •  подходит","  •  match") if eligible(self.candidate) else t("  •  вне фильтра","  •  excluded")))
            if self.candidate else t("Скопируйте аналог с сайта торговли","Copy an item from trade"))
        self.tree.delete(*self.tree.get_children())
        included=[]
        def order(pair):
            _,(item,price)=pair
            try:
                value=trade.estimate([price],self.rates(),self.app.units())[0]
            except ValueError:
                value=float("inf")
            return not eligible(item),value
        for i,(item,price) in sorted(enumerate(self.offers),key=order):
            ok=eligible(item)
            if ok:
                included.append((item,price))
            self.tree.insert("","end",iid=str(i),values=("✓" if ok else "—",self.app.item_title(item.display_name),price))
        summary=t("Подходят","Matched")+f"  {len(included)} / {len(self.offers)}"
        band=trade.market_range(included,self.rates(),self.app.units())
        if band:
            fmt=lambda v:self.app.local(format_price(v,self.rates()))
            summary+=t("    Медиана ","    Median ")+fmt(band.middle)
            if band.actionable:
                summary+=t("    Быстро ","    Quick ")+fmt(band.quick)+t("    Выше рынка ","    Higher ask ")+fmt(band.patient)
            elif band.used>1:
                summary+="    "+fmt(band.low)+" – "+fmt(band.high)
            level=[t("очень низкая","very low"),t("низкая","low"),t("средняя","medium")][band.confidence]
            summary+=t("    Учтено ","    Used ")+str(band.used)+t("   •   Уверенность ","   •   Confidence ")+level
        elif included:
            summary+=t("   Нет курса","   No rate")
        self.summary.config(text=summary)

    def render(self):
        app,t=self.app,self.t
        m=app.main
        bar=row(m,pady=(0,12))
        button(bar,t("Мой предмет из буфера","My item from clipboard"),lambda:self.paste(True),True)
        if not self.item:
            label(m,t("Сравнение с рынком","Compare with the market"),16,theme.ACCENT,True,pady=12)
            for s in (t("1. Наведите мышь на камень или предмет снаряжения и нажмите Ctrl+C.","1. Hover over a gem or gear and press Ctrl+C."),
                      t("2. Загрузите предмет из буфера и выберите нужные свойства.","2. Load the item and choose its modifiers."),
                      t("3. Нажмите «Оценить на рынке» для поиска без входа.","3. Select Check market to search without signing in.")):
                label(m,s,11,theme.INK,pady=5)
            return
        item=self.item
        label(bar,app.item_title(item.display_name),12,theme.ACCENT,True,side="left",padx=8)
        controls=row(m,pady=(0,10))
        self.market_button=button(controls,t("Оценить на рынке","Check market"),self.market,True)
        self.search_button=button(controls,t("Сайт ↗","Site ↗"),self.search)
        for pct in (() if item.rarity=="Gem" else (100,90,80)):
            button(controls,f"{pct}%",lambda p=pct:self.preset(p/100))
        same=check(controls,t("Та же база","Same base"),self.exact,self.refresh)
        if item.rarity in ("Unique","Gem") or not trade.category(item) or not trade.base(item):
            same.config(state="disabled")
        if item.rarity in ("Unique","Gem"):
            tags=[t("Осквернено","Corrupted") if item.corrupted else t("Без осквернения","Uncorrupted")]
            if item.rarity=="Gem":
                if item.quality:
                    tags.append(t("Качество","Quality")+f" ≥ {item.quality}%")
                if trade.sockets(item):
                    tags.append(t("Гнёзда","Sockets")+f" ≥ {trade.sockets(item)}")
            label(m,"    •    ".join(tags),10,theme.MINT,pady=4)
        mods=trade.filters_for(item)
        unknown=sum(not mod.key for mod in mods)
        if not trade.base(item) and not trade.category(item):
            label(m,t("Не удалось определить базу или категорию","Unknown base and category"),10,theme.ACCENT)
        if item.rarity!="Gem":
            head=row(m,theme.FIELD)
            label(head,t("СВОЙСТВО  /  без флажка — вне поиска","MODIFIER  /  unchecked rows excluded"),9,theme.ACCENT,True,side="left",padx=10,pady=6)
            label(head,t("МИН.             АНАЛОГ (Δ)","MIN.               OFFER (Δ)"),9,theme.ACCENT,True,side="right",padx=20)
        bottom=row(m,side="bottom",pady=(10,0))
        self.summary=label(bottom,"",11,theme.MINT,True,pady=4)
        self.candidate=getattr(self,"candidate",None)
        self.candidate_name=label(bottom,"",10,theme.SOFT)
        actions=row(bottom,pady=(4,6))
        button(actions,t("Аналог из буфера","Paste listing"),lambda:self.paste(False))
        label(actions,t("Цена","Price"),side="left",padx=6)
        self.price=getattr(self,"price",None) or tk.StringVar()
        field(actions,self.price,12,padx=6)
        button(actions,t("Учесть цену","Save price"),self.save,True)
        button(actions,t("Удалить","Remove"),self.remove)
        self.tree=ttk.Treeview(bottom,columns=("ok","name","price"),show="headings",height=3,selectmode="browse")
        for key,title,width in (("ok","✓",45),("name",t("Предложение","Listing"),305),("price",t("Цена","Price"),120)):
            self.tree.column(key,width=width,anchor="w")
            self.tree.heading(key,text=title,anchor="w")
        scrollbar=ttk.Scrollbar(bottom,command=self.tree.yview)
        scrollbar.pack(side="right",fill="y")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(fill="x")
        self.tree.bind("<<TreeviewSelect>>",self.choose)
        area=tk.Frame(m,bg=theme.PANEL)
        area.pack(fill="both",expand=True)
        canvas=tk.Canvas(area,bg=theme.PANEL,highlightthickness=0,height=80)
        scroll=ttk.Scrollbar(area,command=canvas.yview)
        scroll.pack(side="right",fill="y")
        canvas.config(yscrollcommand=scroll.set)
        canvas.pack(fill="both",expand=True)
        body=tk.Frame(canvas,bg=theme.PANEL)
        window=canvas.create_window(0,0,anchor="nw",window=body)
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(window,width=e.width))
        body.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        self.deltas={}
        if item.rarity=="Gem":
            label(body,app.item_title(item.name),16,theme.INK,True,padx=16,pady=12)
            label(body,t("Уровень камня","Gem level")+"    "+str(item.gem_level or "—"),12,theme.ACCENT,padx=16)
            label(body,t("Сравниваем камни одного уровня с тем же статусом осквернения.",
                         "Comparing gems of the same level and corruption status."),10,theme.SOFT,padx=16,pady=8)
        for i,mod in enumerate(mods):
            line=row(body,theme.PANEL if i%2 else theme.SIDE,pady=1)
            if not mod.key:
                label(line,"—   "+mod.line,10,theme.SOFT,padx=8,pady=5)
                continue
            active,value,_=self.selected[mod.key]
            self.deltas[mod.key]=label(line,"—",10,theme.MINT,side="right",padx=6)
            self.deltas[mod.key].config(width=14,anchor="center")
            box=tk.Entry(line,textvariable=value,width=8,bg=theme.FIELD,fg=theme.INK,relief="flat",
                         insertbackground=theme.ACCENT,font=("Segoe UI",11))
            box.pack(side="right",ipady=4)
            box.bind("<KeyRelease>",self.refresh)
            check(line,mod.line,active,self.refresh)
        if not mods or unknown:
            label(body,t("Строки без флажка не распознаны или не поддерживаются.",
                         "Rows without a checkbox are unknown or unsupported."),9,theme.SOFT,padx=8,pady=5)
        for line in body.winfo_children():
            for child in [line,*line.winfo_children()]:
                child.bind("<MouseWheel>",lambda e:canvas.yview_scroll(-1 if e.delta>0 else 1,"units"))
        self.refresh()

    def choose(self,event):
        if self.tree.selection():
            self.candidate,price=self.offers[int(self.tree.selection()[0])]
            self.price.set(price)
            other={m.key:m.value for m in trade.filters_for(self.candidate) if m.key}
            for key,w in self.deltas.items():
                v=other.get(key)
                w.config(text="—" if v is None else f"{v:g} ({v-self.selected[key][2]:+g})")
            self.candidate_name.config(text=self.app.item_title(self.candidate.display_name))

    def remove(self):
        if self.tree.selection():
            self.offers.pop(int(self.tree.selection()[0]))
            self.candidate=None
            self.price.set("")
            self.refresh()

