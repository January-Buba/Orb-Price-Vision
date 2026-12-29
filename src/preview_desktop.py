"""Local Tauri preview. All Tk operations run on the UI thread."""
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import storage

PAGES = {"market": 1, "classic": 0, "settings": 3, "diagnostics": 4, "maps": 5}


def dispatch(app, action):
    if action == "refresh":
        if app.ninja.enabled:
            app.refresh_prices()
    elif action in PAGES or action in ("army", "temple"):
        app.restore()
        if action in PAGES:
            app.render(PAGES[action])
        else:
            app.open_tool(int(action == "temple"))


def snapshot(app):
    from overlay import display_hotkey
    n = app.ninja
    rates = n._cache.rates if n._cache else {}
    return dict(lang=app.cfg["lang"], league=app.league_title(app.cfg["league"]),
                rates=[1, rates.get("chaos"), rates.get("exalted")],
                age=app.local(n.age_text()), busy=n._refreshing, online=n.enabled,
                items=len(n._cache.by_name) if n._cache else 0,
                keys=[display_hotkey(app.hotkeys.get("hotkey_"+k,"")) for k in
                      ("price_check","scan","army","temple")])


class Preview:
    def __init__(self, app):
        self.app = app
        self.temp = tempfile.TemporaryDirectory(dir=storage.HOME,ignore_cleanup_errors=True)
        self.path = Path(self.temp.name)
        self.last = snapshot(app)
        storage.write(self.path/"status.json",self.last)
        self.started = time.monotonic()
        self.ready = False
        self.process = subprocess.Popen([str(Path(sys._MEIPASS)/"orb-desktop.exe")],
                                       env=dict(os.environ, OPV_BRIDGE=str(self.path)))
        app.root.after(100,self.poll)

    def poll(self):
        try:
            if self.process.poll() is not None:
                self.temp.cleanup()
                if not self.ready:
                    self.app.restore()
                elif self.app.win.state()=="withdrawn" and not self.app.tray:
                    self.app.to_tray()
                return
            if not self.ready:
                if (self.path/"ready").exists():
                    self.ready=True
                elif time.monotonic()-self.started>18:
                    raise TimeoutError("Desktop did not respond")
            data=snapshot(self.app)
            if data!=self.last:
                storage.write(self.path/"status.json",data)
                self.last=data
            cmd=self.path/"command"
            if cmd.exists():
                name=cmd.read_text(encoding="utf8")
                cmd.unlink()
                dispatch(self.app,name)
            self.app.root.after(250,self.poll)
        except Exception:
            logging.exception("Desktop preview")
            self.ready=False
            self.close()
            self.app.restore()

    def close(self):
        self.temp.cleanup()
