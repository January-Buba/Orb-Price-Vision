"""Local item comparisons and links to the official PoE 2 trade UI."""
import base64
import gzip
import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass,field,replace
from functools import lru_cache
from urllib.parse import quote

import lexicon
from item_parser import _clean_mod,parse_item
from valuation import compare

SITE="https://pathofexile2.com/trade/search/poe2/"
NUMBER=re.compile(r"\+?\d+(?:[.,]\d+)?")
KINDS={
    "jewel":"jewels|самоцветы",
    "map.tablet":"tablets|таблички|плитки|плитка",
    "flask.charm":"charms|обереги",
    "accessory.ring":"rings|ring|кольца|кольцо",
    "accessory.amulet":"amulets|amulet|амулеты|амулет",
    "accessory.belt":"belts|belt|пояса|пояс",
    "armour.helmet":"helmets|helmet|шлемы|шлем",
    "armour.chest":"body armours|body armour|нательные доспехи|доспехи",
    "armour.gloves":"gloves|перчатки",
    "armour.boots":"boots|сапоги|ботинки",
    "armour.towershield":"tower shields|башенные щиты",
    "armour.buckler":"bucklers|баклеры",
    "armour.focus":"foci|focuses|фокусы",
    "weapon.sceptre":"sceptres|скипетры",
    "weapon.spear":"spears|копья",
    "weapon.crossbow":"crossbows|арбалеты",
    "weapon.onemace":"one hand maces|одноручные булавы",
    "weapon.twomace":"two hand maces|двуручные булавы",
    "weapon.warstaff":"quarterstaves|боевые посохи",
    "armour.quiver":"quivers|quiver|колчаны",
    "weapon.bow":"bows|bow|луки",
    "weapon.wand":"wands|wand|жезлы",
    "weapon.flail":"flails|цепы",
    "weapon.talisman":"talismans|талисманы",
    "weapon.dagger":"daggers|кинжалы",
    "weapon.claw":"claws|когти",
    "weapon.onesword":"one hand swords|одноручные мечи",
    "weapon.twosword":"two hand swords|двуручные мечи",
    "weapon.oneaxe":"one hand axes|одноручные топоры",
    "weapon.twoaxe":"two hand axes|двуручные топоры",
    "armour.targe":"targes|тарчи",
    "armour.crestshield":"crest shields|гербовые щиты",
    "weapon.staff":"staves|staff|посохи",
}
CLASSES={word:key for key,words in KINDS.items() for word in words.split("|")}


@dataclass(frozen=True)
class Mod:
    line:str
    key:str=""
    value:float=0
    tier:str=""
    affix:str=""
    maximum:bool=False
    ceiling:float|None=None


@lru_cache(maxsize=1)
def index():
    names=defaultdict(set)
    for row in (lexicon.ASSETS/"trade_stats.tsv").read_text(encoding="utf8").splitlines():
        key,pattern=row.split("\t")
        names[key.split(".")[0],lexicon.fold(pattern.replace("+#","#"))].add(key)
    return {shape:next(iter(keys)) for shape,keys in names.items() if len(keys)==1}


PROPERTIES={
    "Armour":("ar","Броня"),"Evasion Rating":("ev","Уклонение"),
    "Energy Shield":("es","Энергетический щит"),"Block Chance":("block","Шанс блока"),
    "Attacks per Second":("aps","Атак в секунду"),"Critical Hit Chance":("crit","Шанс критического удара"),
    "Critical Strike Chance":("crit","Шанс критического удара"),"Spirit":("spirit","Дух")}
DAMAGE={"Physical Damage":"pdps","Elemental Damage":"edps"}


def equipment(item):
    """Use displayed values, including the item's current quality."""
    if item.rarity not in ("Rare","Magic","Unique"):
        return []
    raw=lexicon.normalize_clipboard(item.raw).partition("Item Level:")[0]
    ru=bool(re.search("[а-яА-Я]",item.item_class))
    stats={}
    damage={}
    for line in raw.splitlines():
        key,_,value=line.partition(":")
        key=key.strip()
        if key in PROPERTIES:
            match=re.match(r"\s*(\d+(?:[.,]\d+)?)",value)
            if match:
                code,label=PROPERTIES[key]
                num=float(match[1].replace(",","."))
                if 0<num<=1e7:
                    stats[code]=Mod(f"{label if ru else key}   {num:g}","prop."+code,num)
        elif key in DAMAGE:
            pairs=re.findall(r"(\d+)\s*[-–—]\s*(\d+)",value)
            if pairs:
                damage[DAMAGE[key]]=sum((float(lo)+float(hi))/2 for lo,hi in pairs)
    if "aps" in stats and damage:
        damage["dps"]=sum(damage.values())
        for code,en,label in [("dps","DPS","Урон в секунду"),("pdps","Physical DPS","Физический DPS"),
                              ("edps","Elemental DPS","Стихийный DPS")]:
            value=round(damage.get(code,0)*stats["aps"].value,2)
            if 0<value<=1e7:
                stats[code]=Mod(f"{label if ru else en}   {value:g}","prop."+code,value)
    return list(stats.values())


@lru_cache(maxsize=1)
def conditions():
    result={}
    for line in (lexicon.ASSETS/"trade_conditions.tsv").read_text(encoding="utf8").splitlines():
        test,branch,key,pattern=line.split("\t")
        result[test,int(branch),key.split(".")[0],lexicon.fold(pattern.replace("+#","#"))]=key
    return result


def conditional_key(item,kind,shape):
    cat=category(item)
    if not cat:
        return None
    tests={"WEAPON":cat.startswith("weapon."),"ARMOUR":cat.startswith("armour.") and cat!="armour.quiver",
           "Amulet":cat=="accessory.amulet"}
    for test,match in tests.items():
        key=conditions().get((test,int(not match),kind,shape))
        if key:
            return key


def modifiers(item,advanced=False):
    if item.unidentified or item.rarity=="Gem":
        return []
    # Keep explicit, implicit and special sources separate even with just one section.
    result=equipment(item)
    started=False
    seen=set()
    tier=affix=""
    for raw in lexicon.normalize_clipboard(item.raw).splitlines():
        if raw.startswith("Item Level:"):
            started=True
            continue
        if raw.startswith("{"):
            affix="P" if re.search("prefix|префикс",raw,re.I) else "S" if re.search("suffix|суффикс",raw,re.I) else ""
            found=re.search(r"(?:tier|уровень|ранг|тир)\s*:?\s*(\d{1,2})\b",raw,re.I)
            tier="T"+found[1] if found else ""
            continue
        if raw.startswith("--------"):
            tier=affix=""
        if not started or not raw or raw.startswith(("--------","{","Note:","Price:","~",'"')) or raw in ("Corrupted","Mirrored","Split"):
            continue
        kind="implicit" if raw.lower().endswith(("(implicit)","(собственное)")) else "explicit"
        tag=re.search(r"\(([^()]+)\)$",raw)
        if advanced and tag:
            kind={"руна":"rune","расколотое":"fractured","создано":"crafted","оскверненное":"desecrated",
                  "зачарование":"enchant"}.get(lexicon.fold(tag[1]),lexicon.fold(tag[1]))
            if kind=="собственное":
                kind="implicit"
            if kind not in ("rune","crafted","fractured","desecrated","enchant","implicit"):
                kind="explicit"
        line=_clean_mod(raw)
        numbers=NUMBER.findall(line)
        shape=lexicon.fold(NUMBER.sub("#",line))
        key=index().get((kind,shape))
        if advanced and not key:
            key=conditional_key(item,kind,shape)
        if (not key or key in seen or not numbers or len(numbers)>2 or
                not advanced and re.search(r"\((rune|fractured|crafted|enchant|desecrated|руна|зачарование|расколотое|создано)\)$",raw,re.I)):
            result.append(Mod(raw))
        else:
            values=[float(n.replace(",",".")) for n in numbers]
            if not all(0<=n<=1e7 for n in values):
                result.append(Mod(raw))
                continue
            seen.add(key)
            rolls=re.findall(r"(\d+(?:\.\d+)?)\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)",raw.replace(",","."))
            maximum=len(rolls)==len(values) and all(float(lo)<=float(v)==float(hi) for v,lo,hi in rolls)
            ceiling=sum(float(hi) for _,_,hi in rolls)/len(rolls) if len(rolls)==len(values) and all(
                float(lo)<=float(v)<=float(hi)<=1e7 for v,lo,hi in rolls) else None
            result.append(Mod(raw,key,sum(values)/len(values),tier,affix,maximum,ceiling))
        if len(result)>=24:
            break
    return result


@lru_cache(maxsize=1)
def translations():
    table={}
    for line in (lexicon.ASSETS/"trade_stats.tsv").read_text(encoding="utf8").splitlines():
        key,pattern=line.split("\t")
        if re.search("[а-яА-Я]",pattern):
            table.setdefault(key,pattern)
    for line in (lexicon.ASSETS/"trade_conditions.tsv").read_text(encoding="utf8").splitlines():
        _,_,key,pattern=line.split("\t")
        if re.search("[а-яА-Я]",pattern):
            table.setdefault(key,pattern)
    return table


def translated_stat(line,key):
    pattern=translations().get(key)
    numbers=NUMBER.findall(line)
    if not pattern or len(numbers)!=pattern.count("#"):
        return line
    for value in numbers:
        pattern=pattern.replace("#",value,1)
    return pattern


@lru_cache(maxsize=1)
def unique_bases():
    result=defaultdict(list)
    for line in (lexicon.ASSETS/"unique_bases.tsv").read_text(encoding="utf8").splitlines():
        base_name,name=line.split("\t")
        result[lexicon.fold(base_name)].append(name)
    return dict(result)


def candidates(item):
    if item.unidentified and item.rarity=="Unique":
        return unique_bases().get(lexicon.fold(item.base_type),[])
    return []


# Official stat IDs for unconditional single, paired and all-element/attribute rolls.
ELEMENTS={"3372524247":1,"4220027924":1,"1671376347":1,"2915988346":2,
          "3441501978":2,"4277795662":2,"2901986750":3}
ATTRIBUTES={"3261801346":1,"328541901":1,"4080418644":1,"538848803":2,
            "1535626285":2,"2300185227":2,"1379411836":3,"2897413282":3}


def filters_for(item):
    mods=modifiers(item,advanced=True)
    values=[(m.key.partition("stat_")[2],m.value) for m in mods if m.key]
    elemental=sum(ELEMENTS.get(key,0)*v for key,v in values)
    total=elemental+sum(v for key,v in values if key=="2923486259")
    attributes=sum(ATTRIBUTES.get(key,0)*v for key,v in values)
    ru=bool(re.search("[а-яА-Я]",item.item_class))
    for key,en,label,value in [
        ("elemental_resistance","Elemental resistance","Сопротивление стихиям",elemental),
        ("resistance","Resistance","Все сопротивления",total),
        ("attributes","Attributes","Характеристики",attributes)]:
        if value:
            mods.append(Mod(f"Σ {label if ru else en}   {value:g}","pseudo.pseudo_total_"+key,value))
    return mods


def base(item):
    if item.rarity=="Magic":
        return ""
    return item.base_type if re.fullmatch(r"[a-zA-Z][a-zA-Z' -]{1,90}",item.base_type) else ""


def category(item):
    return CLASSES.get(lexicon.fold(item.item_class))


def limits(selected):
    result={}
    for key,text in selected.items():
        value=float(text.strip().replace(",","."))
        if not math.isfinite(value) or not 0<=value<=1e7:
            raise ValueError("range")
        result[key]=value
    return result


def sockets(item):
    raw=item.sockets.strip()
    if raw.isdigit():
        return min(6,int(raw[:2]))
    return len(re.findall(r"[RGBWADS]",raw.upper()))


def details(item):
    filters={"corrupted":{"option":str(item.corrupted).lower()}}
    if item.rarity=="Gem":
        if item.gem_level:
            filters["gem_level"]={"min":item.gem_level,"max":item.gem_level}
        if sockets(item):
            filters["gem_sockets"]={"min":sockets(item)}
    return filters


@lru_cache(maxsize=1)
def _magic_names():
    catalog=defaultdict(set)
    for (kind,ru),names in lexicon.reverse.items():
        if kind!="ITEM":continue
        catalog[ru].update(names)
        for name in names:catalog[lexicon.fold(name)].add(name)
    return catalog


def market_base(item):
    if item.rarity!="Magic":return base(item)
    # Never submit the generated name of a magic item as a base type.
    words=lexicon.fold(item.base_type).split()
    if not 1<=len(words)<=20:return ""
    catalog=_magic_names()
    for length in range(len(words),0,-1):
        if length==1 and len(words)>1:break
        matches=set()
        for start in range(len(words)-length+1):
            matches.update(catalog.get(" ".join(words[start:start+length]),()))
        if matches:return next(iter(matches)) if len(matches)==1 else ""
    return ""


def exact_base(item,profile="quick"):
    return bool(market_base(item)) and (profile=="exact" or item.rarity in ("Unique","Gem","Normal")
        or category(item) in (None,"flask.charm","map.tablet"))


def search_query(item,minimums,exact=True,*,maximums=None,status="securable",indexed=None,
                 corrupted=None,ilvl=None,quality=None,runes=None,price_min=None,price_max=None,currency=None):
    known={m.key for m in filters_for(item) if m.key}
    maximums=maximums or {}
    if not maximums.keys()<=known or status not in ("securable","online","any","available"):
        raise ValueError("filters")
    if indexed not in (None,"1day","3days","1week","2weeks","1month") or currency not in (None,"divine","chaos","exalted"):
        raise ValueError("trade")
    if not minimums.keys()<=known or item.rarity not in ("Normal","Rare","Magic","Unique","Gem") or item.unidentified:
        raise ValueError("item")
    rarity=item.rarity.lower()
    if not exact and rarity in ("rare","magic") and not (category(item)=="jewel" and rarity=="magic"):
        rarity="nonunique"
    filters={"rarity":{"option":rarity}}
    query={"status":{"option":status},"filters":{"type_filters":{"filters":filters}}}
    if item.rarity in ("Unique","Gem"):
        query["filters"]["misc_filters"]={"filters":details(item)}
        if item.rarity=="Unique":
            query["name"]=item.name
        else:
            filters.pop("rarity")
            if item.quality:
                filters["quality"]={"min":item.quality}
        exact=True
        if not base(item):
            raise ValueError("base")
    if exact and market_base(item):
        query["type"]=market_base(item)
    elif category(item):
        filters["category"]={"option":category(item)}
    else:
        raise ValueError("base")
    def bounds(lo,hi):
        result=limits({k:str(v) for k,v in (("min",lo),("max",hi)) if v is not None})
        if result.get("min",0)>result.get("max",1e7):
            raise ValueError("range")
        return result
    gear={}
    stats=[]
    for key in dict.fromkeys([*minimums,*maximums]):
        value=bounds(minimums.get(key),maximums.get(key))
        if key.startswith("prop."):
            gear[key[5:]]=value
        else:
            stats.append({"id":key,"value":value})
    for key,v,upper in (("ilvl",ilvl,100),("quality",quality,100),("rune_sockets",runes,10)):
        if v is not None:
            if type(v) is not int or not 0<=v<=upper:
                raise ValueError("limits")
            (gear if key=="rune_sockets" else filters)[key]={"min":v}
    if corrupted is not None:
        if type(corrupted) is not bool:
            raise ValueError("corrupted")
        misc=query["filters"].setdefault("misc_filters",{"filters":{}})["filters"]
        misc["corrupted"]={"option":str(corrupted).lower()}
    if gear:
        query["filters"]["equipment_filters"]={"filters":gear}
    if stats:
        query["stats"]=[{"type":"and","filters":stats}]
    trade={}
    if indexed:
        trade["indexed"]={"option":indexed}
    price=bounds(price_min,price_max)
    if currency:
        price["option"]=currency
    if price:
        trade["price"]=price
    if trade:
        query["filters"]["trade_filters"]={"filters":trade}
    return query


def search_url(league,item,minimums,exact=True,**options):
    query=search_query(item,minimums,exact,**options)
    payload=gzip.compress(json.dumps(query,separators=(",",":")).encode(),mtime=0)
    return SITE+quote(league.strip() or "Standard",safe="")+"/"+base64.urlsafe_b64encode(payload).decode().rstrip("=")


def offer(text):
    item=parse_item(text)
    ordinary=item and item.rarity=="Normal" and category(item) and item.item_level is not None
    if not item or item.unidentified or not ordinary and item.rarity not in ("Rare","Magic","Unique","Gem"):
        raise ValueError("item")
    match=re.search(r"(?im)^(?:Note: |Price: )?(?:~(?:price|b/o) )?(\d+(?:[.,]\d+)?)\s+(divine|div|chaos|exalted|ex)\s*$",
                    lexicon.normalize_clipboard(text))
    return item,(match[1]+" "+match[2] if match else "")


def matches(item,candidate,minimums,exact):
    if item.rarity!=candidate.rarity:
        return False
    if item.rarity in ("Unique","Gem"):
        if item.name!=candidate.name or item.corrupted!=candidate.corrupted:
            return False
        if item.rarity=="Gem" and ((item.gem_level and candidate.gem_level!=item.gem_level)
                or (candidate.quality or 0)<(item.quality or 0) or sockets(candidate)<sockets(item)):
            return False
        exact=True
    if exact and base(item):
        if base(item)!=base(candidate):
            return False
    elif not category(item) or category(item)!=category(candidate):
        return False
    values={m.key:m.value for m in filters_for(candidate) if m.key}
    return all(values.get(key,-1)>=limit for key,limit in minimums.items())


def estimate(prices,rates,units):
    return compare(";".join(prices),rates,units)


# Relative weights only choose the initial filters. No price is inferred from them.
WEIGHTS={"3299347043":80,"2250533757":30,"3372524247":35,"4220027924":35,
         "1671376347":35,"2923486259":25,"1509134228":100,"1050105434":120}


def combined_resists(item,mods):
    if item.rarity!="Rare":
        return False
    keys={m.key.partition("stat_")[2] for m in mods if m.value and m.value>0}
    return len(keys & (ELEMENTS.keys() | {"2923486259"}))>=2 and any(
        m.key=="pseudo.pseudo_total_resistance" and m.value>0 for m in mods)


def profile(item,mode):
    """Select only supported filters. Exact compares recognised rolls, not the item's identity."""
    mods=[m for m in filters_for(item) if m.key and not m.key.startswith("pseudo.")]
    suggested_keys=suggested(item)
    if mode=="resists" and combined_resists(item,filters_for(item)):
        keys={k for k in suggested_keys if k.partition("stat_")[2] not in ELEMENTS.keys() | {"2923486259"}}
        return keys | {"pseudo.pseudo_total_resistance"},90,{}
    if mode=="exact":
        return {m.key for m in mods},100,{m.key:(m.value,m.value) for m in mods}
    if mode=="broad":
        chosen=[m for m in mods if m.key in suggested_keys]
        if len(chosen)>2:
            least=min(chosen,key=lambda m:priority(item,m))
            suggested_keys.discard(least.key)
        return suggested_keys,90,{}
    return suggested_keys,90,{}


def priority(item,m):
    """Compare rolls on their own scale. The score selects filters, never a price."""
    key=m.key.partition("stat_")[2]
    if m.key=="prop.dps":
        return 6
    if key=="2250533757" and category(item)=="armour.boots":
        return 5+min(m.value/35,1)
    if re.search(r"level of all|к уровню всех",m.line,re.I):
        return 4+min(m.value/5,1)
    if m.key in ("prop.ar","prop.ev","prop.es"):
        return 3+min(m.value/500,1)
    scale=WEIGHTS.get(key)
    if scale:
        return 2+min(m.value/scale,2)
    if key in ("2891184298","3981240776","210067635") or re.search(
            r"level of|уровн.+умени|attack speed|скорост.+атак",m.line,re.I):
        return 3
    return 1


def comparable_rolls(item, stats, limit):
    """Count weapon damage once. Its components are used in roll_similarity."""
    rolls = [m for m in stats.values()
             if m.key not in ("prop.pdps", "prop.edps") or "prop.dps" not in stats]
    return sorted(rolls, key=lambda m: priority(item, m), reverse=True)[:limit]


def roll_similarity(mod, target, values):
    """Match physical and elemental DPS separately before combining them."""
    if mod.key == "prop.dps":
        keys = ("prop.pdps", "prop.edps")
        own = [target[k].value if k in target else 0 for k in keys]
        other = [values.get(k, 0) for k in keys]
        # Use the component sums on both sides to avoid total DPS rounding.
        scale = max(sum(own), sum(other))
        return sum(min(a, b) for a, b in zip(own, other)) / scale if scale else 0
    value = values.get(mod.key, 0)
    return min(value, mod.value) / max(value, mod.value)


def suggested(item):
    mods=[m for m in modifiers(item,advanced=True) if m.key.startswith("explicit.") or
          m.key in ("prop.dps","prop.ar","prop.ev","prop.es")]
    return {m.key for m in sorted(mods,key=lambda m:priority(item,m),reverse=True)[:3]}


@dataclass(frozen=True)
class MarketRange:
    low:float
    middle:float
    high:float
    used:int
    confidence:int
    quick:float
    patient:float
    excluded:int
    minimum:float|None=field(default=None,compare=False)
    average:float|None=field(default=None,compare=False)

    def position(self, value):
        # Converted prices can differ by a few ULPs after the JSON round trip.
        if value < self.low and not math.isclose(value, self.low, rel_tol=1e-12):
            return -1
        if value > self.high and not math.isclose(value, self.high, rel_tol=1e-12):
            return 1
        return 0

    @property
    def actionable(self):
        return self.used>=4 and self.confidence>0 and self.quick<self.patient


def market_range(offers,rates,units,*,trim_summary=False):
    """Affixsmith-style asking-price band, denominated in divine orbs."""
    best={}
    anonymous=False
    for i,(item,price) in enumerate(offers):
        try:
            amount,unit=price.split()
            if unit in rates and unit not in ("chaos","div","ex","exalted","divine"):
                rate=rates[unit]
                if not rate or rate<=0 or not math.isfinite(rate):continue
                value=float(amount)/rate
                if not math.isfinite(value) or value<=0:continue
            else:
                value=estimate([price],rates,units)[0]
        except ValueError:
            continue
        seller=item.listing_seller
        if seller is None:
            anonymous=True
            seller=-(i+1)
        best[seller]=min(best.get(seller,value),value)
    if not best:
        return None
    import strategy
    values=list(best.values())
    band = MarketRange(*strategy.execute("range", dict(values=values, anonymous=anonymous)))
    if trim_summary:
        # The native estimator trims only the two tails. Market history
        # deliberately retains raw seller minima and means.
        values = [value for value in values if band.position(value) == 0]
    return replace(band, minimum=min(values), average=sum(values)/len(values))


def listing_price(price,currency):
    text=lexicon.fold(price+" "+currency)
    amounts=re.findall(r"\d+(?:[.,]\d+)?",lexicon.fold(price))
    if len(amounts)!=1 or re.search(r"\b(greater|perfect|lesser|shard|большая|совершенная|осколок)\b",text):
        return None
    amount=float(amounts[0].replace(",","."))
    if not 0<amount<=1e7:
        return None
    for unit,pattern in (("divine",r"\bdiv(?:ine)?\b|божествен|бож\.|currencydivine|divineorb"),
                         ("chaos",r"\bchaos\b|хаос|currencychaos|chaosorb"),
                         ("exalted",r"\bex(?:alted)?\b|возвышени|возв\.|currencyexalted|exaltedorb")):
        if re.search(pattern,text):
            return f"{amount:g} {unit}"
    return None


def from_page(item,rows,exact):
    """Treat page fields as untrusted display strings. Never interpret them as commands."""
    if not isinstance(rows,list):
        return []
    def clean(s):
        return " ".join(s.split())[:180] if isinstance(s,str) else ""
    results={}
    for row in rows[:100]:
        if not isinstance(row,dict) or row.get("gone") is True:
            continue
        name,typ,rarity=(clean(row.get(k)) for k in ("name","base","rarity"))
        if item.rarity == "Rare" and row.get("identified") is False:
            continue
        if not typ or (rarity and rarity!=item.rarity):
            continue
        typ=lexicon.canonical(typ,"GEM" if item.rarity=="Gem" else "ITEM")
        if item.rarity=="Unique" and lexicon.canonical(name,"UNIQUE")!=item.name:
            continue
        if exact and base(item) and typ!=base(item):
            continue
        price=listing_price(clean(row.get("price")),clean(row.get("currency")))
        if not price:
            continue
        lines=[]
        for field in ("implicit","mods"):
            raw=row.get(field,[])
            if not isinstance(raw,list):
                continue
            for line in raw[:35]:
                line=clean(line)
                if line and ":" not in line and "--------" not in line:
                    lines.append(line+(" (implicit)" if field=="implicit" else ""))
        header=(name or typ)+"\n"+typ if item.rarity in ("Rare","Unique") else typ
        text=f"Item Class: {item.item_class}\nRarity: {item.rarity}\n{header}\n--------\nItem Level: 1\n--------\n"+"\n".join(lines)
        props=lexicon.normalize_clipboard(str(row.get("properties",""))[:2048])
        gear=[p for p in props.splitlines() if p.partition(":")[0].strip() in PROPERTIES.keys()|DAMAGE.keys()]
        if gear:
            text=text.replace("Item Level: 1","\n".join(gear)+"\nItem Level: 1",1)
        if item.rarity in ("Unique","Gem"):
            for prop in props.splitlines():
                if prop=="Corrupted" or re.fullmatch(r"(?:Level|Quality|Sockets): [\w+% ()-]{1,48}",prop):
                    text+="\n--------\n"+prop
        if type(row.get("level")) is int and 0<row["level"]<=100:
            text=text.replace("Item Level: 1","Item Level: "+str(row["level"]),1)
        candidate=parse_item(text)
        if candidate and candidate.rarity==item.rarity:
            seller=row.get("seller")
            candidate.from_listing=True
            if type(seller) is int and 0<seller<=100:
                candidate.listing_seller=seller
            results[text,price,candidate.listing_seller]=(candidate,price)
    return list(results.values())
