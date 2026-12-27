"""Small currency pictures in price labels, in place of the currency name or beside it."""
import re
from functools import cache
from PIL import Image, ImageTk
import storage

STYLES=("text","icon","both")
MARKS={"chaos":"\ue001","ex":"\ue002","div":"\ue003"}   # stand for a picture inside a label text
FILES={"\ue001":"chaos-orb","\ue002":"exalted-orb","\ue003":"divine-orb"}


def path(mark):
    return storage.HOME/"icons"/(FILES[mark]+".webp")


def mark(text,style,units):
    """'5 div' -> '5 <picture>' or '5 <picture> Div'. Names stay until the icons are downloaded."""
    if style=="text" or not all(path(m).exists() for m in FILES):
        return text
    return re.sub(r"(?<=\d )(chaos|ex|div)\b",lambda m:MARKS[m[1]]+(" "+units[m[1]] if style=="both" else ""),text)


def crowded(text):
    return bool(re.search("[\ue001-\ue003] \\w",text))


@cache
def picture(mark,height):
    with Image.open(path(mark)) as im:
        im=im.convert("RGBA")
        im=im.crop(im.getchannel("A").point(lambda a:255*(a>40)).getbbox())   # the files have wide empty margins
        return ImageTk.PhotoImage(im.resize((max(1,round(height*im.width/im.height)),height),Image.Resampling.LANCZOS))


def draw_text(c,x,y,text,font,fill,anchor,tag):
    """create_text that also draws pictures; the result works wherever canvas takes an item."""
    pieces=[p.strip() for p in re.split("([\ue001-\ue003])",text)]
    if len(pieces)==1:
        return c.create_text(x,y,text=text,font=font,fill=fill,anchor=anchor,tags=(tag,))
    group=None
    left=0
    for piece in filter(None,pieces):
        if piece in FILES:
            image=picture(piece,size)
            c.create_image(left,0,image=image,anchor="w",tags=(tag,group))
            left+=image.width()+gap
            continue
        item=c.create_text(left,0,text=piece,font=font,fill=fill,anchor="w",tags=(tag,))
        x0,y0,x1,y1=c.bbox(item)
        if group is None:
            group=f"{tag}-{item}"
            size,gap=round((y1-y0)*.8),max(1,round((y1-y0)*.08))
        c.addtag_withtag(group,item)
        left=x1+gap
    x0,y0,x1,y1=c.bbox(group)
    c.move(group,x-(x0 if "w" in anchor else x1 if "e" in anchor else (x0+x1)/2),y-(y1 if "s" in anchor else (y0+y1)/2))
    return group
