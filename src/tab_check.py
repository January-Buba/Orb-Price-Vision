"""Debug view: shows what the Ctrl+F window detection saw on one frame."""
from PIL import ImageDraw
from panels import title_boxes
from stash_layouts import TITLES
from stash_scan import occupied_slots, stash_region_right

STASH="#b9aeff"
INVENTORY="#50dcff"
LAYOUT="#7CFC5A"


def annotate(img,probe):
    out=img.copy()
    draw=ImageDraw.Draw(out)
    line=max(2,round(img.height/540))
    def box(rect,color,width=line):
        x,y,w,h=rect
        draw.rectangle((x,y,x+w,y+h),outline=color,width=width)
    for name,(text,known) in probe["titles"].items():
        if known:
            x0,y0,x1,y1=title_boxes(img.size)[name]
            box((x0,y0,x1-x0,y1-y0),STASH if name=="stash" else INVENTORY,line*2)
    if probe["mode"]=="ritual":
        x,y,dx,dy=probe["ritual"]
        box((x,y,12*dx,10*dy),STASH,line*2)
        return out
    w,h=img.size
    box((0,int(h*.105),stash_region_right(w,h),int(h*.86)-int(h*.105)),STASH,line)
    if probe.get("layout"):
        for rect,_ in probe["layout"][1]:
            box(rect,LAYOUT,1)
        for rect in probe["owned"]:
            box(rect,LAYOUT,line*2)
    else:
        for rect in probe["stash_slots"]:
            box(rect,STASH,line*2)
    for rect in probe["inv_grid"]:
        box(rect,INVENTORY,1)
    for rect in occupied_slots(img,probe["inv_grid"]):
        box(rect,INVENTORY,line*2)
    return out


def report(img,probe,t):
    mode=probe["mode"]
    title={"ritual":t("Дары Ритуала","Ritual Favours"),"stash":t("Тайник","Stash"),
           "inventory":t("Только инвентарь","Inventory only"),
           "reward":t("Окно наград или неизвестное окно","Reward or unknown window")}[mode]
    if mode=="ritual":
        return title,t("Найдены золотой заголовок и сетка 12×10.","Gold title and 12×10 grid found.")
    def header(name):
        text,known=probe["titles"][name]
        return (f"«{text}»" if text else t("не прочитан","not read"))+("" if known or not text else t(" — не распознан"," — not recognised"))
    yes=lambda v:t("да","yes") if v else t("нет","no")
    layout=probe.get("layout")
    return title,"\n".join(([
        t("Раскладка вкладки (зелёная): ","Tab layout (green): ")+t(*TITLES[layout[0]]),
        t("Подтверждено предметов по местам: ","Items confirmed by place: ")+str(len(probe["owned"]))] if layout else [])+[
        t("Определено по: ","Decided by: ")+(t("заголовку окна","window title") if probe["titled"] else t("ячейкам, заголовки не распознаны","cells, no title recognised")),
        t("Заголовок слева: ","Left title: ")+header("stash"),
        t("Заголовок справа: ","Right title: ")+header("inventory"),
        t("Занятых ячеек слева (жёлтые): ","Occupied cells on the left (yellow): ")+str(len(probe["stash_slots"])),
        t("Сетка инвентаря справа (голубая): ","Inventory grid on the right (blue): ")+yes(probe["inv_grid"]),
        t("Занятых клеток инвентаря: ","Occupied inventory cells: ")+str(len(occupied_slots(img,probe["inv_grid"]))),
        t("Строк с названиями наград: ","Reward name rows: ")+str(len(probe["printed"] or []))])
