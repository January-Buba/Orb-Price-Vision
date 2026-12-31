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
os.environ["ORB_PRICE_VISION_HOME"]=folder.name
import main
import preferences
import storage
from overlay import keyboard, display_hotkey

# Exercise handlers directly without handling keys from another active window.
patch.object(keyboard,"hook_key",return_value=lambda:None).start()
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
app.quantity.set("2,5")
assert [c[2]["text"] for c in app.exchange_cards]==["2,5","50","750"]
app.quantity.set("bad")
assert all(c[2]["text"]=="—" for c in app.exchange_cards)
app.quantity.set("1")
app.open_commands()
app.command_entry.insert(0,"храм")
app.win.update()
assert app.command_list.size()==1
app.command_entry.focus_force()
app.win.update()
app.command_entry.event_generate("<Return>")
app.win.update()
assert app.page==9 and app.last_tool==1 and not app.commands
app.render(6)
app.panel_settings()
for zoom in (70,150,100):
    app.zoom.set(zoom)
    app.opacity_controls["army"].set(75)
    app.pin_controls["army"].set(True)
    app.apply_panels.invoke()
    app.win.update()
    assert app.cfg["ui_scale"]==zoom and app.apply_panels.winfo_ismapped()
    assert app.cfg["panel_alpha"]["army"]==75 and "army" in app.cfg["pinned"]
app.render(0)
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
app.tree.selection_set("0")
for period in (1,7,30,0):
    app.periods[period].invoke()
    app.win.update()
    assert app.chart_days==period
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
assert "1 / 1" in a.summary["text"] and all(k in a.summary["text"] for k in ("Мин. ", "Средняя ", "Оценка ", "Учтено 1")),a.summary["text"]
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
from price_sources import NinjaPrices,LINEAGE
lineage="Класс предмета: Камни поддержки\nРедкость: Камень\nБесславие Зерфи\n--------\nУровень: 1"
prices=NinjaPrices(app.cfg["league"],by_name={"zerphi's infamy":(3.86,LINEAGE)})
with patch.object(app.root,"clipboard_get",return_value=lineage),patch.object(app.ninja,"prices",return_value=prices),patch.object(app,"show") as shown,patch("trade_hud.TradeHUD.open") as opened:
    app.read_item(-1)
    app.root.after(500,app.root.quit)
    app.root.mainloop()
    assert not opened.called and shown.called, (opened.call_args,shown.call_args)
    assert all(v in shown.call_args.args[1] for v in ("× 1","poe.ninja","3.86")),shown.call_args
print("lineage OK")
with patch.object(app.root,"clipboard_get",return_value=own),patch("guest_trade.market.find",return_value=((sample_quote,),False)) as lookup,patch("webbrowser.open") as browser:
    import ctypes
    user=ctypes.windll.user32
    with patch.object(user,"GetClipboardSequenceNumber",side_effect=[11]*12+[12,12]), \
         patch.object(user,"GetAsyncKeyState",return_value=0),patch.object(user,"GetOpenClipboardWindow",return_value=0), \
         patch.object(user,"IsClipboardFormatAvailable",return_value=1),patch.object(keyboard,"send") as send:
        app._action_handlers()["hotkey_price_check"](11)
        def await_price():
            if lookup.called and not app._trade_view.pending:
                app.root.quit()
            else:
                app.root.after(40,await_price)
        timeout=app.root.after(4000,app.root.quit)
        app.root.after(40,await_price)
        app.root.mainloop()
        app.root.after_cancel(timeout)
        send.assert_called_once_with([29,46])
    view=app._trade_view
    assert lookup.call_count==1 and lookup.call_args.args[2]=={"explicit.stat_3299347043":90}
    assert not browser.called and not app.win.winfo_ismapped() and not app.trade_btn.winfo_ismapped()
    hud_style=main.desktop.u.GetWindowLongW(main.desktop.u.GetParent(app.root.winfo_id()),-20)
    assert hud_style & 0x80 and not hud_style & 0x40000
    canvases=[w for w in view.results.winfo_children() if isinstance(w,tk.Canvas)]
    def texts(canvas):
        return {canvas.itemcget(i,"text") for i in canvas.find_all() if canvas.type(i)=="text"}
    assert {"Минимум","Оценка · медиана","Средняя"} <= texts(canvases[0])
    assert {"Продавец","Цена ↑"} <= texts(canvases[1])
    assert len(view.batch)==1 and view.batch[0].price=="10 chaos"
    def click(text):
        for frame in view.parent.winfo_children():
            for child in frame.winfo_children():
                if isinstance(child,tk.Button) and child["text"]==text:
                    child.invoke()
                    app.root.update()
                    return
        raise AssertionError(text)
    assert not view.exact
    click("Свернуть")
    assert view.collapsed and view.results.winfo_children()
    click("Развернуть")
    click(view.t("Мини","Mini"))
    assert view.mini
    click(view.t("Полный","Full"))
    click(view.t("+ Сравнить","+ Compare"))
    assert len(app.price_pins)==1
    click(view.t("‹ Рынок","‹ Market"))
    captions={child["text"] for frame in view.parent.winfo_children() for child in frame.winfo_children()
              if isinstance(child,tk.Label)}
    assert not {"Анализ редкого предмета","Потенциал свойств","История цен","Условия поиска","Разбор цены"} & captions
    assert view.parent.winfo_children()[-1]==view.results
    click("⋯")
    click("‹ Рынок")
    assert lookup.call_count==1
    def toggle_stat():
        stat=next(w for row in view.parent.winfo_children() for w in row.winfo_children()
                  if isinstance(w,tk.Label) and w.cget("cursor")=="hand2")
        stat.event_generate("<Button-1>")
        app.root.update()
    toggle_stat()
    assert not view.selected and not view.batch
    toggle_stat()
    assert view.selected=={"explicit.stat_3299347043"}
    click("≤ —")
    for key in ("1","2","0","Готово"):
        click(key)
    assert view.overrides["explicit.stat_3299347043"]==(90,120)
    def stat_button(text):
        return next(w for row in view.parent.winfo_children() for w in row.winfo_children()
                    if isinstance(w,tk.Button) and w.cget("text")==text)
    stat_button("≤ 120").event_generate("<Button-3>")
    app.root.update()
    assert view.overrides["explicit.stat_3299347043"]==(90,None)
    stat_button("≥ 90").event_generate("<MouseWheel>",delta=120)
    app.root.update()
    assert view.overrides["explicit.stat_3299347043"]==(91,None)
    stat=next(w for row in view.parent.winfo_children() for w in row.winfo_children()
              if isinstance(w,tk.Label) and w.cget("cursor")=="hand2")
    stat.event_generate("<Button-3>")
    app.root.update()
    for key in ("1","5","0","Готово"):
        click(key)
    assert view.simulated["explicit.stat_3299347043"]==150
    click("В сети")
    assert view.options["status"]=="online"
    view.reset()
    assert not view.simulated and not view.overrides and view.options=={"corrupted":False}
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
    # A peer application already copied the item between E down and E up.
    with patch.object(user,"GetClipboardSequenceNumber",return_value=82), \
         patch.object(user,"GetOpenClipboardWindow",return_value=0),patch.object(user,"IsClipboardFormatAvailable",return_value=1), \
         patch.object(keyboard,"send") as send,patch.object(app.root,"clipboard_get",return_value=own) as clip:
        app._action_handlers()["hotkey_price_check"](81)
        app.root.update()
        send.assert_not_called()
        clip.assert_called_once()
        assert isinstance(app._trade_view,TradeHUD)
    app.hide()
    tablet=TradeHUD(app,parse_item('Класс предмета: Плитки\nРедкость: Редкий\nЖуткая печать\nПлитка Бездны\n--------\nУровень предмета: 80\n--------\nДобавляет Бездны на карту\nОсталось зарядов - 5\n--------\n17% увеличение редкости монстров на карте\n10% увеличение эффективности монстров\nБездны на карте с увеличенным на 15% шансом могут привести к Глубинам Бездны\nБездны на карте порождают увеличенное на 25% количество монстров\n'))
    tablet.open()
    app.root.update()
    import base64,gzip,json
    for mode,count in (("quick",3),("exact",4),("broad",2)):
        tablet.choose_profile(mode)
        app.root.update()
        assert len(tablet.selected)==count
        tablet.open_site()
        token=browser.call_args.args[0].split("/")[-1]
        opts=json.loads(gzip.decompress(base64.urlsafe_b64decode(token+"===")))
        assert len(opts["stats"][0]["filters"])==count
    from guest_trade import Unavailable
    tablet.finish(Unavailable("limit",900))
    assert "15:00" in tablet.summary.cget("text")
    tablet.retry_at=1
    tablet.countdown(tablet.summary)
    assert "повторить" in tablet.summary.cget("text")
    import market_history,trade_search,time
    for offset in (1800,900,0):
        band=trade_search.MarketRange(5,10,20,8,2,7,14,0,5,12)
        market_history.record(tablet.history_key,[("chaos",band)],now=int(time.time())-offset)
    tablet.home()
    app.root.update()
    assert any("ориентир за 24" in str(w.cget("text")) for w in tablet.results.winfo_children() if "text" in w.keys())
    for metric in ("minimum","median","average"):
        tablet.change_chart(1,"chaos",metric)
        app.root.update()
    tablet.home()
    app.root.update()
    assert lookup.call_count==2
    app.hide()
app.game_active=lambda:False
app.cfg.update(original)
app.win.deiconify()
print("guest HUD OK")
import modules
app.render(0)
app.render(8)
app.win.update()
from preview_desktop import snapshot
saved_keys=dict(app.hotkeys)
app.apply_hotkeys(dict(saved_keys,hotkey_price_check="ctrl+q",hotkey_scan="ctrl+g"),save=False)
app.win.update()
assert snapshot(app)["keys"][:2]==["Ctrl+Q","Ctrl+G"]
assert [w["text"] for w,key,_ in app._module_keys][:4]==["Ctrl+Q","Ctrl+G","Ctrl+G","Ctrl+G"]
app.apply_hotkeys(saved_keys,save=False)
def controls(parent):
    for child in parent.winfo_children():
        if isinstance(child,tk.Checkbutton):
            yield child
        yield from controls(child)
switches=list(controls(app.main))
assert len(switches)==len(modules.MODULES)+8==14
assert [w["text"] for w in switches[-4:]]==["Храм Атзири","Армия","Прогноз на карте","Резерв в крепости"]
assert all(w.winfo_ismapped() and w.winfo_rooty()+w.winfo_height()<=app.win.winfo_rooty()+app.win.winfo_height() for w in switches)
for switch,(key,*_) in zip(switches,modules.MODULES+(("auto_ritual",),("auto_expedition",),("reward_refresh",),("expedition_list",))):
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
app.render(9)
assert len(app.tools.views)==2
for i in range(len(app.tools.views)):
    app.tools.open(i)
    app.win.update()
    if i==0:
        assert len(app.tools.tree.get_children())>0
    else:
        assert app.tools.temple_canvas.find_all()
print("Tools OK")
import army_field
import workshop
import live_scan
from PIL import Image
assert app.hotkeys["hotkey_army"]=="f7"
assert app.hotkeys["hotkey_expedition"]=="shift+f7"
area=(123,0,0,1280,720)
units=workshop.data()["troops"]
def sample(side):
    return [army_field.Stack(units[i],x,y,3) for i,(x,y) in enumerate(army_field.anchors(1280,side))]
app.game_active=lambda:True
with patch.object(live_scan,"game_rect",return_value=area),patch.object(army_field.ImageGrab,"grab",return_value=Image.new("RGB",(1280,720))) as grab,patch.object(army_field,"scan",return_value=(sample(True),sample(False))):
    app._action_handlers()["hotkey_army"]()
    def wait_scan():
        if app._army_reading: app.root.after(50,wait_scan)
        else: app.root.quit()
    app.root.after(200,wait_scan)
    timeout=app.root.after(15000,app.root.quit)
    app.root.mainloop()
    app.root.after_cancel(timeout)
    grab.assert_called_once()
    canvas=app.labels.canvas
    assert sum(canvas.type(i)=="text" for i in canvas.find_all())>=18
    style=main.desktop.u.GetWindowLongW(app.labels._hwnd(),-20)
    assert style&0x20 and style&0x80 and not style&0x40000
    selector=next(b for b in app.labels.strategy_bar.winfo_children() if isinstance(b,tk.Button) and "↻" in b["text"])
    selector.invoke()
    app.root.update()
    assert "Беречь" in selector["text"]
    assert grab.call_count==1
    app.tools.open(0)
    app.tools.deployment()
    app.win.update()
    assert len(app.tools.tree.get_children())==4
    app.tools.open(1)
    app._action_handlers()["hotkey_hide"]()
    app.root.update()
    assert not app.labels.win.winfo_viewable()
    import temple,strategy
    state=temple.empty()
    state["board"][49]="architect"
    state["spots"]=[(.4,.6)]*81
    state["hand"]=[{"k":"path"}]
    with patch.object(strategy,"scan",return_value=state):
        app._action_handlers()["hotkey_temple"]()
        app.root.after(200,wait_scan)
        app.root.mainloop()
        assert any("E8" in canvas.itemcget(i,"text") for i in canvas.find_all() if canvas.type(i)=="text")
        assert app.tools.temple_canvas.find_withtag("suggestion")
        assert app.tools.temple_canvas.find_withtag("built_road")
        assert str(app.tools.preview_temple["state"])=="normal"
        timeline=app.tools.temple_timeline
        timeline.current(1)
        timeline.event_generate("<<ComboboxSelected>>")
        app.root.update()
        assert app.tools.temple_canvas.find_withtag("route330")
        assert len(app.temple_draft["hand"])==1
        timeline.current(0)
        timeline.event_generate("<<ComboboxSelected>>")
        app.root.update()
        app.tools.preview_temple.invoke()
        assert len(app.temple_draft["hand"])==0 and len(app.temple_seen["hand"])==1
        app.tools.clear_temple.invoke()
        app.root.update()
        assert not hasattr(app,"temple_seen") and not app.temple_draft["hand"]
        assert app.temple_draft["board"]==temple.empty()["board"]
        assert not app.labels.win.winfo_viewable()
    # Hand back to automatic detection after a manual request. No stale army timeout.
    app.live=live_scan.LiveScan(app)
    app.cfg["auto_temple"]=True
    state["hand"]=[{"k":"path"},{"k":"generator"}]
    state["unclear"]=[11]
    with patch.object(strategy,"scan",return_value=state):
        app._action_handlers()["hotkey_temple"]()
        app.root.after(200,wait_scan)
        app.root.mainloop()
        app.root.update()
        assert app._army_job is None and app.live.shown[0]=="temple"
        visible=texts(app.live.view.canvas)
        assert "C2 ?" in visible and "E6" in visible and any("Генератор" in text for text in visible),visible
        assert not any("E8" in text for text in visible)
        app.live.view.hide()
        app.live.pending.put((app.live.epoch,app.live.shown))
        app.root.after_cancel(app.live.token)
        app.live.tick()
        app.root.update()
        assert app.live.view.win.winfo_viewable()
        app.live.pending.put((app.live.epoch,None))
        app.root.after_cancel(app.live.token)
        app.live.tick()
        assert not app.live.view.win.winfo_viewable() and not app.labels.strategy_bar
    app.live.stop()
    del app.live
app.game_active=lambda:False
print("Army and Temple overlays OK")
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
import updates
app.new_release="v99.0.0"
updates.badge(app)
assert "v99.0.0" in app.version_badge["text"]
with patch("webbrowser.open") as link:
    app.version_badge.event_generate("<Button-1>")
    app.root.update()
    link.assert_called_once_with("https://github.com/January-Buba/Orb-Price-Vision/releases/tag/v99.0.0")
app.win.iconify()
app.win.update()
app.win.after(250,app.win.quit)
app.win.mainloop()
assert app.tray and app.win.state()=="withdrawn"
app.restore()
app.win.update()
app.settings_panel()
app.win.update()
assert app._settings_win.attributes("-toolwindow")
app.win.tk.call(app.win.protocol("WM_DELETE_WINDOW"))
assert app._settings_win is None
app.root.update()
assert app.win.state()=="withdrawn" and app.tray
assert not main.desktop.u.IsWindowVisible(main.desktop.u.GetParent(app.win.winfo_id()))
with patch.object(main.desktop.u,"TrackPopupMenu",return_value=1):
    app.tray.menu()
app.root.update()
assert app.win.state()=="normal" and app.tray is None
app.to_tray()
with patch.object(main.desktop.u,"TrackPopupMenu",return_value=2):
    app.tray.menu()
print("UI checks OK")
main.logging.shutdown()

