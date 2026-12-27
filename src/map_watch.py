"""Keep the modifiers of the current map on screen.

Only the area the player marked is captured, never the whole screen. Frames stay
in memory for one reading."""
from collections import Counter
from difflib import SequenceMatcher
from queue import SimpleQueue
import logging
import re
import threading
import time
import tkinter as tk
import numpy as np
from PIL import Image, ImageGrab, ImageTk
import desktop
import game_log
import lexicon
import map_info
import preferences
import screen_scan as sc
from live_scan import INTERVAL, game_rect
import theme

MATCH=.86  # share of equal letters; recognition slips a letter or two over the game picture
LOADING=3  # seconds after a new area while the old picture may still be on screen
FORGET=4   # readings without a modifier before it leaves the panel


def letters(text):
    return re.sub(r"[\W\d_]+","",text)


FORMS=[(letters(pattern),key,pattern.count("#")) for pattern,key in map_info.PATTERNS.items()]


def closest(text):
    """(score, mod id, how many numbers it has) of the most similar known modifier."""
    plain,best=letters(lexicon.fold(text)),(0,"",0)
    if len(plain)<8:
        return best
    matcher=SequenceMatcher(autojunk=False)
    matcher.set_seq2(plain)
    for form,key,numbers in FORMS:
        if abs(len(form)-len(plain))>.3*len(plain):
            continue
        matcher.set_seq1(form)
        floor=max(MATCH,best[0])
        if matcher.real_quick_ratio()>=floor and matcher.quick_ratio()>=floor:
            score=matcher.ratio()
            if score>=MATCH and score>best[0]:
                best=(score,key,numbers)
    return best


def read_lines(lines):
    """Recognised text -> {mod id: value}. A long modifier may take up to three lines."""
    mods,i={},0
    while i<len(lines):
        found=[(*closest(" ".join(lines[i:i+n])),n) for n in range(1,min(3,len(lines)-i)+1)]
        score,key,numbers,n=max(found,key=lambda f:f[0])
        if not key:
            i+=1
            continue
        rolls=map_info.template(" ".join(lines[i:i+n]))[1]
        # Specks of the background read as stray digits; real rolls are nearly always percentages.
        rolls=([r for r in rolls if "%" in r] or rolls)[:numbers]
        mods[key]="/".join(filter(None,[mods.get(key,""),*rolls]))
        i+=n
    return mods


def pixels(area,width,height):
    x,y,w,h=area
    return round(x*width),round(y*height),round((x+w)*width),round((y+h)*height)


def rows(words):
    """Recognised pieces -> text rows. The list is one column, so everything at one height is one row."""
    result=[]
    for text,x,y,_,h in sorted(words,key=lambda b:b[2]+b[4]/2):
        middle=y+h/2
        if result and abs(middle-result[-1][0])<.5*max(h,result[-1][1]):
            result[-1][2].append((x,text))
        else:
            result.append([middle,h,[(x,text)]])
    return [" ".join(text for _,text in sorted(row[2])) for row in result]


def recognise(img):
    """Two readings: as is, and only the blue of the modifier text for bright places."""
    img=img.convert("RGB")
    a=np.asarray(img).astype(np.int16)
    blue=255-np.clip((a[:,:,2]-np.maximum(a[:,:,0],a[:,:,1]))*2.1,0,255)
    text=Image.fromarray(blue.astype(np.uint8)).convert("RGB")
    text=text.resize((img.width*2,img.height*2),Image.Resampling.LANCZOS)
    return [rows(sc.ocr_image_boxes(view)) for view in (img,text)]


def read(img):
    plain,blue=map(read_lines,recognise(img))
    return {key:plain.get(key) or blue.get(key,"") for key in {**plain,**blue}}


class Tally:
    """One map list from many imperfect readings over a moving picture."""
    def __init__(self):
        self.votes,self.missing={},{}
        self.others=0

    def add(self,mods):
        if not mods:
            return
        if len(self.votes.keys()&mods.keys())<len(mods)/2:
            self.others+=1
            if self.votes and self.others<2:
                return   # one odd reading (an item tooltip, scenery) must not wipe the list
            self.votes,self.missing={},{}   # another map
        self.others=0
        for key in list(self.votes):
            self.missing[key]=0 if key in mods else self.missing.get(key,0)+1
            if self.missing[key]>=FORGET:
                del self.votes[key]
        for key,value in mods.items():
            votes=self.votes.setdefault(key,Counter())
            votes[value]+=1 if value else 0

    def mods(self):
        return {key:votes.most_common(1)[0][0] for key,votes in self.votes.items()}


class MapWatch:
    def __init__(self,app):
        self.app=app
        self.win=None
        self.knob=None   # the icon shown while Alt is held
        self.hidden=self.moving=False
        self.grip=None   # where the mouse holds the panel while it is dragged
        self.tally=Tally()
        self.log=game_log.AreaLog()
        self.log_due=0
        self.area=None      # where the player is, None without the game's log
        self.map=None       # the last map, still shown in the tab after leaving it
        self.maps={}        # map -> its list, for a return through a portal
        self.checked={}     # modifiers of the waystone checked last outside a map
        self.drawn=None
        self.busy=False
        self.due=self.quiet=0
        self.epoch=0
        self.jobs,self.results=SimpleQueue(),SimpleQueue()
        self.thread=None
        self.token=app.root.after(700,self.tick)

    def handles(self):
        return [desktop.u.GetParent(win.winfo_id()) for win in (self.win,self.knob) if win]

    def hide(self):
        if self.win:
            self.win.destroy()   # the icon goes with it
        self.win=self.knob=self.drawn=self.grip=None

    def pause(self,seconds):
        """Out of the way of a manual scan; the list itself is kept."""
        self.hide()
        self.quiet=time.monotonic()+seconds

    def toggle(self):
        self.hidden,self.moving=not self.hidden,False
        self.hide()
        self.app.show_current()

    def move(self,on):
        self.moving=on
        if on:
            self.hidden=False
        self.hide()
        self.app.show_current()

    def forget(self):
        self.hide()
        self.epoch+=1
        self.tally=Tally()
        if self.area in self.maps:
            self.maps[self.area]=self.tally
        self.app.show_current()

    def outside(self):
        """Hideout, town, campaign: known to be no map."""
        return self.area is not None and not game_log.is_map(self.area)

    def mods(self):
        return {**map_info.bosses(self.map,self.app.cfg),**self.tally.mods()}

    def waystone(self,mods):
        if self.outside():
            self.checked=mods

    def enter(self,area):
        """The game loaded another area."""
        self.area=area
        self.epoch+=1
        self.due=time.monotonic()+LOADING
        if area is None or self.outside():
            return
        self.map=area
        new=area not in self.maps
        self.tally=self.maps.setdefault(area,Tally())
        if new:
            self.tally.add(self.checked)
            self.checked={}
        self.app.show_current()

    def add(self,mods):
        before=self.tally.mods()
        self.tally.add(mods)
        if self.tally.mods()!=before:
            self.app.show_current()

    def stop(self):
        self.app.root.after_cancel(self.token)
        self.jobs.put(None)
        self.hide()

    def consume(self):
        while (job:=self.jobs.get()) is not None:
            self.work(*job)

    def work(self,area,box,epoch,ours):
        mods={}
        try:
            if game_rect()==area and epoch==self.epoch:
                _,ox,oy,_,_=area
                x0,y0,x1,y1=box
                with desktop.hidden_from_capture(ours):
                    img=ImageGrab.grab(bbox=(ox+x0,oy+y0,ox+x1,oy+y1),all_screens=True,include_layered_windows=False)
                mods=read(img)
        except Exception:
            logging.exception("Map area scan")
        finally:
            self.results.put((epoch,mods))

    def tick(self):
        app=self.app
        self.token=app.root.after(150,self.tick)
        chosen=app.cfg["map_mods"] and app.cfg["map_area"]
        if not self.results.empty():
            epoch,mods=self.results.get()
            self.busy=False
            if chosen and epoch==self.epoch:
                self.add(mods)
        area=game_rect() if chosen else None
        now=time.monotonic()
        if not area or now<self.quiet:
            self.hide()
            return
        if now>=self.log_due:
            self.log_due=now+1
            place=self.log.poll(area[0])
            if place!=self.area:
                self.enter(place)
        box=pixels(chosen,*area[3:])
        if self.hidden or self.outside() and not self.moving:
            self.hide()
        else:
            self.draw(area,box)
            self.show_knob(area,not self.moving and bool(desktop.u.GetAsyncKeyState(0x12)&0x8000))  # Alt
        if self.busy or now<self.due or self.outside() or app._scanning or app._stash_scanning:
            return
        self.busy=True
        self.due=now+INTERVAL
        if self.thread is None:
            self.thread=threading.Thread(target=self.consume,name="opv-map",daemon=True)
            self.thread.start()
        self.jobs.put((area,box,self.epoch,self.handles()))

    def draw(self,area,box):
        if self.grip:
            return
        app,cfg=self.app,self.app.cfg
        groups=map_info.shown(map_info.Waystone(mods=self.mods()),cfg)
        look=(area,box,groups,cfg["lang"],cfg["size"],cfg["opacity"],self.moving)
        if look==self.drawn:
            return
        self.hide()
        self.drawn=look
        if not groups and not self.moving:
            return
        self.win=win=tk.Toplevel(app.root,bg=theme.BG,padx=8,pady=4,highlightthickness=1,highlightbackground=theme.ACCENT if self.moving else theme.LINE)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost",True,"-alpha",cfg["opacity"])
        if self.moving:
            app.draw_movable(win,groups)
            self.make_draggable(win,area)
        else:
            app.draw_compact(win,groups)
        win.update_idletasks()
        # Beside the marked area, so the game's own list stays readable.
        _,ox,oy,w,h=area
        x,y=box[0]-win.winfo_reqwidth()-8,box[1]
        if x<0:
            x,y=box[2]-win.winfo_reqwidth(),box[3]+8
        if cfg["map_pos"]:
            x,y=round(cfg["map_pos"][0]*w),round(cfg["map_pos"][1]*h)
        self.place(win,area,x,y)
        win.deiconify()
        win.update_idletasks()
        desktop.transparent(win,not self.moving)  # clicks go to the game

    def show_knob(self,area,on):
        """A small icon on the corner of the panel; only it takes clicks, the rest still passes them."""
        if self.grip or not self.win or on==bool(self.knob):
            return
        if not on:
            self.knob.destroy()
            self.knob=None
            return
        self.knob=knob=tk.Toplevel(self.win,bg=theme.ACCENT)
        knob.withdraw()
        knob.overrideredirect(True)
        knob.attributes("-topmost",True)
        tk.Label(knob,text="✥",font=("Segoe UI",13,"bold"),bg=theme.ACCENT,fg=theme.BG,padx=5).pack()
        knob.update_idletasks()
        x,y=self.win.winfo_rootx()-area[1],self.win.winfo_rooty()-area[2]
        self.place(knob,area,x+self.win.winfo_width()-knob.winfo_reqwidth(),y)
        knob.deiconify()
        knob.update_idletasks()
        desktop.transparent(knob,False)
        self.make_draggable(self.win,area,knob)

    @staticmethod
    def place(win,area,x,y):
        """Put the panel at x, y of the game window, always completely inside it."""
        _,ox,oy,w,h=area
        x=max(0,min(x,w-win.winfo_reqwidth()))
        y=max(0,min(y,h-win.winfo_reqheight()))
        win.geometry(f"+{ox+x}+{oy+y}")
        return x,y

    def make_draggable(self,win,area,knob=None):
        """Drag the panel by itself, or by the icon that moves along with it."""
        _,ox,oy,w,h=area
        def follow(e):
            x,y=self.place(win,area,e.x_root-ox-self.grip[0],e.y_root-oy-self.grip[1])
            if knob:
                self.place(knob,area,x+win.winfo_width()-knob.winfo_reqwidth(),y)
            return x,y
        def press(e):
            self.grip=e.x_root-win.winfo_rootx(),e.y_root-win.winfo_rooty()
        def drag(e):
            if self.grip:
                follow(e)
        def release(e):
            if self.grip:
                x,y=follow(e)
                self.grip=None
                self.app.cfg["map_pos"]=[round(x/w,4),round(y/h,4)]
                preferences.save(self.app.cfg)
        held=knob or win
        held.config(cursor="fleur")
        # Labels pass their mouse events on to the window they are in.
        held.bind("<ButtonPress-1>",press)
        held.bind("<B1-Motion>",drag)
        held.bind("<ButtonRelease-1>",release)


def choose_area(app,img,origin,done):
    """Frozen game picture; the player drags a frame around the list. done(area or None)."""
    win=tk.Toplevel(app.root,bg=theme.BG,cursor="crosshair")
    win.overrideredirect(True)
    win.attributes("-topmost",True)
    win.geometry(f"{img.width}x{img.height}+{origin[0]}+{origin[1]}")
    canvas=tk.Canvas(win,highlightthickness=0,bg=theme.BG)
    canvas.pack(fill="both",expand=True)
    win.photo=ImageTk.PhotoImage(img)
    canvas.create_image(0,0,image=win.photo,anchor="nw")
    canvas.create_rectangle(0,img.height-54,img.width,img.height,fill=theme.BG,outline="")
    canvas.create_text(img.width//2,img.height-27,fill=theme.ACCENT,font=("Segoe UI",14,"bold"),
                       text=app.tr("Обведите мышью список свойств карты   •   Esc — отмена","Drag a frame around the map modifier list   •   Esc to cancel"))
    frame=canvas.create_rectangle(0,0,0,0,outline=theme.ACCENT,width=3)
    start=[]
    def finish(area=None):
        win.destroy()
        done(area)
    def move(e):
        if start:
            canvas.coords(frame,*start,e.x,e.y)
    def release(e):
        if not start:
            return
        (x0,x1),(y0,y1)=sorted((start[0],max(0,min(e.x,img.width)))),sorted((start[1],max(0,min(e.y,img.height))))
        if x1-x0<80 or y1-y0<20:  # a stray click
            start.clear()
            canvas.coords(frame,0,0,0,0)
            return
        finish([round(x0/img.width,4),round(y0/img.height,4),round((x1-x0)/img.width,4),round((y1-y0)/img.height,4)])
    canvas.bind("<ButtonPress-1>",lambda e:start.__setitem__(slice(None),[e.x,e.y]))
    canvas.bind("<B1-Motion>",move)
    canvas.bind("<ButtonRelease-1>",release)
    win.bind("<Escape>",lambda e:finish())
    win.focus_force()
    return win
