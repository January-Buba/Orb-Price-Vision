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
app.render(0)
app.win.update()
app.exchange_cards[1][2].event_generate("<Button-1>")
app.win.update()
assert [c[2]["text"] for c in app.exchange_cards]==["0,05","1","15"]
app.exchange_cards[0][0].event_generate("<Button-1>")
assert [c[2]["text"] for c in app.exchange_cards]==["1","20","300"]
app.render(1)
for query in ("хаос","chaos"):
    app.query.set(query)
    app.root.after(150,app.root.quit)
    app.root.mainloop()
    assert app.tree.item("0","values")==("Сфера хаоса","Валюта","1.0 "+app.cfg["short_chaos"])
app.query.set("orb сфера")
app.price_unit="exalted"
app.price_min.set("15,0")
app.price_max.set("15")
app.populate()
assert [r[0] for r in app.results]==["Chaos Orb"]
assert app.tree.item("0","values")[2]=="15 "+app.cfg["short_exalted"]
app.price_max.set("300")
app.render(0)
app.win.update()
app.render(1)
assert len(app.results)==2
app.price_max.set("15")
app.price_min.set("16")
app.populate()
assert not app.results and "Минимум" in app.note["text"]
app.reset_market()
app.win.update()
assert len(app.results)==2 and app.price_unit=="divine" and not app.query.get()
market=app.tree
nav=app.nav[0]
for page in (5,0,1):
    app.nav[page].invoke()
    app.win.update()
assert app.tree is market and app.nav[0] is nav and 2 not in app.nav
assert len(app.stat_values)==2
app.loot_panel()
app.root.update()
assert "Сессия" in app.body["text"] and "Цены" in app.body["text"]
app.hide()
import trade_search
own="Класс предмета: Кольца\nРедкость: Редкий\nЛёд\nЗолотое кольцо\n--------\nУровень предмета: 75\n--------\n+100 к максимуму здоровья"
listing="Item Class: Rings\nRarity: Rare\nFrost\nGold Ring\n--------\nItem Level: 80\n--------\n+95 to maximum Life\n--------\nNote: ~price 2 divine"
with patch.object(app.root,"clipboard_get",return_value=own):
    app.read_item()
    app.win.update()
assert app.page==7
a=app.appraisal
with patch.object(app.root,"clipboard_get",return_value=listing):
    a.paste(False)
a.save()
a.save()
assert len(a.offers)==1 and "0 / 1" in a.summary["text"],a.summary["text"]
a.preset(.9)
assert "1 / 1" in a.summary["text"] and "Медиана" in a.summary["text"]
assert "95 (-5)" in a.deltas["explicit.stat_3299347043"]["text"]
with patch("appraisal.webbrowser.open") as opened:
    a.search_button.invoke()
    assert opened.call_args.args[0].startswith(trade_search.SITE)
from guest_trade import Quote
sample_quote=Quote("10 chaos",1,"Second","Gold Ring",80,("+98 to maximum Life",),(),())
with patch("guest_trade.market.find",return_value=((sample_quote,),False)):
    a.market_button.invoke()
    app.root.after(400,app.root.quit)
    app.root.mainloop()
assert len(a.offers)==2 and "2 / 2" in a.summary["text"],a.summary["text"]
assert a.tree.get_children()[0]=="1"
a.preset(1)
assert "0 / 2" in a.summary["text"]
print("appraisal OK")
gem="Класс предмета: Камни умений\nРедкость: Камень\nПриручение зверя\n--------\nУровень: 18\nКачество: +20%"
with patch.object(app.root,"clipboard_get",return_value=gem):
    app.read_item()
    app.win.update()
assert app.page==7 and app.appraisal.item.name=="Tame Beast"
assert app.appraisal.item.gem_level==18
print("gem OK")
original=dict(app.cfg)
app.cfg.update(guest_trade=True,network=True)
app.game_active=lambda:True
app.win.withdraw()
with patch.object(app.root,"clipboard_get",return_value=own),patch("guest_trade.market.find",return_value=((sample_quote,),False)) as lookup,patch("webbrowser.open") as browser:
    app.read_item(-1)
    app.root.after(350,app.root.quit)
    app.root.mainloop()
    view=app._trade_view
    assert lookup.call_count==1 and lookup.call_args.args[2]=={"explicit.stat_3299347043":90}
    assert not browser.called and not app.win.winfo_ismapped() and not app.trade_btn.winfo_ismapped()
    assert len(view.results.winfo_children())==2
    band=view.results.winfo_children()[0]
    assert isinstance(band,tk.Canvas)
    assert any(band.itemcget(i,"text") in ("Цена лотов","Listing price") for i in band.find_all() if band.type(i)=="text")
    def click(text):
        for frame in view.parent.winfo_children():
            for child in frame.winfo_children():
                if isinstance(child,tk.Button) and child["text"]==text:
                    child.invoke()
                    app.root.update()
                    return
        raise AssertionError(text)
    view.filters()
    click("≤ —")
    for key in ("1","2","0","Готово"):
        click(key)
    assert view.overrides["explicit.stat_3299347043"]==(90,120)
    click("Модель")
    click("100")
    for key in ("1","5","0","Готово"):
        click(key)
    assert view.simulated["explicit.stat_3299347043"]==150
    view.settings()
    click("В сети")
    assert view.options["status"]=="online"
    view.reset()
    assert not view.simulated and not view.overrides and not view.options
    view.detail(sample_quote)
    click("‹ Лоты")
    view.percent.set(80)
    view.start()
    app.hide()
    app.root.after(250,app.root.quit)
    app.root.mainloop()
    assert not app.root.winfo_ismapped() and app._trade_view is None
    assert lookup.call_args.args[2]=={"explicit.stat_3299347043":80}
    app.cfg["network"]=False
    app.read_item(-1)
    app.root.update()
    assert lookup.call_count==2
    app.hide()
    from item_parser import parse_item
    from trade_hud import TradeHUD
    from guest_trade import Batch
    unknown=parse_item("Класс предмета: Кольца\nРедкость: Уникальный\nЗолотое кольцо\n--------\nНеопознано")
    chooser=TradeHUD(app,unknown)
    chooser.open()
    app.root.update()
    assert lookup.call_count==2 and chooser.alive()
    chooser.variant("Andvarius")
    app.root.update()
    assert app._trade_view.item.name=="Andvarius"
    app._trade_view.finish((Batch([sample_quote]*10,15,25),False))
    app.root.update()
    app._trade_view.browse(6)
    app.root.update()
    app.hide()
app.game_active=lambda:False
app.cfg.update(original)
app.win.deiconify()
print("guest HUD OK")
import modules
app.render(0)
app.render(8)
app.win.update()
def controls(parent):
    for child in parent.winfo_children():
        if isinstance(child,tk.Checkbutton):
            yield child
        yield from controls(child)
switches=list(controls(app.main))
assert len(switches)==len(modules.MODULES)==5
for switch,(key,*_) in zip(switches,modules.MODULES):
    previous=app.cfg[key]
    switch.invoke()
    assert app.cfg[key]!=previous and preferences.load()[key]!=previous
    switch.invoke()
    assert app.cfg[key]==previous and preferences.load()[key]==previous
app.render(0)
app.win.update()
print("Modules OK")
import time
app.ninja._cache=NinjaPrices(app.cfg["league"],categories={"Currency":[("Chaos Orb",0.05),("Divine Orb",1)]},
                             rates={"chaos":20,"exalted":300},fetched_at=time.time())
app.stash_snapshot=((0,"Chaos Orb",2,.1,(20,40,70,70)),)
app.render(9)
def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)
for i in range(len(app.tools.views)):
    app.tools.open(i)
    app.win.update()
    if i==0:
        assert len(app.tools.tree.get_children())==1
    if i==1:
        target=storage.HOME/"export.filter"
        def press(name):
            next(c for c in descendants(app.tools.body) if isinstance(c,tk.Button) and c["text"]==name).invoke()
        press("Создать правила")
        app.win.update()
        with patch("tools_page.filedialog.asksaveasfilename",return_value=str(target)):
            press("Экспорт копии")
        assert "Divine Orb" in target.read_text(encoding="utf8")
    if i in (2,3,4):
        assert len(app.tools.tree.get_children())>0
    if i==3:
        first=app.tools.tree.get_children()[0]
        app.tools.tree.selection_set(first)
        app.tools.tree.focus_force()
        app.tools.tree.event_generate("<Return>")
        app.win.update()
        assert first not in app.tools.tree.get_children()
    if i==4:
        assert len(app.tools.tree.get_children())==106
        app.tools.tree.focus_force()
        app.tools.tree.event_generate("<Return>")
        app.win.update()
        assert any(p.name.startswith("campaign-") for p in storage.HOME.glob("*.json"))
print("Tools OK")
for factor in (1,1.25,1.5,1.75,2):
    app.root.tk.call("tk","scaling",factor*96/72)
    width=min(1920,int(1080*factor))
    height=min(990,int(710*factor))
    app.win.geometry(f"{width}x{height}")
    for page in app.pages:
        app.render(page)
        app.win.update()
        assert app.main.winfo_ismapped()
        if page==9:
            for index in range(len(app.tools.views)):
                app.tools.open(index)
                app.win.update()
                for part in app.tools.body.winfo_children():
                    assert part.winfo_ismapped(),(factor,index,part)
        if page==0:
            cards=[c[0] for c in app.exchange_cards]
            gaps=[b.winfo_x()-a.winfo_x()-a.winfo_width() for a,b in zip(cards,cards[1:])]
            assert gaps==[8,8],gaps
        for w in app.main.winfo_children():
            if not w.winfo_ismapped():
                raise RuntimeError((factor,page,w))
    print("tk scale",factor,"visible main sections")
app.exit_app()
print("UI checks OK")
main.logging.shutdown()

