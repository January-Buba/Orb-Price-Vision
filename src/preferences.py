import json
import math
from pathlib import Path
import storage
import map_info
import price_floor
import coins
import theme
import re
from overlay import DEFAULT_CONFIG, CONFIG_PATH, sanitize_hotkeys

DEFAULT_CONFIG.update(evaluate_v2=True,price_key_v340=True,guest_trade=True,army_auto=True,auto_mission=False,auto_reserve=False,auto_temple=False,army_reserve={},temple_goal="rush",network=False,ocr_lang="auto",price_check=True,stash_scan=True,live_ritual=True,live_runes=True,auto_ritual=False,auto_expedition=False,map_mods=True,short_chaos="C",short_exalted="Ex",short_divine="Div",map_hidden=[],map_levels={},map_area=[],map_pos=[],stash_floor=0,stash_floors=price_floor.FLOORS,stash_per_unit=False,stash_glow=[5,"div"],trend_from=30,ritual_floor=[0,"chaos"],ritual_pos=[],bar_pos=[],price_style="text",deals=True,welcomed=False,theme=theme.DEFAULT,accent="")
PANELS=("window","labels","rewards","map","bar","army","temple")
DEFAULT_CONFIG.update(reward_refresh=False,expedition_list=True,expedition_pos=[],watch_change=0,ui_scale=100,panel_alpha={},pinned=[],army_pos=[],temple_pos=[],motion=True)
PROFILES = storage.HOME / "profiles.json"


def limit(value):
    """[amount, currency]"""
    return isinstance(value,list) and len(value)==2 and type(value[0]) in (int,float) and 0<=value[0]<=1e6 and value[1] in price_floor.CURRENCIES


def clean(data):
    if not isinstance(data, dict):
        raise ValueError("JSON object required")
    cfg = dict(DEFAULT_CONFIG)
    for k, v in cfg.items():
        value = data.get(k)
        if type(value) is type(v):
            cfg[k] = value
    # In 2.1.3 the two Expedition windows had independent opt-ins.
    if data.get("auto_runes") is True:
        cfg["auto_expedition"]=True
    from overlay import normalize_hotkey
    if not data.get("price_key_v340") and (
            "hotkey_price_check" not in data or normalize_hotkey(cfg["hotkey_price_check"])=="alt+e"):
        occupied=any(k.startswith("hotkey_") and k!="hotkey_price_check" and
                     normalize_hotkey(v)=="ctrl+e" for k,v in cfg.items())
        cfg["hotkey_price_check"]="" if occupied else "ctrl+e"
    cfg["price_key_v340"]=True
    cfg["evaluate_v2"]=True
    if "hotkey_army" not in data:
        occupied={normalize_hotkey(v) for k,v in cfg.items()
                  if k.startswith("hotkey_") and k not in ("hotkey_army","hotkey_expedition")}
        if normalize_hotkey(cfg["hotkey_expedition"])=="f7":
            cfg["hotkey_expedition"]=next((key for key in ("shift+f7","ctrl+f7","alt+f7","f11") if key not in occupied),"")
        occupied.add(normalize_hotkey(cfg["hotkey_expedition"]))
        cfg["hotkey_army"]=next((key for key in ("f7","shift+f7","ctrl+f7","f11") if key not in occupied),"")
    if data.get("live_scan") is False:  # before the Modules page one switch stopped both
        cfg["live_ritual"] = cfg["live_runes"] = False
    for k in ("league", "profile"):
        cfg[k] = cfg[k].strip()[:64] or DEFAULT_CONFIG[k]
    for k in ("short_chaos","short_exalted","short_divine"):
        cfg[k] = "".join(cfg[k].split())[:8] or DEFAULT_CONFIG[k]
    cfg["map_hidden"] = [k for k in map_info.MODS if k in cfg["map_hidden"]]
    cfg["map_levels"] = {k:v for k,v in cfg["map_levels"].items() if k in map_info.MODS and type(v) is int and v in map_info.LEVELS}
    cfg["army_reserve"]={k:v for k,v in cfg["army_reserve"].items() if type(v) is int and 1<=v<=9999}
    if cfg["temple_goal"] not in ("rush","farm","money","snake"): cfg["temple_goal"]="rush"
    if cfg["theme"] not in theme.PALETTES:
        cfg["theme"] = theme.DEFAULT
    if not re.fullmatch(r"#[0-9a-fA-F]{6}",cfg["accent"]):
        cfg["accent"] = ""
    area = cfg["map_area"]
    if len(area)!=4 or not all(type(v) in (int,float) and 0<=v<=1 for v in area) or min(area[2:])<.01 or area[0]+area[2]>1.001 or area[1]+area[3]>1.001:
        cfg["map_area"] = []
    if cfg["watch_change"] not in (0,5,10,20,30):cfg["watch_change"]=0
    cfg["ui_scale"]=max(70,min(150,cfg["ui_scale"]))
    cfg["pinned"]=[k for k in PANELS if k in cfg["pinned"] and k!="labels"]
    cfg["panel_alpha"]={k:v for k,v in cfg["panel_alpha"].items()
                        if k in PANELS and type(v) is int and 40<=v<=100}
    for k in ("map_pos","ritual_pos","bar_pos","army_pos","temple_pos","expedition_pos"):
        if len(cfg[k])!=2 or not all(type(v) in (int,float) and 0<=v<=1 for v in cfg[k]):
            cfg[k] = []
    if cfg["price_style"]=="text" and cfg.get("currency_icons"): cfg["price_style"]="icon"
    if cfg["price_style"] not in coins.STYLES:
        cfg["price_style"] = "text"
    cfg["currency_icons"]=cfg["price_style"]!="text"
    for k in ("stash_glow","ritual_floor"):
        if not limit(cfg[k]):
            cfg[k] = DEFAULT_CONFIG[k]
    if len(cfg["stash_floors"])!=len(price_floor.FLOORS) or not all(limit(v) and v[0] for v in cfg["stash_floors"]):
        cfg["stash_floors"] = DEFAULT_CONFIG["stash_floors"]
    if "welcomed" not in data:  # settings from before the first-run page belong to a player who needs none
        cfg["welcomed"] = bool(data)
    if not 0<=cfg["stash_floor"]<=len(price_floor.FLOORS):
        cfg["stash_floor"] = 0
    if cfg["ocr_lang"] not in ("auto","ru","en"):
        cfg["ocr_lang"]="auto"
    if cfg["lang"] not in ("ru", "en"):
        cfg["lang"] = "ru"
    if len(cfg["position"]) != 2 or not all(type(x) is int and abs(x)<100000 for x in cfg["position"]):
        cfg["position"] = []
    for k, lo, hi in (("opacity", .4, 1.), ("size", 8, 18), ("label_timeout_seconds", 0, 3600), ("trend_from", 0, 1000), ("ninja_ttl_seconds", 120, 300)):
        val = cfg[k]
        cfg[k] = max(lo, min(hi,val)) if math.isfinite(val) else DEFAULT_CONFIG[k]
    grid = data.get("stash_grid")
    if isinstance(grid,dict) and all(type(grid.get(k)) is int and 0<=grid[k]<=limit for k,limit in zip(("x","y","cell_size","cols","rows"),(16000,16000,512,32,32))) and min(grid["cell_size"],grid["cols"],grid["rows"])>0:
        cfg["stash_grid"] = grid
    cfg.update(sanitize_hotkeys(cfg)[0])
    return cfg


def load():
    return clean(storage.read(CONFIG_PATH, {}))


def save(cfg):
    profiles = storage.read(PROFILES,{})
    profiles[cfg["profile"]] = clean(cfg)
    if CONFIG_PATH.exists():
        storage.write(CONFIG_PATH.with_suffix(".bak"), load())
    storage.write(PROFILES, profiles)
    storage.write(CONFIG_PATH, clean(cfg))


def imported(path, current):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not {"profile","league"} <= data.keys():
        raise ValueError("Orb Price Vision JSON")
    result = clean(data)
    result["network"] = current["network"]
    result["guest_trade"]=current.get("guest_trade",False)
    return result
