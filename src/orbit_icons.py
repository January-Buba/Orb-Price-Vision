"""24-unit vector glyphs for the desktop shell, rasterised at the display DPI."""
from PIL import Image,ImageDraw,ImageTk


def glyph(parent,code,size,color):
    side=round(size*parent.winfo_fpixels("1i")/96)
    k=max(4,side//5)
    im=Image.new("RGBA",(24*k,24*k))
    draw=ImageDraw.Draw(im)
    width=round(1.6*k)
    def coords(args):return tuple(round(x*k) for x in args)
    def path(*points):draw.line(coords(points),fill=color,width=width,joint="curve")
    def ring(x,y,r):
        draw.ellipse(coords((x-r,y-r,x+r,y+r)),outline=color,width=width)
    def rect(x,y,w,h,r=1.5):
        draw.rounded_rectangle(coords((x,y,x+w,y+h)),radius=round(r*k),outline=color,width=width)
    if code==0xE80F:
        rect(3,3,7,10)
        rect(14,3,7,6)
        rect(3,16,7,5)
        rect(14,12,7,9)
    elif code==0xE9D2:
        path(3,3,3,20,21,20)
        path(6,15,11,10,14,13,21,6)
        path(15,6,21,6,21,12)
    elif code==0xE721:
        ring(10,10,7)
        path(15,15,21,21)
        path(7,10,10,7,13,10,10,13,7,10)
    elif code==0xE8EC:
        path(3,4,12,4,21,13,13,21,3,11,3,4)
        ring(8,8,1.8)
    elif code==0xE895:
        path(3,8,20,8,15,3)
        path(21,16,4,16,9,21)
    elif code==0xE707:
        path(3,6,9,3,15,6,21,3,21,18,15,21,9,18,3,21,3,6)
        path(9,3,9,18)
        path(15,6,15,21)
    elif code==0xE90F:
        path(3,4,7,5,20,18,18,20,5,7,3,4)
        path(13,20,20,13)
        path(3,20,10,13)
        path(4,13,10,19)
        path(14,9,19,4,21,3,20,6,16,10)
    elif code==0xECA5:
        for x,y in ((7,7),(17,7),(7,17)):
            rect(x-3.5,y-3.5,7,7)
        path(17,13,21,17,17,21,13,17,17,13)
    elif code==0xE790:
        path(4,14,15,3,20,8,9,19,4,20,4,14)
        path(13,5,18,10)
        path(5,14,10,19)
    elif code==0xE713:
        for y,x in ((5,8),(12,16),(19,10)):
            path(2,y,x-2,y)
            ring(x,y,2.7)
            path(x+2,y,22,y)
    elif code==0xE9D9:
        path(2,12,7,12,10,4,14,20,17,12,22,12)
    elif code==0xE8A5:
        ring(12,12,9.5)
        path(16,8,10,10,8,16,14,14,16,8)
    elif code==0xE823:
        ring(12,12,9)
        path(12,6,12,12,16,14)
    elif code==0xE81E:
        path(3,8,12,3,21,8,12,13,3,8)
        path(3,12,12,17,21,12)
        path(3,16,12,21,21,16)
    elif code==0xE7EE:
        path(4,4,12,3,20,4,20,11,18,16,12,21,6,16,4,11,4,4)
        path(8,13,12,8,16,13)
    elif code==0xE825:
        path(2,9,12,3,22,9,2,9)
        for x in (5,10,14,19):path(x,11,x,18)
        path(2,20,22,20)
    elif code==0xE722:
        for x,dx in ((3,5),(21,-5)):
            for y,dy in ((3,5),(21,-5)):
                path(x+dx,y,x,y,x,y+dy)
        path(3,12,21,12)
    elif code==0xE890:
        path(3,12,7,8,12,6,17,8,21,12,17,16,12,18,7,16,3,12)
        ring(12,12,3)
        path(3,21,21,3)
    elif code==0xE8AB:
        path(5,3,5,22)
        path(5,5,10,3,15,6,20,4,20,14,15,16,10,13,5,15)
    else:
        return ""
    return ImageTk.PhotoImage(im.resize((side,side),Image.Resampling.LANCZOS),master=parent)
