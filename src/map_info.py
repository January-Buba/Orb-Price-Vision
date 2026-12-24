"""Waystone modifiers from copied item text: groups, danger levels and exclusions."""
import re
from dataclasses import dataclass, field
import lexicon

LEVELS=range(5)
# Neutral, mild, notable, dangerous, deadly.
COLORS=("#edf1ff","#6be4bd","#ffd166","#ff9152","#ff5d8f")
GROUPS={"player":("Игрок","Player"),"monsters":("Монстры","Monsters"),"bosses":("Редкие и боссы","Rares and bosses"),
        "area":("Область","Area"),"reward":("Награда","Reward"),"boss":("Босс карты","Map boss")}
LEVEL_NAMES=(("Обычный","Neutral"),("Слабый","Mild"),("Заметный","Notable"),("Опасный","Dangerous"),("Смертельный","Deadly"))
PROPERTIES={"revives":("доступно возрождений","revives available"),"rarity":("редкость предметов","item rarity"),
            "quantity":("количество предметов","item quantity"),
            "pack":("размер групп монстров","pack size","monster pack size"),"monster_rarity":("редкость монстров","monster rarity"),
            "effectiveness":("эффективность монстров","monster effectiveness"),
            "waystones":("шанс выпадения путевого камня","waystone drop chance")}
FIELDS={name:key for key,names in PROPERTIES.items() for name in names}
ROLL=r"[+\-−]?(\d+(?:[.,]\d+)?)%?"


@dataclass
class Mod:
    id: str
    group: str
    level: int
    en: str
    ru: str

    def text(self,lang,value=""):
        text=self.ru if lang=="ru" else self.en
        # A line without a number ("an additional Shrine") keeps only the name.
        return text.replace("#",value) if value else re.sub(r":? [+\-]?#.*","",text)


@dataclass
class Waystone:
    tier: str = ""
    corrupted: bool = False
    unidentified: bool = False
    properties: dict = field(default_factory=dict)
    mods: dict = field(default_factory=dict)      # id -> rolled value, "" without one
    unknown: list = field(default_factory=list)


MODS,PATTERNS,BOSSES={},{},{}
for line in (lexicon.ASSETS/"map_mods.tsv").read_text(encoding="utf-8").splitlines():
    key,group,level,en,ru,*patterns=line.split("\t")
    MODS[key]=Mod(key,group,int(level),en,ru)
    for pattern in "|".join(patterns).split("|"):
        PATTERNS[pattern]=key
for line in (lexicon.ASSETS/"map_bosses.tsv").read_text(encoding="utf-8").splitlines():
    key,level,en,ru,maps=line.split("\t")
    MODS[key]=Mod(key,"boss",int(level),en,ru)
    for area in maps.split("|"):
        BOSSES.setdefault(area,[]).append(key)


def template(line):
    """Mod line -> (text with # for every number, the numbers)."""
    line=re.sub(r"(?<=\d)\([^)]*\)","",line)             # 25(20-30)% -> 25%
    line=re.sub(r"\s+—.*$|\s*\([^\d)]*\)\s*$","",line)   # — Unscalable Value, (enchant)
    line=lexicon.fold(line).rstrip(".")
    return re.sub(ROLL,"#",line),[m[0].lstrip("+-−") for m in re.finditer(ROLL,line)]


def number(text):
    return float(text.rstrip("%").replace(",","."))


def read(item):
    """Waystone from a parsed item; None for other items and for a map with nothing to show."""
    heading=lexicon.fold(item.item_class+" "+item.name+" "+item.base_type)
    if item.rarity in ("Currency","Gem") or not re.search(r"\bwaystones?\b|\bпутев\w+ кам\w+",heading):
        return None
    result=Waystone(corrupted=item.corrupted,unidentified=item.unidentified)
    sections=[[ln.strip() for ln in part.splitlines() if ln.strip()] for part in lexicon.normalize_clipboard(item.raw).split("--------")]
    tier=re.search(r"\((?:tier|ур\.?|уровень)\s*(\d+)\)",heading)
    result.tier=tier[1] if tier else ""
    values,first={},True
    below=False
    for section in filter(None,sections[1:]):
        if not below:
            for line in section:
                name,_,value=line.partition(":")
                roll=re.search(ROLL,value)
                if name=="Item Level":
                    below=True
                elif roll and name=="Waystone Tier":
                    result.tier=roll[1]
                elif roll and lexicon.fold(name) in FIELDS:
                    result.properties[FIELDS[lexicon.fold(name)]]=roll[0]
            continue
        found=[(line,*template(line)) for line in section if line[0] not in "{("]
        # Usage hints and flags are sections of their own without a single known mod.
        flags={"Corrupted","Unidentified","Mirrored"}
        if not any(text in PATTERNS for _,text,_ in found) and not (first and item.rarity in ("Magic","Rare") and not flags&set(section)):
            continue
        first=False
        for line,text,rolls in found:
            if text in PATTERNS:
                seen=values.setdefault(PATTERNS[text],{})
                if rolls and seen.get(text) and len(rolls)==1:
                    total=number(seen[text])+number(rolls[0])
                    seen[text]=f"{total:g}"+"%"*rolls[0].endswith("%")
                else:
                    seen[text]="/".join(rolls)
            elif line not in flags:
                result.unknown.append(line)
    result.mods={key:"/".join(filter(None,seen.values())) for key,seen in values.items()}
    return result if result.mods or result.unknown or result.unidentified else None


def level(cfg,key):
    return cfg["map_levels"].get(key,MODS[key].level)


def bosses(area,cfg):
    """Bosses of this map the player wants to be warned about. "…_NoBoss" maps are not in the list."""
    return {key:"" for key in BOSSES.get(area[0].lower() if area else "",()) if level(cfg,key)}


def shown(waystone,cfg):
    """[(group, [(Mod, value, level)])] by falling danger, without the excluded mods."""
    rows={}
    for key,value in waystone.mods.items():
        if key not in cfg["map_hidden"]:
            rows.setdefault(MODS[key].group,[]).append((MODS[key],value,level(cfg,key)))
    return [(group,sorted(rows[group],key=lambda row:-row[2])) for group in GROUPS if group in rows]
