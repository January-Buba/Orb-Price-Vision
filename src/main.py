import os
# Tiny template matrices should not fan out across all CPU cores during gameplay.
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["MKL_NUM_THREADS"]="1"
import re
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
from PIL import Image, ImageGrab, ImageTk
import desktop
import storage
import preferences
import updates
import locales
import lexicon
import screen_scan
import live_scan
import map_info
import map_watch
import modules
import coins
from knob import Knob
import stash_layouts
import tab_check
import tkinter as tk
from dashboard import Dashboard, button, label, row
import theme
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
        theme.apply(cfg["theme"],cfg["accent"])
        super().__init__(cfg)
        self.root.report_callback_exception=self.error
        self.icon=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent.parent))/"assets"/"vision.ico"
        self.art=Image.open(self.icon).convert("RGBA")
        self.mark=ImageTk.PhotoImage(self.art.resize((44,44),Image.Resampling.LANCZOS))
        self.tray=None
        self.system_scale=float(self.root.tk.call("tk","scaling"))
        self.root.tk.call("tk","scaling",self.system_scale*cfg["ui_scale"]/100)
        self.init_ui()
        self.apply_windows()
        self.knobs=(Knob(self.root,self.panel_rect,self.move_panel,self.keep_panel),Knob(self.root,self.bar_rect,self.move_bar,self.keep_bar))
        if SMOKE:
            self.root.after(750,self.smoke)
        else:
            self.knob_tick()
            if not self.cfg["welcomed"]:
                self.win.update_idletasks()   # the page wraps its text by the window width
                self.render(10)

    def tr(self,ru,en):
        return ru if self.cfg["lang"]=="ru" else en

    @staticmethod
    def set_ocr(cfg):
        screen_scan.OCR_LANGUAGE=cfg["lang"] if cfg["ocr_lang"]=="auto" else cfg["ocr_lang"]

    def item_title(self,name):
        return lexicon.display(name) if self.cfg["lang"]=="ru" else name

    def local(self,text):
        return (locales.translate if self.cfg["lang"]=="ru" else locales.abbreviate)(text,self.units())

    def priced(self,text):
        """A price for the labels over the game: currency as text, picture or both."""
        return self.local(coins.mark(text,self.cfg["price_style"],self.units()))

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
        actions={**super()._action_handlers(),"hotkey_map":self.toggle_map,"hotkey_army":self.army_plan,"hotkey_temple":lambda:self.army_plan(True)}
        def contextual(key,fn):
            def invoke(*args):
                if not modules.key_works(self.cfg,key):
                    return
                game=self.game_active()
                if game or self.win.focus_displayof() is not None or key=="hotkey_hide":
                    if game:
                        self.last_game_action=key
                        logging.info("Game shortcut accepted: %s",key)
                    if hasattr(self,'watch') and key=='hotkey_scan':
                        self.watch.pause(1.5)
                    if hasattr(self,'live') and key in ('hotkey_hide','hotkey_scan'):
                        self.live.pause()
                    fn(*args)
            return invoke
        return {key:contextual(key,fn) for key,fn in actions.items()}

    def army_plan(self,temple=False):
        from army_field import request
        request(self,temple)

    def set_module(self,key,on):
        if key=="army_detection":
            self.cfg["auto_mission"]=self.cfg["auto_reserve"]=on
        else:
            self.cfg[key]=on
        preferences.save(self.cfg)
        cached=self.cached.pop(0,None)
        if cached:
            cached[0].destroy()
        if hasattr(self,"live"):
            self.live.pause()
            if key=="auto_temple":
                self.live.temple_muted=False
            self.watch.move(False)
        if key=="deals":
            self.nav[12].config(state="normal" if on else "disabled")

    def floor_bar(self,paint):
        """Price buttons in the empty strip under the stash; paint() redraws the labels."""
        win=self.labels.bar=tk.Toplevel(self.root,bg=theme.BG,padx=6,pady=5,highlightthickness=1,highlightbackground=theme.LINE)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-toolwindow",True)
        win.attributes("-topmost",True,"-alpha",self.cfg["panel_alpha"].get("bar",100)/100)
        cfg=self.cfg
        def show():
            for old in win.winfo_children():
                old.destroy()
            titles=[self.tr("Все","All"),*(self.priced(f"{least:g} {currency}")+"+" for least,currency in cfg["stash_floors"])]
            for i,title in enumerate(titles):
                amount,*mark=re.split("([\ue001-\ue003])",title)
                b=button(win,title,lambda i=i:choose(stash_floor=i),i==cfg["stash_floor"],padx=2)
                if mark:   # a button holds one picture on one side of its text
                    b.config(text=amount.strip()+"+"+("  "+mark[1].strip("+ ")).rstrip(),image=coins.picture(mark[0],round(b.winfo_fpixels("14p"))),compound="right")
            button(win,self.tr("за шт.","each") if cfg["stash_per_unit"] else self.tr("за стопку","per stack"),
                   lambda:choose(stash_per_unit=not cfg["stash_per_unit"]),padx=(12,2))
            paint()
        def choose(**change):
            cfg.update(change)
            preferences.save(cfg)
            show()
            win.update_idletasks()
            self.move_bar(*self.bar_rect()[:2])   # the last button changes its width
        show()
        win.update_idletasks()
        ox,oy,w,h=self.screen()
        fx,fy=cfg["bar_pos"] or ((.304*h-win.winfo_reqwidth()/2)/w,.737)
        self.move_bar(round(ox+fx*w),round(oy+fy*h))
        win.deiconify()
        win.update_idletasks()
        desktop.transparent(win,False)

    def screen(self):
        """The monitor of the last scan."""
        x,y,w,h=screen_scan.capture_origin()
        return x,y,w or self.root.winfo_screenwidth(),h or self.root.winfo_screenheight()

    def bar_rect(self):
        bar=self.labels.bar
        return bar and (bar.winfo_rootx(),bar.winfo_rooty(),bar.winfo_reqwidth(),bar.winfo_reqheight())

    def move_bar(self,x,y):
        ox,oy,w,h=self.screen()
        width,height=self.bar_rect()[2:]
        x,y=max(ox,min(x,ox+w-width)),max(oy,min(y,oy+h-height))
        self.labels.bar.geometry(f"+{x}+{y}")
        self._panel_bounds=x,y,width,height   # a click on the buttons must not hide the labels
        return x,y

    def keep_bar(self,x,y):
        ox,oy,w,h=self.screen()
        self.cfg["bar_pos"]=[round((x-ox)/w,4),round((y-oy)/h,4)]
        preferences.save(self.cfg)

    def panel_rect(self):
        if self.root.winfo_viewable() and not self.cfg["locked"]:
            return self.root.winfo_rootx(),self.root.winfo_rooty(),self.root.winfo_width(),self.root.winfo_height()

    def move_panel(self,x,y):
        self.root.geometry(f"+{x}+{y}")
        self._panel_bounds=x,y,self.root.winfo_width(),self.root.winfo_height()
        return x,y

    def keep_panel(self,x,y):
        self.cfg["position"]=[x,y]
        preferences.save(self.cfg)

    def knob_tick(self):
        self.root.after(150,self.knob_tick)
        held=desktop.alt_held()
        for i,knob in enumerate(self.knobs):
            knob.tick(held and (i==0 or "bar" not in self.cfg["pinned"]))

    def clip_action(self):
        if not self._busy:
            self.read_item()

    def apply_windows(self):
        cfg=self.cfg
        self.win.attributes("-alpha",cfg["panel_alpha"].get("window",100)/100,
                            "-topmost","window" in cfg["pinned"])
        self.root.attributes("-alpha",cfg["opacity"])
        self.labels.opacity=cfg["panel_alpha"].get("labels",100)/100
        if self.labels.win:
            self.labels.win.attributes("-alpha",self.labels.opacity)
        self.root.tk.call("tk","scaling",self.system_scale*cfg["ui_scale"]/100)
        self.scale=self.win.winfo_fpixels("1i")/96

    def apply_theme(self):
        theme.apply(self.cfg["theme"],self.cfg["accent"])
        self.hide()
        self.paint_panel()
        self.style_widgets()
        # Panels over the game are redrawn in the new colours by their next tick.
        if hasattr(self,"live"):
            self.live.pause()
            self.watch.hide()

    def connect(self):
        if self.ninja.enabled:
            self.refresh_prices(reconnect=True)
        else:
            self.configure_app({**self.cfg,"network":True})

    def configure_app(self,data):
        if self._busy or self._scanning or self._stash_scanning:
            messagebox.showinfo("Orb Price Vision",self.tr("Дождитесь окончания обработки","Wait for processing"),parent=self.win)
            return False
        cfg=preferences.clean(data)
        network_changed=cfg["network"]!=self.cfg["network"]
        if cfg["network"] and not self.cfg["network"]:
            if not messagebox.askyesno("poe.ninja",self.tr(
                "Подключить цены и значки poe.ninja и проверку новых версий на GitHub? При включённом автопоиске оценка предмета отправляет на рынок PoE 2 лигу и фильтры вещи. Снимки и полный текст из буфера остаются на ПК.",
                "Enable poe.ninja prices, icons and GitHub update checks? With auto-search enabled, price check sends league and item filters to PoE 2 trade. Screens and full clipboard text stay local."),parent=self.win):
                return False
        if hasattr(self,'live'):
            self.live.pause()
        self.hide()
        preferences.save(self.cfg)
        preferences.save(cfg)
        if (cfg["profile"],cfg["league"])!=(self.cfg["profile"],self.cfg["league"]):
            self.appraisal=None
            self.last_appraised=None
            self.price_pins=[]
            self.watch_summary=""
        if (cfg["network"],cfg["league"])!=(self.cfg["network"],self.cfg["league"]):
            self.ninja.stop.set()
            self.ninja=NinjaClient(cfg["league"],cfg["ninja_ttl_seconds"])
            self.ninja.enabled=cfg["network"]
            self.ninja.start_background_refresh()
            self.last_trade_url="https://pathofexile2.com/trade/search/poe2/"+urllib.parse.quote(cfg["league"],safe="")
            self._templates=self._name_index=None
            self.rates={}
            self.cfg=cfg
            threading.Thread(target=self._prewarm,daemon=True).start()
        self.cfg=cfg
        self.apply_theme()
        self.set_ocr(cfg)
        self.loot=LootTracker(storage.HOME/("loot-"+storage.key(cfg["profile"]+"|"+cfg["league"])+".json"))
        self.apply_hotkeys(sanitize_hotkeys(cfg)[0],save=False)
        self.apply_windows()
        self.shell_key=None
        self.render(0)
        if network_changed and hasattr(self,"live"):updates.check(self)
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
        self.show_game(hwnd)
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

    def draw_mods(self,box,groups):
        """Modifiers by section and, below, one segment each for the overall danger."""
        size=self.cfg["size"]
        self.draw_groups(box,groups,size)
        self.draw_danger(box,groups)

    def draw_groups(self,box,groups,size):
        for group,rows in groups:
            label(box,self.tr(*map_info.GROUPS[group]).upper(),size-2,theme.ACCENT,True,pady=(8,0))
            for mod,value,level in rows:
                label(box,mod.text(self.cfg["lang"],value),size,map_info.COLORS[level],level>2,padx=(10,0))

    def draw_compact(self,box,groups):
        """The current map in a small square: the bosses, then mods without sections, the most dangerous first."""
        for mod,value,level in sorted((r for _,rows in groups for r in rows),key=lambda r:(r[0].group!="boss",-r[2])):
            if mod.group=="boss":
                label(box,"⚠  "+self.tr("Босс: ","Boss: ")+mod.text(self.cfg["lang"]),self.cfg["size"]+1,map_info.COLORS[level],True)
                continue
            label(box,mod.text(self.cfg["lang"],value),self.cfg["size"]-2,map_info.COLORS[level],level>2)
        self.draw_danger(box,groups)

    def draw_movable(self,box,groups):
        t,size=self.tr,self.cfg["size"]
        label(box,"✥  "+t("Перетащите мышью","Drag with the mouse"),size,theme.ACCENT,True,pady=(0,4))
        if groups:
            self.draw_compact(box,groups)
        else:
            label(box,t("Здесь будут свойства карты","Map modifiers will be here"),size-2)
        button(row(box,pady=(6,2)),t("Готово","Done"),lambda:self.watch.move(False),True)

    def draw_danger(self,box,groups):
        bar=row(box,pady=(10,2))
        for level in sorted((level for _,rows in groups for *_,level in rows),reverse=True):
            tk.Frame(bar,bg=map_info.COLORS[level],height=6).pack(side="left",fill="x",expand=True,padx=1)

    def pick_map_area(self):
        t=self.tr
        hwnd=desktop.game_window()
        if not hwnd:
            messagebox.showinfo("Orb Price Vision",t("Окно Path of Exile 2 не найдено. Запустите игру и зайдите на карту.","Path of Exile 2 window not found. Start the game and enter a map."),parent=self.win)
            return
        if not messagebox.askokcancel("Orb Price Vision",t(
                "Сейчас откроется игра. Сделайте так, чтобы список свойств карты был виден. Через 5 секунд картинка замрёт, и вы обведёте список мышью.",
                "The game opens now. Make the map modifier list visible. In 5 seconds the picture freezes and you drag a frame around the list."),parent=self.win):
            return
        self.hide()
        self.watch.pause(8)
        self.live.pause()
        self.show_game(hwnd)
        self.root.after(5000,self._freeze_map_area)

    @staticmethod
    def show_game(hwnd):
        if desktop.u.IsIconic(hwnd):
            desktop.u.ShowWindow(hwnd,9)
        desktop.u.SetForegroundWindow(hwnd)

    def move_map(self):
        hwnd=desktop.game_window()
        if not hwnd:
            messagebox.showinfo("Orb Price Vision",self.tr("Окно Path of Exile 2 не найдено. Запустите игру.","Path of Exile 2 window not found. Start the game."),parent=self.win)
            return
        self.watch.move(True)
        self.show_game(hwnd)

    def toggle_map(self):
        if hasattr(self,'watch'):
            self.watch.toggle()

    def _freeze_map_area(self):
        area=live_scan.game_rect()
        if not area:
            self.restore()
            messagebox.showerror("Orb Price Vision",self.tr("Игра не была активным окном. Попробуйте ещё раз.","The game was not the active window. Try again."),parent=self.win)
            return
        _,x,y,w,h=area
        with desktop.hidden_from_capture((x,y,x+w,y+h)):
            img=ImageGrab.grab(bbox=(x,y,x+w,y+h),all_screens=True,include_layered_windows=False).convert("RGB")
        def done(chosen):
            if not chosen:
                self.restore()
                return
            self.set_map_area(chosen)
            crop=img.crop(map_watch.pixels(chosen,w,h))
            def read():
                try:
                    mods,lines=map_watch.read(crop),map_watch.recognise(crop)[0]
                    report=lambda:self.map_area_report(mods,lines)
                except Exception as exc:
                    logging.exception("Map area check")
                    message=self.local(str(exc))
                    report=lambda:(self.restore(),messagebox.showerror("Orb Price Vision",message,parent=self.win))
                self.root.after(0,report)
            threading.Thread(target=read,daemon=True).start()
        map_watch.choose_area(self,img,(x,y),done)

    def map_area_report(self,mods,lines):
        """Tell the player at once whether the marked list can be read."""
        t=self.tr
        self.watch.add(mods)
        self.restore()
        self.render(5)
        text=t(f"Область сохранена. Найдено свойств: {len(mods)}",f"Area saved. Modifiers found: {len(mods)}")
        text+="".join("\n•  "+map_info.MODS[key].text(self.cfg["lang"],value) for key,value in mods.items())
        if not mods:
            text+="\n\n"+t("Прочитанный текст:","Text read:")+"\n"+("\n".join(lines)[:600] or "—")
        messagebox.showinfo("Orb Price Vision",text,parent=self.win)

    def loot_new_map(self):
        if self._busy:
            return
        if self.session.started is None:
            # Manual tracking is still available when the game log is unavailable.
            if not desktop.game_window():
                return
            self.session.reset()
        self.session.advance()
        self.changed()
        if hasattr(self,'watch'):
            self.watch.forget()

    def set_map_area(self,area):
        self.cfg["map_area"]=area
        preferences.save(self.cfg)
        self.watch.forget()
        if self.page==5:
            self.render()

    def show_map(self,waystone):
        t,size=self.tr,self.cfg["size"]
        if hasattr(self,'watch'):
            self.watch.waystone(waystone.mods)
        groups=map_info.shown(waystone,self.cfg)
        def draw(box):
            names={"revives":t("попыток","revives"),"rarity":t("редкость","rarity"),"quantity":t("количество","quantity"),"pack":t("группы","packs"),
                   "monster_rarity":t("редкие монстры","monster rarity"),"effectiveness":t("эффективность","effectiveness"),"waystones":t("камни","waystones")}
            facts=[f"{names[k]} {v}" for k,v in waystone.properties.items()]
            if waystone.corrupted:
                facts.append(t("осквернён","corrupted"))
            for i in range(0,len(facts),4):
                label(box,"   •   ".join(facts[i:i+4]),size-1,theme.SOFT)
            if waystone.unidentified:
                label(box,t("Камень не опознан: свойства скрыты","Unidentified: modifiers are hidden"),size,theme.INK)
            self.draw_mods(box,groups)
            if waystone.unknown:
                label(box,t("Нет в списке","Not in the list").upper(),size-2,theme.ACCENT,True,pady=(8,0))
                for line in waystone.unknown:
                    label(box,line,size,theme.INK,padx=(10,0)).config(wraplength=size*45)
            hidden=len(waystone.mods)-sum(len(rows) for _,rows in groups)
            if hidden:
                label(box,t(f"Исключено: {hidden}",f"Excluded: {hidden}"),size-1,theme.SOFT,pady=(8,0))
        self.labels.hide()
        self.show(t("Путевой камень","Waystone")+(f"   {waystone.tier}" if waystone.tier else ""),"",auto_hide=True,draw=draw)

    def show_tab_check(self,title,text,view):
        self.hide()  # icon loading may have opened the overlay panel
        self.restore()
        win=tk.Toplevel(self.win,bg=theme.BG)
        win.transient(self.win)
        win.title(self.tr("Проверка вкладки","Tab check"))
        win.iconbitmap(str(self.icon))
        label(win,title,15,theme.ACCENT,True,padx=14,pady=(12,4))
        label(win,text,10,theme.INK,padx=14)
        label(win,self.tr("Снимок сохранён на этом ПК: ","Frame saved on this PC: ")+str(storage.HOME/"tab_debug.png"),9,theme.SOFT,padx=14,pady=6)
        view.thumbnail((win.winfo_screenwidth()*2//3,win.winfo_screenheight()*3//5))
        win.photo=ImageTk.PhotoImage(view)
        tk.Label(win,image=win.photo,bg=theme.BG).pack(padx=14,pady=(0,14))

    def to_tray(self):
        self.dismiss_commands()
        if self.tray is None:
            try:
                self.tray=desktop.Tray(self.win,self.icon,self.restore,self.exit_app,self.tr)
            except OSError:
                if messagebox.askyesno("Orb Price Vision",self.tr("Трей недоступен. Выйти?","Tray unavailable. Exit?"),parent=self.win):
                    self.exit_app()
                return
        self._close_settings()
        self.win.withdraw()

    def restore(self):
        if self.tray:
            self.tray.stop()
            self.tray=None
        self.win.deiconify()
        if self.win.state()=="iconic":
            self.win.state("normal")
        self.win.lift()
        self.win.focus_force()

    def exit_app(self):
        if getattr(self,"preview",None):
            self.preview.close()
        if hasattr(self,'live'):
            self.live.stop()
            self.watch.stop()
        self.ninja.stop.set()
        if self.tray:
            self.tray.stop()
        if hasattr(self,"_bindings"):
            self._bindings.close()
        self.stop_input()
        self.root.destroy()

    def stop_input(self):
        mouse_ok = not self._click_watcher or self._click_watcher.stop()
        keys_ok = not hasattr(self, "key_loop") or self.key_loop.stop(
            getattr(keyboard._listener, "listening_thread", None))
        return mouse_ok and keys_ok

    def smoke(self):
        from PIL import ImageGrab
        from winrt.windows.media.ocr import OcrEngine
        import numpy
        result={"numpy":numpy.__version__,"ocr":[],"hotkeys":len(self._hotkey_handles)}
        try:
            result["ocr"]=[lang.language_tag for lang in OcrEngine.available_recognizer_languages]
        except OSError as exc:
            # Report a missing Windows OCR service without losing other checks.
            result["ocr_error"]=str(exc)
        for i in self.pages:
            self.render(i)
            self.win.update()
            if i==9:
                for index in range(len(self.tools.views)):
                    self.tools.open(index)
                    self.win.update()
                result["tools"]=len(self.tools.views)
                import strategy,temple
                trial=temple.empty()
                trial["hand"]=[{"k":"path"}]
                waiting=not strategy.route(trial)["steps"]
                trial["board"][49]="architect"
                plan=strategy.route(trial)
                result["strategy"]=bool(waiting and plan["steps"] and plan["steps"][0]["i"]==67
                                        and [a["what"] for a in plan["aims"]]==["architect"])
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
        from trade_search import offer
        sample="Item Class: Rings\nRarity: Rare\nAmber\nGold Ring\n--------\nItem Level: 80\n--------\n+100 to maximum Life"
        self.open_appraisal(offer(sample)[0])
        panel=self.appraisal
        panel.add(offer(sample.replace("+100","+91"))[0],"2 div")
        panel.preset(.9)
        panel.save()
        self.win.update()
        result["appraisal"]=panel.tree.item("0","values")[0]=="✓" and "explicit.stat_3299347043" in panel.selected
        import native_scan
        from trade_search import from_page
        result["rust_scan"]=native_scan.components(numpy.ones((9,9),dtype=bool),5)==[(0,0,3,3,9)]
        import strategy
        result["rust_header"]=strategy.execute("header",{},bytes([220,180,90])*100) and not strategy.execute("header",{},bytes(300))
        from guest_trade import parse_rows
        from trade_hud import TradeHUD,price_groups
        quotes=parse_rows([{"listing":{"price":{"amount":2,"currency":"divine"}},
                            "item":{"baseType":"Gold Ring","name":"Ice","explicitMods":["+95 to maximum Life"]}}])
        view=TradeHUD(self,panel.item)
        view.auto=False
        view.open()
        self.root.update()
        view.finish((quotes,False))
        children=view.results.winfo_children()
        prices=children[0]
        captions={prices.itemcget(i,"text") for i in prices.find_all() if prices.type(i)=="text"}
        result["guest_trade"]=(len(from_page(panel.item,[quotes[0].row()],True))==1 and
                                len(children)==4 and
                                {self.tr("Минимум","Minimum"),self.tr("Оценка · медиана","Estimate · median"),
                                 self.tr("Средняя","Average")} <= captions and
                                view.results.winfo_children()[-1].cget("cursor")=="hand2" and
                                not self.trade_btn.winfo_ismapped())
        self.hide()
        from orb_prices import game_text
        previous=self.cfg["currency_icons"]
        self.cfg["currency_icons"]=True
        self.labels.draw([(170,120,game_text(self,"★ 1 div"),theme.ACCENT)],
                         totals=[(220,190,game_text(self,"Inventory: 2 chaos · 30 ex"))])
        c=self.labels.canvas
        result["orb_icons"]=sum(c.type(i)=="image" for i in c.find_all())
        self.cfg["currency_icons"]=previous
        self.root.update()
        result["labels"]=len(self.labels.pill_rects)
        self.labels.hide()
        self.show('Orb Price Vision','Overlay')
        self.root.update()
        self.root.after(300, self.finish_smoke,result)

    def finish_smoke(self,result):
        result["overlay"]=self.root.winfo_viewable()
        result["views"]=len(self.pages)
        self.cfg["lang"]="en"
        self.render(3)
        self.panel_style()
        self.win.tk.call(self.win.protocol("WM_DELETE_WINDOW"))
        result["tray"]=self.win.state()
        self.restore()
        self.win.update()
        result["restored"]=self.win.state()
        self.exit_app()
        result["input_stopped"]=self.stop_input()
        storage.write(storage.HOME/"smoke.json",result)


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
                app.live=live_scan.LiveScan(app)
                app.watch=map_watch.MapWatch(app)
                app.root.after(2500,lambda:updates.check(app))
                if "--classic" not in sys.argv and getattr(sys,"frozen",False) and (Path(sys._MEIPASS)/"orb-desktop.exe").is_file():
                    import preview_desktop
                    try:
                        app.preview=preview_desktop.Preview(app)
                        app.win.title("Orb Price Vision   ·   3.4.3")
                    except OSError:
                        logging.exception("Cannot launch desktop")
                        app.restore()
            from hotkeys import keyboard_loop
            app.key_loop=keyboard_loop(keyboard)
            try:
                app.run()
            finally:
                app.stop_input()
    except Exception:
        logging.exception("Startup")
        if not SMOKE:
            messagebox.showerror("Orb Price Vision","Ошибка запуска. Подробности в журнале vision.log." if preferences.load()["lang"]=="ru" else "Startup failed. See vision.log.")
        sys.exit(1)
