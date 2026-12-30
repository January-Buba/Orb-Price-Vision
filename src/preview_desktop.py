"""One Windows dashboard. Tauri renders navigation and the exchange workspace.
Game panels and editors share the existing UI thread and profile.
"""
import ctypes as c
from ctypes import wintypes as w
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import desktop
import storage
import theme

PAGES = {"home":0,"market":1,"settings":3,"diagnostics":4,"maps":5,"theme":6,
         "appraisal":7,"modules":8,"welcome":10,"labels":11,"deals":12}


def dispatch(app, action):
    if action in PAGES:
        if app.page!=PAGES[action] or getattr(app,"commands",None):
            app.render(PAGES[action])
    elif action in ("army","temple"):
        app.open_tool(int(action=="temple"))
    elif action=="connect":
        app.connect()
    elif action=="refresh":
        if app.ninja.enabled:
            app.refresh_prices()
    elif action=="pause":
        app.session.toggle_pause()
    elif action=="version":
        import updates
        updates.open_release(app)
    elif action in ("compact","expand"):
        app.preview.compact(action=="compact")
    elif action=="panels":
        app.render(6)
        app.panel_settings()
    else:
        fn={"tray":app.to_tray,"clipboard":app.clip_action,"exchange":app.exchange_panel,
            "trade":app._open_trade,"hotkeys":app.settings_panel,"commands":app.open_commands,
            "nextmap":app.loot_new_map}.get(action)
        if fn:
            fn()


def snapshot(app):
    from overlay import display_hotkey
    import modules
    n=app.ninja
    rates=n._cache.rates if n._cache else {}
    page=next((k for k,v in PAGES.items() if v==app.page),None)
    current=page or ("temple" if getattr(app,"last_tool",0) else "army")
    return dict(lang=app.cfg["lang"],league=app.league_title(app.cfg["league"]),
                rates=[1,rates.get("chaos"),rates.get("exalted")],
                age=app.local(n.age_text()),busy=n._refreshing or getattr(app,"_price_request",None) is n,online=n.enabled,
                notice=app.price_feedback(),
                items=len(n._cache.by_name) if n._cache else 0,
                keys=[display_hotkey(app.hotkeys.get("hotkey_"+k,"")) if modules.key_works(app.cfg,"hotkey_"+k) else "—"
                      for k in ("price_check","scan","army","temple")],
                session=list(app.session.values()),running=app.session.started is not None,paused=app.session.paused is not None,
                game=bool(app.last_state[-1]),page=current,commands=bool(getattr(app,"commands",None)),
                update=getattr(app,"new_release",None), motion=app.cfg["motion"],
                scale=app.cfg["ui_scale"]/100,
                detect=[bool(app.cfg.get("auto_mission") or app.cfg.get("auto_reserve")),bool(app.cfg.get("auto_temple"))],
                colors=[theme.BG,theme.SIDE,theme.PANEL,theme.INK,theme.ACCENT,theme.SOFT,theme.VIOLET,theme.MINT],
                mini=getattr(getattr(app,"preview",None),"mini",False))


class Preview:
    def __init__(self,app):
        import tkinter as tk
        self.app=app
        self.temp=tempfile.TemporaryDirectory(dir=storage.HOME,ignore_cleanup_errors=True)
        self.path=Path(self.temp.name)
        self.last=snapshot(app)
        storage.write(self.path/"status.json",self.last)
        self.started=time.monotonic()
        self.ready=self.mini=self.closed=False
        self.frame=tk.Frame(app.win,bg=theme.SIDE,bd=0,highlightthickness=0)
        self.frame.place(x=0,y=0,relwidth=1,relheight=1)
        self.frame.bind("<Configure>",self.resize)
        self.next_snapshot=0
        self.layout_key=None
        self.hwnd=None
        try:
            self.process=subprocess.Popen([str(Path(sys._MEIPASS)/"orb-desktop.exe")],
                env=dict(os.environ,OPV_BRIDGE=str(self.path),OPV_PARENT=str(self.frame.winfo_id())))
        except OSError:
            self.frame.destroy()
            self.temp.cleanup()
            raise
        app.root.after(70,self.poll)

    def resize(self,event=None):
        if self.hwnd and not self.closed:
            width,height=self.frame.winfo_width(),self.frame.winfo_height()
            # Do not block Tk while the WebView thread processes a DPI change.
            desktop.u.SetWindowPos(self.hwnd,None,0,0,width,height,0x4014)

    def layout(self):
        app=self.app
        full=app.page==0 and getattr(app,"commands",None) is None
        width=round(207*app.scale)
        key=(app.viewport,full,width)
        if key==self.layout_key:
            return
        self.layout_key=key
        app.sidebar.pack_forget()
        app.viewport.grid_configure(padx=(0 if full else width,0))
        self.frame.place_configure(width=0 if full else width,relwidth=1 if full else 0)
        self.frame.lift()
        app.win.after_idle(app.fit_shell)

    def compact(self,enabled):
        if enabled==self.mini:
            return
        win=self.app.win
        self.mini=enabled
        if enabled:
            self.original=(win.state(),win.geometry(),win.minsize(),win.attributes("-topmost"))
            win.state("normal")
            scale=win.winfo_fpixels("1i")/96
            win.minsize(round(420*scale),round(110*scale))
            win.geometry(f"{round(470*scale)}x{round(116*scale)}")
            win.attributes("-topmost",True)
        else:
            state,geometry,minimum,pinned=self.original
            win.minsize(*minimum)
            win.geometry(geometry)
            win.attributes("-topmost",pinned)
            if state=="zoomed":
                win.state(state)

    def poll(self):
        if self.closed:
            return
        try:
            if self.process.poll() is not None:
                raise RuntimeError(f"WebView closed ({self.process.returncode})")
            if not self.ready:
                marker=self.path/"ready"
                if marker.exists() and marker.stat().st_size:
                    self.hwnd=w.HWND(int(marker.read_text()))
                    pid=w.DWORD()
                    desktop.u.GetWindowThreadProcessId(self.hwnd,c.byref(pid))
                    if pid.value!=self.process.pid:
                        raise RuntimeError("Unexpected desktop window")
                    self.ready=True
                    self.resize()
                elif time.monotonic()-self.started>25:
                    raise TimeoutError("Desktop did not respond")
            if self.ready and not self.app.tray:
                files=sorted(self.path.glob("*.cmd"))
                for cmd in files:
                    name=cmd.read_text(encoding="utf8")
                    cmd.unlink()
                    try:
                        dispatch(self.app,name)
                    except Exception:
                        self.app.error(*sys.exc_info())
                previous=self.layout_key
                self.layout()
                if not files and previous==self.layout_key and time.monotonic()<self.next_snapshot:
                    self.app.root.after(95,self.poll)
                    return
                self.next_snapshot=time.monotonic()+(1.0 if self.app.page==0 else 2.0)
                data=snapshot(self.app)
                if data!=self.last:
                    try:
                        storage.write(self.path/"status.json",data)
                    except PermissionError:
                        # Retry on the next tick if Windows still has an open reader.
                        pass
                    else:
                        self.last=data
            self.app.root.after(90 if not self.app.tray else 600,self.poll)
        except Exception:
            logging.exception("Desktop fallback")
            self.close()
            self.app.preview=None
            self.frame.destroy()
            self.app.shell_key=None
            self.app.render()

    def close(self):
        self.closed=True
        if self.mini:
            self.compact(False)
        self.temp.cleanup()
