import os
# Tiny template matrices should not fan out across all CPU cores during gameplay.
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["MKL_NUM_THREADS"]="1"
import sys
import time
import ctypes
import urllib.parse
import threading
import traceback
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tkinter import messagebox
from PIL import Image, ImageTk
import desktop
import storage
import preferences
import locales
import lexicon
import screen_scan
import stash_layouts
import tab_check
import tkinter as tk
from dashboard import Dashboard, label
from theme import BG, ACCENT as GOLD, INK, SOFT
from stash_scan import StashScanUnavailable
from price_sources import TradeUnavailable
from overlay import Overlay, LootTracker, NinjaClient, keyboard, sanitize_hotkeys

logging.basicConfig(level=logging.INFO,handlers=[RotatingFileHandler(storage.HOME/"vision.log",maxBytes=200000,backupCount=2,encoding="utf-8")])
SMOKE = "--smoke" in sys.argv


class Vision(Dashboard,Overlay):
    game_active = staticmethod(desktop.game_active)

    def __init__(self):
        cfg=preferences.load()
        if SMOKE:
            cfg["network"]=False
        self.set_ocr(cfg)
        super().__init__(cfg)
        self.root.report_callback_exception=self.error
        self.icon=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent.parent))/"assets"/"vision.ico"
        self.art=Image.open(self.icon).convert("RGBA")
        self.mark=ImageTk.PhotoImage(self.art.resize((44,44),Image.Resampling.LANCZOS))
        self.tray=None
        self.init_ui()
        self.win.attributes("-alpha",1.0)
        if SMOKE:
            self.root.after(750,self.smoke)

    def tr(self,ru,en):
        return ru if self.cfg["lang"]=="ru" else en

    @staticmethod
    def set_ocr(cfg):
        screen_scan.OCR_LANGUAGE=cfg["lang"] if cfg["ocr_lang"]=="auto" else cfg["ocr_lang"]

    def item_title(self,name):
        return lexicon.display(name) if self.cfg["lang"]=="ru" else name

    def local(self,text):
        return (locales.translate if self.cfg["lang"]=="ru" else locales.abbreviate)(text,self.units())

    def units(self):
        return {"chaos":self.cfg["short_chaos"],"ex":self.cfg["short_exalted"],"div":self.cfg["short_divine"]}

    def position_panel(self):
        desktop.place(self.root,self.cfg["position"])

    def panel_style(self):
        desktop.transparent(self.root,self.cfg["through"])

    def error(self,kind,value,tb):
        logging.error("UI",exc_info=(kind,value,tb))
        if SMOKE:
            self.exit_app()
        else:
            messagebox.showerror("Orb Price Vision",self.tr("Не удалось выполнить действие. Подробности в журнале vision.log.",str(value)),parent=self.win)

    def _action_handlers(self):
        actions=super()._action_handlers()
        def contextual(key,fn):
            def invoke():
                game=self.game_active()
                if game or self.win.focus_displayof() is not None or key=="hotkey_hide":
                    if game:
                        self.last_game_action=key
                        logging.info("Game shortcut accepted: %s",key)
                    if hasattr(self,'live') and key in ('hotkey_hide','hotkey_scan'):
                        self.live.pause()
                    fn()
            return invoke
        return {key:contextual(key,fn) for key,fn in actions.items()}

    def clip_action(self):
        if not self._busy:
            self.read_item()

    def connect(self):
        self.configure_app({**self.cfg,"network":True})

    def configure_app(self,data):
        if self._busy or self._scanning or self._stash_scanning:
            messagebox.showinfo("Orb Price Vision",self.tr("Дождитесь окончания обработки","Wait for processing"),parent=self.win)
            return False
        cfg=preferences.clean(data)
        if cfg["network"] and not self.cfg["network"]:
            if not messagebox.askyesno("poe.ninja",self.tr(
                "Запрашивать цены по названию лиги и загружать значки с CDN при сканировании? Снимки, содержимое буфера и профиль остаются на ПК.",
                "Request prices by league and fetch CDN icons when scanning? Screens, clipboard and profile stay local."),parent=self.win):
                return False
        if hasattr(self,'live'):
            self.live.pause()
        self.hide()
        preferences.save(self.cfg)
        preferences.save(cfg)
        if (cfg["network"],cfg["league"])!=(self.cfg["network"],self.cfg["league"]):
            self.ninja.stop.set()
            self.ninja=NinjaClient(cfg["league"],cfg["ninja_ttl_seconds"])
            self.ninja.enabled=cfg["network"]
            self.ninja.start_background_refresh()
            self.last_trade_url="https://www.pathofexile.com/trade2/search/poe2/"+urllib.parse.quote(cfg["league"],safe="")
            self._templates=self._name_index=None
            self.rates={}
            self.cfg=cfg
            threading.Thread(target=self._prewarm,daemon=True).start()
        self.cfg=cfg
        self.set_ocr(cfg)
        self.loot=LootTracker(storage.HOME/("loot-"+storage.key(cfg["profile"]+"|"+cfg["league"])+".json"))
        self.apply_hotkeys(sanitize_hotkeys(cfg)[0],save=False)
        self.root.attributes("-alpha",cfg["opacity"])
        self.render(0)
        return True

    def check_tab(self):
        """Debug: bring the game forward, take one frame, show how it was classified."""
        if self._busy or self._scanning or self._stash_scanning:
            messagebox.showinfo("Orb Price Vision",self.tr("Дождитесь окончания обработки","Wait for processing"),parent=self.win)
            return
        hwnd=desktop.game_window()
        if not hwnd:
            messagebox.showinfo("Orb Price Vision",self.tr("Окно Path of Exile 2 не найдено. Запустите игру и откройте нужную вкладку.","Path of Exile 2 window not found. Start the game and open the tab to check."),parent=self.win)
            return
        self._scanning=self._stash_scanning=True
        if hasattr(self,'live'):
            self.live.pause()
        self.hide()
        if desktop.u.IsIconic(hwnd):
            desktop.u.ShowWindow(hwnd,9)
        desktop.u.SetForegroundWindow(hwnd)
        # Give Windows time to repaint the game over the dashboard.
        self.root.after(700,lambda:threading.Thread(target=self._check_tab_worker,daemon=True).start())

    def _check_tab_worker(self):
        try:
            if not self.game_active():
                raise RuntimeError(self.tr("Не удалось переключиться на игру.","Could not switch to the game."))
            img=screen_scan.capture_screen()
            probe=self._probe_window(img)
            if probe["mode"]=="stash":
                try:
                    names,matrix,*_=self._ensure_templates("Orb Price Vision")
                    probe["layout"]=stash_layouts.find(img,names,matrix)
                    if probe["layout"]:
                        probe["owned"]=[r for r,*_ in stash_layouts.read(img,probe["layout"][1],names,matrix)[0]]
                except (TradeUnavailable,StashScanUnavailable) as exc:
                    logging.warning("Tab check without icons: %s",exc)
            title,text=tab_check.report(img,probe,self.tr)
            view=tab_check.annotate(img,probe)
            view.save(storage.HOME/"tab_debug.png")
            logging.info("Tab check: %s | %s",title,text.replace("\n","; "))
            done=lambda:self.show_tab_check(title,text,view)
        except Exception as exc:
            logging.exception("Tab check")
            message=str(exc)
            done=lambda:(self.restore(),messagebox.showerror("Orb Price Vision",message,parent=self.win))
        finally:
            self._scanning=self._stash_scanning=False
        self.root.after(0,done)

    def show_tab_check(self,title,text,view):
        self.hide()  # icon loading may have opened the overlay panel
        self.restore()
        win=tk.Toplevel(self.win,bg=BG)
        win.title(self.tr("Проверка вкладки","Tab check"))
        win.iconbitmap(str(self.icon))
        label(win,title,15,GOLD,True,padx=14,pady=(12,4))
        label(win,text,10,INK,padx=14)
        label(win,self.tr("Снимок сохранён на этом ПК: ","Frame saved on this PC: ")+str(storage.HOME/"tab_debug.png"),9,SOFT,padx=14,pady=6)
        view.thumbnail((win.winfo_screenwidth()*2//3,win.winfo_screenheight()*3//5))
        win.photo=ImageTk.PhotoImage(view)
        tk.Label(win,image=win.photo,bg=BG).pack(padx=14,pady=(0,14))

    def to_tray(self):
        if self.tray is None:
            self.tray=desktop.Tray(self.win,self.icon,self.restore)
        self.win.withdraw()

    def restore(self):
        if self.tray:
            self.tray.stop()
            self.tray=None
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def exit_app(self):
        if hasattr(self,'live'):
            self.live.stop()
        self.ninja.stop.set()
        if self.tray:
            self.tray.stop()
        if hasattr(self,"_bindings"):
            self._bindings.close()
        self.root.destroy()

    def smoke(self):
        from PIL import ImageGrab
        from winrt.windows.media.ocr import OcrEngine
        import numpy
        result={"numpy":numpy.__version__,"ocr":[lang.language_tag for lang in OcrEngine.available_recognizer_languages],
                "hotkeys":len(self._hotkey_handles)}
        for i in range(5):
            self.render(i)
            self.win.update()
            if "--screens" in sys.argv:
                hwnd=desktop.u.GetParent(self.win.winfo_id())
                ImageGrab.grab(window=hwnd).save(storage.HOME/f"page{i}.png")
        from PIL import ImageDraw, ImageFont
        from screen_scan import ocr_image
        if result["ocr"]:
            canvas=Image.new("RGB",(800,220),"white")
            font=ImageFont.truetype("arial.ttf",46)
            original=screen_scan.OCR_LANGUAGE
            for lang,sample in (("ru","Божественная сфера"),("en","Divine Orb")):
                if any(code.startswith(lang) for code in result["ocr"]):
                    screen_scan.OCR_LANGUAGE=lang
                    draw=ImageDraw.Draw(canvas)
                    draw.rectangle((0,0,800,220),fill="white")
                    draw.text((40,60),sample,fill="black",font=font)
                    lines=ocr_image(canvas)
                    result["recognition_"+lang]=lines
                    hits=screen_scan.match_lines(lines,{"Divine Orb":1})
                    result["recognized_"+lang]=bool(hits and hits[0]["name"]=="Divine Orb")
            screen_scan.OCR_LANGUAGE=original
        self.settings_panel()
        self.win.update()
        if "--screens" in sys.argv:
            ImageGrab.grab(window=desktop.u.GetParent(self._settings_win.winfo_id())).save(storage.HOME/"keys.png")
        self._close_settings()
        self.labels.draw([(170,120,self.local("1 div"),"#ffc880")])
        self.root.update()
        result["labels"]=len(self.labels.pill_rects)
        self.labels.hide()
        self.loot_panel()
        self.root.update()
        self.root.after(300, self.finish_smoke,result)

    def finish_smoke(self,result):
        result["overlay"]=self.root.winfo_viewable()
        result["views"]=5
        self.cfg["lang"]="en"
        self.render(3)
        self.panel_style()
        self.to_tray()
        result["tray"]=self.win.state()
        self.restore()
        self.win.update()
        result["restored"]=self.win.state()
        storage.write(storage.HOME/"smoke.json",result)
        self.exit_app()


if __name__=="__main__":
    try:
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.CreateMutexW.restype=ctypes.c_void_p
        mutex=kernel.CreateMutexW(None,False,"Local\\OrbPriceVision"+storage.key(str(storage.HOME)))
        if ctypes.get_last_error()==183:
            if not SMOKE:
                messagebox.showinfo("Orb Price Vision","Приложение уже запущено. Проверьте трей." if preferences.load()["lang"]=="ru" else "Already running. Check the tray.")
        else:
            app=Vision()
            if not SMOKE:
                from live_scan import LiveScan
                app.live=LiveScan(app)
            app.run()
    except Exception:
        logging.exception("Startup")
        if not SMOKE:
            messagebox.showerror("Orb Price Vision","Ошибка запуска. Подробности в журнале vision.log." if preferences.load()["lang"]=="ru" else "Startup failed. See vision.log.")
        sys.exit(1)
