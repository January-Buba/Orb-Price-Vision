import tkinter as tk
from market_art import MarketArt
from PIL import Image,ImageTk,ImageDraw
from tkinter import ttk, colorchooser, filedialog, messagebox
from pathlib import Path
import os
import sys
import preferences
import updates
import storage
import desktop
import lexicon
import market_filter
import map_info
import game_log
import modules
import deals
import price_floor
import coins
import threading
import logging
from overlay import display_hotkey, format_price, _fmt_duration
from price_sources import EXCHANGE_CATEGORIES, UNIQUE_CATEGORIES

import theme


from orbit_icons import glyph as symbol


def orbital_art(image,size):
    """Two thin arcs around the original currency artwork, rendered once per theme."""
    s=size*3
    disc=Image.new("RGBA",(s,s))
    pen=ImageDraw.Draw(disc)
    ink=tuple(theme.rgb(theme.ACCENT))
    pen.ellipse((4,4,s-5,s-5),fill=(*ink,16),outline=(*ink,54),width=3)
    for start in (125,305):
        pen.arc((4,4,s-5,s-5),start,start+62,fill=(*ink,180),width=4)
    d=round(.76*s)
    disc.alpha_composite(image.convert("RGBA").resize((d,d),Image.Resampling.LANCZOS),((s-d)//2,)*2)
    return ImageTk.PhotoImage(disc.resize((size,size),Image.Resampling.LANCZOS))


def round_panel(panel,radius=12):
    """Antialiased corner caps keep the native controls and keyboard focus."""
    outer=panel.master["bg"]
    border=panel["highlightbackground"] if int(panel["highlightthickness"]) else panel["bg"]
    size=max(5,round(radius*panel.winfo_fpixels("1i")/96))
    side=size*3
    art=Image.new("RGB",(side,side),outer)
    pen=ImageDraw.Draw(art)
    pen.ellipse((0,0,2*side,2*side),fill=panel["bg"],outline=border,width=3)
    for i,(x,y,anchor) in enumerate(((0,0,"nw"),(0,1,"sw"),(1,1,"se"),(1,0,"ne"))):
        image=ImageTk.PhotoImage(art.rotate(90*i).resize((size,size),Image.Resampling.LANCZOS),master=panel)
        cap=tk.Label(panel,image=image,borderwidth=0,highlightthickness=0,padx=0,pady=0)
        cap.image=image
        cap.place(relx=x,rely=y,anchor=anchor,bordermode="outside")


def row(parent, color=None, **layout):
    f = tk.Frame(parent, bg=color or parent["bg"])
    f.pack(fill="x", **layout)
    return f


def label(parent, text, size=10, color=None, bold=False, **layout):
    widget = tk.Label(parent, text=text, fg=color or theme.INK, bg=parent["bg"], justify="left",
                      font=("Segoe UI",size,"bold" if bold else "normal"), anchor="w")
    widget.pack(**({"anchor":"w"} | layout))
    return widget


def button(parent, text, fn, active=False, **layout):
    bg = theme.ACCENT if active else theme.FIELD
    b = tk.Button(parent, text=text, bg=bg, fg=theme.BG if active else theme.INK, activebackground=theme.GLOW,
                  activeforeground=theme.BG, relief="flat", borderwidth=0, cursor="hand2",
                  font=("Segoe UI",10,"bold"), padx=13, pady=7, command=fn)
    b.pack(**({"side":"left","padx":(0,7)} | layout))
    theme.style_action(b,active)
    return b


def field(parent, var, width=20, **layout):
    w = tk.Entry(parent, textvariable=var, width=width, fg=theme.INK, bg=theme.FIELD, insertbackground=theme.ACCENT,
                 font=("Segoe UI",11), relief="flat", highlightthickness=1, highlightbackground=theme.HOVER,highlightcolor=theme.ACCENT)
    w.pack(side="left",ipady=6, **layout)
    return w


class Dashboard:
    def init_ui(self):
        self.win = win = tk.Toplevel(self.root, bg=theme.BG)
        win.title("Orb Price Vision")
        win.bind("<Control-KeyPress>",lambda e:self.open_commands() if e.keycode==75 else None)
        win.bind("<Button-1>",self.dismiss_commands,add="+")
        win.iconbitmap(str(self.icon))
        win.protocol("WM_DELETE_WINDOW", self.to_tray)
        def minimize(event):
            if event.widget==win and win.state()=="iconic":
                win.after_idle(lambda:self.to_tray() if win.state()=="iconic" else None)
        win.bind("<Unmap>",minimize,add="+")
        scale = win.winfo_fpixels("1i")/96
        width, height = min(int(1140*scale),win.winfo_screenwidth()-40),min(max(640,int(754*scale)),win.winfo_screenheight()-90)
        win.geometry(f"{width}x{height}")
        win.minsize(min(width,round(820*scale)),min(height,max(620,int(600*scale))))   # the whole menu stays visible
        self.scale=scale
        self.style_widgets()
        self.session = game_log.Session()
        self.page = 0
        self.query = tk.StringVar()
        self.category = tk.StringVar(value="∗")
        self.favorite_only = False
        self.aliases=storage.read(storage.HOME/"aliases.json",{})
        self.price_min=tk.StringVar()
        self.price_max=tk.StringVar()
        self.price_unit="divine"
        for var in (self.price_min,self.price_max):
            var.trace_add("write",self.queue_search)
        self.desc = True
        self.sort_column = 2
        self.search_job=None
        self.query.trace_add("write",self.queue_search)
        self.mod_query = tk.StringVar()
        self.mod_query.trace_add("write",lambda *_:self.populate())
        self.mod_group = 0
        self.render()
        self.last_state = (self.ninja.status,self.ninja.fetched_at,self.ninja.last_checked_at,desktop.game_window())
        self.tick()

    def style_widgets(self):
        self.win.configure(bg=theme.BG)
        scale=self.scale
        style = ttk.Style(self.win)
        style.theme_use("clam")
        style.configure("Treeview",background=theme.BG,fieldbackground=theme.BG,foreground=theme.INK,borderwidth=0,
                        rowheight=int(36*scale),font=("Segoe UI",10))
        style.configure("Treeview.Heading",background=theme.PANEL,foreground=theme.ACCENT,relief="flat",padding=10,font=("Segoe UI",10,"bold"))
        style.map("Treeview.Heading",background=[("active",theme.FIELD)])
        style.map("Treeview", background=[("selected",theme.SELECT)],foreground=[("selected",theme.INK)])
        style.configure("TCombobox",fieldbackground=theme.FIELD,background=theme.FIELD,foreground=theme.INK,arrowcolor=theme.ACCENT,padding=6)
        style.map("TCombobox",fieldbackground=[("readonly",theme.FIELD)],foreground=[("readonly",theme.INK)])
        style.configure("Vertical.TScrollbar",background=theme.FIELD,troughcolor=theme.SIDE,bordercolor=theme.SIDE,
                        lightcolor=theme.FIELD,darkcolor=theme.FIELD,arrowcolor=theme.SOFT,arrowsize=12)
        style.map("Vertical.TScrollbar",background=[("active",theme.HOVER)])
        style.configure("Treeview",bordercolor=theme.SIDE,darkcolor=theme.SIDE,lightcolor=theme.SIDE,indent=2)
        style.configure("TCombobox",bordercolor=theme.FIELD,lightcolor=theme.FIELD,darkcolor=theme.FIELD)

    def queue_search(self,*_):
        if self.search_job:
            self.win.after_cancel(self.search_job)
        self.search_job=self.win.after(95,self.finish_search)

    def finish_search(self):
        self.search_job=None
        if self.page==1:
            self.populate()

    pages=(0,1,7,11,12,5,9,8,6,3,4,10)
    appraisal=None

    def open_appraisal(self,item):
        from appraisal import Appraisal
        self.hide()
        self.appraisal=Appraisal(self,item)
        self.render(7)
        self.restore()

    def appraisal_page(self):
        from appraisal import Appraisal
        if self.appraisal is None:
            self.appraisal=Appraisal(self,getattr(self,"last_appraised",None))
        self.appraisal.render()


    def open_tool(self,index):
        self.last_tool=index
        self.render(9)

    def dismiss_commands(self,event=None):
        box=getattr(self,"commands",None)
        if box is None or (event and str(event.widget).startswith(str(box)+".")):
            return
        box.destroy()
        self.commands=None
        if not event and self.main is not None:
            self.main.focus_set()
        return "break"

    def open_commands(self):
        if getattr(self,"commands",None) is not None:
            self.command_entry.focus_set()
            return "break"
        t=self.tr
        box=self.commands=tk.Frame(self.host,bg=theme.PANEL,highlightthickness=1,
                                   highlightbackground=theme.ACCENT)
        box.place(relx=.5,y=6,anchor="n",width=min(round(530*self.scale),self.host.winfo_width()-12))
        top=row(box,padx=14,pady=(10,6))
        label(top,t("Быстрый переход","Quick navigation"),12,theme.INK,True,side="left")
        button(top,"Esc",self.dismiss_commands,side="right",padx=0).config(pady=2)
        query=tk.StringVar(box)
        self.command_entry=entry=field(row(box,padx=14),query,fill="x",expand=True)
        actions=[(self.names[i],lambda i=i:self.render(i)) for i in self.pages]
        def windows():
            self.render(6)
            self.panel_settings()
        actions[1:1]=[(t("Окна, масштаб и HUD","Windows, scale and HUD"),windows),(t("Армия","Army"),lambda:self.open_tool(0)),
                      (t("Храм Атзири","Atziri’s Temple"),lambda:self.open_tool(1)),
                      (t("Горячие клавиши","Hotkeys"),self.settings_panel)]
        choices=self.command_list=tk.Listbox(box,bg=theme.SIDE,fg=theme.INK,height=7,
                    selectbackground=theme.SELECT,selectforeground=theme.ACCENT,
                    bd=0,highlightthickness=0,activestyle="none",exportselection=False,
                    font=("Segoe UI",12),cursor="hand2",takefocus=False)
        choices.pack(fill="x",padx=14,pady=(10,4))
        hint=label(box,"",9,theme.SOFT,padx=14,pady=(2,10))
        matches=[]
        def select(index):
            if matches:
                index%=len(matches)
                choices.selection_clear(0,"end")
                choices.selection_set(index)
                choices.see(index)
            return "break"
        def search(*args):
            matches[:]=[(name,fn) for name,fn in actions if query.get().strip().casefold() in name.casefold()]
            choices.delete(0,"end")
            for name,_ in matches:
                choices.insert("end","  "+name)
            select(0)
            hint.config(text=t("↑ ↓  Выбрать     Enter  Открыть","↑ ↓  Select     Enter  Open") if matches
                        else t("Раздел не найден","No matching section"))
        def run(event):
            selected=choices.curselection()
            if selected:
                fn=matches[selected[0]][1]
                self.dismiss_commands()
                fn()
            return "break"
        query.trace_add("write",search)
        # Keep the Tcl variable alive through the lifetime of the palette.
        entry.query=query
        for widget in (entry,choices):
            widget.bind("<Escape>",lambda e:self.dismiss_commands())
            widget.bind("<Return>",run)
            for key,delta in [("<Up>",-1),("<Down>",1)]:
                widget.bind(key,lambda e,d=delta:select((choices.curselection() or [0])[0]+d))
        def clicked(event):
            if matches:
                index=choices.nearest(event.y)
                bounds=choices.bbox(index)
                if bounds and bounds[1]<=event.y<bounds[1]+bounds[3]:
                    select(index)
                    return run(event)
        choices.bind("<ButtonRelease-1>",clicked)
        search()
        entry.focus_set()
        return "break"

    def build_shell(self):
        t=self.tr
        embedded=getattr(getattr(self,"preview",None),"frame",None)
        for w in self.win.winfo_children():
            if w is not embedded:
                w.destroy()
        self.cached={}
        self.nav={}
        self.nav_icons={}
        self.main=None
        # Give small displays a scrollable surface instead of cutting off the last controls.
        viewport=tk.Canvas(self.win,bg=theme.BG,highlightthickness=0,bd=0)
        viewport.grid(row=0,column=0,sticky="nsew")
        self.win.rowconfigure(0,weight=1)
        self.win.columnconfigure(0,weight=1)
        v=ttk.Scrollbar(self.win,orient="vertical",command=viewport.yview)
        h=ttk.Scrollbar(self.win,orient="horizontal",command=viewport.xview)
        viewport.config(xscrollcommand=h.set,yscrollcommand=v.set)
        shell=tk.Frame(viewport,bg=theme.BG)
        surface=viewport.create_window(0,0,anchor="nw",window=shell)
        def fit(event=None):
            if event and event.widget!=self.win or not viewport.winfo_exists():return
            client_width,client_height=self.win.winfo_width(),self.win.winfo_height()
            shell_ui=getattr(self,"preview",None)
            docked=shell_ui and shell_ui.ready
            if docked and self.page!=0:
                client_width-=round(207*self.scale)
            width=max(615,round(775*self.scale)) if docked else max(795,round(960*self.scale))
            height=max(620,round(665*self.scale),0 if docked else side.winfo_reqheight())
            vertical=client_height<height
            horizontal=client_width-(v.winfo_reqwidth() if vertical else 0)<width
            vertical=client_height-(h.winfo_reqheight() if horizontal else 0)<height
            if vertical:v.grid(row=0,column=1,sticky="ns")
            else:v.grid_remove()
            if horizontal:h.grid(row=1,column=0,sticky="ew")
            else:h.grid_remove()
            width=max(width,client_width-(v.winfo_reqwidth() if vertical else 0))
            height=max(height,client_height-(h.winfo_reqheight() if horizontal else 0))
            viewport.itemconfig(surface,width=width,height=height)
            viewport.configure(scrollregion=(0,0,width,height))
        self.fit_shell=fit
        self.viewport=viewport
        self.sidebar=side=tk.Frame(shell,bg=theme.SIDE)
        side.pack(side="left",fill="y")
        logo = row(side,pady=(20,16),padx=20)
        tk.Label(logo,image=self.mark,bg=theme.SIDE).pack(side="left")
        brand=tk.Frame(logo,bg=theme.SIDE)
        brand.pack(side="left",padx=(10,0))
        label(brand,"Orb Price",14,theme.INK,True)
        label(brand,"V I S I O N",9,theme.VIOLET,True)
        row(side,theme.FIELD,padx=16,pady=(0,12)).config(height=1)
        self.names={10:t("Первый запуск","First steps"),11:t("Ценники","Price labels"),12:t("Обмен","Exchange"),0:t("Обзор","Overview"),1:t("Рынок","Market"),3:t("Настройки","Settings"),
                    4:t("Диагностика","Diagnostics"),5:t("Моды карт","Map mods"),6:t("Тема","Theme"),9:t("Инструменты","Tools"),8:t("Модули","Modules"),7:t("Оценка","Appraisal")}
        for i in self.pages:
            if i==6:
                row(side,theme.FIELD,padx=16,pady=10).config(height=1)
            code=(0xE80F,0xE9D2,0,0xE713,0xE9D9,0xE707,0xE790,0xE721,0xECA5,0xE90F,0xE8A5,0xE8EC,0xE895)[i]
            self.nav_icons[i]=[symbol(side,code,20,color) for color in (theme.SOFT,theme.ACCENT)]
            b=button(side,"   "+self.names[i],
                     lambda i=i: self.render(i) if i!=self.page else None,
                     side="top",fill="x",padx=12,pady=2)
            self.nav[i]=b
            b.marker=tk.Frame(b,width=3,bg=theme.ACCENT)
            b.config(anchor="w",compound="left",pady=4,font=("Segoe UI Semibold",10))
            b.bind("<Enter>",lambda e:e.widget.config(bg=theme.HOVER,fg=theme.INK))
            b.bind("<Leave>",lambda e,i=i:self.highlight(i))
        self.version_color,self.update_color=theme.SOFT,theme.MINT
        self.version_badge=label(side,"",9,theme.SOFT,side="bottom",pady=18,padx=8)
        updates.badge(self)
        button(side,t("В трей","To tray"),self.to_tray,side="bottom",fill="x",padx=12)
        button(side,t("Горячие клавиши","Hotkeys"),self.settings_panel,side="bottom",fill="x",padx=12,pady=8)
        if getattr(self,"fit_id",None):
            self.win.unbind("<Configure>",self.fit_id)
        self.fit_id=self.win.bind("<Configure>",fit,add="+")
        viewport.after_idle(fit)
        self.host=tk.Frame(shell,bg=theme.BG)
        self.host.pack(fill="both",expand=True,padx=26,pady=20)
        self.trade_btn.config(text=t("Торговля","Open Trade"))
        self.close_btn.config(text=self.local(self._close_btn_text()))

    def highlight(self,i):
        active=self.page==i
        marker=self.nav[i].marker
        if active:
            marker.place(x=0,rely=.22,relheight=.56)
        else:
            marker.place_forget()
        self.nav[i].config(image=self.nav_icons[i][active],bg=theme.SELECT if active else theme.SIDE,
                           fg=theme.ACCENT if active else theme.SOFT)

    def render(self,page=None):
        self.dismiss_commands()
        # Keep navigation fixed and raise ready frames without remapping their children.
        key=(self.cfg["lang"],self.cfg["theme"],self.cfg["accent"],self.scale)
        if key!=getattr(self,"shell_key",None):
            self.build_shell()
            self.shell_key=key
        old=self.main
        previous=self.page
        if page is not None and previous!=page:
            self.sort_column=1 if page==5 else 2
            self.desc=page!=5
            self.page=page
        for i in self.pages:
            self.highlight(i)
        page=self.page
        if page in self.cached:
            self.main,self.status=self.cached[page]
            if page==0:
                self.refresh_home()
            else:
                self.tree,self.note,self.results,self.desc,self.sort_column=self.market_state
                if self.market_snapshot is not self.ninja._cache or self.last_criteria!=self.market_criteria():
                    self.populate()
        else:
            self.main=tk.Frame(self.host,bg=theme.BG)
            header=row(self.main,pady=(0,12))
            rail=row(self.main,theme.LINE,pady=(0,12))
            rail.config(height=2)
            tk.Frame(rail,bg=theme.ACCENT).place(relwidth=.12,relheight=1)
            tk.Frame(rail,bg=theme.VIOLET).place(relx=.12,relwidth=.04,relheight=1)
            label(header,self.names[page],22,theme.INK,True,side="left")
            jump=button(header,self.tr("Поиск   Ctrl+K","Search   Ctrl+K"),self.open_commands,padx=15)
            jump.icon=symbol(jump,0xE721,15,theme.VIOLET)
            jump.config(font=("Segoe UI",9),fg=theme.SOFT,pady=4,image=jump.icon,
                        compound="left",text="   "+jump["text"])
            self.status=label(header,"",10,theme.MINT,side="right",pady=6)
            self.status.config(bg=theme.PANEL,padx=12,pady=6)
            {0:self.home,1:self.market,3:self.settings,4:self.help,5:self.map_mods,6:self.themes,9:self.tools_page,8:self.modules_page,7:self.appraisal_page,10:self.welcome,11:self.labels_page,12:self.deals_page}[page]()
            if page in (0,1):
                self.cached[page]=(self.main,self.status)
        self.indicator()
        if old is not self.main:
            if not self.main.winfo_manager():
                self.main.place(x=0,y=0,relwidth=1,relheight=1)
            self.main.lift()
            if old is not None and previous!=page and self.cfg.get("motion",True):
                frame=self.main
                def glide(step=0):
                    if self.main is frame and frame.winfo_exists():
                        frame.place_configure(y=round(10*(1-step/7)**3))
                        if step<7:frame.after(14,glide,step+1)
                glide()
            if old is not None:
                self.main.focus_set()
                if previous not in self.cached or self.cached[previous][0] is not old:
                    old.destroy()

    def tools_page(self):
        from tools_page import Tools
        self.tools=Tools(self)

    def modules_page(self):
        self._module_keys=[]
        t=self.tr
        label(self.main,t("Изменения действуют сразу. Клавиши выключенного модуля не работают.","Changes apply at once. The keys of a disabled module do nothing."),9,theme.SOFT,pady=(0,8))
        for key,hotkey,title,about in modules.MODULES:
            card=row(self.main,theme.PANEL,pady=2)
            round_panel(card,9)
            on=tk.BooleanVar(value=self.cfg[key])
            top=row(card,padx=12,pady=(2,0))
            tk.Checkbutton(top,text=t(*title),variable=on,command=lambda key=key,on=on:self.set_module(key,on.get()),bg=theme.PANEL,fg=theme.INK,selectcolor=theme.FIELD,
                           activebackground=theme.PANEL,activeforeground=theme.ACCENT,font=("Segoe UI",11,"bold"),pady=0).pack(side="left")
            if key=="deals":
                label(top,t("на вкладке «Обмен»","on the Exchange page"),10,theme.ACCENT,True,side="right")
            else:
                binding=hotkey or "hotkey_scan"
                badge=label(top,self.local(display_hotkey(self.hotkeys[binding])),10,theme.ACCENT,True,side="right")
                self._module_keys.append((badge,binding,""))
            label(card,t(*about),9,theme.SOFT,padx=(38,12),pady=(0,4)).config(wraplength=max(400,self.win.winfo_width()-310))

        panel=row(self.main,theme.PANEL,pady=2)
        round_panel(panel,9)
        def toggle(parent,title,value,command):
            tk.Checkbutton(parent,text=title,variable=value,command=command,
                           bg=theme.PANEL,fg=theme.INK,selectcolor=theme.FIELD,activebackground=theme.PANEL,
                           activeforeground=theme.ACCENT,font=("Segoe UI",10,"bold")).pack(side="left",padx=6)

        rewards=row(panel)
        label(rewards,t("Автоопределение","Auto-detect"),10,theme.ACCENT,True,side="left",padx=12)
        for key,title in (("auto_ritual",t("Ритуал","Ritual")),("auto_expedition",t("Экспедиция","Expedition")),
                          ("reward_refresh",t("Каждые 1,5 с","Every 1.5 s")),("expedition_list",t("Список экспедиции","Expedition list"))):
            value=tk.BooleanVar(value=self.cfg[key])
            toggle(rewards,title,value,lambda k=key,v=value:self.set_module(k,v.get()))

        detectors=row(panel,padx=6)
        temple_on=tk.BooleanVar(value=self.cfg["auto_temple"])
        toggle(detectors,t("Храм Атзири","Atziri Temple"),temple_on,
               lambda:self.set_module("auto_temple",temple_on.get()))
        children={k:tk.BooleanVar(value=self.cfg[k]) for k in ("auto_mission","auto_reserve")}
        army_on=tk.BooleanVar(value=any(v.get() for v in children.values()))
        def army_changed():
            for value in children.values():
                value.set(army_on.get())
            self.set_module("army_detection",army_on.get())
        def child_changed(key):
            army_on.set(any(v.get() for v in children.values()))
            self.set_module(key,children[key].get())
        toggle(detectors,t("Армия","Army"),army_on,army_changed)
        for key,title in (("auto_mission",t("Прогноз на карте","Map forecast")),
                          ("auto_reserve",t("Резерв в крепости","Fortress reserves"))):
            toggle(detectors,title,children[key],lambda k=key:child_changed(k))
        label(self.main,t("Храм проверяется автоматически. Армия и награды — после клика в игре. Ручной скан доступен отдельно.",
                          "The Temple is checked periodically. Army and rewards are detected on click. Manual scan remains available."),9,theme.SOFT)

    def league_title(self,league):
        return self.tr({"Conquerors of Wraeclast":"Завоеватели Рэкласта","Standard":"Стандарт","Hardcore":"Хардкор"}.get(league,league),league)

    def profile_title(self,name):
        return self.tr("Основной",name) if name=="Main" else name

    def indicator(self):
        n = self.ninja
        state = {"online":self.tr("На связи","Online"),"offline":self.tr("Локально","Offline"),"partial":self.tr("Часть цен","Partial")}[n.status]
        game=self.tr("Игра найдена","Game found") if desktop.game_window() else self.tr("Игра не найдена","Game not found")
        self.status.config(text=f"●  {game}   ·   {self.league_title(self.cfg['league'])}   ·   {state}",fg=theme.MINT if n.status=="online" else theme.ACCENT)

    def tick(self):
        current = (self.ninja.status,self.ninja.fetched_at,self.ninja.last_checked_at,desktop.game_window())
        if current != self.last_state:
            self.last_state = current
            if self.ninja._cache:
                self.rates=self.ninja._cache.rates
            self.indicator()
            self.changed()
        if self.page==0 and self.win.winfo_viewable():
            self.refresh_home()
        self.root.after(1000,self.tick)

    def check_stars(self):
        import price_watch
        try:
            stars=storage.read(self.favorites(),[])
            price_watch.capture(self.cfg["profile"],self.cfg["league"],stars,self.ninja._cache)
            alerts=price_watch.changed(self.cfg["profile"],self.cfg["league"],stars,self.ninja._cache,self.cfg["watch_change"])
        except OSError:
            logging.warning("Could not save watchlist")
            return
        if not alerts:return
        t=self.tr
        title=t("Избранное","Favourites")+f"  ·  {len(alerts)}"
        text="\n".join(f"{self.item_title(n)[:32]}   {delta:+.1f}%   ·   {price:.4g} div" for n,delta,price in alerts[:4])
        self.watch_summary=title+"  ·  "+text.splitlines()[0]
        if self.page==1:self.watch_label.config(text=self.watch_summary)
        if self.tray:
            self.tray.notify(title,text[:245])
        elif self.win.winfo_viewable():
            banner=tk.Button(self.win,text=self.watch_summary,command=lambda:(banner.destroy(),self.render(1)),
                    bg=theme.SELECT,fg=theme.MINT,relief="flat",padx=14,pady=8)
            banner.place(relx=.98,rely=.97,anchor="se")
            banner.after(8500,banner.destroy)

    def changed(self):
        self.check_stars()
        if self.page==0:
            self.refresh_home()
        elif self.page==1 and self.market_snapshot is not self.ninja._cache:
            self.populate()

    def refresh_home(self):
        n=self.ninja
        age=self.tr("Проверка цен…","Checking prices…") if n.enabled and n._refreshing else self.local(n.age_text())
        age=self.price_feedback() or age
        if age!=self.last_age:
            self.age_label.config(text="poe.ninja   ·   "+age)
            self.last_age=age
        for widget,value in zip(self.stat_values,self.session.values()):
            if widget["text"]!=value:
                widget.config(text=value)
        rates=n._cache.rates if n._cache else {}
        values=(1,rates.get("chaos"),rates.get("exalted"))
        if not values[self.base_currency]:
            self.base_currency=0
        raw=self.quantity.get().strip().replace(",",".")
        quantity=float(raw) if raw.isascii() and raw.replace(".","",1).isdigit() and len(raw)<=9 else 0
        self.quantity_field.config(highlightbackground=theme.FIELD if quantity else theme.ACCENT)
        snapshot=(values,self.base_currency,quantity)
        pause=self.tr("Пауза","Pause") if self.session.paused is None else self.tr("Продолжить","Resume")
        state="disabled" if self.session.started is None else "normal"
        if self.pause_button["text"]!=pause or self.pause_button["state"]!=state:
            self.pause_button.config(text=pause,state=state)
        if self.exchange_snapshot==snapshot:
            return
        self.exchange_snapshot=snapshot
        for i,(card,icon,amount,caption) in enumerate(self.exchange_cards):
            active=i==self.base_currency
            value=quantity*values[i]/values[self.base_currency] if quantity and values[i] else None
            number=f"{value:.5g}" if value else "—"
            bg=theme.SELECT if active else theme.SIDE
            card.config(bg=bg,highlightbackground=theme.ACCENT if active else theme.FIELD)
            for w in (icon,amount,caption):
                w.config(bg=bg)
            amount.config(fg=theme.ACCENT if active else theme.INK,
                          text=number.replace(".",",") if self.cfg["lang"]=="ru" else number)


    def home(self):
        self._home_keys=[]
        m,t,n = self.main,self.tr,self.ninja
        self.last_age=self.exchange_snapshot=None
        banner = row(m,theme.PANEL)
        banner.config(highlightthickness=1,highlightbackground=theme.FIELD)
        info = row(banner,padx=16,pady=(12,0))
        label(info,t("Конвертер","Converter"),12,theme.INK,True,side="left",padx=(0,12))
        self.quantity=tk.StringVar(info,"1")
        self.quantity_field=field(info,self.quantity,8)
        self.quantity_field.config(justify="center")
        self.quantity_field.bind("<Escape>",lambda e:self.quantity.set("1"))
        self.quantity_field.bind("<FocusIn>",lambda e:e.widget.select_range(0,"end"))
        for value in (1,10,100):
            button(info,str(value),lambda v=value:self.quantity.set(str(v)),padx=(5,0)).config(padx=8,pady=4)
        self.quantity.trace_add("write",lambda *_:self.refresh_home())
        self.age_label=label(info,"",9,theme.SOFT,side="right",pady=4)
        exchange=row(banner,padx=16,pady=(10,14))
        self.base_currency=getattr(self,"base_currency",0)
        self.exchange_cards=[]
        self.orbs=[]
        def select(index):
            self.base_currency=index
            self.refresh_home()
        for i,(slug,title) in enumerate([("divine",t("Божественная сфера","Divine Orb")),
                                         ("chaos",t("Сфера хаоса","Chaos Orb")),
                                         ("exalted",t("Сфера возвышения","Exalted Orb"))]):
            exchange.columnconfigure(i,weight=1,uniform="currency")
            card=tk.Frame(exchange,bg=theme.SIDE,highlightthickness=1,takefocus=True,
                          highlightcolor=theme.GLOW,cursor="hand2")
            card.grid(row=0,column=i,sticky="nsew",padx=(0,8 if i<2 else 0))
            card.columnconfigure(1,weight=1)
            icon=tk.Label(card,bg=theme.SIDE)
            icon.grid(row=0,column=0,rowspan=2,padx=(10,6))
            try:
                size=round(58*self.scale)
                with Image.open(lexicon.ASSETS/(slug+"-orb.webp")) as im:
                    art=orbital_art(im,size)
                self.orbs.append(art)
                icon.config(image=art)
            except OSError:
                pass
            amount=tk.Label(card,font=("Segoe UI",18,"bold"),anchor="w")
            amount.grid(row=0,column=1,sticky="ew",pady=(6,0))
            caption=tk.Label(card,text=title,fg=theme.SOFT,font=("Segoe UI",10),anchor="w")
            caption.grid(row=1,column=1,sticky="ew",pady=(0,9))
            def resize(e,icon=icon,caption=caption):
                if e.width<round(229*self.scale):
                    icon.grid_remove()
                    caption.config(padx=5)
                else:
                    icon.grid()
                    caption.config(padx=0)
            card.bind("<Configure>",resize)
            for widget in (card,icon,amount,caption):
                widget.bind("<Button-1>",lambda e,i=i:select(i))
            for key in ("<Return>","<space>"):
                card.bind(key,lambda e,i=i:select(i))
            self.exchange_cards.append((card,icon,amount,caption))
        actions = row(banner,padx=16,pady=(0,14))
        button(actions,t("Подключиться к poe.ninja","Connect to poe.ninja"),self.connect)
        button(actions,t("Обновить цены","Refresh prices"),self.refresh_prices,True).config(
            state="normal" if n.enabled else "disabled")
        button(actions,t("Предмет из буфера","Price clipboard"),self.clip_action)
        button(actions,t("Обмен","Exchange"),self.exchange_panel)
        button(actions,t("Торговля  ↗","Trade  ↗"),self._open_trade)
        strip = row(m,pady=12)
        self.stat_values=[]
        for i,name in enumerate((t("Сессия","Session"),t("Карта","Map"))):
            card = tk.Frame(strip,bg=theme.PANEL,highlightthickness=1,highlightbackground=theme.FIELD)
            card.grid(row=0,column=i,sticky="ew",padx=(0,9 if i==0 else 0))
            strip.columnconfigure(i,weight=1,uniform="stats")
            card.icon=symbol(card,(0xE823,0xE81E)[i],38,theme.VIOLET if not i else theme.ACCENT)
            tk.Label(card,image=card.icon,bg=theme.PANEL,padx=4,pady=4).pack(side="left",padx=(16,2))
            if i==0:
                def pause():
                    self.session.toggle_pause()
                    self.refresh_home()
                self.pause_button=button(card,"",pause,side="right",padx=10)
            label(card,name,10,theme.SOFT,padx=14,pady=(11,2))
            self.stat_values.append(label(card,"",16,theme.INK,True,padx=14,pady=(0,12)))
        round_panel(banner)
        for panel in strip.winfo_children():round_panel(panel)
        self.refresh_home()
        game_header=row(m,pady=(0,5))
        label(game_header,t("В игре","In game"),14,theme.INK,True,side="left")
        button(game_header,t("Настроить клавиши","Edit hotkeys"),self.settings_panel,side="right",padx=0).config(pady=3)
        shortcuts=self.shortcuts=row(m)
        for i,(key,code,info) in enumerate((
            ("price_check",0xE721,t("Оценить предмет","Check hovered item")),
            ("scan",0xE722,t("Оценить по снимку","Scan screen")),
            ("army",0xE7EE,t("Расстановка армии","Army formation")),
            ("temple",0xE825,t("Храм Атзири","Atziri’s Temple")),
            ("loot_new_map",0xE8AB,t("Следующая карта","Next map")),
            ("hide",0xE890,t("Скрыть метки и HUD","Hide labels and HUD")))):
            if not modules.key_works(self.cfg,"hotkey_"+key):
                continue
            if key=="price_check" and not self.cfg["price_check"]:
                info=t("Путевой камень","Waystone")
            i=len(shortcuts.winfo_children())
            col=i%2
            shortcuts.columnconfigure(col,weight=1,uniform="commands")
            tile=tk.Frame(shortcuts,bg=theme.SIDE,cursor="hand2")
            tile.grid(row=i//2,column=col,sticky="ew",padx=(0,9 if not col else 0),pady=4)
            tile.icon=symbol(tile,code,24,theme.ACCENT)
            tk.Label(tile,image=tile.icon,bg=theme.SIDE).pack(side="left",padx=(12,6),pady=7)
            cap=label(tile,self.local(display_hotkey(self.hotkeys["hotkey_"+key])),10,theme.ACCENT,True,side="right",padx=12)
            self._home_keys.append((cap,"hotkey_"+key,""))
            cap.config(bg=theme.FIELD,pady=3,padx=9)
            label(tile,info,10,theme.INK,side="left")
            def launch(event,key=key):
                if key in ("army","temple"):
                    self.open_tool(int(key=="temple"))
                else:
                    self.settings_panel()
            def hover(color,tile=tile,cap=cap):
                for part in (tile,*tile.winfo_children()):
                    if part!=cap:part.config(bg=color)
            tile.bind("<Enter>",lambda e,fn=hover:fn(theme.HOVER))
            tile.bind("<Leave>",lambda e,fn=hover:fn(theme.SIDE))
            for part in (tile,*tile.winfo_children()):
                part.bind("<Button-1>",launch)
        auto=[t(*names) for key,names in (("live_ritual",("Дары","Favours")),("live_runes",("Экспедиция","Expedition"))) if self.cfg[key]]
        suffix=" · "+t(" и "," and ").join(auto)+t(" · один кадр"," · one frame")
        badge=label(m,display_hotkey(self.hotkeys["hotkey_scan"])+suffix if auto else t("Скан наград отключён","Reward scan disabled"),9,theme.SOFT,pady=10)
        if auto:self._home_keys.append((badge,"hotkey_scan",suffix))

    def table(self, headers):
        box = tk.Frame(self.main,bg=theme.BG)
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
        tree.tag_configure("odd",background=theme.SIDE)
        tree.tag_configure("gold",foreground=theme.ACCENT)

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
        prices=row(self.main,pady=(9,0))
        units=("divine","chaos","exalted")
        label(prices,t("Цена от","Price from"),side="left",padx=(0,8))
        field(prices,self.price_min,8)
        label(prices,t("до","to"),side="left",padx=8)
        field(prices,self.price_max,8)
        currency=ttk.Combobox(prices,state="readonly",width=20,values=[
            t("Божественная сфера","Divine Orb"),t("Сфера хаоса","Chaos Orb"),
            t("Сфера возвышения","Exalted Orb")])
        currency.current(units.index(self.price_unit))
        currency.pack(side="left",padx=8)
        def change_unit(_):
            self.price_unit=units[currency.current()]
            self.populate()
        currency.bind("<<ComboboxSelected>>",change_unit)
        def aliases():
            path=filedialog.askopenfilename(parent=self.win,filetypes=[("TSV","*.tsv")],
                title=t("Имя EN и синонимы через табуляцию","English name, tab, aliases"))
            if path:
                try:
                    words=market_filter.read_aliases(Path(path))
                    storage.write(storage.HOME/"aliases.json",words)
                except (ValueError,OSError):
                    messagebox.showerror("Orb Price Vision",t("Нужен TSV в UTF-8. Пример строки: Chaos Orb\tхаоска","Use UTF-8 TSV, e.g. Chaos Orb\tchaos"),parent=self.win)
                    return
                self.aliases=words
                self.populate()
        button(prices,t("Импорт TSV","Import TSV"),aliases)
        button(prices,t("Сбросить всё","Reset all"),self.reset_market,side="right",padx=0)
        self.note=label(self.main,"",9,theme.SOFT,pady=(10,0))
        self.table((t("Предмет","Item"),t("Категория","Category"),t("Цена","Price")))
        watch=row(self.main,side="bottom",pady=3)
        def cycle_watch():
            levels=(0,5,10,20,30)
            self.cfg["watch_change"]=levels[(levels.index(self.cfg["watch_change"])+1)%len(levels)]
            preferences.save(self.cfg)
            alert_button.config(text=title())
            self.check_stars()
        def title():
            pct=self.cfg["watch_change"]
            return self.tr("★ Уведомления ","★ Alerts ")+(f"±{pct}%" if pct else self.tr("выкл","off"))
        alert_button=button(watch,title(),cycle_watch)
        self.chart_days=0
        self.periods={}
        def period(days):
            self.chart_days=days
            for key,btn in self.periods.items():
                btn.config(fg=theme.ACCENT if key==days else theme.INK)
            self.market_trend()
        for days,caption in [(30,t("30 д","30d")),(7,t("7 д","7d")),(1,t("24 ч","24h")),(0,"poe.ninja")]:
            btn=self.periods[days]=button(watch,caption,lambda d=days:period(d),side="right",padx=2)
            btn.config(padx=6,pady=4,fg=theme.ACCENT if not days else theme.INK)
        self.watch_label=label(watch,getattr(self,"watch_summary",""),9,theme.MINT,side="left")
        self.market_chart=tk.Canvas(self.main,bg=theme.PANEL,highlightthickness=0,height=60)
        self.market_chart.pack(fill="x",side="bottom",pady=(6,0))
        self.tree.bind("<<TreeviewSelect>>",self.market_trend)
        self.tree.bind("<Double-1>",self.star)
        self.tree.bind("<Return>",self.star)
        self.populate()
        self.check_stars()

    def market_trend(self,event=None):
        if self.page!=1 or not self.market_chart.winfo_exists():
            return
        c=self.market_chart
        c.delete("all")
        selection=self.tree.selection()
        text=self.tr("Выберите предмет, чтобы посмотреть динамику цены","Select an item for its price trend")
        if selection and self.market_snapshot and int(selection[0])<len(self.results):
            name=self.results[int(selection[0])][0]
            text=self.item_title(name)[:35]
            if self.chart_days:
                import price_watch,time
                now=time.time()
                points=price_watch.history(self.cfg["profile"],self.cfg["league"],name,self.chart_days,now)
                if points:
                    change=points[-1][1]/points[0][1]-1
                    text+=f" · {points[-1][1]:.4g} div · "+(f"{change:+.1%}" if len(points)>1 else self.tr("Первая точка","First sample"))
                    values=[p for _,p in points]
                    low,high=min(values),max(values)
                    color=theme.MINT if change>=0 else theme.VIOLET
                    width=min(310,c.winfo_width()*.37)
                    coords=[(c.winfo_width()-18-width*(now-stamp)/(86400*self.chart_days),
                             30 if low==high else 49-38*(price-low)/(high-low)) for stamp,price in points]
                    if len(coords)>1:c.create_line(*coords,fill=color,width=2)
                    x,y=coords[-1]
                    c.create_oval(x-3,y-3,x+3,y+3,fill=color,outline="")
                else:
                    text=self.tr("Добавьте в избранное двойным щелчком. История копится при обновлении цен.",
                                 "Double-click to favourite. History builds up on price refresh.")
                c.create_text(14,30,anchor="w",fill=theme.INK,text=text,font=("Segoe UI",10,"bold"))
                return
            previous=getattr(self.ninja,"previous",None)
            old=previous.lookup(name) if previous and previous.league==self.market_snapshot.league else None
            if old:
                text+=self.tr("   ·   с обновления ","   ·   since refresh ")+f"{self.results[int(selection[0])][2]/old-1:+.1%}"
            points=self.market_snapshot.trends.get(name.lower(),[])
            samples=[(i,p) for i,p in enumerate(points) if p is not None]
            if len(samples)>1:
                values=[p for _,p in samples]
                color=theme.MINT if values[-1]>=0 else "#ff96b0"
                text+=self.tr("   ·   7 дней","   ·   7 days")+f"   {values[-1]:+.1f}%"
                width=min(310,c.winfo_width()*.37)
                prev=None
                for i,p in samples:
                    x=c.winfo_width()-width-18+width*i/(len(points)-1)
                    y=30 if max(values)==min(values) else 48-36*(p-min(values))/(max(values)-min(values))
                    if prev and i==prev[0]+1:
                        c.create_line(*prev[1:],x,y,fill=color,width=2)
                    c.create_oval(x-3,y-3,x+3,y+3,fill=color,outline="")
                    prev=i,x,y
            else:
                text+=self.tr("   ·   Нет истории цен","   ·   No price history")
        c.create_text(14,30,anchor="w",fill=theme.INK,text=text,font=("Segoe UI",10,"bold"))

    def reset_market(self):
        for var in (self.query,self.price_min,self.price_max):
            var.set("")
        if self.search_job:
            self.win.after_cancel(self.search_job)
            self.search_job=None
        self.price_unit="divine"
        self.category.set("∗")
        self.favorite_only=False
        self.cached.pop(1,None)
        self.render()

    def toggle_filter(self):
        self.cached.pop(1,None)
        self.favorite_only=not self.favorite_only
        self.render()

    def favorites(self):
        return storage.HOME / ("stars-"+storage.key(self.cfg["profile"])+".json")

    def star(self,event):
        if self.page!=1:
            return
        if self.tree.selection() and (event.keysym=="Return" or self.tree.identify_row(event.y)):
            name=self.results[int(self.tree.selection()[0])][0]
            stars=set(storage.read(self.favorites(),[]))
            stars.symmetric_difference_update({name})
            storage.write(self.favorites(),sorted(stars))
            self.check_stars()
            self.populate()

    def labels_page(self):
        t,cfg,m=self.tr,self.cfg,self.main
        units=[self.units()[c] for c in price_floor.CURRENCIES]
        rows=[]
        def limit(title,value,key):
            line=row(m,theme.PANEL,pady=2)
            unit=ttk.Combobox(line,values=units,state="readonly",width=6)
            unit.current(price_floor.CURRENCIES.index(value[1]))
            unit.pack(side="right",padx=(6,14))
            amount=tk.StringVar(value=f"{value[0]:g}")
            field(line,amount,8)
            line.winfo_children()[-1].pack(side="right",ipady=4)
            label(line,title,10,side="left",padx=14,pady=9)   # last, so a narrow window cuts the text and not the fields
            rows.append((key,amount,unit))
        label(m,t("Кнопки под тайником","Buttons under the stash"),14,theme.INK,True,pady=(0,4))
        for i,value in enumerate(cfg["stash_floors"]):
            limit(t(f"Кнопка {i+1}: показывать предметы от",f"Button {i+1}: show items from"),value,"stash_floors")
        label(m,t("Что показывать","What to show"),14,theme.INK,True,pady=(12,4))
        limit(t("Рамка вокруг предметов в тайнике от (0 — без рамки)","Frame around stash items from (0 for none)"),cfg["stash_glow"],"stash_glow")
        limit(t("Награды Ритуала от (0 — все)","Ritual rewards from (0 for all)"),cfg["ritual_floor"],"ritual_floor")
        line=row(m,theme.PANEL,pady=2)
        trend=tk.StringVar(value=f"{cfg['trend_from']}")
        field(line,trend,8)
        line.winfo_children()[-1].pack(side="right",ipady=4,padx=14)
        label(line,t("Стрелка ▲▼ при изменении цены за 7 дней от, % (0 — нет)","Arrow ▲▼ when the price moved in 7 days by, % (0 for none)"),10,side="left",padx=14,pady=9)
        line=row(m,theme.PANEL,pady=2)
        style=ttk.Combobox(line,values=[t("Текст","Text"),t("Иконка","Icon"),t("Иконка и текст","Icon and text")],state="readonly",width=16)
        style.current(coins.STYLES.index(cfg["price_style"]))
        style.pack(side="right",padx=14)
        label(line,t("Валюта на ценниках","Currency on the labels"),10,side="left",padx=14,pady=9)
        each=tk.BooleanVar(value=cfg["stash_per_unit"])
        tk.Checkbutton(m,text=t("Цена за штуку, а не за всю стопку","Price of one item instead of the stack"),variable=each,bg=theme.BG,fg=theme.INK,selectcolor=theme.FIELD,
                       activebackground=theme.BG,activeforeground=theme.ACCENT,font=("Segoe UI",10)).pack(anchor="w",pady=6)
        def number(var):
            return float(var.get().replace(",",".").strip() or 0)
        def save():
            try:
                found={"stash_floors":[]}
                for key,amount,unit in rows:
                    value=[number(amount),price_floor.CURRENCIES[unit.current()]]
                    if not preferences.limit(value) or key=="stash_floors" and not value[0]:
                        raise ValueError
                    if key=="stash_floors":
                        found[key].append(value)
                    else:
                        found[key]=value
                found["trend_from"]=int(number(trend))
                if not 0<=found["trend_from"]<=1000:
                    raise ValueError
            except (ValueError,OverflowError):
                messagebox.showerror("Orb Price Vision",t("Введите положительные числа. Ноль можно только там, где это написано.","Enter positive numbers. Zero works only where it says so."),parent=self.win)
                return
            cfg.update(found,currency_icons=style.current()!=0,stash_per_unit=each.get(),price_style=coins.STYLES[style.current()])
            preferences.save(cfg)
            self.hide()
            if hasattr(self,"live"):
                self.live.pause()
            note.config(text=t("Сохранено","Saved"))
        bar=row(m,pady=(4,0))
        button(bar,t("Сохранить","Save"),save,True)
        note=label(bar,"",10,theme.MINT,side="left",padx=8)

    def deals_page(self):
        """Best currency to buy or sell one item; asks poe.ninja only about the item the player picks."""
        t,m,n=self.tr,self.main,self.ninja
        if not self.cfg["deals"]:
            button(row(m),t("Включить обмен","Enable exchange"),lambda:(self.set_module("deals",True),self.render()),True)
            return
        label(m,t("Выберите предмет: программа сравнит, за какую валюту его дешевле купить и выгоднее продать.","Pick an item to see which currency buys it cheapest and sells it best."),9,theme.SOFT,pady=(0,8))
        query=tk.StringVar()
        bar=row(m)
        field(bar,query,16,fill="x",expand=True)
        body=tk.Frame(m,bg=theme.BG)
        body.pack(fill="both",expand=True,pady=12)
        box=tk.Listbox(body,width=34,bg=theme.PANEL,fg=theme.INK,selectbackground=theme.SELECT,selectforeground=theme.INK,relief="flat",highlightthickness=0,
                       activestyle="none",exportselection=False,font=("Segoe UI",10))
        scroll=ttk.Scrollbar(body,command=box.yview)
        box.config(yscrollcommand=scroll.set)
        box.pack(side="left",fill="y")
        scroll.pack(side="left",fill="y")
        out=tk.Frame(body,bg=theme.BG)
        out.pack(side="left",fill="both",expand=True,padx=(16,0))
        stars=set(storage.read(self.favorites(),[]))
        items=[(name,cat) for cat in EXCHANGE_CATEGORIES for name,_ in (n._cache.categories.get(cat,[]) if n._cache else [])]
        items.sort(key=lambda i:(i[0] not in stars,lexicon.fold(self.item_title(i[0]))))
        shown=[]
        def search(*_):
            shown[:]=[i for i in items if lexicon.matches(lexicon.fold(query.get()),i[0])]
            box.delete(0,"end")
            box.insert("end",*(("★ " if name in stars else "  ")+self.item_title(name) for name,_ in shown))
        def say(text,color=None):
            for old in out.winfo_children():
                old.destroy()
            label(out,text,10,color or theme.SOFT).config(wraplength=int(420*self.scale))
        def pick(_):
            if not box.curselection():
                return
            name,cat=shown[box.curselection()[0]]
            self.deal=name
            if not n.enabled:
                say(t("Для этой вкладки нужны цены из сети. Подключите poe.ninja на вкладке «Обзор».","This page needs online prices. Connect poe.ninja on the Overview page."))
                return
            say(t("Загрузка курсов…","Loading rates…"))
            def load():
                try:
                    result=deals.ways(deals.pairs(n.league,cat,name),n.prices().rates)
                except Exception as exc:
                    logging.warning("Exchange rates: %s",exc)
                    result=None
                self.root.after(0,lambda:out.winfo_exists() and self.deal==name and show(name,result))
            threading.Thread(target=load,daemon=True).start()
        def show(name,result):
            if not result:
                say(t("Не удалось получить курсы этого предмета. Попробуйте позже.","Could not get the rates of this item. Try again later.") if result is None else
                    t("По этому предмету нет сделок.","This item has no trades."))
                return
            say(self.item_title(name),theme.INK)
            out.winfo_children()[0].config(font=("Segoe UI",15,"bold"))
            busy=[r for r in result if not r["thin"]]
            if len(busy)>1:
                best,last=busy[0],busy[-1]
                unit=lambda r:self.units()[r["currency"]]
                label(out,t(f"Купить дешевле за {unit(best)}, продать выгоднее за {unit(last)}",f"Buy for {unit(best)}, sell for {unit(last)}"),11,theme.MINT,True,pady=(4,0))
                label(out,t(f"Разница {last['over']:.0%}",f"Difference {last['over']:.0%}"),10,theme.SOFT)
            for r in result:
                line=row(out,theme.PANEL,pady=3)
                label(line,self.local(f"{r['rate']:.4g} {r['currency']}"),13,theme.ACCENT,True,side="left",padx=14,pady=9)
                label(line,t("мало сделок","few trades") if r["thin"] else t("дешевле всего","cheapest") if r is result[0] else f"+{r['over']:.0%}",10,
                      theme.SOFT if r["thin"] else theme.MINT if r is result[0] else theme.INK,True,side="right",padx=14)
                label(line,self.local(f"= {r['cost']:.4g} div"),10,theme.SOFT,side="left")
            label(out,t("Это средние курсы poe.ninja, а не заказы в игре. Обмен вашей валюты на нужную посчитан по среднему курсу. Перед сделкой сверьтесь с биржей: маленькую разницу съест курс самой сделки.",
                        "These are poe.ninja averages, not orders in the game. Getting the needed currency is counted at the average rate. Check the in-game exchange first: a small difference is easily lost in the deal itself."),9,theme.SOFT,pady=8).config(wraplength=int(420*self.scale))
        query.trace_add("write",search)
        box.bind("<<ListboxSelect>>",pick)
        search()
        say(t("Избранное с вкладки «Рынок» стоит первым.","Favourites from the Market page come first.") if items else t("Цен пока нет. Подключите poe.ninja на вкладке «Обзор».","No prices yet. Connect poe.ninja on the Overview page."))

    def welcome(self):
        t,c,m=self.tr,self.cfg,self.main
        def finish():
            self.cfg["welcomed"]=True
            preferences.save(self.cfg)
            self.render(0)
        button(row(m,side="bottom"),t("Готово","Done"),finish,True)   # first, so it is never cut off
        def setup(**change):
            if self.configure_app({**self.cfg,**change}):
                self.render(10)
        def step(number,done,title,about,choices):
            card=row(m,theme.PANEL,pady=4)
            label(card,("✓  " if done else f"{number}.  ")+title,12,theme.MINT if done else theme.INK,True,padx=14,pady=(8,0))
            label(card,about,9,theme.SOFT,padx=14)
            bar=row(card,padx=14,pady=(4,9))
            for text,fn,active in choices:
                button(bar,text,fn,active)
        step(1,False,t("Язык","Language"),t("Язык программы. Текст в игре читается на нём же, другой можно выбрать в настройках.","The language of the program and of the game text; a different game language is in Settings."),
             [(name,lambda k=k:setup(lang=k),c["lang"]==k) for k,name in (("ru","Русский"),("en","English"))])
        step(2,False,t("Лига","League"),t("Для какой лиги показывать цены.","The league to price for."),
             [(self.league_title(k),lambda k=k:setup(league=k),c["league"]==k) for k in ("Conquerors of Wraeclast","Standard","Hardcore")])
        step(3,c["network"],t("Цены","Prices"),t("Цены и значки берутся с poe.ninja. Снимки экрана остаются на этом ПК.","Prices and icons come from poe.ninja. Screens stay on this PC."),
             [] if c["network"] else [(t("Подключить poe.ninja","Connect poe.ninja"),lambda:setup(network=True),True)])
        step(4,bool(c["map_area"]),t("Область карты","Map area"),t("Нужна только для модов карт. Зайдите на карту и обведите список свойств. Можно сделать позже на вкладке «Моды карт».","Only for map modifiers. Enter a map and frame the modifier list. Can be done later on the Map mods page."),
             [(t("Выбрать область на карте","Mark the list on a map"),self.pick_map_area,not c["map_area"])])
        keys=lambda k:self.local(display_hotkey(self.hotkeys[k]))
        label(m,t(f"В игре: {keys('hotkey_scan')} — цены в тайнике, {keys('hotkey_price_check')} — цена предмета под курсором, {keys('hotkey_hide')} — скрыть. Игра должна быть в окне без рамки.",
                  f"In game: {keys('hotkey_scan')} prices the stash, {keys('hotkey_price_check')} the item under the cursor, {keys('hotkey_hide')} hides. Run the game in borderless mode."),10,theme.INK,pady=8).config(wraplength=max(400,self.win.winfo_width()-320))

    def panel_settings(self):
        for w in self.main.winfo_children()[1:]:
            w.destroy()
        t,cfg=self.tr,self.cfg
        bar=row(self.main,pady=(0,8))
        button(bar,t("‹ Палитра","‹ Colours"),lambda:self.render(6))
        label(bar,t("Масштаб","Scale"),11,theme.INK,True,side="left",padx=8)
        self.zoom=zoom=tk.IntVar(self.win,cfg["ui_scale"])
        def slider(parent,var,start,end):
            tk.Scale(parent,from_=start,to=end,resolution=1,variable=var,orient="horizontal",
                     length=round(170*self.scale),bg=parent["bg"],fg=theme.INK,showvalue=False,
                     troughcolor=theme.FIELD,activebackground=theme.ACCENT,bd=0,highlightthickness=0,
                     sliderlength=16).pack(side="left",padx=6)
            value=label(parent,"",10,theme.ACCENT,True,side="left")
            value.configure(width=6)
            def display(*args):value.config(text=f"{var.get()}%")
            var.trace_add("write",display)
            display()
        slider(bar,zoom,70,150)
        def check(parent,title,on):
            var=tk.BooleanVar(self.win,on)
            tk.Checkbutton(parent,text=title,variable=var,fg=theme.INK,bg=parent["bg"],
                activebackground=parent["bg"],activeforeground=theme.VIOLET,selectcolor=theme.FIELD,
                font=("Segoe UI",10),bd=0).pack(side="right",padx=6)
            return var
        motion=check(bar,t("Переходы","Transitions"),cfg["motion"])
        head=row(self.main,pady=(0,5))
        label(head,t("Прозрачность окон","Window opacity"),12,theme.VIOLET,True,side="left")
        compact=check(head,t("Компактный HUD","Compact HUD"),cfg["compact"])
        self.opacity_controls=alpha={}
        self.pin_controls=pins={}
        for key,(ru,en) in zip(("hud",*preferences.PANELS),[
                ("Оценка и HUD","Price HUD"),("Приложение","Main window"),("Ценники","Labels"),
                ("Награды","Rewards"),("Моды карты","Map mods"),("Пороги цен","Price bar"),
                ("Армия","Army"),("Храм","Temple")]):
            line=row(self.main,theme.PANEL,pady=2)
            label(line,t(ru,en),10,theme.INK,True,side="left",padx=12,pady=6).config(width=17)
            default=round(cfg["opacity"]*100) if key in ("hud","map") else 100
            alpha[key]=tk.IntVar(self.win,cfg["panel_alpha"].get(key,default))
            slider(line,alpha[key],40,100)
            if key!="labels":
                title=t("Поверх окон","Always on top") if key=="window" else t("Закрепить","Lock")
                pins[key]=check(line,title,cfg["locked"] if key=="hud" else key in cfg["pinned"])
        label(self.main,t("Удерживайте Alt для перемещения. Панели армии и храма тяните за левый край.",
                          "Hold Alt to move panels. Drag army and temple controls by their left grips."),9,theme.SOFT,pady=5)
        def apply():
            data=dict(cfg,ui_scale=zoom.get(),motion=motion.get(),compact=compact.get(),
                opacity=alpha["hud"].get()/100,locked=pins["hud"].get(),
                panel_alpha={k:v.get() for k,v in alpha.items() if k!="hud"},
                pinned=[k for k in preferences.PANELS if k in pins and pins[k].get()])
            if self.configure_app(data):
                self.style_widgets()
                sw,sh=self.win.winfo_screenwidth(),self.win.winfo_screenheight()
                width,height=min(round(1140*self.scale),sw-40),min(max(640,round(754*self.scale)),sh-90)
                self.win.minsize(min(width,round(820*self.scale)),min(height,max(620,round(600*self.scale))))
                self.win.geometry(f"{width}x{height}")
                self.render(6)
                self.panel_settings()
        bar=row(self.main)
        self.apply_panels=button(bar,t("Применить","Apply"),apply,True)
        button(bar,t("Сбросить позиции","Reset positions"),self.reset_position)

    def themes(self):
        button(row(self.main,pady=(0,10)),self.tr("Окна, масштаб и HUD","Windows, scale and HUD"),self.panel_settings,True)
        t,cfg=self.tr,self.cfg
        label(self.main,t("Меняется сразу: окно, панели и метки в игре. Выбор хранится в профиле.","Changes at once: window, panels and labels in game. The choice is kept in the profile."),9,theme.SOFT,pady=(0,8))
        grid=row(self.main)
        for i,(name,(ru,en,bg,side,panel,_,accent,ink,soft,good)) in enumerate(theme.PALETTES.items()):
            current=name==cfg["theme"]
            # A real button keeps Tab and Space working; the picture under it shows the palette itself.
            card=tk.Frame(grid,bg=side,highlightthickness=2,highlightbackground=accent if current else theme.FIELD)
            card.grid(row=i//3,column=i%3,sticky="ew",padx=(0,10),pady=(0,10))
            grid.columnconfigure(i%3,weight=1,uniform="themes")
            pick=tk.Button(card,text=("✓  " if current else "")+t(ru,en),bg=side,fg=ink,activebackground=panel,activeforeground=accent,relief="flat",bd=0,
                           anchor="w",padx=12,pady=8,cursor="hand2",font=("Segoe UI",12,"bold"),command=lambda name=name:self.set_theme(name,""))
            pick.pack(fill="x")
            colors=row(card,padx=12,pady=(2,12))
            for color in (bg,panel,accent,good,soft):
                tk.Frame(colors,bg=color,width=26,height=18,highlightthickness=1,highlightbackground=soft).pack(side="left",padx=(0,5))
        label(self.main,t("Основной цвет","Accent colour"),14,theme.INK,True,pady=(10,6))
        bar=row(self.main)
        tk.Frame(bar,bg=theme.ACCENT,width=40,height=34).pack(side="left",padx=(0,10))
        button(bar,t("Выбрать свой","Choose your own"),self.pick_accent,not cfg["accent"])
        if cfg["accent"]:
            button(bar,t("Как в теме","From the theme"),lambda:self.set_theme(cfg["theme"],""))
        label(self.main,t("Слишком тёмный цвет осветляется, чтобы текст читался. Цвета опасности модов и ценных находок от темы не зависят.",
                          "A colour that is too dark is lightened to stay readable. Danger and top price colours do not depend on the theme."),9,theme.SOFT,pady=8).config(wraplength=max(400,self.win.winfo_width()-320))

    def pick_accent(self):
        color=colorchooser.askcolor(theme.ACCENT,parent=self.win,title=self.tr("Основной цвет","Accent colour"))[1]
        if color:
            self.set_theme(self.cfg["theme"],color)

    def set_theme(self,name,accent):
        self.cfg.update(theme=name,accent=accent)
        preferences.save(self.cfg)
        self.apply_theme()
        self.render()

    def map_mods(self):
        t=self.tr
        bar=row(self.main)
        field(bar,self.mod_query,16,fill="x",expand=True)
        titles=[t("Все разделы","All sections"),*(t(*names) for names in map_info.GROUPS.values())]
        group=ttk.Combobox(bar,state="readonly",values=titles,width=20)
        group.current(self.mod_group)
        group.pack(side="left",padx=8)
        def choose(_):
            self.mod_group=group.current()
            self.populate()
        group.bind("<<ComboboxSelected>>",choose)
        button(bar,t("Сбросить всё","Reset all"),self.reset_mods,padx=0)
        self.note=label(self.main,"",9,theme.SOFT,pady=(10,0))
        place=row(self.main,side="bottom",pady=(8,0))
        area=self.cfg["map_mods"] and self.cfg["map_area"]
        if self.cfg["map_mods"]:
            button(place,t("Выбрать область на карте","Mark the list on a map"),self.pick_map_area,not area)
        else:
            button(place,t("Включить модуль","Enable module"),lambda:(self.set_module("map_mods",True),self.render()),True)
        if area:
            button(place,t("Передвинуть","Move"),self.move_map)
            button(place,t("Убрать","Remove"),lambda:self.set_map_area([]))
        self.map_state=label(place,t("Панель на карте выключена","Panel on maps is off"),9,theme.SOFT,side="left",padx=8)
        tools=row(self.main,side="bottom")
        button(tools,t("Показывать","Show"),lambda:self.set_mods(hide=False))
        button(tools,t("Исключить","Exclude"),lambda:self.set_mods(hide=True))
        for level in map_info.LEVELS:
            button(tools,str(level),lambda level=level:self.set_mods(level=level),padx=(0,3)).config(fg=map_info.COLORS[level])
        self.now=tk.Frame(self.main,bg=theme.PANEL,padx=12,pady=8) if area else None
        if self.now:
            self.now.pack(side="right",anchor="n",padx=(12,0),pady=12)
        self.table((t("Свойство","Modifier"),t("Раздел","Section"),t("Опасность","Danger")))
        self.tree.config(selectmode="extended")
        for column,width in enumerate((270,120,170)):
            self.tree.column(str(column),width=width)
        for level,color in enumerate(map_info.COLORS):
            self.tree.tag_configure(f"level{level}",foreground=color)
        self.tree.tag_configure("hidden",foreground=theme.DIM)
        self.tree.bind("<Double-1>",lambda e:self.tree.identify_row(e.y) and self.set_mods())
        self.tree.bind("<space>",lambda e:self.set_mods())
        for level in map_info.LEVELS:
            self.tree.bind(str(level),lambda e,level=level:self.set_mods(level=level))
        self.populate()

    def show_current(self):
        """The modifiers of the current map beside the table, updated while the game runs."""
        if self.page!=5 or not self.now or not self.now.winfo_exists():
            return
        for widget in self.now.winfo_children():
            widget.destroy()
        t=self.tr
        label(self.now,t("Текущая карта","Current map"),12,theme.ACCENT,True,pady=(0,6))
        keys=self.local(display_hotkey(self.hotkeys["hotkey_map"]))
        self.map_state.config(text=t("Скрыта в игре\nПоказать: ","Hidden in game\nShow: ")+keys if hasattr(self,"watch") and self.watch.hidden else
                              t("Alt в игре: передвинуть за ✥\nСкрыть: ","Alt in game: drag by ✥\nHide: ")+keys)
        mods=self.watch.mods() if hasattr(self,"watch") else {}
        groups=map_info.shown(map_info.Waystone(mods=mods),self.cfg)
        if groups:
            self.draw_compact(self.now,groups)
            for widget in self.now.winfo_children():
                if isinstance(widget,tk.Label):
                    widget.config(wraplength=230)  # a long boss name must not squeeze the table
        else:
            label(self.now,t("Все найденные свойства исключены.","Every modifier found is excluded.") if mods else
                  t("Пока не прочитана. Откройте в игре список свойств карты.","Not read yet. Open the map modifier list in the game."),9,theme.SOFT).config(wraplength=190)

    def set_mods(self,hide=None,level=None):
        """Change the selected modifiers; without arguments each one is switched on or off."""
        picked=set(self.tree.selection())
        if not picked:
            return
        if level is None:
            hidden=set(self.cfg["map_hidden"])
            self.cfg["map_hidden"]=sorted(hidden^picked if hide is None else hidden|picked if hide else hidden-picked)
        else:
            self.cfg["map_levels"]={**self.cfg["map_levels"],**dict.fromkeys(picked,level)}
        preferences.save(self.cfg)
        self.populate()

    def reset_mods(self):
        if messagebox.askyesno("Orb Price Vision",self.tr("Вернуть исходный список и опасность всех свойств?","Restore the original list and danger of every modifier?"),parent=self.win):
            self.cfg.update(map_hidden=[],map_levels={})
            preferences.save(self.cfg)
            self.populate()

    def populate_mods(self):
        t,cfg=self.tr,self.cfg
        query,groups=lexicon.fold(self.mod_query.get()),list(map_info.GROUPS)
        hidden=set(cfg["map_hidden"])
        rows=[(m,map_info.level(cfg,m.id)) for m in map_info.MODS.values()
              if (query in lexicon.fold(m.ru) or query in lexicon.fold(m.en)) and self.mod_group in (0,groups.index(m.group)+1)]
        order=(lambda r:lexicon.fold(r[0].text(cfg["lang"])),lambda r:(groups.index(r[0].group),-r[1]),lambda r:r[1])[self.sort_column]
        rows.sort(key=order,reverse=self.desc)
        picked,scroll=self.tree.selection(),self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        for m,level in rows:
            off=m.id in hidden
            silent=m.group=="boss" and not level
            self.tree.insert("","end",iid=m.id,values=(("✕   " if off else "–   " if silent else "✓   ")+m.text(cfg["lang"]),t(*map_info.GROUPS[m.group]),
                             t("исключено","excluded") if off else t("не предупреждать","no warning") if silent else f"{level}   {t(*map_info.LEVEL_NAMES[level])}"),tags=("hidden" if off else f"level{level}",))
        self.tree.selection_set([k for k in picked if self.tree.exists(k)])
        self.tree.yview_moveto(scroll)
        total=[m.id for m in map_info.MODS.values() if m.group!="boss"]
        on=len(set(total)-hidden)
        self.note.config(text=t("Цифра 1–4 — предупреждать на картах с этим боссом, 0 — не предупреждать","1–4 to be warned on maps with this boss, 0 for no warning")
                         if self.mod_group==groups.index("boss")+1 else
                         t(f"Показывается {on} из {len(total)}\nДвойной щелчок или пробел — исключить или вернуть, 0–4 — опасность",
                           f"Showing {on} of {len(total)}\nDouble click or Space to exclude or restore, 0–4 for danger"))
        self.show_current()

    def market_criteria(self):
        return (lexicon.fold(self.query.get()),self.category.get(),self.price_min.get(),
                self.price_max.get(),self.price_unit,self.favorite_only)

    def populate(self):
        if self.page==5:
            self.populate_mods()
            return
        if self.page!=1:
            return
        n,t=self.ninja,self.tr
        self.market_snapshot=n._cache
        rates=self.market_snapshot.rates if self.market_snapshot else {}
        stars=set(storage.read(self.favorites(),[]))
        criteria=self.market_criteria()
        q,cat=criteria[:2]
        changed=criteria!=getattr(self,"last_criteria",None)
        self.last_criteria=criteria
        try:
            limits=market_filter.bounds(*criteria[2:5],rates)
            rows=list(market_filter.select(self.market_snapshot.categories if self.market_snapshot else {},
                                           q,cat,stars,self.favorite_only,limits,self.aliases))
            self.note.config(fg=theme.SOFT,text=f"{len(rows)}   ·   "+t("Поиск по словам RU/EN • Двойной щелчок — в избранное","RU/EN keyword search • Double click to toggle favourite")+"    ·    "+self.local(n.age_text()))
        except ValueError as exc:
            rows=[]
            errors={"number":t("Введите неотрицательную цену, например 0,5","Enter a non-negative price, for example 0.5"),
                    "order":t("Минимум превышает максимум","Minimum exceeds maximum"),
                    "rate":t("Нет курса этой сферы. Обновите цены или выберите божественные сферы.","Rate unavailable. Refresh prices or choose Divine Orbs.")}
            self.note.config(fg=theme.ACCENT,text=errors[str(exc)])
        self.results=sorted(rows,key=lambda a:lexicon.fold(self.item_title(a[0])) if self.sort_column==0 else self.local(a[1]) if self.sort_column==1 else a[2],reverse=self.desc)
        self.market_state=self.tree,self.note,self.results,self.desc,self.sort_column
        scroll=self.tree.yview()[0] if self.tree.get_children() else 0
        self.tree.delete(*self.tree.get_children())
        # Avoid running the full sentence translator for every cell.
        units=self.units()
        categories={c:self.local(c) for c in {r[1] for r in rows}}
        for i,(name,c,val) in enumerate(self.results):
            fav=name in stars
            if limits!=(None,None):
                unit={"divine":"div","chaos":"chaos","exalted":"ex"}[self.price_unit]
                number=f"{val*rates.get(self.price_unit,1):.6g}" if unit!="div" else f"{val:.6g}"
                if self.cfg["lang"]=="ru":
                    number=number.replace(".",",")
                price=number+" "+units.get(unit,unit)
            else:
                number,sep,unit=format_price(val,rates).partition(" ")
                price=number+sep+units.get(unit,unit)
            self.tree.insert("","end",iid=str(i),
                             values=(("★  " if fav else "")+self.item_title(name),categories[c],price),
                             tags=("odd" if i%2 else "", "gold" if fav else ""))
        if scroll and not changed and not q:
            self.tree.yview_moveto(scroll)
        self.market_trend()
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
        label(m,t("Для нового профиля введите имя и сохраните. Выбор из списка сразу загрузит профиль.","Enter a new name to save a profile. Selecting a saved name loads it immediately."),9,theme.SOFT)
        variables={}
        short=row(m,pady=(8,0))
        label(short,t("Сокращения в ценах","Price abbreviations"),side="left")
        for k,title in (("short_chaos",t("Хаос","Chaos")),("short_exalted",t("Возв.","Exalted")),("short_divine",t("Бож.","Divine"))):
            label(short,title,10,theme.SOFT,side="left",padx=(12,6))
            variables[k]=tk.StringVar(value=c[k])
            field(short,variables[k],6)
        options=row(m,theme.PANEL,pady=8)
        for i,(k,title) in enumerate([
            ("compact",t("Компактная панель","Compact panel")),("locked",t("Закрепить панель","Lock panel")),
            ("through",t("Пропускать клики","Click through")),("hide_on_click",t("Скрывать метки по клику","Hide labels on click")),
            ("show_scan_panel",t("Сводка сканирования","Scan summary")),("stash_labels",t("Подписи цен","Price labels")),
            ("currency_icons",t("Иконки сфер вместо текста в игре","Orb icons instead of text in game")),
            ("stash_labels_unrecognized",t("Отмечать неизвестные","Mark unknown items")),("network",t("Цены и проверка обновлений","Prices and update checks")),
            ("guest_trade",t("Автопоиск на рынке","Auto-search trade"))]):
            v=variables[k]=tk.BooleanVar(value=c[k])
            tk.Checkbutton(options,text=title,variable=v,bg=theme.PANEL,fg=theme.INK,selectcolor=theme.FIELD,activebackground=theme.PANEL,
                           activeforeground=theme.ACCENT,font=("Segoe UI",10)).grid(row=i//2,column=i%2,sticky="w",padx=12,pady=1)
            options.columnconfigure(i%2,weight=1)
        for k,title,lo,hi in [("opacity",t("Видимость, %","Opacity, %"),40,100),("size",t("Размер шрифта","Font size"),8,18),("label_timeout_seconds",t("Автоскрытие, с (0 — выкл.)","Timeout, s (0 off)"),0,120)]:
            line=row(m)
            label(line,title,10,theme.SOFT,side="left").config(width=26)
            v=variables[k]=tk.IntVar(value=round(c[k]*100) if k=="opacity" else c[k])
            tk.Scale(line,from_=lo,to=hi,variable=v,orient="horizontal",bg=theme.BG,fg=theme.ACCENT,highlightthickness=0,
                     troughcolor=theme.FIELD,activebackground=theme.ACCENT,bd=0).pack(fill="x",expand=True)
        auto=tk.BooleanVar(value=desktop.startup())
        if getattr(sys,"frozen",False):
            tk.Checkbutton(m,text=t("Запускать при входе в Windows","Start when signing in"),variable=auto,bg=theme.BG,fg=theme.INK,selectcolor=theme.FIELD,activebackground=theme.BG,activeforeground=theme.ACCENT,font=("Segoe UI",10)).pack(anchor="w",pady=6)
        def apply():
            data={**c,**{k:v.get() for k,v in variables.items()}, "lang":["ru","en"][lang.current()],"ocr_lang":["auto","ru","en"][ocr_lang.current()],"profile":profiles.get(profile.get(),{}).get("profile","Main" if profile.get()==self.profile_title("Main") else profile.get()),"league":leagues.get(league.get(),league.get())}
            data["label_timeout_enabled"]=data["label_timeout_seconds"]>0
            if data["currency_icons"]!=c["currency_icons"]:
                data["price_style"]="icon" if data["currency_icons"] else "text"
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
        self.cfg.update(position=[],map_pos=[],ritual_pos=[],bar_pos=[],army_pos=[],temple_pos=[],expedition_pos=[])
        preferences.save(self.cfg)
        if hasattr(self,"live"):
            self.live.pause()
        if hasattr(self,"watch"):
            self.watch.hide()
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
        box=row(self.main,theme.PANEL,pady=(0,16))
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
        for title,text in [("Orb Price Vision","3.4.2   /   Windows x64"),(t("Распознавание Windows","Windows OCR"),ocr),("poe.ninja",self.local(self.ninja.status+"   /   "+self.ninja.age_text())),
                           (t("Предметы","Items"),len(self.ninja._cache.by_name) if self.ninja._cache else 0),
                           (t("Значки","Icons"),icons),
                           (t("Горячие клавиши","Hotkeys"),f"{len(self._hotkey_handles)} / {sum(bool(v) for v in self.hotkeys.values())}")]:
            line=row(box,padx=15,pady=7)
            label(line,title,10,theme.SOFT,side="left").config(width=22)
            label(line,str(text),10,theme.ACCENT,True,side="left")
        from opv_metrics import summary
        perf=row(self.main,theme.PANEL,pady=(0,8))
        label(perf,t("Медиана / P95   ·   из кэша / всего (до 100 замеров)","Median / P95   ·   cached / total (last 100)"),10,theme.SOFT,padx=12,pady=4)
        for key,title in [("battle",t("Армия","Army")),("temple",t("Маршрут","Route")),("scan",t("Храм","Temple")),("rewards",t("Награды","Rewards"))]:
            line=row(perf,padx=12,pady=1)
            label(line,title,10,theme.SOFT,side="left").config(width=14)
            label(line,summary(key),10,theme.ACCENT,side="left")
        label(self.main,t("Как пользоваться","Getting started"),14,theme.INK,True,pady=8)
        text=t("Откройте PoE 2 в окне без рамки. В настройках укажите язык текста игры. Наведите мышь и нажмите клавишу оценки. Для сканирования откройте награды или тайник. Первый запуск загружает значки. Для чтения текста нужен компонент распознавания Windows на языке игры. Список клавиш доступен слева. F9 может конфликтовать с Exiled Exchange 2.",
               "Choose the game text language in Settings and use borderless mode. Hover and press the price key, or scan a stash or reward window. First scan downloads icons. Install Windows OCR for the selected language. See Hotkeys on the left. F9 may conflict with Exiled Exchange 2.")
        label(self.main,text,10,theme.SOFT,pady=6).config(wraplength=max(400,self.win.winfo_width()-320))
        label(self.main,t("Независимый проект. Grinding Gear Games не участвует в разработке и не одобряла продукт.","This product isn't affiliated with or endorsed by Grinding Gear Games in any way."),9,theme.SOFT,pady=8)
        bar=row(self.main)
        button(bar,t("Папка данных","Data folder"),lambda:os.startfile(storage.HOME))
        button(bar,t("Проверить оверлей","Test overlay"),lambda:self.show("Orb Price Vision",t("Оверлей работает","Overlay active")))
        button(row(self.main),t("Проверить вкладку","Check tab"),self.check_tab)

    def estimate(self,name):
        from tkinter import simpledialog
        from valuation import compare
        self.hide()
        self.restore()
        class PriceDialog(simpledialog.Dialog):
            def body(dialog,frame):
                frame.config(bg=theme.BG)
                label(frame,self.tr("Цены с сайта торговли через точку с запятой","Trade prices separated by semicolons"))
                label(frame,self.local("10 ex; 2 chaos; 0.1 div"),10,theme.ACCENT)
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
        messagebox.showinfo(self.item_title(name),self.tr("Минимальные цены","Lowest prices")+self.local(" (div)\n")+
                            "   •   ".join(f"{v:.4g}" for v in low)+"\n\n"+
                            self.tr("Медиана","Median")+self.local(f"  {median:.4g} div"),parent=self.win)
