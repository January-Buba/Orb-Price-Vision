"""Temple Boss Rush. Manual corrections and a one-shot, click-through game overlay."""
import copy
import threading
import tkinter as tk
import logging
from PIL import ImageTk
import strategy
import theme
from overlay import display_hotkey

NAMES={
"path":"Дорога","architect":"Архитектор","key":"Зал королевского доступа","atziri":"Атзири",
"garrison":"Гарнизон","commander":"Командир","armoury":"Арсенал","smithy":"Кузница",
"golem":"Мастерская големов","generator":"Генератор","thaumaturge":"Тауматург",
"alchemy":"Лаборатория алхимика","corruption":"Зал осквернения","sacrificial":"Жертвенный зал",
"spymaster":"Начальник шпионов","synthflesh":"Лаборатория плоти","surgeon":"Хирург",
"vault":"Сокровищница","legion":"Казармы легиона","transcendent":"Казармы вознесённых",
"currency":"Хранилище валюты","gem":"Хранилище камней","augment":"Хранилище улучшений",
"tablet":"Хранилище табличек","unique":"Хранилище уникальных предметов","extract":"Зал извлечения",
"reward":"Неизвестная награда","water":"Вода","mountain":"Горы","grass":"Луга",
"forest":"Лес","swamp":"Болото","desert":"Пустыня"}
EN={"key":"Royal Access Chamber","architect":"Architect","golem":"Golem Works","gem":"Lineage Gems Vault",
    "unique":"Uniques Vault","tablet":"Tablets Vault","augment":"Augments Vault","currency":"Currency Vault",
    "synthflesh":"Synthflesh Lab","surgeon":"Flesh Surgeon","vault":"Treasure Vault","extract":"Extraction Chamber"}


def empty():
    board=[None]*81
    board[76]="path"
    return dict(board=board,tier=[0]*81,hand=[],unclear=[],unsure=0,lit=[],exits={})


def cell(i):
    return chr(65+i%9)+str(i//9+1)


def name(t,k):
    return t(NAMES.get(k,k),EN.get(k,k.title()))


def lines(t,s,result):
    aim=next((a for a in result["aims"] if not a["connected"]),result["aims"][-1])
    out=[t("Цель","Target")+"  ·  "+name(t,aim["what"])+"   "+cell(aim["cell"])]
    if s["unclear"] or s["unsure"]:
        out.append(t("Проверьте клетки и карты","Check cells and cards")+f'  ·  {len(s["unclear"])} / {s["unsure"]}')
    for j,c in enumerate(result["steps"],1):
        out.append(f'{j}   {cell(c["i"])}   {name(t,c["k"])}   ·   №{c["n"]+1}')
    if not result["steps"]:
        out.append(t("Нет доступных ходов","No available moves") if s["hand"] else t("Добавьте карты","Add cards"))
    return out


def draw(app,area,s,result):
    _,x,y,w,h=area
    labels=app.labels
    labels.live_geometry=x,y,w,h
    try:
        labels.draw([])
    finally:
        del labels.live_geometry
    c=labels.canvas
    scale=h/1440
    def tag(x,y,text,color,anchor="center"):
        item=c.create_text(x,y,text=text,fill=color,anchor=anchor,font=("Segoe UI",-max(11,round(18*scale)),"bold"))
        l,u,r,b=c.bbox(item)
        box=c.create_rectangle(l-6,u-4,r+6,b+4,outline=color,fill=theme.PANEL)
        c.tag_lower(box,item)
    for n,line in enumerate(lines(app.tr,s,result)):
        tag(w-24,30+n*max(26,38*scale),line,theme.ACCENT if not n else theme.INK,"e")
    for j,step in enumerate(result["steps"],1):
        px,py=s["spots"][step["i"]]
        tag(px*w,py*h,str(j),theme.MINT)


def page(tools):
    from tkinter import ttk
    from dashboard import label,button,row
    app,t=tools.app,tools.t
    key=display_hotkey(app.hotkeys["hotkey_temple"])
    tools.hint(key+t(" в игре  ·  Откройте консоль Храма. Номера на поле показывают порядок ходов.",
                     " in game  ·  Open the Temple console. Numbers show move order."))
    s=copy.deepcopy(getattr(app,"temple_seen",empty()))
    body=tk.Frame(tools.body,bg=theme.PANEL)
    body.pack(fill="both",expand=True)
    controls=tk.Frame(body,bg=theme.PANEL)
    controls.pack(side="right",fill="y",padx=14,pady=10)
    c=tools.temple_canvas=tk.Canvas(body,width=180,height=180,bg=theme.PANEL,highlightthickness=0)
    c.pack(fill="both",expand=True,side="left")
    label(controls,t("Карты и комнаты","Cards and rooms"),12,theme.ACCENT,True)
    options=[k for k in NAMES if k!="atziri"]
    pick=ttk.Combobox(controls,state="readonly",values=[name(t,k) for k in options],width=31)
    pick.pack(pady=7)
    pick.current(0)
    actions=row(controls)
    hand=label(controls,"",9,theme.SOFT,pady=6)
    hand.config(wraplength=285)
    info=label(controls,"",10,theme.MINT,pady=6)
    info.config(wraplength=305)
    tools.hint(t("ЛКМ ставит выбранную комнату, ПКМ убирает. Вход E9. Выход E1. Карты добавляйте сверху вниз.",
                 "Left click places a room, right click clears it. Entrance E9. Exit E1. Add cards top to bottom."))
    centers={}
    images={}
    current=[]
    def paint(*args):
        c.delete("all")
        w,h=c.winfo_width(),c.winfo_height()
        d=max(1,min(w/20,h/18))
        radius=d*.94
        for i,k in enumerate(s["board"]):
            a,b=i%9-4,i//9-4
            x,y=centers[i]=(w/2+(a-b)*d,h/2+(a+b)*d)
            active=i in current
            border=theme.MINT if active else theme.ACCENT if k else theme.SELECT
            c.create_polygon(x-radius,y,x,y-radius,x+radius,y,x,y+radius,outline=border,fill=theme.SELECT if k else theme.BG)
            text=str(current.index(i)+1) if active else "?" if i in s["unclear"] else cell(i)
            if k in strategy.icons() and not active and d>=14:
                size=int(1.38*d)
                if (k,size) not in images:
                    images[k,size]=ImageTk.PhotoImage(strategy.icon(k).resize((size,size)))
                c.create_image(x,y,image=images[k,size])
            else:
                c.create_text(x,y,text=text,fill=theme.MINT if active else theme.INK if k else theme.SOFT,
                              font=("Segoe UI",-max(8,int(d*.52)),"bold"))
    c.bind("<Configure>",paint)
    generation=0
    def refresh():
        nonlocal generation
        generation+=1
        current.clear()
        paint()
        hand.config(text="   ".join(f'{i+1} {name(t,v["k"])}' for i,v in enumerate(s["hand"])) or t("До 6 карт","Up to 6 cards"))
        info.config(text=t("Нажмите «Маршрут»","Press Plan"))
    def click(e):
        i=min(centers,key=lambda j:(centers[j][0]-e.x)**2+(centers[j][1]-e.y)**2)
        x,y=centers[i]
        if i==76 or abs(e.x-x)+abs(e.y-y)>min(c.winfo_width()/20,c.winfo_height()/18): return
        s["board"][i]=None if e.num==3 else options[pick.current()]
        s["tier"][i]=int(bool(s["board"][i]))
        s["exits"].pop(str(i),None)
        if i in s["unclear"]: s["unclear"].remove(i)
        s["lit"]=[]
        refresh()
    c.bind("<Button-1>",click)
    c.bind("<Button-3>",click)
    def add():
        k=options[pick.current()]
        if k=="architect" or len(s["hand"])>=6: return
        s["hand"].append({"k":k})
        refresh()
    def load(reset=False):
        s.update(empty() if reset else copy.deepcopy(getattr(app,"temple_seen",s)))
        refresh()
    def plan():
        refresh()
        token=generation
        snap=copy.deepcopy(s)
        info.config(text=t("Расчёт…","Planning…"))
        def finish(result):
            if not c.winfo_exists() or token!=generation: return
            if result is None:
                info.config(text=t("Не удалось рассчитать маршрут","Planning failed"))
                return
            current.extend(v["i"] for v in result["steps"])
            info.config(text="\n".join(lines(t,s,result)))
            paint()
        def work():
            result=None
            try: result=strategy.route(snap)
            except Exception: logging.exception("Temple route")
            app.root.after(0,lambda:finish(result))
        threading.Thread(target=work,daemon=True).start()
    button(actions,t("+ Карта","+ Card"),add)
    button(actions,t("Убрать","Undo"),lambda:(s["hand"].pop(),refresh()) if s["hand"] else None)
    button(actions,t("Маршрут","Plan"),plan,True)
    foot=row(controls,side="bottom")
    button(foot,t("Последний скан","Last scan"),lambda:load())
    button(foot,t("Сброс","Reset"),lambda:load(True))
    refresh()
