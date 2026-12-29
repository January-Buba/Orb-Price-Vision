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
        app.win.withdraw()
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
            for name,page in [("market",1),("army",9),("temple",9),("settings",3),("classic",0)]:
                cmd=preview.path/"command"
                cmd.write_text(name)
                until(lambda:not cmd.exists())
                assert app.page==page and app.win.winfo_viewable(), name
                if page==9:assert app.last_tool==int(name=="temple")
            print("Navigation passed")
        finally:
            app.exit_app()
            import logging
            logging.shutdown()
            assert preview.process.wait(timeout=10)==0
