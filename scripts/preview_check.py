"""Offline desktop integration check, including the bundled React page."""
from pathlib import Path
import tempfile
import sys
import os
import time
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"src"))
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
    os.environ["ORB_PRICE_VISION_HOME"]=profile
    import main, preview_desktop, preferences
    from overlay import keyboard
    cfg=preferences.load()
    cfg.update(network=False,lang="ru",welcomed=True)
    with patch.object(keyboard,"hook_key",return_value=lambda:None), patch.object(preferences,"load",return_value=cfg):
        app=main.Vision()
        with patch.object(sys,"_MEIPASS",str(root/"build/desktop-target/release"),create=True):
            preview=app.preview=preview_desktop.Preview(app)
        app.win.deiconify()
        def until(predicate):
            limit=time.monotonic()+22
            while not predicate():
                app.root.update()
                assert time.monotonic()<limit, "UI timeout"
                assert preview.process.poll() is None, preview.process.returncode
                time.sleep(.04)
        try:
            until(lambda:preview.ready)
            print("React, Tauri IPC and WebView2 ready",preview.process.pid,flush=True)
            if "--inspect" in sys.argv:
                until(lambda:(preview.path/"checked").exists())
            for name,page in [("home",0),("market",1),("army",9),("temple",9),("settings",3),
                              ("labels",11),("modules",8),("appraisal",7),("deals",12),("maps",5),
                              ("diagnostics",4),("theme",6),("welcome",10),("home",0),("compact",0),("expand",0),("market",1)]:
                if name=="temple" and "--capture" in sys.argv:
                    import temple
                    app.temple_draft=temple.empty()
                    for index in (67,58,49,50,51,42,41,60):
                        app.temple_draft["board"][index]="path"
                cmd=preview.path/"0001.cmd"
                print("Checking",name,flush=True)
                cmd.write_text(name)
                until(lambda:not cmd.exists())
                assert app.page==page and app.win.winfo_viewable(), name
                if page==9:assert app.last_tool==int(name=="temple")
                if name in ("compact","expand"):assert preview.mini==(name=="compact")
                if "--capture" in sys.argv and name in ("home","market","compact","temple"):
                    from PIL import ImageGrab
                    app.win.lift()
                    stamp=time.monotonic()
                    until(lambda:time.monotonic()-stamp>0.6)
                    x,y=app.win.winfo_rootx(),app.win.winfo_rooty()
                    image=ImageGrab.grab((x,y,x+app.win.winfo_width(),y+app.win.winfo_height()))
                    image.thumbnail((780,520))
                    image.save(root/"build"/("qa-"+name+".png"))
            print("Navigation passed")
            for _ in range(3):
                app.to_tray()
                app.root.update()
                assert app.tray and app.win.state()=="withdrawn"
                import desktop
                desktop.u.PostMessageW(app.tray.hwnd,0x8145,1,0x202)
                until(lambda:app.tray is None and app.win.winfo_viewable())
                assert app.preview is preview and preview.process.poll() is None and app.page==1
            print("Tray left click passed x3")
            if "--capture" in sys.argv:
                import ctypes as c
                from ctypes import wintypes as w
                stamp=time.monotonic()
                until(lambda:time.monotonic()-stamp>1)
                rect=w.RECT()
                desktop.u.GetClientRect(preview.hwnd,c.byref(rect))
                print("styles",hex(desktop.u.GetWindowLongW(preview.hwnd,-16)&0xffffffff),hex(desktop.u.GetWindowLongW(preview.hwnd,-20)&0xffffffff),rect.right,rect.bottom,preview.frame.winfo_width(),preview.frame.winfo_height())
                x,y=app.win.winfo_rootx(),app.win.winfo_rooty()
                im=ImageGrab.grab((x,y,x+preview.frame.winfo_width(),y+app.win.winfo_height()))
                im.save(root/"build"/"qa-tray.png")
                assert (rect.right,rect.bottom)==im.size
                assert all(max(im.getpixel((x,y))[:3])<175 for x,y in [(2,im.height//2),(im.width-2,im.height//2),(im.width//2,im.height-2)])
        except Exception:
            print((Path(profile)/"vision.log").read_text(encoding="utf8")[-1300:])
            raise
        finally:
            app.exit_app()
            import logging
            logging.shutdown()
            assert preview.process.wait(timeout=10)==0
