"""Themed chest and backpack for the two summary badges."""
import theme
from orb_prices import price_text

def total_badge(c,tag,x,y,text,style,scale,chest):
    size,height=style or (max(10,round(16*scale)),round(39*scale))
    if not style:
        y-=height/2
    unit=max(1,height/32)
    opts=dict(tags=(tag,))
    tid=price_text(c,x+14*unit,y,text=text,font=("Segoe UI",size,"bold"),
                      anchor="center",fill=theme.INK,**opts)
    l,_,r,_=c.bbox(tid)
    box=(l-34*unit,y-height/2,r+8*unit,y+height/2)
    bg=c.create_rectangle(*box,fill=theme.SIDE,outline=theme.LINE,width=1,**opts)
    c.tag_lower(bg,tid)
    def coords(*points):
        return [(l-18*unit if i%2==0 else y)+v*unit for i,v in enumerate(points)]
    def shape(*points,fill=theme.SELECT):
        c.create_polygon(*coords(*points),fill=fill,outline=theme.ACCENT,width=1,**opts)
    if chest:
        shape(-10,-2,-10,-6,-7,-9,7,-9,10,-6,10,-2)
        shape(-10,0,10,0,10,8,-10,8)
        for dx in (-7,7):
            c.create_line(*coords(dx,-8,dx,8),fill=theme.ACCENT,**opts)
        shape(-2,-3,2,-3,2,2,-2,2,fill=theme.GLOW)
    else:
        shape(-4,-7,-3,-11,3,-11,4,-7,fill=theme.SIDE)
        shape(-9,8,-8,-5,-5,-8,5,-8,8,-5,9,8,6,10,-6,10)
        shape(-8,-5,8,-5,6,-1,0,1,-6,-1,fill=theme.LINE)
        shape(-5,3,5,3,5,7,-5,7,fill=theme.FIELD)
    return tuple(round(v) for v in box)

