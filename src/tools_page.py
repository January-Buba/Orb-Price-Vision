"""Tools share the dashboard's theme and never control the game."""
import tkinter as tk
from tkinter import ttk,filedialog
from PIL import Image,ImageTk
import temple
import theme
import workshop as w
from dashboard import label,row,button,field
from overlay import display_hotkey


class Tools:
    def __init__(self,app):
        self.app,self.t=app,app.tr
        t=self.t
        self.body=tk.Frame(app.main,bg=theme.BG)
        self.tabs=row(app.main,pady=(0,12))
        self.body.pack(fill="both",expand=True)
        self.views=[(t("Армия","Army"),self.army),(t("Храм Атзири","Atziri’s Temple"),lambda:temple.page(self))]
        self.open(getattr(app,"last_tool",0))

    def open(self,index):
        for parent in (self.tabs,self.body):
            for child in parent.winfo_children():
                child.destroy()
        self.app.last_tool=index
        for i,(name,_) in enumerate(self.views):
            button(self.tabs,name,lambda i=i:self.open(i),i==index)
        self.views[index][1]()

    def hint(self,text):
        return label(self.body,text,10,theme.SOFT,pady=(0,9))

    def grid(self,cols):
        frame=tk.Frame(self.body,bg=theme.PANEL)
        frame.pack(fill="both",expand=True,pady=(6,0))
        tree=ttk.Treeview(frame,show="headings",columns=list(range(len(cols))),height=4,selectmode="browse")
        scroll=ttk.Scrollbar(frame,command=tree.yview)
        scroll.pack(side="right",fill="y")
        tree.config(yscrollcommand=scroll.set)
        tree.pack(fill="both",expand=True)
        for i,(name,width) in enumerate(cols):
            tree.heading(str(i),text=name,anchor="w")
            tree.column(str(i),width=width,minwidth=38,stretch=width>=150)
        tree.tag_configure("active",foreground=theme.MINT,background=theme.SELECT)
        tree.tag_configure("muted",foreground=theme.SOFT)
        self.tree=tree
        return tree

    def deployment(self):
        import army_field
        t=self.t
        teams,order,stats=self.app.last_deployment
        for child in self.body.winfo_children():child.destroy()
        head=row(self.body,pady=4)
        button(head,t("‹ Армия","‹ Army"),lambda:self.open(0))
        label(head,t("Последний скан","Last scan"),12,theme.VIOLET,True,side="left")
        if stats:
            self.hint(t("Вариантов","Finalists")+f"  {stats['candidates']}   ·   "+
                t("Сценариев на вариант","Trials per formation")+f"  {stats['samples']}")
        else:
            self.hint(t("Быстрая расстановка по видимым отрядам. Для моделирования нужны оба полных состава и численность.",
                        "Quick placement from visible units. Simulation requires two complete armies and counts."))
        choices=row(self.body,pady=5)
        buttons=[]
        summary=label(self.body,"",10,theme.MINT,True,pady=6)
        columns=[(t("Линия","Lane"),65),(t("Спереди","Front"),190),
                 (t("Сзади","Back"),190),(t("Противник","Enemy"),210)]
        if stats:columns.append((t("Потери ОЗ","HP loss"),110))
        table=self.grid(columns)
        def unit(s):
            if s is None:return "—"
            return t(w.russian().get(s.troop["id"],s.troop["n"]),s.troop["n"])+f" ×{s.count or '?'}"
        def show(plan):
            for i,b in enumerate(buttons):
                active=stats["plans"][i] is plan
                b.config(bg=theme.ACCENT if active else theme.FIELD,fg=theme.BG if active else theme.INK)
            table.delete(*table.get_children())
            own,enemy=teams
            placement=plan["order"] if plan else order
            def stack(i):
                index=placement[i]
                if index==army_field.SIEGE:return t("Осадное орудие","Siege engine")
                return (("+ " if index>=8 else "")+unit(own[index])) if index>=0 else "—"
            if plan:
                delta=plan["win"]-stats["plans"][-1]["win"]
                detail=t("К порядку карт","Compared with card order")+f"  {delta*100:+.1f} "+t("п.п.","pp")
                if plan.get("guard_win") is not None:
                    detail+="   ·   "+army_field.guard_text(t,plan)
                else:
                    detail+=t("   ·   Приоритет ","   ·   Focus ")+unit(enemy[plan["first"]])
                summary.config(text=detail)
            for i in range(4):
                rivals=" / ".join(unit(enemy[j]) for j in (i,i+4))
                values=[f"{i+1} / {i+5}",stack(i),stack(i+4),rivals]
                if plan:
                    values.append(" / ".join(f"{plan['health_lost'][j]:.0%}" if placement[j]>=0 else "—"
                                             for j in (i,i+4)))
                table.insert("","end",values=values,
                    tags=("active",) if plan and plan["first"]%4==i else ())
        if stats:
            if stats.get("engine_loss") is not None:
                self.hint(t("Сценарий осады с заданными ОЗ и уроном. Потери ОЗ усреднены по всем боям.","Custom siege HP and damage. HP loss averages all trials."))
            else:
                self.hint(t("Потери ОЗ спереди / сзади усреднены по всем боям. Прочность орудия не моделируется.",
                        "Front / back HP loss averages all trials. Siege engine durability is not simulated."))
            for p in stats["plans"]:
                text=army_field.plan_title(t,p["mode"])+f'   {p["win"]:.0%} / {p["lost"]:.0%}'
                buttons.append(button(choices,text,lambda p=p:show(p)))
                if len(stats["plans"])>4:buttons[-1].config(padx=4,font=("Segoe UI",9))
            self.hint(t("Победы / потери мощи в победах. При нуле побед показаны средние потери во всех сценариях.",
                        "Wins / power lost in wins. With no wins, losses cover all trials."))
        show(stats["plans"][0] if stats else None)

    def reserve(self):
        import preferences
        t,cfg=self.t,self.app.cfg
        for child in self.body.winfo_children():child.destroy()
        head=row(self.body,pady=4)
        button(head,t("‹ Армия","‹ Army"),lambda:self.open(0))
        label(head,t("Войска в резерве","Reserve troops"),12,theme.VIOLET,True,side="left")
        key=display_hotkey(self.app.hotkeys["hotkey_army"])
        self.hint(t(f"{key} в крепости заменяет список по правой панели. Проверьте числа перед расчётом.",
                    f"{key} in the fortress replaces the list from the right panel. Verify counts before planning."))
        troops=sorted(w.data()["troops"],key=lambda u:t(w.russian().get(u["id"],u["n"]),u["n"]))
        names=[t(w.russian().get(u["id"],u["n"]),u["n"]) for u in troops]
        bar=row(self.body)
        pick=ttk.Combobox(bar,state="readonly",values=names,width=29)
        pick.pack(side="left")
        pick.current(0)
        count=tk.StringVar(value="1")
        field(bar,count,6)
        model=cfg.get("siege_model",{})
        engine=row(self.body,pady=6)
        hp=tk.StringVar(value=str(model.get("hp","")))
        hit=tk.StringVar(value=str(model.get("damage","")))
        for caption,var in [(t("ОЗ орудия","Engine HP"),hp),(t("Урон за ход","Damage per turn"),hit)]:
            label(engine,caption,side="left",padx=4)
            field(engine,var,8)
        note=label(self.body,"",10,theme.MINT,True,pady=4)
        self.hint(t("Сценарий осады · гибель орудия означает поражение. Без заданных параметров учитывается только прикрытие.",
                    "Siege scenario · losing the engine means defeat. Without parameters only the guard is tracked.")).config(wraplength=730)
        tree=self.grid([(t("Отряд","Unit"),400),(t("Количество","Count"),120)])
        pool=dict(cfg.get("army_reserve",{}))
        def refresh():
            tree.delete(*tree.get_children())
            for i,u in enumerate(troops):
                if u["id"] in pool:tree.insert("","end",iid=str(i),values=(names[i],pool[u["id"]]))
            note.config(text=t("Отрядов","Stacks")+f" · {len(pool)}/32")
        def select(e):
            if tree.selection():
                i=int(tree.selection()[0])
                pick.current(i)
                count.set(str(pool[troops[i]["id"]]))
        tree.bind("<<TreeviewSelect>>",select)
        def save():
            cfg["army_reserve"]=dict(pool)
            preferences.save(cfg)
            refresh()
        def add():
            uid=troops[pick.current()]["id"]
            if not count.get().isascii() or not count.get().isdigit() or len(count.get())>4 or not int(count.get()) or (len(pool)>=32 and uid not in pool):
                note.config(text=t("Количество 1–9999, до 32 отрядов","Count 1–9999, up to 32 stacks"))
                return
            pool[uid]=int(count.get())
            save()
        def remove():
            pool.pop(troops[pick.current()]["id"],None)
            save()
        def reset():
            pool.clear()
            save()
        def apply_model(clear=False):
            if clear:
                hp.set("")
                hit.set("")
                cfg["siege_model"]={}
            else:
                try:
                    h,d=(float(x.get().replace(",",".")) for x in (hp,hit))
                    if not (0<h<=1e9 and 0<=d<=1e9):raise ValueError
                except ValueError:
                    note.config(text=t("Введите ОЗ больше нуля и неотрицательный урон","Enter positive HP and nonnegative damage"))
                    return
                cfg["siege_model"]=dict(hp=h,damage=d)
            save()
            note.config(text=t("Сохранено · повторите скан","Saved · scan again"))
        button(bar,t("Записать","Set"),add,True)
        button(bar,t("Убрать","Remove"),remove)
        button(bar,t("Очистить","Clear"),reset)
        button(engine,t("Включить сценарий","Enable scenario"),apply_model,True)
        button(engine,t("Выключить","Disable"),lambda:apply_model(True))
        refresh()

    def army(self):
        t=self.t
        def troop_name(a):
            return t(w.russian()[a["id"]],a["n"])
        key=display_hotkey(self.app.hotkeys["hotkey_army"])
        label(self.body,t(f"{key} в игре  ·  Откройте поле перед боем. Совместите номера карточек и позиций.",
                          f"{key} in game  ·  Open the deployment board. Match card numbers to positions."),
              10,theme.ACCENT,True,pady=(0,8))
        import preferences
        auto=tk.BooleanVar(value=self.app.cfg["army_auto"])
        def toggle():
            self.app.cfg["army_auto"]=auto.get()
            preferences.save(self.app.cfg)
        tk.Checkbutton(self.body,text=t("Автоматически моделировать бой после каждого скана","Simulate combat automatically after each scan"),
            variable=auto,command=toggle,bg=theme.BG,fg=theme.INK,activeforeground=theme.ACCENT,activebackground=theme.BG,
            selectcolor=theme.FIELD,font=("Segoe UI",10)).pack(anchor="w",pady=(0,8))
        switches=row(self.body,pady=(0,5))
        button(switches,t("Резерв и осада","Reserves and siege"),self.reserve,True)
        detect=tk.BooleanVar(value=self.app.cfg.get("auto_mission",False))
        def detection():
            self.app.cfg["auto_mission"]=detect.get()
            preferences.save(self.app.cfg)
            if hasattr(self.app,"live"):self.app.live.pause()
        tk.Checkbutton(switches,text=t("Прогноз после клика по карте без F7","Forecast on map click without F7"),
            variable=detect,command=detection,bg=theme.BG,fg=theme.INK,activeforeground=theme.ACCENT,
            activebackground=theme.BG,selectcolor=theme.FIELD,font=("Segoe UI",10)).pack(side="left")
        troops=sorted(w.data()["troops"],key=troop_name)
        names=[troop_name(a) for a in troops]
        self.hint(t("Выберите противника или выделите один портрет на снимке. Сравнение при равном темпе атак.",
                    "Choose an enemy or crop one portrait. Comparison assumes equal attack speed."))
        bar=row(self.body)
        pick=ttk.Combobox(bar,state="readonly",values=names,width=28)
        pick.pack(side="left",padx=(0,8))
        pick.current(0)
        amount=tk.StringVar(value="5")
        budget=tk.StringVar(value="50")
        for caption,var in [(t("Врагов","Enemies"),amount),(t("Мощь","Power"),budget)]:
            label(bar,caption,side="left",padx=5)
            field(bar,var,5)
        actions=row(self.body,pady=8)
        note=label(actions,"",9,theme.MINT,side="right")
        self.hint(t("Удары до победы и поражения • Без аур, перемещения и контроля. Меньшее отношение лучше.",
                    "Hits to win and lose • Excludes auras, movement and crowd control. Lower ratio is better."))
        tree=self.grid([(t("Отряд","Troop"),240),(t("Кол-во","Count"),80),(t("До победы","To win"),108),
            (t("До поражения","To lose"),138),(t("Отношение","Ratio"),110)])
        def refresh(*_):
            tree.delete(*tree.get_children())
            try:
                rows=w.counters(troops[pick.current()],int(amount.get()),int(budget.get()))
            except ValueError:
                note.config(text=t("Введите числа от 1 до 9999","Enter counts from 1 to 9999"))
                return
            note.config(text=t("Доступно отрядов","Available troops")+f" · {len(rows)}")
            for i,(troop,n,a,b) in enumerate(rows):
                tree.insert("","end",values=(troop_name(troop),n,a,b,f"{a/b:.2f}"),tags=("active",) if not i else ())
        def found(match):
            if match:
                key,score=match
                pick.current(next(i for i,v in enumerate(troops) if v["id"]==key))
                refresh()
                note.config(text=t("Сходство","Similarity")+f" · {score:.0%}")
            else:
                note.config(text=t("Не распознано. Выберите отряд вручную.","Unknown. Choose manually."))
        if getattr(self.app,"last_deployment",None):
            button(actions,t("Последний бой","Last battle"),self.deployment,True)
        button(actions,t("Открыть снимок","Open image"),lambda:self.crop(found))
        button(actions,t("Из буфера","Paste image"),lambda:self.crop(found,True))
        pick.bind("<<ComboboxSelected>>",refresh)
        for var in (amount,budget):
            var.trace_add("write",refresh)
        refresh()

    def crop(self,done,paste=False):
        from PIL import ImageGrab
        try:
            if paste:
                img=ImageGrab.grabclipboard()
                if not isinstance(img,Image.Image):
                    done(None)
                    return
            else:
                name=filedialog.askopenfilename(parent=self.app.win,filetypes=[("Image","*.png *.jpg *.jpeg *.webp *.bmp")])
                if not name: return
                with Image.open(name) as original:
                    img=original.convert("RGB")
        except (OSError,ValueError,Image.DecompressionBombError):
            done(None)
            return
        win=tk.Toplevel(self.app.win)
        win.title(self.t("Обведите портрет без рамки","Drag around the portrait without borders"))
        win.transient(self.app.win)
        win.bind("<Escape>",lambda e:win.destroy())
        scale=min(4,(self.app.win.winfo_screenwidth()-90)/img.width,(self.app.win.winfo_screenheight()-145)/img.height)
        size=tuple(max(1,round(n*scale)) for n in img.size)
        canvas=tk.Canvas(win,width=size[0],height=size[1],highlightthickness=0,cursor="crosshair")
        canvas.pack()
        canvas.art=ImageTk.PhotoImage(img.resize(size))
        canvas.create_image(0,0,image=canvas.art,anchor="nw")
        rect=canvas.create_rectangle(0,0,0,0,outline=theme.ACCENT,width=2)
        def start(e):
            canvas.origin=(e.x,e.y)
        def move(e):
            canvas.coords(rect,*canvas.origin,e.x,e.y)
        def finish(e):
            x,y=canvas.origin
            box=tuple(round(n/scale) for n in (min(x,e.x),min(y,e.y),max(x,e.x),max(y,e.y)))
            win.destroy()
            done(w.identify(img.crop(box)) if min(box[2]-box[0],box[3]-box[1])>=12 else None)
        canvas.bind("<Button-1>",start)
        canvas.bind("<B1-Motion>",move)
        canvas.bind("<ButtonRelease-1>",finish)
        win.grab_set()
