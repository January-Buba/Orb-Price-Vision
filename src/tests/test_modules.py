from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
import live_scan
import game_log
import map_watch
import modules
import overlay
import preferences

WAYSTONE="Item Class: Waystones\nRarity: Rare\nGrim Passage\nWaystone (Tier 15)\n--------\nItem Level: 80\n--------\nMonsters fire 2 additional Projectiles\n"
ORB="Item Class: Stackable Currency\nRarity: Currency\nChaos Orb\n--------\nStack Size: 1/20\n"


def test_old_auto_scan_switch_turns_both_scans_off():
    old=preferences.clean({"live_scan":False,"live_ritual":True})
    assert not old["live_ritual"] and not old["live_runes"] and "live_scan" not in old
    assert preferences.clean({"live_scan":True,"live_ritual":False})["live_runes"]
    assert all(preferences.clean({})[key] for key,*_ in modules.MODULES)


def test_keys_of_a_disabled_module():
    def works(key,**off):
        return bool(modules.key_works(preferences.clean(off),key))
    assert not works("hotkey_scan",stash_scan=False) and not works("hotkey_map",map_mods=False)
    assert works("hotkey_price_check",price_check=False)      # still opens waystones
    assert not works("hotkey_price_check",price_check=False,map_mods=False)
    assert works("hotkey_hide",**{key:False for key,*_ in modules.MODULES})


@pytest.mark.parametrize("text,off,opens,prices",[
    (WAYSTONE,{},True,False),(WAYSTONE,{"price_check":False},True,False),(WAYSTONE,{"map_mods":False},False,True),
    (ORB,{},False,True),(ORB,{"price_check":False},False,False)])
def test_copied_item_goes_to_an_enabled_module(text,off,opens,prices):
    app=SimpleNamespace(cfg=preferences.clean(off),root=SimpleNamespace(clipboard_get=lambda:text),show_map=Mock(),show=Mock(),open_appraisal=Mock(),
                        tr=lambda ru,en:en,ninja=None,loot=None)
    with patch.object(overlay.threading,"Thread") as thread:
        overlay.Overlay.read_item(app)
    assert app.show_map.called==opens
    assert app.open_appraisal.called==(prices and text==WAYSTONE)
    assert thread.called==(prices and text==ORB)
    assert app.show.called==(not opens and not prices)


def test_disabled_scans_do_not_look_at_the_game():
    cfg=preferences.clean({"live_ritual":False,"live_runes":False,"map_mods":False,"map_area":[.7,.1,.2,.3]})
    app=SimpleNamespace(session=game_log.Session(),root=SimpleNamespace(after=lambda *a:1),cfg=cfg,ninja=SimpleNamespace(_cache=True),
                        _scanning=False,_stash_scanning=False,_busy=False)
    for module,scan in ((live_scan,live_scan.LiveScan(app)),(map_watch,map_watch.MapWatch(app))):
        with patch.object(module,"game_rect") as rect, patch.object(map_watch.desktop,"game_window",return_value=None):
            scan.tick()
            rect.assert_not_called()
            assert scan.jobs.empty()
