"""Colour palettes. Read colours as theme.BG at the moment of drawing: apply() changes them live."""

# name: (title ru, title en, background, side, panel, field, accent, text, muted text, good)
PALETTES={
    "night":("Орбита","Orbit","#0c1019","#111725","#192235","#243049","#72d9ff","#f1f5ff","#abbcd8","#74e6c6"),
    "graphite":("Графит","Graphite","#101113","#16181b","#1e2125","#2b2f35","#8fc7ff","#f1f3f5","#a3aab3","#7fdcae"),
    "exile":("Изгнанник","Exile","#10101b","#181827","#202036","#303049","#b9aeff","#f6f4ff","#b9b6d7","#82e1dd"),
    "crimson":("Багровая","Crimson","#130b0e","#1b1014","#27171c","#3a232a","#ff97a3","#ffeef0","#c09aa1","#7fdcb4"),
    "emerald":("Изумруд","Emerald","#08120f","#0d1a16","#132620","#1e382f","#72e2b4","#e9fbf4","#8fb5a6","#a8e66f"),
    "abyss":("Бездна","Abyss","#0f0a18","#160f22","#201731","#2f2345","#cda2ff","#f4edff","#ab9cc4","#73e0c4"),
}
DEFAULT="night"


def rgb(color):
    return [int(color[i:i+2],16) for i in (1,3,5)]


def mix(first,second,share):
    return "#"+"".join(f"{round(a+(b-a)*share):02x}" for a,b in zip(rgb(first),rgb(second)))


def luminance(color):
    channels=[v/255/12.92 if v<=10 else ((v/255+.055)/1.055)**2.4 for v in rgb(color)]
    return sum(v*k for v,k in zip(channels,(.2126,.7152,.0722)))


def readable(color):
    """The player's own accent, lightened until it can be read on the dark background."""
    while luminance(color)<.28:
        color=mix(color,"#ffffff",.1)
    return color


def apply(name=DEFAULT,accent=""):
    """BG…MINT come from the palette, the rest is derived from them."""
    global VIOLET
    global BG,SIDE,PANEL,FIELD,ACCENT,INK,SOFT,MINT,HOVER,SELECT,GLOW,LINE,DIM,BEST
    _,_,BG,SIDE,PANEL,FIELD,ACCENT,INK,SOFT,MINT=PALETTES[name]
    if accent:
        ACCENT=readable(accent)
    VIOLET="#b9a2ff" if name=="night" else mix(ACCENT,INK,.25)
    HOVER=mix(FIELD,INK,.1)        # buttons under the mouse, borders
    SELECT=mix(PANEL,ACCENT,.2)    # current page, selected rows, headings
    GLOW=mix(ACCENT,"#ffffff",.3)  # active button under the mouse, dear prices
    LINE=mix(ACCENT,BG,.3)         # frames of price labels
    DIM=mix(SOFT,BG,.45)           # excluded rows
    BEST=mix(PANEL,MINT,.13)       # best reward row


apply()


def hud_badge(canvas,x,y,text,color,size,anchor="center",scale=1):
    """Shared game marker with a rounded surface and a short status stripe."""
    item=canvas.create_text(x,y,text=text,fill=color,anchor=anchor,
                            font=("Segoe UI Semibold",-max(11,round(size*scale))))
    l,u,r,b=canvas.bbox(item)
    pad=max(5,round(7*scale))
    l,u,r,b=l-pad,u-3,r+pad,b+3
    d=min(7,(b-u)//3)
    panel=canvas.create_polygon(l+d,u,r-d,u,r,u,r,u+d,r,b-d,r,b,r-d,b,l+d,b,l,b,l,b-d,l,u+d,l,u,
                                smooth=True,splinesteps=5,fill=SIDE,outline=LINE)
    canvas.tag_lower(panel,item)
    canvas.create_line(l+1,u+d,l+1,b-d,width=2,fill=color,capstyle="round")
    return item


def style_action(widget,primary=False):
    """Keep button colours consistent in game and in the desktop editor."""
    widget.configure(activebackground=GLOW,activeforeground=BG,cursor="hand2",bd=0,relief="flat")
    widget.bind("<Enter>",lambda e:widget.configure(bg=GLOW if primary else HOVER))
    widget.bind("<Leave>",lambda e:widget.configure(bg=ACCENT if primary else FIELD))
