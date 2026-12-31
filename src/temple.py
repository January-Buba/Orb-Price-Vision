"""Temple planning. Manual corrections and a one-shot, click-through game overlay."""
import copy
import tkinter as tk
from PIL import ImageTk
import strategy
import temple_plans
import theme
from overlay import display_hotkey

NAMES={
"path":"Коридор","architect":"Архитектор","key":"Ключница","atziri":"Атзири",
"garrison":"Караульная","commander":"Комната командира","armoury":"Склад","smithy":"Кузница",
"golem":"Мастерская","generator":"Генератор","thaumaturge":"Лаборатория волшебства",
"alchemy":"Обитель душ","corruption":"Зал осквернения","sacrificial":"Алтарь жертвоприношения",
"spymaster":"Начальник шпионов","synthflesh":"Лаборатория протезов","surgeon":"Хирург",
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


GOALS=("rush","farm","money","snake")
TIERS=("","I","II","III","IV")
BONUSES=("Размер групп","Сила редких","Гуманоиды","Редкость сундуков","Конструкты","Опыт","Сила уникальных","Редкие монстры","Магические монстры","Редкость","Моды редких","Редкие сундуки")
EN_BONUSES=("Pack size","Rare power","Humanoids","Chest rarity","Constructs","Experience","Unique power","Rares","Magic","Rarity","Rare mods","Rare chests")
DIRECTIONS=((1,-1),(1,1),(-1,1),(-1,-1))
DEVICES=("Crystallised Corruption","Core Destabiliser","Architect's Orb","Vaal Cultivation Orb")


def title(t,goal):
    return t(("Босс-раш","Свободный фарм","Ценные комнаты","Змейка"),("Boss rush","Free farming","Valuable rooms","Snake"))[GOALS.index(goal)]


def next_goal(k):
    return GOALS[(GOALS.index(k)+1)%len(GOALS)]


def configure(app,s):
    s["goal"]=app.cfg["temple_goal"]
    p=app.ninja._cache
    s["prices"]={k:p.to_exalted(p.lookup(k)) for k in DEVICES if p and p.league==app.cfg["league"] and p.lookup(k)}


def objective(t,s,r):
    goal=s.get("goal","rush")
    if goal=="snake":
        if r["steps"] and r["steps"][0]["i"] not in (75,77):
            return t("Змейка · продолжить с ","Snake · continue at ")+cell(r["steps"][0]["i"])
        return t("Змейка · старт D9 или F9","Snake · start at D9 or F9")
    if goal=="farm":return t("Улучшения комнат и бонусы Храма","Room upgrades and Temple bonuses")
    if goal=="money":
        n=len(s.get("prices",{}))
        return t("Уровень III · котировки ","Tier III · priced ")+f"{n}/4"+(t(" · остальные оценочно"," · estimates for others") if n<4 else "")
    if "key" in s["board"]:
        index=1 if r["aims"][0]["connected"] else 0
    elif any(c["k"]=="key" for c in s["hand"]):
        return t("Поставьте ключницу у дороги к E1","Place Royal Access by the road to E1")
    elif "architect" in s["board"]:
        if r["aims"][0]["connected"]:return t("Победите Архитектора и заберите ключницу","Defeat the Architect and get Royal Access")
        index=0
    else:
        return t("Укажите Архитектора или ключницу","Mark the Architect or Royal Access")
    a=r["aims"][index]
    return name(t,a["what"])+"  ·  "+cell(a["cell"])+"  ·  "+(t("путь открыт","connected") if a["connected"] else t("осталось ","gap ")+str(a["gap"]) if a["gap"]<99 else t("нет пути","blocked"))


def next_preview(s,result):
    """Simulate just one validated move, preserving card orientation and the scan."""
    if not result["steps"] or s["unclear"] or s["unsure"]:return None
    step=result["steps"][0]
    n,i=step["n"],step["i"]
    if (not 0<=n<min(len(s["hand"]),len(result["valid"]))
            or not 0<=i<len(s["board"]) or s["board"][i] is not None
            or i not in result["valid"][n] or s["hand"][n]["k"]!=step["k"]):
        return None
    draft=copy.deepcopy(s)
    card=draft["hand"].pop(n)
    draft["board"][i]=card["k"]
    draft["exits"][str(i)]=card.get("exits",15)
    draft["more"]=list(result["more"])
    draft["more"][i]=0
    draft["lit"]=[]
    draft.pop("selected_card",None)
    if s.get("goal")=="snake":
        draft["snake_tip"]=i
        if s.get("stages") and len(result["steps"])==1:
            draft["hand"]=draft["stages"].pop(0)
    return draft


def reason(t,step,goal):
    if goal=="snake":return t("Продлевает цепочку без развилки","Extends the chain without a fork")
    if goal=="rush":
        for aim in step.get("progress",[]):
            if aim["before"]>aim["after"]:
                end=t("путь открыт","connected") if aim["connected"] else str(aim["after"])
                start=str(aim["before"]) if aim["before"]<99 else "—"
                return name(t,aim["what"])+"  "+start+" → "+end
    if step["ups"]:
        return "  ·  ".join(f"{cell(i)} {TIERS[a] or '—'} → {TIERS[b] or '—'}" for i,a,b in step["ups"][:2])
    gains=[(b-a,i) for i,(a,b) in enumerate(zip(step["before"],step["after"])) if b>a]
    if gains:
        value,index=max(gains)
        return t(BONUSES,EN_BONUSES)[index]+f" +{value}%"
    return t("Связка для следующих ходов","Setup for later moves")


def road_directions(board,exits,i):
    # Same direction order and connection test as the Rust planner.
    mask=0
    own=exits.get(str(i),15)
    for direction,delta in enumerate((-9,1,9,-1)):
        j=i+delta
        if not 0<=j<81 or abs(i%9-j%9)>1 or not board[j] or board[j]=="reward":
            continue
        opposite=1<<((direction+2)%4)
        if board[j]!="path" or own&(1<<direction) or exits.get(str(j),15)&opposite:
            mask|=1<<direction
    return mask


def road_segments(x,y,size,mask):
    """Keep the open ends and angular turns shown on a Temple card."""
    ends=[(x+dx*size,y+dy*size) for i,(dx,dy) in enumerate(DIRECTIONS) if mask&(1<<i)]
    if not ends:return []
    if len(ends)==2:
        return [ends] if mask in (5,10) else [[ends[0],(x,y),ends[1]]]
    return [[(x,y),end] for end in ends]


def road_art(lines,width):
    """Composite the full network one stroke layer at a time, then antialias."""
    import math
    from PIL import Image,ImageDraw,ImageColor
    xs,ys=zip(*(p for line,_ in lines for p in line))
    margin=math.ceil(width)+2
    left,top=math.floor(min(xs))-margin,math.floor(min(ys))-margin
    w,h=math.ceil(max(xs))-left+margin,math.ceil(max(ys))-top+margin
    scale=4 if w*h<500000 else 2
    image=Image.new("RGBA",(w*scale,h*scale))
    draw=ImageDraw.Draw(image)
    strokes=[([(round((x-left)*scale),round((y-top)*scale)) for x,y in line],color) for line,color in lines]
    # Square junctions and flat open ends. Draw all rims before interiors.
    for rim in (True,False):
        radius=width*scale*(.50 if rim else .36)
        for points,color in strokes:
            ink=color if rim else tuple(round(a*.57+b*.43) for a,b in
                zip(ImageColor.getrgb(theme.FIELD),ImageColor.getrgb(color)))
            for (x,y),(u,v) in zip(points,points[1:]):
                length=math.hypot(u-x,v-y)
                if not length:continue
                dx,dy=(y-v)*radius/length,(u-x)*radius/length
                draw.polygon([(x+dx,y+dy),(u+dx,v+dy),(u-dx,v-dy),(x-dx,y-dy)],fill=ink)
            x,y=points[len(points)//2] if len(points)==3 else points[0]
            if len(points)==3 or (len(points)==2 and any(
                other is not points and other[0]==points[0] for other,_ in strokes)):
                d=radius*math.sqrt(2)
                draw.polygon([(x-d,y),(x,y-d),(x+d,y),(x,y+d)],fill=ink)
    return left,top,image.resize((w,h),Image.Resampling.LANCZOS)


def hud_art(image,matte):
    # Windows removes only the exact colour key. Blend partial edges against
    # the theme instead of letting Tk blend them with the transparent canvas.
    from PIL import Image,ImageFilter
    alpha=image.getchannel("A")
    outline=alpha.point(lambda a:255 if a>=96 else 0).filter(ImageFilter.MaxFilter(3))
    result=Image.new("RGBA",image.size,matte)
    result.alpha_composite(image)
    result.putalpha(outline)
    return result


def paint_roads(c,lines,width):
    if not lines:return
    left,top,image=road_art(lines,width)
    if getattr(c,"temple_matte",None):
        image=hud_art(image,c.temple_matte)
    photo=ImageTk.PhotoImage(image,master=c)
    item=c.create_image(left,top,anchor="nw",image=photo,tags="built_road")
    if not hasattr(c,"road_images"):c.road_images={}
    c.road_images[item]=photo


def road(c,x,y,size,mask,color):
    paint_roads(c,[(line,color) for line in road_segments(x,y,size,mask)],max(3,size*.92))


def symbol(c,x,y,k,size,exits=15):
    if k=="path":
        road(c,x,y,size*.32,exits,theme.ACCENT)
    elif k in strategy.icons():
        if not hasattr(c,"temple_art"):c.temple_art={}
        matte=getattr(c,"temple_matte",None)
        key=(k,size,matte)
        if key not in c.temple_art:
            image=strategy.icon(k).resize((size,size))
            c.temple_art[key]=ImageTk.PhotoImage(hud_art(image,matte) if matte else image,master=c)
        c.create_image(x,y,image=c.temple_art[key])
    else:
        c.create_text(x,y,text="?",fill=theme.SOFT)


RESTRICTIONS={
    "occupied":("Клетка занята","Cell occupied"),
    "unique":("Такая комната уже есть","Room already built"),
    "lab_access":("Нужен коридор или хирург. Выберите лабораторию для проверки подсветки.","Requires a corridor or surgeon. Select the lab to check highlighted tiles."),
    "unlit":("Нужна подсвеченная игрой клетка","Use a game-highlighted cell"),
    "isolated":("Нет соседа, соединённого со входом","No neighbour connected to the entrance"),
    "road":("Нужна соседняя дорога от входа","Requires an adjacent connected road"),
    "orientation":("Дорога не направлена к соседней дороге","Road does not face the adjacent road"),
    "outlet":("Выход коридора не направлен на генератор","Corridor must face the Dynamo"),
    "smithy":("Кузница уже связана с мастерской големов","Smithy already has a Golem Works"),
    "incompatible":("Нет совместимой соседней комнаты","No compatible neighbouring room"),
    "snake_start":("Начните змейку с D9 или F9","Start the snake at D9 or F9"),
    "branch":("Змейка не допускает развилку или отдельную ветку","Snake requires a single chain"),
    "tip":("Продолжайте с конца предыдущего этапа","Continue at the previous tip"),
    "unknown":("Сначала уточните клетку во вкладке «Храм»","Identify this cell in Temple first"),
}


def restriction(t,s,plan,n,i):
    if i in s["unclear"]:return t(*RESTRICTIONS["unknown"])
    code=plan["blocked"][n][i]
    return t(*RESTRICTIONS[code]) if code else ""


def efficiency(t,before,after):
    def ratio(m):return f'{m["linked"]}/{m["rooms"]}' if m["rooms"] else "—"
    return (t("Связано ","Linked ")+ratio(before)+" → "+ratio(after)
            +f'   ·   III+  {before["high"]} → {after["high"]}')


def stage_editor(parent,t,state,apply):
    from tkinter import ttk
    from dashboard import button,label
    win=tk.Toplevel(parent,bg=theme.BG,padx=16,pady=14)
    win.title(t("Змейка · будущие карты","Snake · future cards"))
    win.transient(parent.winfo_toplevel())
    label(win,t("План после текущей руки","Plan after current hand"),13,theme.ACCENT,True)
    label(win,t("Задайте до трёх рук. Пустая рука завершает прогноз. Стрелки указывают выходы дорог.",
                "Choose up to three hands. An empty hand ends the forecast. Arrows mark road exits."),10,theme.SOFT,pady=8)
    cards=[None,{"k":"path"}]
    cards.extend({"k":"path","exits":mask} for mask in (5,10,3,6,12,9,7,11,13,14))
    cards.extend({"k":k} for k in NAMES if k not in ("path","atziri","architect","reward","legion","transcendent","water","mountain","grass","forest","swamp","desert"))
    captions=["—"]+[name(t,c["k"])+(" "+"".join(a for d,a in enumerate("↗↘↙↖") if c.get("exits",15)&(1<<d)) if c["k"]=="path" else "") for c in cards[1:]]
    fields=[]
    for j in range(3):
        group=tk.Frame(win,bg=theme.PANEL,padx=6,pady=5)
        group.grid_columnconfigure(0,weight=1)
        group.pack(side="left",padx=3,anchor="n")
        label(group,t("Этап ","Stage ")+str(j+2),11,theme.MINT,True)
        hand=(state.get("stages",[])+[[],[],[]])[j]
        fields.append([])
        for i in range(6):
            f=ttk.Combobox(group,values=captions,width=24,state="readonly")
            f.pack(pady=3)
            f.current(cards.index(hand[i]) if i<len(hand) and hand[i] in cards else 0)
            fields[-1].append(f)
    def accept():
        hands=[[cards[f.current()] for f in group if f.current()>0] for group in fields]
        if [] in hands:hands=hands[:hands.index([])]
        apply(copy.deepcopy(hands))
        win.destroy()
    button(group,t("Рассчитать","Calculate"),accept,True,side="bottom",pady=6)
    win.grab_set()


def compare_plans(state):
    if state["unclear"] or state["unsure"] or not state["hand"]:return {}
    return {goal:strategy.route(dict(state,goal=goal)) for goal in ("rush","farm","money")}


def risk(t,choice):
    notes=[]
    if choice.get("dead_end"):
        notes.append(t("Тупик · нет места для продолжения","Dead end · no space to extend"))
    if choice.get("lost"):
        notes.append(t("Не останется места для карт ","No remaining spot for cards ")+
                     ", ".join(f"№{n+1}" for n in choice["lost"]))
    if choice.get("joins",0)>1:
        notes.append(t("Соединит несколько ветвей","Connects multiple neighbours"))
    return " · ".join(notes)


def sync_scan(app,state,plan):
    # Compare editable fields only. Geometry and cached planner output can vary per frame.
    previous=getattr(app,"temple_seen",None)
    draft=getattr(app,"temple_draft",None)
    if state["unclear"] or state["unsure"]:return
    app.temple_seen=state
    fields=("board","tier","hand","exits","unclear","unsure","stages","snake_tip")
    baseline=previous or empty()
    if draft and any(draft.get(k)!=baseline.get(k) for k in fields):return
    # The editor changes tier offsets, leaving the scanned tier array intact.
    # A fresh scan may already imply nonzero offsets without any manual edit.
    if draft and "more" in draft:
        offsets=baseline.get("more")
        if offsets is None:
            offsets=strategy.route(baseline)["more"] if any(baseline["tier"]) else [0]*81
        if draft["more"]!=offsets:return
    app.temple_draft=copy.deepcopy(state)
    update=getattr(app,"update_temple",None)
    if update:update(state,plan)


def draw_trail(canvas,step,points,scale):
    for a,b in zip(step.get("trail",()),step.get("trail",())[1:]):
        if abs(a%9-b%9)+abs(a//9-b//9)!=1:continue
        canvas.create_line(*points[a],*points[b],fill=theme.MINT,width=max(2,round(3*scale)),
                           dash=(5,4),tags="route330")


def draw_route(c,s,result,w,h,scale):
    if result.get("goal")!=s.get("goal","rush"):return
    if not result["steps"] or s.get("unclear") or s.get("unsure"):return
    if s.get("goal")!="snake":
        draw_trail(c,result["steps"][0],[(x*w,y*h) for x,y in s["spots"]],scale)
        return
    route=[step["i"] for step in result["steps"]]
    if route[0] in (75,77):route.insert(0,76)
    route.extend(result.get("future",[]))
    future=set(result.get("future",[]))
    for a,b in zip(route,route[1:]):
        if abs(a%9-b%9)+abs(a//9-b//9)!=1:continue
        x,y=s["spots"][a]
        u,v=s["spots"][b]
        preview=b in future
        c.create_line(x*w,y*h,u*w,v*h,fill=theme.VIOLET if preview else theme.MINT,
                      width=max(2,round(scale*(4 if preview else 6))),
                      dash=(6,6) if preview else (),stipple="gray50" if preview else "gray75",
                      arrow="last",arrowshape=(7,9,4))


def draw(app,area,s,result,view=None):
    _,x,y,w,h=area
    labels=view or app.labels
    labels.live_geometry=x,y,w,h
    try:labels.draw([])
    finally:del labels.live_geometry
    c=labels.canvas
    c.delete("all")
    c.temple_matte=theme.BG
    c.road_images={}
    scale=max(.68,h/1440)
    def tag(x,y,text,color,anchor="center"):
        theme.hud_badge(c,x,y,text,color,18,anchor,scale)
    left=w-round(410*scale)
    uncertain=bool(s["unclear"] or s["unsure"])
    # Room recognition is useful even when there is no safe placement.
    for i,k in enumerate(s["board"]):
        if not k or k=="path" or i in s["unclear"]:continue
        px,py=s["spots"][i]
        tier=s["tier"][i]
        suffix=" "+TIERS[tier] if 0<tier<len(TIERS) else ""
        theme.hud_badge(c,px*w,py*h+32*scale,cell(i)+suffix,theme.SOFT,13,"center",scale)
    for i in s["unclear"]:
        px,py=s["spots"][i]
        tag(px*w,py*h+34*scale,cell(i)+" ?",theme.VIOLET)
    # A highlighted first move is confirmed independently of distant unknown cells.
    confirmed=False
    if uncertain and not s["unsure"] and result["steps"]:
        first=result["steps"][0]
        confirmed=(first["i"] in s["lit"] and not s["board"][first["i"]] and
                   (s.get("selected_card")==first["n"] or len(s["hand"])==1))
        if confirmed:
            result=dict(result,steps=[first],future=[])
    planned=set() if uncertain and not confirmed else {step["n"] for step in result["steps"]}
    unused=[(i,card) for i,card in enumerate(s["hand"]) if i not in planned]
    if unused:
        top=round(h*.41)
        tag(left,top,app.tr("Карты в руке","Cards in hand") if not planned else
            app.tr("Вне маршрута","Outside route"),theme.SOFT,"w")
        for j,(i,card) in enumerate(unused,1):
            cy=top+j*43*scale
            symbol(c,left+13*scale,cy,card["k"],round(36*scale),card.get("exits",15))
            prefix="" if s["unsure"] else f"№{i+1}   "
            tag(left+42*scale,cy,prefix+name(app.tr,card["k"]),theme.INK,"w")
    if uncertain and not confirmed:
        tag(left,26*scale,app.tr("Храм · неполный скан","Temple · partial scan"),theme.VIOLET,"w")
        tag(left,76*scale,app.tr("Проверьте распознавание в Храме","Check recognition in Temple"),theme.VIOLET,"w")
        return
    if confirmed:
        tag(left,26*scale,app.tr("Неполный скан · ход по подсветке","Partial scan · highlighted move"),theme.MINT,"w")
    else:
        tag(left,26*scale,objective(app.tr,s,result),theme.ACCENT,"w")
        tag(left,(33+43*(len(result["steps"])+3))*scale,efficiency(app.tr,result["before"],result["after"]),theme.MINT,"w")
        if result["steps"]:
            tag(left,(33+43*(len(result["steps"])+1))*scale,reason(app.tr,result["steps"][0],s.get("goal","rush")),theme.VIOLET,"w")
            if result.get("future"):
                preview=" → ".join(map(cell,result["future"][:4]))
                tag(left,(33+43*(len(result["steps"])+2))*scale,app.tr("Прогноз · ","Preview · ")+preview,theme.VIOLET,"w")
        draw_route(c,s,result,w,h,scale)
        if s.get("goal")=="snake" and result["steps"] and result["steps"][0]["i"] in (75,77):
            first=result["steps"][0]["i"]
            for i in (75,77):
                if i==first or not any(i in cells for cells in result["valid"]):continue
                px,py=s["spots"][i]
                tag(px*w,py*h,app.tr("Старт ","Start ")+cell(i),theme.VIOLET)
        if result["steps"]:
            first=result["steps"][0]
            recommended=next((o for o in result["choices"][first["n"]] if o["i"]==first["i"]),{})
            warning=risk(app.tr,{**recommended,**first})
            if warning:
                for n,msg in enumerate(warning.split(" · ")):
                    tag(left,(33+43*(len(result["steps"])+4+n))*scale,msg,theme.VIOLET,"w")
    for j,step in enumerate(result["steps"],1):
        cy=(33+j*43)*scale
        card=s["hand"][step["n"]]
        symbol(c,left+13*scale,cy,step["k"],round(36*scale),card.get("exits",15))
        tag(left+42*scale,cy,f'{j}   {cell(step["i"])}   {name(app.tr,step["k"])}   ·   №{step["n"]+1}',theme.INK,"w")
        px,py=s["spots"][step["i"]]
        size=round((86 if step["k"]=="path" else 43)*scale)
        dx,dy=h*.043,h*.037
        cx,cy=px*w,py*h
        color=theme.MINT if j==1 else theme.ACCENT
        c.create_polygon(cx,cy-dy,cx+dx,cy,cx,cy+dy,cx-dx,cy,
                         outline=color,fill="",width=max(2,round(3*scale)),tags="placement")
        symbol(c,cx,cy,step["k"],size,card.get("exits",15))
        tag(cx,cy+35*scale,f'{j} · {cell(step["i"])}',color)
    if s.get("goal")=="snake" and not result["steps"] and not s["unclear"] and not s["unsure"]:
        tag(left,100*scale,app.tr("Нет продолжения без развилки","No extension without a fork"),theme.SOFT,"w")
    elif s.get("goal")=="rush" and not result["steps"]:
        if any(not a["connected"] for a in result["aims"]):
            tag(left,83*scale,app.tr("Нет хода к цели · сохраните путь","No progress · keep the route clear"),theme.SOFT,"w")
    elif s["unclear"] or s["unsure"] or not result["steps"]:
        tag(left,338*scale,app.tr("Проверьте карты в «Инструментах»","Check cards in Tools"),theme.SOFT,"w")


def page(tools):
    from tkinter import ttk
    from dashboard import label,button,row
    import preferences
    app,t=tools.app,tools.t
    s=copy.deepcopy(getattr(app,"temple_draft",getattr(app,"temple_seen",empty())))
    history=[]
    current={}
    forecasts=[]
    selected=None
    editing=not bool(s["hand"])
    bar=row(tools.body,pady=(0,7))
    modes={}
    def mode(k):
        app.cfg["temple_goal"]=k
        if k!="snake":s.pop("snake_tip",None)
        preferences.save(app.cfg)
        refresh()
    for k in GOALS:
        modes[k]=button(bar,title(t,k),lambda k=k:mode(k))
    def compare():
        plans=compare_plans(s)
        if not plans:return
        win=tk.Toplevel(c,bg=theme.BG)
        win.title(t("Сравнение стратегий","Compare strategies"))
        win.transient(c.winfo_toplevel())
        win.resizable(False,False)
        win.bind("<Escape>",lambda e:win.destroy())
        def apply(k):
            win.destroy()
            mode(k)
        label(win,t("Прогноз для текущей руки","Forecast for the current hand"),13,theme.ACCENT,True,pady=10)
        for k,r in plans.items():
            card=row(win,theme.PANEL,padx=12,pady=4)
            head=row(card,padx=10,pady=5)
            button(head,title(t,k),lambda k=k:apply(k),k==s["goal"])
            label(head,efficiency(t,r["before"],r["after"]),10,theme.MINT,True,side="left")
            route=" → ".join(cell(step["i"]) for step in r["steps"])
            first=name(t,r["steps"][0]["k"])+" · " if route else ""
            label(card,first+(route or t("Нет хода","No move")),10,theme.INK,padx=12)
            changes=[f"{n} {b-a:+d}%" for n,a,b in zip(t(BONUSES,EN_BONUSES),r["before"]["bonus"],r["after"]["bonus"]) if a!=b]
            label(card,"  ·  ".join(changes) or t("Бонусы без изменений","No bonus changes"),10,theme.SOFT,padx=12,pady=6).config(wraplength=540)
        label(win,t("Нажмите на стратегию, чтобы выбрать её.","Click a strategy to select it."),10,theme.SOFT,pady=8)
        win.update_idletasks()
        owner=c.winfo_toplevel()
        x=owner.winfo_rootx()+(owner.winfo_width()-win.winfo_width())//2
        y=owner.winfo_rooty()+(owner.winfo_height()-win.winfo_height())//2
        win.geometry(f"+{max(0,x)}+{max(0,y)}")
        win.grab_set()
    tools.compare_temple=button(bar,t("Сравнить","Compare"),compare)
    key=display_hotkey(app.hotkeys["hotkey_temple"])
    label(bar,key+t("  ·  Скан в игре","  ·  Scan in game"),10,theme.MINT,True,side="right")
    toolbar=row(tools.body,pady=(0,5))
    detect=tk.BooleanVar(value=app.cfg.get("auto_temple",False))
    def toggle_scan():
        app.cfg["auto_temple"]=detect.get()
        preferences.save(app.cfg)
        if hasattr(app,"live"):
            app.live.pause()
            app.live.temple_muted=False
    tk.Checkbutton(toolbar,text=t("Автоскан пульта","Auto-scan console"),command=toggle_scan,
        variable=detect,bg=theme.BG,fg=theme.INK,activeforeground=theme.ACCENT,
        activebackground=theme.BG,selectcolor=theme.FIELD).pack(side="left")
    titlebox=tools.layout_name=ttk.Combobox(toolbar,width=17,values=list(temple_plans.layouts()))
    titlebox.pack(side="left",padx=6)
    titlebox.set(t("Мой храм","My Temple"))
    def save_layout():
        from tkinter import messagebox
        key=titlebox.get().strip()
        if key in temple_plans.layouts() and not messagebox.askyesno(t("Храм","Temple"),t("Заменить планировку?","Replace layout?"),parent=c):return
        try:temple_plans.save(key,s)
        except (ValueError,OSError):
            note.config(text=t("Проверьте имя и данные","Check name and data"))
            return
        titlebox.config(values=list(temple_plans.layouts()))
        note.config(text=t("Сохранено","Saved"))
    def restore_layout():
        try:data=temple_plans.restore(titlebox.get().strip())
        except ValueError:
            note.config(text=t("Планировка не найдена или повреждена","Missing or invalid layout"))
            return
        app.cfg["temple_goal"]=data["goal"]
        preferences.save(app.cfg)
        load(data)
    def stages(hands):
        remember()
        s["stages"]=hands
        mode("snake")
    tools.save_layout=button(toolbar,t("Сохранить","Save"),save_layout)
    tools.load_layout=button(toolbar,t("Открыть","Load"),restore_layout)
    tools.stages=button(toolbar,t("Этапы змейки","Snake stages"),lambda:stage_editor(c,t,s,stages))
    foot=row(tools.body,side="bottom",pady=(6,0))
    def preview():
        plan=next_preview(s,current)
        if plan:load(plan)
    tools.preview_temple=button(foot,t("Примерить ход","Preview move"),preview,True)
    last=button(foot,t("Последний скан","Last scan"),lambda:load(app.temple_seen))
    button(foot,t("Отменить ход","Undo"),lambda:undo())
    tools.clear_temple=button(foot,t("Очистить","Clear"),lambda:clear())
    note=label(foot,"",9,theme.SOFT,side="right")
    panel=tk.Frame(tools.body,bg=theme.PANEL)
    panel.pack(fill="both",expand=True)
    controls=tk.Frame(panel,bg=theme.PANEL)
    controls.pack(side="right",fill="y",pady=8,padx=10)
    c=tools.temple_canvas=tk.Canvas(panel,width=160,height=160,bg=theme.PANEL,highlightthickness=0)
    c.pack(fill="both",expand=True,padx=4,pady=4)
    goal=label(controls,"",10,theme.ACCENT,True,pady=4)
    goal.config(wraplength=322)
    tabs=row(controls,pady=4)
    edit=button(tabs,t("1. Храм","1. Temple"),lambda:select(None,True))
    use=button(tabs,t("2. Карты","2. Cards"),lambda:select(0,False))
    actions=row(controls,pady=5)
    keys=[k for k in NAMES if k not in ("atziri","reward")]
    pick=ttk.Combobox(actions,values=[name(t,k)for k in keys],state="readonly",width=21)
    pick.pack(side="left",padx=(0,6))
    pick.current(0)
    button(actions,t("+ Карта","+ Card"),lambda:add())
    hand=tk.Canvas(controls,width=312,height=64,bg=theme.SIDE,highlightthickness=0)
    hand.pack(fill="x",pady=4)
    timeline=tools.temple_timeline=ttk.Combobox(controls,state="readonly",width=34)
    timeline.pack(fill="x",pady=3)
    def cursor():
        return max(0,timeline.current())
    def change_step(event):
        tools.preview_temple.config(state="disabled" if cursor() or not next_preview(s,current) else "normal")
        paint()
        details()
    timeline.bind("<<ComboboxSelected>>",change_step)
    caption=label(controls,"",11,theme.MINT,True,pady=3)
    caption.config(wraplength=310)
    text=tk.Text(controls,width=36,height=6,bg=theme.PANEL,fg=theme.INK,wrap="word",relief="flat",
                 font=("Segoe UI",10),spacing3=4,highlightthickness=0)
    text.pack(fill="both",expand=True)
    text.tag_config("accent",foreground=theme.ACCENT,font=("Segoe UI",10,"bold"))
    centers={}
    def highlight(b,yes):
        b.config(bg=theme.ACCENT if yes else theme.FIELD,fg=theme.BG if yes else theme.INK)
    def step_of(n):
        return next(((j,step)for j,step in enumerate(current["steps"],1) if step["n"]==n),(None,None))
    def options():
        if editing or selected is None:return []
        return [o for o in current["choices"][selected] if s["goal"]!="snake" or o["score"]>=0]
    def paint(*args):
        if not current:return
        c.delete("all")
        hand.delete("all")
        w,h=c.winfo_width(),c.winfo_height()
        d=max(1,min(w/20,h/20))
        radius=d*.96
        stop=cursor()
        places={} if stop else {o["i"]:j for j,o in enumerate(options())}
        planned={a["i"]:(j,a) for j,a in enumerate(current["steps"][:stop or None],1)}
        for i in range(81):
            a,b=i%9-4,i//9-4
            centers[i]=(w/2+(a-b)*d,h/2+(a+b)*d)
        for i,k in enumerate(current["kind"]):
            x,y=centers[i]
            rank=places.get(i)
            best=rank==0 and (s["goal"]!="rush" or any(a["n"]==selected and a["i"]==i for a in current["steps"][:1]))
            border=theme.MINT if best else theme.ACCENT if rank is not None or k else theme.SELECT
            blocked=not stop and not editing and selected is not None and rank is None and not k
            if blocked:border="#494359"
            c.create_polygon(x-radius,y,x,y-radius,x+radius,y,x,y+radius,outline=border,
                fill=theme.SELECT if k or best else "#211f2d" if blocked else theme.BG,width=2 if best else 1,dash=(3,2) if rank is not None and not best else ())
        if not stop and forecasts and not editing:
            start=current["steps"][-1]["i"]
            for j,stage in enumerate(forecasts):
                route=[start]+[step["i"] for step in stage["steps"]]
                if len(route)<2:break
                color=(theme.VIOLET,theme.ACCENT,theme.MINT)[j]
                c.create_line(*(v for i in route for v in centers[i]),fill=color,width=3,dash=(5,3),tags="stage")
                start=route[-1]
                x,y=centers[start]
                c.create_text(x,y,text=str(j+2),fill=color,font=("Segoe UI",10,"bold"),tags="stage")
        elif not stop and current.get("future") and not editing and not s["unclear"] and not s["unsure"]:
            route=[current["steps"][-1]["i"],*current["future"]]
            c.create_line(*(v for i in route for v in centers[i]),fill=theme.VIOLET,width=2,dash=(4,4))
        # Extend each road slightly past the shared edge to avoid hairline seams.
        lines=[]
        c.road_images={}
        hand.road_images={}
        for i,k in enumerate(current["kind"]):
            if k!="path":continue
            x,y=centers[i]
            mask=s["exits"].get(str(i)) or road_directions(current["kind"],s["exits"],i)
            if i==76:mask|=4
            color=theme.ACCENT if current["inside"][i] else theme.SOFT
            lines.extend((line,color) for line in road_segments(x,y,d*.535,mask))
            if i==76:
                lines.append(([(x-.5*d,y+.5*d),(x-.87*d,y+.87*d)],color))
        paint_roads(c,lines,max(3,d*.54))
        for i,k in enumerate(current["kind"]):
            x,y=centers[i]
            rank=places.get(i)
            best=rank==0 and (s["goal"]!="rush" or any(a["n"]==selected and a["i"]==i for a in current["steps"][:1]))
            if k=="path":continue
            if k:
                symbol(c,x,y,k,max(10,int(1.43*d)),s["exits"].get(str(i),15))
                if k!="path" and current["tier"][i]:
                    c.create_text(x+d*.5,y+d*.37,text=TIERS[current["tier"][i]],fill=theme.MINT,font=("Segoe UI",-max(9,int(.48*d)),"bold"))
            elif i in s["unclear"]:
                c.create_text(x,y,text="?",fill=theme.SOFT)
            elif i in planned and not editing:
                n,a=planned[i]
                if a["k"]=="path":
                    road(c,x,y,d*.49,s["hand"][a["n"]].get("exits",15),theme.MINT)
                    x,y=x-d*.67,y-d*.04
                else:
                    symbol(c,x,y,a["k"],max(10,int(1.22*d)),s["hand"][a["n"]].get("exits",15))
                    x,y=x-d*.47,y-d*.44
                r=d*.36
                c.create_oval(x-r,y-r,x+r,y+r,fill=theme.MINT if n==1 else theme.ACCENT,outline="",tags="suggestion")
                c.create_text(x,y,text=str(n),fill=theme.BG,font=("Segoe UI",-max(9,int(.5*d)),"bold"))
            elif rank is not None or editing or i==4:
                c.create_text(x,y,text=cell(i),fill=theme.MINT if best else theme.SOFT,font=("Segoe UI",-max(8,int(d*.48)),"bold"))
        x,y=centers[4]
        symbol(c,x+d,y-d,"atziri",max(10,int(1.65*d)))
        x,y=centers[76]
        c.create_polygon(x-d*.8,y+d*.8,x-d*.83,y+d*1.22,x-d*1.22,y+d*.83,fill=theme.MINT,outline="")
        if stop:
            target=current["steps"][stop-1]
            draw_trail(c,target,centers,d/22)
            x,y=centers[target["i"]]
            c.create_oval(x-d*.8,y-d*.8,x+d*.8,y+d*.8,outline=theme.MINT,width=2,tags="focus330")
        for j in range(6):
            x=26+j*52
            hand.create_rectangle(x-24,6,x+24,57,fill=theme.SELECT if j==selected else theme.PANEL,
                                  outline=theme.ACCENT if j==selected else theme.LINE)
            if j<len(s["hand"]):
                v=s["hand"][j]
                symbol(hand,x,32,v["k"],38,v.get("exits",15))
                order,_=step_of(j)
                if order:hand.create_text(x-17,14,text=str(order),fill=theme.MINT,font=("Segoe UI",10,"bold"))
            else:hand.create_text(x,32,text="+",fill=theme.SOFT)
    def details(i=None):
        if not current:return
        text.config(state="normal")
        text.delete("1.0","end")
        def line(value,accent=False):
            text.insert("end",value+"\n","accent" if accent else "")
        if cursor():
            step=current["steps"][cursor()-1]
            line(reason(t,step,s["goal"]),True)
            warning=risk(t,step)
            if warning:line(warning,True)
            if step.get("trail"):
                line(" → ".join(map(cell,step["trail"])))
            else:line(t("Пока нет связи со входом","Not connected to entrance yet"))
            for j,old,new in step["ups"]:
                line(f"{cell(j)}   {TIERS[old]} → {TIERS[new]}")
            for title_,old,new in zip(t(BONUSES,EN_BONUSES),step["before"],step["after"]):
                if old!=new:line(f"{title_}   {old}% → {new}%")
            line(t("Просмотр · для правок выберите весь план","Preview · choose full plan to edit"))
            text.config(state="disabled")
            return
        if i is not None and not editing and selected is not None:
            why=restriction(t,s,current,selected,i)
            if why:
                line(cell(i)+" · "+why,True)
                text.config(state="disabled")
                return
        if not editing and selected is not None:
            opts=options()
            candidate=next((o for o in opts if o["i"]==i),opts[0] if opts else {})
            warning=risk(t,candidate)
            if warning:line(warning,True)
        if not s["unclear"] and not s["unsure"]:
            after=forecasts[-1]["after"] if forecasts else current["after"]
            line(efficiency(t,current["before"],after),True)
            for title_,a,b in zip(t(BONUSES,EN_BONUSES),current["before"]["bonus"],after["bonus"]):
                if a!=b:line(f"{title_}  {a}% → {b}%")
            for j,stage in enumerate(forecasts,2):
                cells=" → ".join(cell(step["i"]) for step in stage["steps"])
                line(t("Этап ","Stage ")+str(j)+" · "+(cells or t("нет хода","blocked")),True)
                for step in stage["steps"]:
                    line(cell(step["i"])+"  "+name(t,step["k"])+f' · №{step["n"]+1}')
        if editing or selected is None:
            caption.config(text=name(t,keys[pick.current()]))
            line(t("ЛКМ ставит комнату, ПКМ убирает. Повторный клик меняет уровень.","Left click sets a room, right click clears it. Click again to change tier."))
            line(t("Добавляйте карты сверху вниз. ПКМ на карте удаляет её.","Add cards from top to bottom. Right click a card to remove it."))
        else:
            card=s["hand"][selected]
            opts=options()
            choice=next((x for x in opts if x["i"]==i),opts[0] if opts else None)
            caption.config(text=name(t,card["k"])+("  ·  "+TIERS[choice["tier"]] if choice else ""))
            if card["k"]=="generator":
                line(t("Динамо-машине нужен выход коридора в сторону клетки.","A corridor exit must face the Dynamo cell."))
            if not opts and s["goal"]=="snake":
                line(t("Нет хода без развилки. Сохраните карту или смените режим.","No extension without a fork. Keep the card or switch modes."))
            elif not opts:
                line(t("Сейчас нет допустимых клеток. Сначала сделайте предыдущие ходы.","No valid cells yet. Play earlier steps first."))
            else:
                best=t("Допустимо","Valid") if s["goal"]=="rush" and not any(a["n"]==selected for a in current["steps"][:1]) else t("Лучшее сейчас","Best now")
                line(best+"  ·  "+cell(opts[0]["i"])+
                     (t("     Ещё ","     Also ")+", ".join(cell(x["i"]) for x in opts[1:4]) if len(opts)>1 else ""),True)
                if i is not None and choice["i"]==i:line(t("Просмотр","Preview")+"  ·  "+cell(i))
                if not choice["connected"]:line(t("Комната пока не соединена с входом","Not connected to entrance yet"))
                if choice["lit"]:line(t("В радиусе генератора","Within generator range"))
                for j,a,b,k in choice["ups"]:line(f"{cell(j)}  {name(t,k)}  {TIERS[a]} → {TIERS[b]}")
                for label,a,b in zip(t(BONUSES,EN_BONUSES),current["bonus"],choice["after"]):
                    if a!=b:line(f"{label}   {a}% → {b}%")
                line(t("ЛКМ ставит карту в подсвеченную клетку.","Click a highlighted cell to place this card."))
        if current["steps"]:
            line(t("Зачем первый ход","Why this first move")+" · "+reason(t,current["steps"][0],s["goal"]),True)
            line(t("Порядок для всей руки","Plan for all cards"),True)
            for j,a in enumerate(current["steps"],1):
                line(f'{j}   {cell(a["i"])}   {name(t,a["k"])}   ·   №{a["n"]+1}')
            if not forecasts and current.get("future") and not s["unclear"] and not s["unsure"]:
                line(t("Пунктир · прогноз для будущих карт","Dashed line · future cards preview"),True)
                line(" → ".join(map(cell,current["future"][:6])))
        if s["goal"]=="rush":
            for aim in current["steps"][-1].get("progress",[]) if current["steps"] else []:
                left=aim["after"]
                line(name(t,aim["what"])+" · "+(t("доступно","connected") if aim["connected"] else
                     t("после плана осталось ","remaining after plan ")+str(left) if left<99 else t("нет пути","blocked")))
            if "key" not in s["board"] and not any(c["k"]=="key" for c in s["hand"]):
                line(t("Ключницы нет · сначала победите Архитектора","No Royal Access · defeat the Architect first"),True)
            else:
                line(t("Ключница → Атзири","Royal Access → Atziri"),True)
        text.config(state="disabled")
    def select(n,mode=False):
        nonlocal editing,selected
        editing=mode
        timeline["values"]=[t("Весь план","Full plan")]+([] if editing or s["unclear"] or s["unsure"] else [
            f'{j} · {cell(a["i"])} · {name(t,a["k"])} · №{a["n"]+1}' for j,a in enumerate(current["steps"],1)])
        timeline.current(0)
        tools.preview_temple.config(state="normal" if next_preview(s,current) else "disabled")
        selected=n if n is not None and n<len(s["hand"]) else None
        highlight(edit,editing)
        highlight(use,not editing)
        paint()
        details()
    def remember():
        history.append(copy.deepcopy(s))
        del history[:-40]
    def refresh(result=None):
        nonlocal current,forecasts
        last.config(state="normal" if hasattr(app,"temple_seen") else "disabled")
        configure(app,s)
        current=result or strategy.route(s)
        forecasts=temple_plans.forecast(s,current)
        s["more"]=current["more"]
        tools.compare_temple.config(state="normal" if s["hand"] and not s["unclear"] and not s["unsure"] else "disabled")
        tools.preview_temple.config(state="normal" if next_preview(s,current) else "disabled")
        app.temple_draft=copy.deepcopy(s)
        for k,b in modes.items():highlight(b,k==s["goal"])
        goal.config(text=objective(t,s,current))
        problems=len(s["unclear"])+s["unsure"]
        note.config(text=(t("Проверить","Verify")+f" · {problems}") if problems else
                    t("Комнат и дорог","Rooms and paths")+f' · {sum(bool(v) for i,v in enumerate(s["board"]) if i!=76)}   /   '+t("Карт","Cards")+f' · {len(s["hand"])}/6')
        select(None if editing else (current["steps"][0]["n"] if current["steps"] else 0),editing)
    def load(data,result=None):
        nonlocal editing,s
        if not c.winfo_exists():return
        remember()
        s=copy.deepcopy(data)
        editing=not bool(s["hand"])
        refresh(result)
    app.update_temple=load
    def clear():
        nonlocal s,editing
        if getattr(app,"_temple_job",None) is getattr(app,"_army_job",None) and getattr(app,"_army_job",None):
            app.hide()
        if hasattr(app,"temple_seen"):
            del app.temple_seen
        history.clear()
        s=empty()  # fixed entrance is part of the grid
        editing=True
        pick.current(0)
        refresh()
    def undo():
        nonlocal s,editing
        if history:
            s=history.pop()
            if s.get("goal") in GOALS and s["goal"]!=app.cfg["temple_goal"]:
                app.cfg["temple_goal"]=s["goal"]
                preferences.save(app.cfg)
            editing=not s["hand"]
            refresh()
    def add():
        nonlocal editing
        k=keys[pick.current()]
        if len(s["hand"])==6 or k in ("architect","legion","transcendent"):
            note.config(text=t("Эту карту нельзя добавить","Cannot add this card"))
            return
        remember()
        s["hand"].append({"k":k})
        s["unsure"]=max(0,s["unsure"]-1)
        editing=False
        refresh()
    def hand_click(e):
        if cursor():return
        n=e.x//52
        if 0<=n<len(s["hand"]):
            if e.num==3:
                remember()
                s["hand"].pop(n)
                s.pop("selected_card",None)
                s["lit"]=[]
                refresh()
            else:select(n)
        elif e.num==1:add()
    def locate(e):
        if not centers:return
        i=min(centers,key=lambda j:(centers[j][0]-e.x)**2+(centers[j][1]-e.y)**2)
        x,y=centers[i]
        if abs(e.x-x)+abs(e.y-y)<=min(c.winfo_width(),c.winfo_height())/20:return i
    def click(e):
        if cursor():return
        i=locate(e)
        if i is None or i==76:return
        if not editing:
            if e.num==3:undo();return
            if selected is None or not any(o["i"]==i for o in options()):
                details(i)
                note.config(text=cell(i)+t(" · недоступно"," · unavailable"))
                return
            candidate=next(o for o in options() if o["i"]==i)
            warning=risk(t,candidate)
            if warning:
                from tkinter.messagebox import askyesno
                if not askyesno(cell(i),warning+"\n"+t("Продолжить?","Continue?"),parent=c):return
            remember()
            card=s["hand"].pop(selected)
            k=card["k"]
            s["exits"][str(i)]=card.get("exits",15)
            if s["goal"]=="snake":
                s["snake_tip"]=i
                if not s["hand"] and s.get("stages"):
                    s["hand"]=s["stages"].pop(0)
        else:
            k=keys[pick.current()] if e.num!=3 else None
            if k in ("key","architect") and k in s["board"] and s["board"][i]!=k:return
            remember()
            if k and k==s["board"][i] and k!="path":
                s["more"][i]+=current["tier"][i]%4+1-current["tier"][i]
                refresh()
                return
            s.pop("snake_tip",None)
            s["exits"].pop(str(i),None)
        s["more"][i]=0
        s["board"][i]=k
        if i in s["unclear"]:s["unclear"].remove(i)
        s["lit"]=[]
        s.pop("selected_card",None)
        refresh()
    def hover(e):
        if cursor():return
        i=locate(e)
        if i is not None:
            k=current["kind"][i]
            note.config(text=cell(i)+"   "+(name(t,k) if k else t("Свободно","Empty")))
            if not editing and selected is not None:details(i)
    hand.bind("<Button-1>",hand_click)
    hand.bind("<Button-3>",hand_click)
    pick.bind("<<ComboboxSelected>>",lambda e:select(None,True))
    c.bind("<Configure>",paint)
    c.bind("<Button-1>",click)
    c.bind("<Button-3>",click)
    c.bind("<Motion>",hover)
    c.bind("<Leave>",lambda e:details())
    refresh()
