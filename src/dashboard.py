import tkinter as tk
from market_art import MarketArt
from PIL import Image,ImageTk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import os
import sys
import time
import preferences
import storage
import desktop
import lexicon
from overlay import display_hotkey, format_price, _fmt_duration
from price_sources import EXCHANGE_CATEGORIES, UNIQUE_CATEGORIES

from theme import BG, SIDE, PANEL, FIELD, ACCENT as GOLD, INK, SOFT, MINT


def row(parent, color=None, **layout):
    f = tk.Frame(parent, bg=color or parent["bg"])
    f.pack(fill="x", **layout)
    return f


def label(parent, text, size=10, color=INK, bold=False, **layout):
    widget = tk.Label(parent, text=text, fg=color, bg=parent["bg"], justify="left",
                      font=("Segoe UI",size,"bold" if bold else "normal"), anchor="w")
    widget.pack(**({"anchor":"w"} | layout))
    return widget


def button(parent, text, fn, active=False, **layout):
    bg = GOLD if active else FIELD
    b = tk.Button(parent, text=text, bg=bg, fg=BG if active else INK, activebackground="#899dff",
                  activeforeground=BG, relief="flat", borderwidth=0, cursor="hand2",
                  font=("Segoe UI",10,"bold"), padx=13, pady=7, command=fn)
    b.pack(**({"side":"left","padx":(0,7)} | layout))
    b.bind("<Enter>", lambda e:b.config(bg="#c0cbff" if active else "#33415e"))
    b.bind("<Leave>", lambda e:b.config(bg=bg))
    return b


def field(parent, var, width=20, **layout):
    w = tk.Entry(parent, textvariable=var, width=width, fg=INK, bg=FIELD, insertbackground=GOLD,
                 font=("Segoe UI",11), relief="flat", highlightthickness=1, highlightbackground="#33415e",highlightcolor=GOLD)
    w.pack(side="left",ipady=6, **layout)
    return w


class Dashboard:
    def init_ui(self):
        self.win = win = tk.Toplevel(self.root, bg=BG)
        win.title("Orb Price Vision")
        win.iconbitmap(str(self.icon))
        win.protocol("WM_DELETE_WINDOW", self.exit_app)
        scale = win.winfo_fpixels("1i")/96
        width, height = min(int(1140*scale),win.winfo_screenwidth()-40),min(int(754*scale),win.winfo_screenheight()-90)
        win.geometry(f"{width}x{height}")
        win.minsize(min(width,780),min(height,540))
        style = ttk.Style(win)
        style.theme_use("clam")
        style.configure("Treeview",background=BG,fieldbackground=BG,foreground=INK,borderwidth=0,
                        rowheight=int(36*scale),font=("Segoe UI",10))
        style.configure("Treeview.Heading",background=PANEL,foreground=GOLD,relief="flat",padding=10,font=("Segoe UI",10,"bold"))
        style.map("Treeview.Heading",background=[("active",FIELD)])
        style.map("Treeview", background=[("selected","#364578")],foreground=[("selected",INK)])
        style.configure("TCombobox",fieldbackground=FIELD,background=FIELD,foreground=INK,arrowcolor=GOLD,padding=6)
        style.map("TCombobox",fieldbackground=[("readonly",FIELD)],foreground=[("readonly",INK)])
        style.configure("Vertical.TScrollbar",background=FIELD,troughcolor=SIDE,bordercolor=SIDE,
                        lightcolor=FIELD,darkcolor=FIELD,arrowcolor=SOFT,arrowsize=12)
        style.map("Vertical.TScrollbar",background=[("active","#435380")])
        style.configure("Treeview",bordercolor=SIDE,darkcolor=SIDE,lightcolor=SIDE,indent=2)
        style.configure("TCombobox",bordercolor=FIELD,lightcolor=FIELD,darkcolor=FIELD)
        self.page = 0
        self.query = tk.StringVar()
        self.category = tk.StringVar(value="∗")
        self.favorite_only = False
        self.desc = True
        self.sort_column = 2
        self.search_job=None
        self.query.trace_add("write",self.queue_search)
        self.render()
        self.last_state = (self.ninja.status,self.ninja.fetched_at,self.ninja.last_checked_at,desktop.game_window())
        self.tick()

    def queue_search(self,*_):
        if self.search_job:
            self.win.after_cancel(self.search_job)
        self.search_job=self.win.after(95,self.finish_search)

    def finish_search(self):
        self.search_job=None
        if self.page==1:
            self.populate()

    def render(self, page=None):
        if page is not None:
            if page!=self.page:
                self.sort_column=1 if page==2 else 2
                self.desc=True
            self.page = page
        t = self.tr
        for w in self.win.winfo_children():
            w.destroy()
        side = tk.Frame(self.win,bg=SIDE)
        side.pack(side="left",fill="y")
        logo = row(side,pady=(26,30),padx=20)
        tk.Label(logo,image=self.mark,bg=SIDE).pack(side="left")
        label(logo,"  Orb Price\n  Vision",14,INK,True,side="left")
        names = [t("Обзор","Overview"),t("Рынок","Market"),t("Добыча","Loot"),t("Настройки","Settings"),t("Диагностика","Diagnostics")]
        for i,(name,symbol) in enumerate(zip(names,"◈≋◇⚙ⓘ")):
            b = button(side,f"{symbol}    {name}",lambda i=i:self.render(i),self.page==i,
                       side="top",fill="x",padx=12,pady=3)
            active=i==self.page
            tint="#29345a" if active else SIDE
            b.config(anchor="w",pady=11,bg=tint,fg=GOLD if active else SOFT,
                     font=("Segoe UI",11,"bold" if active else "normal"))
            b.bind("<Enter>",lambda e:e.widget.config(bg="#263250",fg=INK))
            b.bind("<Leave>",lambda e,bg=tint,fg=GOLD if active else SOFT:e.widget.config(bg=bg,fg=fg))
        label(side,"  v1.2.1    •    Windows x64",9,SOFT,side="bottom",pady=18,padx=12)
        button(side,t("В трей","To tray"),self.to_tray,side="bottom",fill="x",padx=12)
        button(side,t("Горячие клавиши","Hotkeys"),self.settings_panel,side="bottom",fill="x",padx=12,pady=8)
        self.main = m = tk.Frame(self.win,bg=BG)
        m.pack(fill="both",expand=True,padx=26,pady=20)
        header = row(m,pady=(0,16))
        label(header,names[self.page],22,INK,True,side="left")
        self.status = label(header,"",10,MINT,side="right",pady=10)
        self.indicator()
        self.trade_btn.config(text=t("Торговля","Open Trade"))
        self.close_btn.config(text=self.local(self._close_btn_text()))
        (self.home,self.market,self.history,self.settings,self.help)[self.page]()

    def league_title(self,league):
        return self.tr({"Conquerors of Wraeclast":"Завоеватели Рэкласта","Standard":"Стандарт","Hardcore":"Хардкор"}.get(league,league),league)

    def profile_title(self,name):
        return self.tr("Основной",name) if name=="Main" else name

    def indicator(self):
        n = self.ninja
        state = {"online":self.tr("На связи","Online"),"offline":self.tr("Локально","Offline"),"partial":self.tr("Часть цен","Partial")}[n.status]
        game=self.tr("Игра найдена","Game found") if desktop.game_window() else self.tr("Игра не найдена","Game not found")
        self.status.config(text=f"●  {game}    /    {self.league_title(self.cfg['league'])}    /    {state}",fg=MINT if n.status=="online" else GOLD)

    def tick(self):
        current = (self.ninja.status,self.ninja.fetched_at,self.ninja.last_checked_at,desktop.game_window())
        if current != self.last_state:
            self.last_state = current
            self.indicator()
            self.changed()
        if self.page==0 and self.win.winfo_viewable():
            self.timer.config(text=self.local(_fmt_duration(self.loot.stats()["session_seconds"])))
        self.root.after(2000,self.tick)

    def changed(self):
        if self.page==0:
            self.refresh_home()
        elif self.page in (1,2):
            self.populate()

    def refresh_home(self):
        n=self.ninja
        self.age_label.config(text="poe.ninja    /    "+self.local(n.age_text()))
        rates=n._cache.rates if n._cache else {}
        for widget,value in zip(self.exchange_values,[1,rates.get("chaos"),rates.get("exalted")]):
            number=f"{value:g}" if value else "—"
            widget.config(text=number.replace(".",",") if self.cfg["lang"]=="ru" else number)
        stats=self.loot.stats()
        for widget,value in zip(self.stat_values,[_fmt_duration(stats["session_seconds"]),f"#{self.loot.current_map}",
            f"{self.loot.total_divine:.3g} div","—" if stats["div_per_hour"] is None else f'{stats["div_per_hour"]:.2g} div']):
            widget.config(text=self.local(value))

    def home(self):
        m,t,n = self.main,self.tr,self.ninja
        banner = row(m,"#192341")
        tk.Frame(banner,bg=GOLD,height=2).pack(fill="x")
        info = row(banner,padx=20,pady=(16,2))
        label(info,t("КУРС ОБМЕНА","EXCHANGE RATE"),9,GOLD,True,side="left")
        self.age_label=label(info,"",9,SOFT,side="right")
        exchange=row(banner,padx=20,pady=(8,20))
        self.exchange_values=[]
        self.orbs=[]
        for i,(slug,title) in enumerate([("divine",t("Божественная сфера","Divine Orb")),
                                         ("chaos",t("Сфера хаоса","Chaos Orb")),
                                         ("exalted",t("Сфера возвышения","Exalted Orb"))]):
            if i:
                label(exchange,"=",17,SOFT,side="left",padx=(4,16))
            cell=tk.Frame(exchange,bg=banner["bg"])
            cell.pack(side="left",expand=True,fill="x")
            try:
                with Image.open(storage.HOME/"icons"/(slug+"-orb.webp")) as im:
                    icon=ImageTk.PhotoImage(im.convert("RGBA").resize((46,46),Image.Resampling.LANCZOS))
                self.orbs.append(icon)
                tk.Label(cell,image=icon,bg=cell["bg"]).pack(side="left",padx=(0,8))
            except OSError:
                pass
            self.exchange_values.append(label(cell,"",19,INK,True))
            label(cell,title,10,SOFT)
        actions = row(banner,padx=20,pady=(0,18))
        if not n.enabled:
            button(actions,t("Подключить poe.ninja","Connect poe.ninja"),self.connect,True)
        else:
            button(actions,t("Обновить цены","Refresh prices"),self.refresh_prices,True)
        button(actions,t("Предмет из буфера","Price clipboard"),self.clip_action)
        button(actions,t("Обмен","Exchange"),self.exchange_panel)
        button(actions,t("Торговля  ↗","Trade  ↗"),self._open_trade)
        strip = row(m,pady=16)
        st = self.loot.stats()
        self.stat_values=[]
        for i,(name,val) in enumerate([(t("Сессия","Session"),_fmt_duration(st["session_seconds"])),(t("Карта","Map"),f"#{self.loot.current_map}"),(t("Добыча","Loot"),f"{self.loot.total_divine:.3g} div"),(t("Доход в час","Hourly rate"),"—" if st["div_per_hour"] is None else f'{st["div_per_hour"]:.2f} div')]):
            card = tk.Frame(strip,bg=PANEL,highlightthickness=1,highlightbackground="#252f48")
            card.grid(row=0,column=i,sticky="ew",padx=(0,9 if i<3 else 0))
            strip.columnconfigure(i,weight=1,uniform="stats")
            label(card,name,10,SOFT,padx=14,pady=(11,2))
            value=label(card,self.local(val),16,MINT if i>=2 else INK,True,padx=14,pady=(0,12))
            self.stat_values.append(value)
            if not i:
                self.timer=value
        self.refresh_home()
        label(m,t("В игре","In game"),14,INK,True,pady=(5,8))
        for key,info in [("price_check",t("Один Ctrl+C и чтение предмета из буфера","One Ctrl+C and clipboard read")),("scan",t("Один снимок монитора игры для оценки тайника и наград","One game monitor capture for stash and rewards")),("loot_new_map",t("Закрыть текущую карту и начать следующую","Finish the current map and start the next")),("hide",t("Скрыть панель и метки","Hide panel and labels"))]:
            line=row(m,PANEL,pady=2)
            label(line,self.local(display_hotkey(self.hotkeys["hotkey_"+key])),10,GOLD,True,side="left",padx=13,pady=7).config(width=12,bg=FIELD,pady=3,anchor="center")
            label(line,info,10,INK,side="left")
        label(m,t("Автоскан • Дары и рунотворческие комбинации каждые 1,5 с в активной игре","Auto-scan • Favours and Runeshape every 1.5 s while the game is active") if self.cfg["live_scan"] else t("Автоскан отключён","Auto-scan disabled"),9,SOFT,pady=10)

    def table(self, headers):
        box = tk.Frame(self.main,bg=BG)
        box.pack(fill="both",expand=True,pady=12)
        self.tree = tree = ttk.Treeview(box,columns=list(range(3)),show="headings",selectmode="browse")
        if self.page==1:
            tree.configure(show="tree headings")
            tree.column("#0",width=42,minwidth=38,stretch=False)
            tree.heading("#0",text="")
            if not hasattr(self,"art_cache"):
                self.art_cache=MarketArt()
        scroll=ttk.Scrollbar(box,command=tree.yview)
        scroll.pack(side="right",fill="y")
        tree.config(yscrollcommand=scroll.set)
        tree.pack(fill="both",expand=True)
        for i,(h,width) in enumerate(zip(headers,[300,155,125])):
            tree.heading(str(i),text=h,anchor="w",command=lambda i=i:self.sort(i))
            tree.column(str(i),width=width,anchor="w")
        tree.tag_configure("odd",background=SIDE)
        tree.tag_configure("gold",foreground=GOLD)

    def sort(self,i):
        self.desc = not self.desc if i==self.sort_column else i==2
        self.sort_column=i
        self.populate()

    def market(self):
        t = self.tr
        bar=row(self.main)
        field(bar,self.query,16,fill="x",expand=True)
        keys=["∗",*EXCHANGE_CATEGORIES,*UNIQUE_CATEGORIES]
        cat=ttk.Combobox(bar,state="readonly",values=[self.local(k) for k in keys],width=23)
        cat.current(keys.index(self.category.get()))
        cat.pack(side="left",padx=8)
        def choose(_):
            self.category.set(keys[cat.current()])
            self.populate()
        cat.bind("<<ComboboxSelected>>",choose)
        button(bar,t("★ Только избранное","★ Favourites"),self.toggle_filter,self.favorite_only,padx=0)
        self.note=label(self.main,"",9,SOFT,pady=(10,0))
        self.table((t("Предмет","Item"),t("Категория","Category"),t("Цена","Price")))
        self.tree.bind("<Double-1>",self.star)
        self.tree.bind("<Return>",self.star)
        self.populate()

    def toggle_filter(self):
        self.favorite_only=not self.favorite_only
        self.render()

    def favorites(self):
        return storage.HOME / ("stars-"+storage.key(self.cfg["profile"])+".json")

    def star(self,event):
        if self.tree.selection() and (event.keysym=="Return" or self.tree.identify_row(event.y)):
            name=self.results[int(self.tree.selection()[0])][0]
            stars=set(storage.read(self.favorites(),[]))
            stars.symmetric_difference_update({name})
            storage.write(self.favorites(),sorted(stars))
            self.populate()

    def history(self):
        t=self.tr
        bar=row(self.main)
        button(bar,t("Новая карта","New map"),self.loot_new_map,True)
        button(bar,t("Показать сводку","Summary"),self.loot_panel)
        button(bar,t("Сбросить","Reset"),self.loot_reset)
        self.note=label(self.main,"",10,GOLD,pady=(12,0))
        self.table((t("Предмет","Item"),t("Карта • Время","Map • Time"),t("Стоимость","Value")))
        self.populate()

    def populate(self):
        n,t=self.ninja,self.tr
        rates=n._cache.rates if n._cache else {}
        stars=set(storage.read(self.favorites(),[]))
        if self.page==1:
            q=lexicon.fold(self.query.get())
            cat=self.category.get()
            rows=[(name,c,v) for c,items in (n._cache.categories if n._cache else {}).items()
                  if cat in ("∗",c) for name,v in items if lexicon.matches(q,name) and (not self.favorite_only or name in stars)]
            self.note.config(text=f"{len(rows)}   /   "+t("Поиск по названию • Двойной щелчок — в избранное","Search by name • Double click to toggle favourite")+"    /    "+self.local(n.age_text()))
        else:
            rows=[(e["name"],f"#{e.get('map',1)}   "+time.strftime("%d.%m %H:%M",time.localtime(e["time"])),e["divine"]) for e in self.loot.entries]
            self.note.config(text=self.profile_title(self.cfg["profile"])+self.local(f"    /    {len(rows)}    •    {self.loot.total_divine:.4g} div"))
        if self.page==2 and self.sort_column==1:
            self.results=[row for _,row in sorted(zip(self.loot.entries,rows),key=lambda pair:pair[0]["time"],reverse=self.desc)]
        else:
            self.results=sorted(rows,key=lambda a:lexicon.fold(self.item_title(a[0])) if self.sort_column==0 else self.local(a[1]) if self.sort_column==1 else a[2],reverse=self.desc)
        scroll=self.tree.yview()[0] if self.tree.get_children() else 0
        self.tree.delete(*self.tree.get_children())
        for i,(name,c,val) in enumerate(self.results):
            fav = self.page==1 and name in stars
            self.tree.insert("","end",iid=str(i),values=(("★  " if fav else "")+self.item_title(name),self.local(c),self.local(format_price(val,rates))),tags=("odd" if i%2 else "", "gold" if fav else ""))

        if self.page==1:
            if scroll and not q:
                self.tree.yview_moveto(scroll)
            self.art_cache.populate(self.tree,self.results,self.ninja)

    def settings(self):
        t,c,m=self.tr,self.cfg,self.main
        bar=row(m,pady=(0,12))
        label(bar,t("Профиль","Profile"),side="left",padx=(0,10))
        raw_profiles=storage.read(preferences.PROFILES,{})
        profiles={self.profile_title(k) if "Основной" not in raw_profiles else k:v for k,v in raw_profiles.items()}
        profile=tk.StringVar(value=self.profile_title(c["profile"]) if "Основной" not in raw_profiles else c["profile"])
        picker=ttk.Combobox(bar,values=sorted(profiles),textvariable=profile,width=15)
        picker.pack(side="left")
        picker.bind("<<ComboboxSelected>>",lambda _:self.use_profile(profiles[profile.get()]))
        label(bar,t("Лига","League"),side="left",padx=12)
        leagues={self.league_title(k):k for k in ("Conquerors of Wraeclast","Standard","Hardcore")}
        league=tk.StringVar(value=self.league_title(c["league"]))
        ttk.Combobox(bar,values=list(leagues),textvariable=league,width=23).pack(side="left",fill="x",expand=True)
        langs=row(m,pady=(0,8))
        label(langs,t("Интерфейс","Interface"),side="left",padx=(0,10))
        lang=ttk.Combobox(langs,values=["Русский","English"],state="readonly",width=12)
        lang.current(["ru","en"].index(c["lang"]))
        lang.pack(side="left")
        label(langs,t("Язык текста в игре","Game text language"),side="left",padx=12)
        ocr_lang=ttk.Combobox(langs,values=[t("Как в интерфейсе","Use interface language"),"Русский","English"],state="readonly",width=21)
        ocr_lang.current(["auto","ru","en"].index(c["ocr_lang"]))
        ocr_lang.pack(side="left")
        label(m,t("Для нового профиля введите имя и сохраните. Выбор из списка сразу загрузит профиль.","Enter a new name to save a profile. Selecting a saved name loads it immediately."),9,SOFT)
        variables={}
        short=row(m,pady=(8,0))
        label(short,t("Сокращения в ценах","Price abbreviations"),side="left")
        for k,title in (("short_chaos",t("Хаос","Chaos")),("short_exalted",t("Возв.","Exalted")),("short_divine",t("Бож.","Divine"))):
            label(short,title,10,SOFT,side="left",padx=(12,6))
            variables[k]=tk.StringVar(value=c[k])
            field(short,variables[k],6)
        options=row(m,PANEL,pady=12)
        for i,(k,title) in enumerate([
            ("live_scan",t("Автоскан раз в 1,5 с","Auto-scan every 1.5 s")),
            ("compact",t("Компактная панель","Compact panel")),("locked",t("Закрепить панель","Lock panel")),
            ("through",t("Пропускать клики","Click through")),("hide_on_click",t("Скрывать метки по клику","Hide labels on click")),
            ("show_scan_panel",t("Сводка сканирования","Scan summary")),("stash_labels",t("Подписи цен","Price labels")),
            ("stash_labels_unrecognized",t("Отмечать неизвестные","Mark unknown items")),("network",t("Цены и значки с poe.ninja","poe.ninja prices and icons"))]):
            v=variables[k]=tk.BooleanVar(value=c[k])
            tk.Checkbutton(options,text=title,variable=v,bg=PANEL,fg=INK,selectcolor=FIELD,activebackground=PANEL,
                           activeforeground=GOLD,font=("Segoe UI",10)).grid(row=i//2,column=i%2,sticky="w",padx=12,pady=2)
            options.columnconfigure(i%2,weight=1)
        for k,title,lo,hi in [("opacity",t("Видимость, %","Opacity, %"),40,100),("size",t("Размер шрифта","Font size"),8,18),("label_timeout_seconds",t("Автоскрытие, с (0 — выкл.)","Timeout, s (0 off)"),0,120)]:
            line=row(m)
            label(line,title,10,SOFT,side="left").config(width=26)
            v=variables[k]=tk.IntVar(value=round(c[k]*100) if k=="opacity" else c[k])
            tk.Scale(line,from_=lo,to=hi,variable=v,orient="horizontal",bg=BG,fg=GOLD,highlightthickness=0,
                     troughcolor=FIELD,activebackground=GOLD,bd=0).pack(fill="x",expand=True)
        auto=tk.BooleanVar(value=desktop.startup())
        if getattr(sys,"frozen",False):
            tk.Checkbutton(m,text=t("Запускать при входе в Windows","Start when signing in"),variable=auto,bg=BG,fg=INK,selectcolor=FIELD,activebackground=BG,activeforeground=GOLD,font=("Segoe UI",10)).pack(anchor="w",pady=6)
        def apply():
            data={**c,**{k:v.get() for k,v in variables.items()}, "lang":["ru","en"][lang.current()],"ocr_lang":["auto","ru","en"][ocr_lang.current()],"profile":profiles.get(profile.get(),{}).get("profile","Main" if profile.get()==self.profile_title("Main") else profile.get()),"league":leagues.get(league.get(),league.get())}
            data["label_timeout_enabled"]=data["label_timeout_seconds"]>0
            data["opacity"]/=100
            if self.configure_app(data) and auto.get()!=desktop.startup():
                desktop.startup(auto.get())
        bar=row(m,pady=10)
        button(bar,t("Сохранить","Save"),apply,True)
        button(bar,t("Положение по умолчанию","Reset position"),self.reset_position)
        button(bar,t("Экспорт","Export"),self.export)
        button(bar,t("Импорт","Import"),self.import_config)

    def use_profile(self,data):
        self.configure_app({**data,"network":self.cfg["network"]})

    def reset_position(self):
        self.cfg["position"]=[]
        preferences.save(self.cfg)
        self.position_panel()

    def export(self):
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension=".json",initialfile="OrbPriceVision.json")
        if path:
            storage.write(Path(path),self.cfg)

    def import_config(self):
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("JSON","*.json *.bak")])
        if path:
            try:
                self.configure_app(preferences.imported(path,self.cfg))
            except (ValueError,OSError) as exc:
                messagebox.showerror("Orb Price Vision",self.tr("Не удалось импортировать настройки. Проверьте файл JSON.",str(exc)),parent=self.win)

    def help(self):
        t=self.tr
        box=row(self.main,PANEL,pady=(0,16))
        try:
            from winrt.windows.media.ocr import OcrEngine
            import screen_scan
            available=[x.language_tag for x in OcrEngine.available_recognizer_languages]
            selected=screen_scan.OCR_LANGUAGE
            label_lang={"ru":t("Русский","Russian"),"en":t("Английский","English")}[selected]
            installed=any(tag.lower().split("-")[0]==selected for tag in available)
            ocr=label_lang+"   •   "+(", ".join(available) if installed else t("установите распознавание текста в Windows","install Windows OCR"))
        except Exception as exc:
            ocr=t("Компонент недоступен","Component unavailable")
        from stash_scan import _load_manifest
        manifest=_load_manifest() or {}
        icons=str(len(manifest.get("items",{})))
        if manifest.get("missing"):
            icons+=t("   •   загружены не все, повтор через час","   •   incomplete, retrying within an hour")
        for title,text in [("Orb Price Vision","1.2.1   /   Windows x64"),(t("Распознавание Windows","Windows OCR"),ocr),("poe.ninja",self.local(self.ninja.status+"   /   "+self.ninja.age_text())),
                           (t("Предметы","Items"),len(self.ninja._cache.by_name) if self.ninja._cache else 0),
                           (t("Значки","Icons"),icons),
                           (t("Горячие клавиши","Hotkeys"),f"{len(self._hotkey_handles)} / {sum(bool(v) for v in self.hotkeys.values())}")]:
            line=row(box,padx=15,pady=7)
            label(line,title,10,SOFT,side="left").config(width=22)
            label(line,str(text),10,GOLD,True,side="left")
        label(self.main,t("Как пользоваться","Getting started"),14,INK,True,pady=8)
        text=t("Откройте PoE 2 в окне без рамки. В настройках укажите язык текста игры. Наведите мышь и нажмите клавишу оценки. Для сканирования откройте награды или тайник. Первый запуск загружает значки. Для чтения текста нужен компонент распознавания Windows на языке игры. Оценки попадают в добычу, сканирование — нет. Список клавиш доступен слева. F9 может конфликтовать с Exiled Exchange 2.",
               "Choose the game text language in Settings and use borderless mode. Hover and press the price key, or scan a stash or reward window. First scan downloads icons. Install Windows OCR for the selected language. Only priced items enter loot. See Hotkeys on the left. F9 may conflict with Exiled Exchange 2.")
        label(self.main,text,10,SOFT,pady=6).config(wraplength=max(400,self.win.winfo_width()-320))
        label(self.main,t("Независимый проект. Grinding Gear Games не участвует в разработке и не одобряла продукт.","This product isn't affiliated with or endorsed by Grinding Gear Games in any way."),9,SOFT,pady=8)
        bar=row(self.main)
        button(bar,t("Папка данных","Data folder"),lambda:os.startfile(storage.HOME))
        button(bar,t("Проверить оверлей","Test overlay"),self.loot_panel)
        button(row(self.main),t("Проверить вкладку","Check tab"),self.check_tab)

    def estimate(self,name):
        from tkinter import simpledialog
        from valuation import compare
        self.hide()
        self.restore()
        class PriceDialog(simpledialog.Dialog):
            def body(dialog,frame):
                frame.config(bg=BG)
                label(frame,self.tr("Цены с сайта торговли через точку с запятой","Trade prices separated by semicolons"))
                label(frame,self.local("10 ex; 2 chaos; 0.1 div"),10,GOLD)
                dialog.value=tk.StringVar()
                return field(frame,dialog.value,36)
            def buttonbox(dialog):
                bar=row(dialog)
                button(bar,self.tr("Сравнить","Compare"),dialog.ok,True)
                button(bar,self.tr("Отмена","Cancel"),dialog.cancel)
                dialog.bind("<Return>",dialog.ok)
                dialog.bind("<Escape>",dialog.cancel)
            def apply(dialog):
                dialog.result=dialog.value.get()
        values=PriceDialog(self.win,self.item_title(name)).result
        if not values:
            return
        try:
            median,low=compare(values,self.ninja._cache.rates if self.ninja._cache else {},self.units())
        except ValueError as exc:
            messagebox.showerror(self.tr("Торговля","Trade"),self.local(str(exc)),parent=self.win)
            return
        if messagebox.askyesno(self.item_title(name),self.tr("Минимальные цены","Lowest prices")+self.local(" (div)\n")+
                               "   •   ".join(f"{v:.4g}" for v in low)+"\n\n"+
                               self.tr("Добавить медиану в добычу?","Add median to loot?")+self.local(f"  {median:.4g} div"),parent=self.win):
            self.loot.add(name,median,"manual")
            self.render(2)
