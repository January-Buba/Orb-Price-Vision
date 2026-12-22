"""Run from repository root with .venv Python and a Windows desktop."""
import os
import sys
import tempfile
from pathlib import Path
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
folder=tempfile.TemporaryDirectory(prefix="Orb Price Vision QA ")
os.environ["EXALT_VISION_HOME"]=folder.name
import main
import preferences
import storage
from overlay import keyboard, display_hotkey

app=main.Vision()
app.root.report_callback_exception=lambda t,v,b:sys.exit(str(v))
app._register_hotkeys()
app.game_active=lambda:False
with patch.object(keyboard,"send") as send:
    app.price_check()
    app.smart_scan()
    assert not send.called and not app._scanning
app.settings_panel()
app._start_capture("hotkey_currency")
app._capture_keypress(SimpleNamespace(keysym="F12",state=0))
assert preferences.load()["hotkey_currency"]=="f12"
app._start_capture("hotkey_currency")
app._capture_keypress(SimpleNamespace(keysym="Cyrillic_tse",keycode=87,state=4))
assert preferences.load()["hotkey_currency"]=="ctrl+w"
assert "сохранено" in app._settings_status["text"]
app._close_settings()
app.configure_app({**app.cfg,"profile":"Карта 2","lang":"en","opacity":.74,"through":True})
assert main.screen_scan.OCR_LANGUAGE=="en"
app.configure_app({**app.cfg,"ocr_lang":"ru"})
assert preferences.load()["ocr_lang"]=="ru" and main.screen_scan.OCR_LANGUAGE=="ru"
app.loot.add("A",1)
app.loot.new_map()
app.configure_app({**app.cfg,"profile":"Main"})
assert not app.loot.entries
app.use_profile(storage.read(preferences.PROFILES,{})["Карта 2"])
assert app.loot.total_divine==1 and app.loot.current_map==2
app.loot_panel()
app.root.update()
assert main.desktop.u.GetWindowLongW(main.desktop.u.GetParent(app.root.winfo_id()),-20)&0x20
app.hide()
app.configure_app({**app.cfg,"lang":"ru","through":False})
from price_sources import NinjaPrices
app.ninja._cache=NinjaPrices("Standard",categories={"Currency":[("Chaos Orb",0.05),("Divine Orb",1)]},rates={"chaos":20,"exalted":300})
app.render(1)
for query in ("хаос","chaos"):
    app.query.set(query)
    app.root.after(150,app.root.quit)
    app.root.mainloop()
    assert app.tree.item("0","values")==("Сфера хаоса","Валюта","1.0 хаос")
app.loot_panel()
app.root.update()
assert "Сессия" in app.body["text"] and "Цены" in app.body["text"]
app.hide()
for factor in (1,1.25,1.5,1.75,2):
    app.root.tk.call("tk","scaling",factor*96/72)
    width=min(1920,int(1080*factor))
    height=min(990,int(710*factor))
    app.win.geometry(f"{width}x{height}")
    for page in range(5):
        app.render(page)
        app.win.update()
        assert app.main.winfo_ismapped()
        for w in app.main.winfo_children():
            if not w.winfo_ismapped():
                raise RuntimeError((factor,page,w))
    print("tk scale",factor,"visible main sections")
app.exit_app()
print("UI checks OK")
main.logging.shutdown()

