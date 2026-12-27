"""Tools share the dashboard's theme and never control the game."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from PIL import Image,ImageTk
import lexicon
import storage
import theme
import workshop as w
from dashboard import label,row,button,field
from price_sources import format_price


class Tools:
    def __init__(self,app):
        self.app,self.t=app,app.tr
        t=self.t
        self.body=tk.Frame(app.main,bg=theme.BG)
        self.tabs=row(app.main,pady=(0,12))
        self.body.pack(fill="both",expand=True)
        self.views=[(t("Тайник","Stash"),self.stash),(t("Фильтр","Filter"),self.filter),
                    (t("Армия","Army"),self.army),(t("Крафт","Craft"),self.craft),
                    (t("Кампания","Campaign"),self.campaign),
                    (t("Журнал","Log"),self.journal)]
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

    def stash(self):
        t=self.t
        self.hint(t("Ctrl+F в игре обновляет список. Координаты указаны в пикселях от края снимка.",
                    "Press Ctrl+F in game to update. Positions in pixels from the top left."))
        bar=row(self.body)
        query=tk.StringVar()
        field(bar,query,22,expand=True,fill="x")
        stat=label(bar,"",10,theme.MINT,True,side="right",padx=12)
        tree=self.grid([(t("Предмет","Item"),240),(t("Окно","Panel"),136),
                        ("X × Y",125),(t("Кол-во","Count"),85),(t("Сумма","Total"),120)])
        last=None
        def refresh(*_):
            nonlocal last
            rows=getattr(self.app,"stash_snapshot",())
            last=rows
            tree.delete(*tree.get_children())
            rates=self.app.ninja._cache.rates if self.app.ninja._cache else {}
            found=w.search_stash(rows,query.get())
            for source,name,count,total,(x,y,_,_) in found:
                tree.insert("","end",values=(self.app.item_title(name),
                    t("Инвентарь","Inventory") if source else t("Тайник","Stash"),
                    f"{x} × {y}",count,self.app.local(format_price(total,rates))))
            stat.config(text=(f"{len(found)} / {len(rows)}   ·   "+self.app.local(format_price(sum(r[3] for r in found),rates)))
                        if rows else t("Нет результатов Ctrl+F","No Ctrl+F results"))
        def poll():
            if last is not getattr(self.app,"stash_snapshot",()):
                refresh()
            tree.after(700,poll)
        query.trace_add("write",refresh)
        refresh()
        poll()

    def filter(self):
        t=self.t
        self.hint(t("Подсветка валют по цене за штуку. Правила добавляются перед исходным фильтром.",
                    "Highlight currency by unit price. New rules precede the original filter."))
        bar=row(self.body)
        minimum=tk.StringVar(value="1")
        label(bar,t("От","From"),side="left",padx=(0,6))
        field(bar,minimum,7)
        unit=ttk.Combobox(bar,state="readonly",width=12,values=(t("Возвышение","Exalted"),t("Хаос","Chaos"),t("Бож.","Divine")))
        unit.current(0)
        unit.pack(side="left",padx=6)
        label(bar,t("Шрифт","Size"),side="left",padx=4)
        size=ttk.Combobox(bar,values=list(range(18,46)),state="readonly",width=4)
        size.set("40")
        size.pack(side="left",padx=(0,8))
        files=row(self.body,pady=8)
        note=self.hint(t("Создайте правила или введите их вручную. Экспорт всегда в новый файл.",
                         "Generate or write rules. Export always creates a new file."))
        editor=tk.Text(self.body,bg=theme.PANEL,fg=theme.INK,insertbackground=theme.ACCENT,
                       bd=0,padx=12,pady=10,undo=True,font=("Consolas",10),height=6)
        editor.pack(fill="both",expand=True)
        source,used,saved=getattr(self.app,"filter_draft",(None,None,""))
        editor.insert("1.0",saved)
        editor.edit_modified(False)
        def save_draft(event=None):
            if event is None or editor.edit_modified():
                self.app.filter_draft=source,used,editor.get("1.0","end-1c")
                editor.edit_modified(False)
        editor.bind("<<Modified>>",save_draft)
        def choose():
            nonlocal source
            path=filedialog.askopenfilename(parent=self.app.win,filetypes=[("PoE","*.filter")])
            if path:
                try:
                    original_text=Path(path).read_text(encoding="utf-8-sig")
                except (ValueError,OSError):
                    note.config(text=t("Нужен доступный файл UTF-8","Choose a readable UTF-8 file"))
                    return
                source=path
                original.config(text=Path(path).name[:36])
                if original_text.startswith(w.BEGIN+"\n") and w.END in original_text and not editor.get("1.0","end-1c").strip():
                    editor.insert("1.0",original_text.split(w.END,1)[0][len(w.BEGIN):].strip())
                save_draft()
        def preview():
            if not source: return
            try:
                content=Path(source).read_text(encoding="utf-8-sig")
            except (ValueError,OSError):
                note.config(text=t("Не удалось прочитать файл","Cannot read file"))
                return
            dialog=tk.Toplevel(self.app.win)
            dialog.title(Path(source).name)
            dialog.transient(self.app.win)
            area=tk.Text(dialog,bg=theme.PANEL,fg=theme.INK,font=("Consolas",10),wrap="none")
            area.pack(fill="both",expand=True)
            area.insert("1.0",content)
            area.config(state="disabled")
            dialog.bind("<Escape>",lambda event:dialog.destroy())
        def generate():
            nonlocal used
            try:
                price=self.app.ninja._cache
                if not price or price.league!=self.app.cfg["league"]:
                    raise ValueError("old")
                rules,n=w.filter_rules(price,minimum.get(),("exalted","chaos","divine")[unit.current()],int(size.get()))
            except ValueError as e:
                note.config(text={"old":t("Обновите цены. Нужны данные не старше часа.","Refresh prices. Data must be under one hour old."),
                    "empty":t("Нет подходящих валют","No matching currency"),
                    "rate":t("Курс недоступен","Exchange rate unavailable")}.get(str(e),t("Проверьте цену","Check price")))
                return
            if editor.get("1.0","end-1c").strip() and not messagebox.askyesno("Orb Price Vision",t("Заменить текст редактора?","Replace editor contents?"),parent=self.app.win):
                return
            used=price
            editor.delete("1.0","end")
            editor.insert("1.0",rules)
            note.config(text=t(f"Подсвечено валют — {n}. Проверьте текст перед экспортом.",f"Highlighted currencies — {n}. Review the rules before export."))
        def export():
            if used:
                try:
                    w.fresh(used)
                except ValueError:
                    note.config(text=t("Цены устарели. Обновите правила.","Stale prices. Regenerate rules."))
                    return
            path=filedialog.asksaveasfilename(parent=self.app.win,initialfile="OrbPriceVision.filter",defaultextension=".filter",filetypes=[("PoE","*.filter")])
            if path:
                try:
                    w.export_filter(source,path,editor.get("1.0","end-1c"))
                except FileExistsError:
                    note.config(text=t("Файл уже есть. Укажите новое имя.","File exists. Choose another name."))
                except (ValueError,OSError):
                    note.config(text=t("Проверьте текст, доступ к файлу и кодировку UTF-8.","Check rules, file access and UTF-8 encoding."))
                else:
                    note.config(text=t("Сохранено   ","Saved   ")+Path(path).name)
        button(bar,t("Создать правила","Generate"),generate,True)
        button(files,t("Исходный .filter","Original .filter"),choose)
        button(files,t("Просмотр","Preview"),preview)
        original=label(files,Path(source).name[:36] if source else t("Без исходника","No original"),side="left")
        button(files,t("Экспорт копии","Export copy"),export,side="right",padx=0)

    def army(self):
        t=self.t
        def troop_name(a):
            return t(w.russian()[a["id"]],a["n"])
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


    def craft(self):
        import re
        import trade_search
        t=self.t
        ds=w.data()
        self.hint(t("Шанс следующего обычного свойства. Двойной щелчок добавляет свойство в модель.",
                    "Next ordinary affix roll. Double-click to add a modifier to the model."))
        bar=row(self.body)
        bases={self.app.item_title(n):n for n in ds["bases"]}
        bases.update({n:n for n in ds["bases"]})
        base=ttk.Combobox(bar,values=sorted(bases),width=27)
        base.set(self.app.item_title("Gold Ring"))
        base.pack(side="left",padx=(0,8))
        level=tk.StringVar(value="80")
        label(bar,"iLvl",side="left",padx=4)
        field(bar,level,5)
        rarity=ttk.Combobox(bar,state="readonly",values=[t("Редкий","Rare"),t("Магический","Magic")],width=14)
        rarity.current(0)
        rarity.pack(side="left",padx=8)
        controls=row(self.body,pady=8)
        label(controls,t("Свойство","Modifier"),side="left",padx=(0,8))
        query=tk.StringVar()
        field(controls,query,16,expand=True,fill="x")
        current=self.hint("")
        info=self.hint("")
        tree=self.grid([(t("Свойство","Modifier"),340),(t("Тип","Side"),115),
                        ("iLvl",70),(t("Шанс","Chance"),105)])
        chosen=[]
        state=None
        def name(i):
            m=ds["mods"][i]
            text=m["x"]
            if self.app.cfg["lang"]=="ru" and len(m.get("h",[]))==1:
                pattern=trade_search.translations().get("explicit.stat_"+str(m["h"][0]))
                numbers=re.findall(r"\([^()]*\d[^()]*\)|\d+(?:\.\d+)?",text)
                if pattern and pattern.count("#")==len(numbers) and numbers:
                    for part in numbers:
                        pattern=pattern.replace("#",part,1)
                    text=pattern
            return text.replace("\n"," · ")
        def update(*_):
            nonlocal state
            tree.delete(*tree.get_children())
            current.config(text="")
            key=bases.get(base.get().strip())
            new=(key,level.get(),rarity.current())
            if state!=new:
                chosen.clear()
                state=new
            if not key:
                info.config(text=t("Выберите базу из списка","Choose a base from the list"))
                return
            try:
                rows,estimated=w.roll_pool(key,int(level.get()),rarity.current()==1,chosen)
            except ValueError:
                info.config(text=t("Проверьте уровень 1–100 и доступную редкость","Check level 1–100 and allowed rarity"))
                return
            current.config(text=t("В модели   ","In model   ")+("   ·   ".join(name(i) for i in chosen) or "—"),wraplength=max(400,self.app.win.winfo_width()-300))
            words=lexicon.fold(query.get()).split()
            chance=0
            for i,p in rows:
                m=ds["mods"][i]
                title=name(i)
                text=lexicon.fold(title+" "+m["x"])
                if not all(word in text for word in words): continue
                chance+=p
                tree.insert("","end",iid=str(i),values=(title,t("Префикс","Prefix") if m["t"]=="p" else t("Суффикс","Suffix"),m["l"],f"{p:.4%}"))
            info.config(text=t("Суммарный шанс","Combined chance")+f"  {chance:.3%}   ·   "+
                (t("Недостающие веса заменены медианой или 1","Unknown weights use median or 1") if estimated
                 else t("Без рун и специальных источников","Excludes runes and special sources")))
        def apply(event=None):
            if tree.selection():
                chosen.append(int(tree.selection()[0]))
                update()
        def undo():
            if chosen:
                chosen.pop()
                update()
        def narrow(event):
            if event.keysym in ("Up","Down","Return","Tab"): return
            q=lexicon.fold(base.get())
            base.config(values=sorted(n for n in bases if q in lexicon.fold(n)))
            update()
        base.bind("<KeyRelease>",narrow)
        base.bind("<<ComboboxSelected>>",update)
        rarity.bind("<<ComboboxSelected>>",update)
        for var in (query,level): var.trace_add("write",update)
        button(controls,t("Добавить","Add"),apply,True,padx=8)
        button(controls,t("Отменить","Undo"),undo,padx=0)
        tree.bind("<Double-1>",apply)
        tree.bind("<Return>",apply)
        update()

    def campaign(self):
        t=self.t
        guide=w.data()["guide"]
        path=storage.HOME/("campaign-"+storage.key(self.app.cfg["profile"])+".json")
        progress=storage.read(path,{})
        bar=row(self.body,pady=(0,9))
        label(bar,t("Персонаж","Character"),side="left",padx=(0,8))
        who=ttk.Combobox(bar,values=list(progress),width=20)
        who.set(next(iter(progress),self.app.cfg["profile"]))
        who.pack(side="left",padx=(0,7))
        missing=tk.BooleanVar(value=False)
        status=self.hint("")
        detail=tk.Text(self.body,height=5,font=("Segoe UI",10),bg=theme.PANEL,fg=theme.INK,padx=10,pady=6,bd=0,wrap="word")
        detail.pack(side="bottom",fill="x",pady=(8,0))
        tree=self.grid([("✓",40),(t("Акт","Act"),60),(t("Зона","Area"),250),
                        (t("Уровень","Level"),94),(t("Маршрут","Path"),144)])
        areas={a["id"]:a for a in guide["areas"]}
        def describe(*_):
            detail.config(state="normal")
            detail.delete("1.0","end")
            if tree.selection():
                zone=areas[tree.selection()[0]]
                ru=self.app.cfg["lang"]=="ru"
                order=guide["order"]
                following=list(dict.fromkeys(order[i+1] for i,key in enumerate(order[:-1]) if key==zone["id"]))
                for next_id in following:
                    detail.insert("end","→ "+t(w.russian()[next_id][0],areas[next_id]["n"])+"   ")
                if following:
                    detail.insert("end","\n")
                if ru:
                    detail.insert("end",zone["n"]+"   ·   "+w.russian()[zone["id"]][1]+"\n")
                for step in zone["s"]:
                    if ru:
                        if step.get("p") in guide["points"]:
                            detail.insert("end","• Очки пассивных умений\n")
                        if step.get("to") in areas and step["to"] not in following:
                            detail.insert("end","→ "+w.russian()[step["to"]][0]+"\n")
                        continue
                    line=step["t"][0] if step.get("t") else ""
                    if step.get("to") in areas: line+=" → "+areas[step["to"]]["n"]
                    if step.get("b") in guide["bonuses"]:
                        line+="   ·   "+" / ".join(guide["bonuses"][step["b"]])
                    if step.get("p") in guide["points"]:
                        line+=t("   ·   Очки пассивных умений","   ·   Passive points")
                    if line: detail.insert("end","• "+line+"\n")
            detail.config(state="disabled")
            detail.yview_moveto(0)
        def refresh(*_,focus=None):
            tree.delete(*tree.get_children())
            done=set(progress.get(who.get().strip(),[]))
            now=getattr(getattr(self.app,"watch",None),"area",None)
            here=guide["same"].get(now[0],now[0]) if now else None
            for a,main in w.campaign_rows(done,missing.get()):
                key=a["id"]
                tree.insert("","end",iid=key,values=("✓" if key in done else "",a["act"],t(w.russian()[key][0],a["n"]),a.get("l","—"),
                            t("Основной","Main") if main else t("Ответвление","Side area")),
                            tags=("active",) if key==here else ("muted",) if key in done else ())
            status.config(text=f"{len(done)}/{len(areas)}   ·   "+t("Двойной щелчок — отметить или вернуть зону.",
                     "Double-click to mark or restore an area. Hints in English."))
            keys=tree.get_children()
            if keys:
                target=focus if focus in keys else here if here in keys else next((k for k in keys if k not in done),keys[0])
                tree.selection_set(target)
                tree.see(target)
            describe()
        def toggle(event=None):
            character=who.get().strip()
            if not character:
                status.config(text=t("Введите имя персонажа","Enter a character name"))
                return
            if tree.selection():
                key=tree.selection()[0]
                after=tree.next(key) or tree.prev(key)
                w.toggle_zone(progress,character,key)
                storage.write(path,progress)
                who.config(values=list(progress))
                refresh(focus=after if missing.get() else key)
        who.bind("<<ComboboxSelected>>",refresh)
        who.bind("<KeyRelease>",refresh)
        who.bind("<FocusOut>",refresh)
        tree.bind("<<TreeviewSelect>>",describe)
        tree.bind("<Double-1>",toggle)
        tree.bind("<Return>",toggle)
        tk.Checkbutton(bar,variable=missing,text=t("Пропущенные","Incomplete"),command=refresh,
                       bg=theme.BG,fg=theme.INK,selectcolor=theme.FIELD,activebackground=theme.PANEL,
                       activeforeground=theme.ACCENT).pack(side="left")
        button(bar,t("К зоне","Current area"),refresh,padx=7)
        button(bar,t("Отметить","Toggle"),toggle,True,padx=0)
        refresh()


    def journal(self):
        import time
        t=self.t
        self.hint(t("Оценки poe.ninja в этом профиле и лиге. Номер карты меняется по Shift+F11.",
                    "poe.ninja valuations in this profile and league. Shift+F11 advances the log map."))
        bar=row(self.body)
        period=ttk.Combobox(bar,state="readonly",values=[t("Всё время","All time"),t("За час","Last hour"),t("За сутки","Last day")],width=12)
        period.current(0)
        period.pack(side="left",padx=(0,8))
        loot=self.app.loot
        maps=sorted({str(e.get("map",1)) for e in loot.entries},key=lambda s:int(s) if s.isdecimal() and len(s)<12 else 0)
        which=ttk.Combobox(bar,state="readonly",values=[t("Все карты","All maps")]+maps,width=13)
        which.current(0)
        which.pack(side="left")
        tree=self.grid([(t("Время","Time"),145),(t("Карта","Map"),80),(t("Предмет","Item"),240),(t("Цена","Price"),130)])
        def refresh(*_):
            tree.delete(*tree.get_children())
            cut=(0,time.time()-3600,time.time()-86400)[period.current()]
            for e in reversed(loot.entries):
                number=str(e.get("map",1))
                if e["time"]<cut or which.current() and which.get()!=number:
                    continue
                tree.insert("","end",values=(time.strftime("%d.%m.%Y %H:%M",time.localtime(e["time"])),
                       number,self.app.item_title(e["name"]),f'{e["divine"]:.5g} div'))
        def undo():
            if loot.entries and messagebox.askyesno("Orb Price Vision",t("Убрать последнюю оценку из журнала?","Remove last entry?")+"\n"+self.app.item_title(loot.entries[-1]["name"]),parent=self.app.win):
                loot.undo_last()
                refresh()
        period.bind("<<ComboboxSelected>>",refresh)
        which.bind("<<ComboboxSelected>>",refresh)
        button(bar,t("Обновить","Refresh"),refresh,padx=8)
        button(bar,t("Отменить последнюю оценку","Undo last entry"),undo)
        refresh()
