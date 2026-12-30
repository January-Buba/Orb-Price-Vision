"""Run from repository root with .venv Python and a Windows desktop."""
import os
import sys
import tempfile
from pathlib import Path
import tkinter as tk

from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
folder=tempfile.TemporaryDirectory(prefix="Orb Price Vision QA ")
os.environ["ORB_PRICE_VISION_HOME"]=folder.name
import main
import preferences

from overlay import keyboard

# Exercise handlers directly without handling keys from another active window.
patch.object(keyboard,"hook_key",return_value=lambda:None).start()
app=main.Vision()
app.root.report_callback_exception=lambda t,v,b:sys.exit(str(v))
import modules
def nodes(w):
    for child in w.winfo_children():
        yield child
        yield from nodes(child)
for lang in ["ru","en"]:
    app.cfg.update(lang=lang,motion=False)
    app.render(8)
    app.win.update()
    boxes={w["text"]:w for w in nodes(app.main) if isinstance(w,tk.Checkbutton)}
    t=app.tr
    army=boxes[t("Армия","Army")]
    temple=boxes[t("Храм Атзири","Atziri Temple")]
    mission=boxes[t("Прогноз на карте","Map forecast")]
    reserve=boxes[t("Резерв в крепости","Fortress reserves")]
    def check(a,b,c):
        cfg=preferences.load()
        assert [cfg[k] for k in ("auto_temple","auto_mission","auto_reserve")]==[a,b,c]
        assert [int(w.getvar(w["variable"])) for w in (temple,mission,reserve,army)]==[a,b,c,b or c]
        assert all(modules.key_works(cfg,k) for k in ("hotkey_army","hotkey_temple"))
    check(0,0,0)
    temple.invoke();check(1,0,0)
    army.invoke();check(1,1,1)
    mission.invoke();check(1,0,1)
    reserve.invoke();check(1,0,0)
    army.invoke();army.invoke();check(1,0,0)
    temple.invoke();check(0,0,0)
    assert reserve.winfo_x()+reserve.winfo_reqwidth() <= reserve.master.winfo_width()
    app.render(0)
app.exit_app()
main.logging.shutdown()
