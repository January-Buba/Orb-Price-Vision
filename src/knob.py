"""A small icon on the corner of a panel while Alt is held: the only part that takes the mouse."""
import tkinter as tk
import desktop
import theme


class Knob:
    def __init__(self,root,rect,move,drop):
        """rect() -> x, y, width, height of the panel on the screen or None;
        move(x, y) -> where the panel really went; drop(x, y) saves the place."""
        self.root,self.rect,self.move,self.drop=root,rect,move,drop
        self.win=None
        self.grip=None   # where the mouse holds the panel while it is dragged

    def tick(self,on):
        if self.grip:
            return
        rect=self.rect() if on else None
        if not rect:
            self.hide()
            return
        if not self.win:
            self.win=win=tk.Toplevel(self.root,bg=theme.ACCENT)
            win.withdraw()
            win.overrideredirect(True)
            win.attributes("-toolwindow",True)
            win.attributes("-topmost",True)
            tk.Label(win,text="✥",font=("Segoe UI",13,"bold"),bg=theme.ACCENT,fg=theme.BG,padx=5).pack()
            win.update_idletasks()
            self.follow(*rect[:3])
            win.deiconify()
            win.update_idletasks()
            desktop.transparent(win,False)
            self.hold(win)
        self.follow(*rect[:3])
        self.win.lift()

    def hide(self):
        if self.win:
            self.win.destroy()
        self.win=self.grip=None

    def follow(self,x,y,width):
        if self.win:
            self.win.geometry(f"+{x+width-self.win.winfo_reqwidth()}+{y}")

    def hold(self,win):
        """Drag the panel by win: the icon or the panel itself."""
        def press(e):
            rect=self.rect()
            if rect:
                self.grip=e.x_root-rect[0],e.y_root-rect[1]
        def drag(e):
            rect=self.grip and self.rect()
            if not rect:   # the panel went away under the mouse
                self.grip=None
                return
            x,y=self.move(e.x_root-self.grip[0],e.y_root-self.grip[1])
            self.follow(x,y,rect[2])
            return x,y
        def release(e):
            place=drag(e)
            self.grip=None
            if place:
                self.drop(*place)
        win.config(cursor="fleur")
        # Labels pass their mouse events on to the window they are in.
        win.bind("<ButtonPress-1>",press)
        win.bind("<B1-Motion>",drag)
        win.bind("<ButtonRelease-1>",release)
