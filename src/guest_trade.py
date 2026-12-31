"""Anonymous, user-triggered PoE 2 searches. No browser, cookies or disk cache."""
import http.client
import json
import math
import re
import threading
import time
from dataclasses import dataclass
from urllib.parse import quote

from price_sources import tls_context
from trade_search import search_query

HOST="www.pathofexile.com"
AGENT="OrbPriceVision/3.4.4 (github.com/January-Buba/Orb-Price-Vision)"
CURRENCIES={"divine":"div","chaos":"chaos","exalted":"ex","exalt":"ex"}
# Trade API ids, not poe.ninja slugs. Keep the original asking unit in the table.
EXCHANGE_UNITS={
    "alch":"Orb of Alchemy", "chance":"Orb of Chance", "regal":"Regal Orb",
    "vaal":"Vaal Orb", "annul":"Orb of Annulment", "transmute":"Orb of Transmutation",
    "aug":"Orb of Augmentation", "gcp":"Gemcutter's Prism", "mirror":"Mirror of Kalandra",
    "artificers":"Artificer's Orb", "whetstone":"Blacksmith's Whetstone",
    "armourers":"Armourer's Scrap", "wisdom":"Scroll of Wisdom",
    "greater-exalted":"Greater Exalted Orb", "perfect-exalted":"Perfect Exalted Orb",
    "greater-chaos":"Greater Chaos Orb", "perfect-chaos":"Perfect Chaos Orb",
    "lesser-jewellers":"Lesser Jeweller's Orb", "greater-jewellers":"Greater Jeweller's Orb",
    "perfect-jewellers":"Perfect Jeweller's Orb",
}
CURRENCIES.update({k:k for k in EXCHANGE_UNITS})

def market_rates(prices):
    if not prices:return {}
    rates=dict(prices.rates)
    for code,name in EXCHANGE_UNITS.items():
        value=prices.lookup(name)
        if type(value) in (float,int) and math.isfinite(value) and value>0:
            rates[code]=1/value
    return rates

TOKEN=re.compile(r"[A-Za-z0-9_-]{1,2048}={0,2}")


class Unavailable(Exception):
    def __init__(self,reason,delay=0):
        self.reason=reason
        self.delay=delay
        super().__init__(reason)


@dataclass(frozen=True)
class Quote:
    price:str
    listing_seller:int | None
    name:str
    base:str
    level:int
    explicit:tuple
    implicit:tuple
    properties:tuple
    indexed:str=""
    status:str="unknown"
    tiers:tuple=()
    extras:tuple=()
    corrupted:bool=False
    rolls:tuple=()
    rarity:str=""
    identified:bool=True

    def row(self):
        amount,unit=self.price.split()
        return dict(rarity=self.rarity,identified=self.identified,level=self.level,price=amount,currency=unit,seller=self.listing_seller,name=self.name,base=self.base,
                    mods=list(self.explicit+self.extras),implicit=list(self.implicit),properties="\n".join(self.properties))


class Batch(tuple):
    """Cumulative results. Server cursor stays with this specific search."""
    def __new__(cls,rows,remaining=0,total=0):
        batch=super().__new__(cls,rows)
        batch.remaining=remaining
        batch.total=total
        return batch


def listing_seconds(indexed,now=None):
    from datetime import datetime,timezone
    try:
        return max(0,int(((now or datetime.now(timezone.utc))-datetime.fromisoformat(indexed)).total_seconds()))
    except (ValueError,TypeError,OverflowError):
        return None


def activity(quotes,now=None):
    """Known sellers and recently indexed listings, not completed sales."""
    sellers=set()
    fresh=dated=0
    for quote in quotes:
        if quote.listing_seller is not None:
            sellers.add(quote.listing_seller)
        age=listing_seconds(quote.indexed,now)
        if age is not None:
            dated+=1
            fresh+=age<86400
    return len(sellers),fresh if dated else None


def age(indexed,ru,now=None):
    seconds=listing_seconds(indexed,now)
    if seconds is None:
        return "—"
    for n,en,label in ((86400,"d","д"),(3600,"h","ч"),(60,"m","мин")):
        if seconds>=n:
            return f"{seconds//n} {label if ru else en}"
    return "<1 мин" if ru else "<1 min"


def plain(value):
    return re.sub(r"\[(?:[^|\]]+\|)?([^\]]+)\]",r"\1",str(value))[:240]


def unpack_mod(raw):
    if isinstance(raw,str):
        return plain(raw),"",""
    if not isinstance(raw,dict):
        return "","",""
    tier=[]
    for group in raw.get("mods") or ():
        code=str(group.get("tier",""))
        if re.fullmatch(r"[PSGT]?\d{1,2}",code):
            tier.append(code)
    key=str(raw.get("hash","")).removeprefix("stat.")
    return plain(raw.get("description","")),key,"/".join(tier)


def parse_rows(data,sellers=None):
    if sellers is None:
        sellers={}
    rows=[]
    for entry in data[:10]:
        if not isinstance(entry,dict):
            continue
        item=entry.get("item") or {}
        listing=entry.get("listing") or {}
        price=listing.get("price") or {}
        unit=CURRENCIES.get(price.get("currency"))
        amount=price.get("amount")
        if not unit or type(amount) not in (int,float) or not 0<amount<=1e7:
            continue
        user=listing.get("account") or {}
        account=user.get("name")
        seller=sellers.setdefault(account,len(sellers)+1) if isinstance(account,str) and account else None
        online=user.get("online")
        status=("afk" if isinstance(online,dict) and online.get("status")=="afk" else
                "online" if online is not None and online is not False else "offline" if "online" in user else "unknown")
        tiers=[]
        extended=item.get("extended")
        if isinstance(extended,dict):
            groups=extended.get("mods")
            if isinstance(groups,dict):
                for mod in (groups.get("explicit") or [])[:16]:
                    if not isinstance(mod,dict):
                        continue
                    tier=str(mod.get("tier",""))
                    if re.fullmatch(r"[PSGT]?\d{1,2}",tier):
                        tiers.append((str(mod.get("name") or "")[:45],tier))
        explicit,implicit,extras,rolls=[],[],[],[]
        for field,tag in (("implicitMods","implicit"),("explicitMods","explicit"),
                          ("runeMods","rune"),("fracturedMods","fractured"),("craftedMods","crafted"),
                          ("enchantMods","enchant"),("desecratedMods","desecrated")):
            for raw in (item.get(field) or [])[:24]:
                line,key,tier=unpack_mod(raw)
                if not line:
                    continue
                rolls.append((line,key,tier))
                if tag=="explicit":
                    explicit.append(line)
                elif tag=="implicit":
                    implicit.append(line)
                else:
                    extras.append(line+" ("+tag+")")
        props=[]
        for prop in item.get("properties",[])[:32]:
            values=[plain(v[0]) for v in prop.get("values",[]) if v]
            if values:
                props.append(plain(prop.get("name",""))+": "+", ".join(values))
        if item.get("corrupted"):
            props.append("Corrupted")
        if item.get("sockets"):
            props.append("Sockets: "+str(len(item["sockets"])))
        value=f"{amount:.8f}".rstrip("0").rstrip(".")
        if value=="0":
            continue
        rows.append(Quote(value+" "+unit,seller,str(item.get("name",""))[:90],
                          str(item.get("baseType") or item.get("typeLine") or "")[:90],
                          int(item.get("ilvl") or 0),tuple(explicit),tuple(implicit),tuple(props),
                          listing.get("indexed",""),status,tuple(tiers),tuple(extras),bool(item.get("corrupted")),tuple(rolls),
                          rarity=str(item.get("rarity") or "").strip().capitalize()[:32],
                          identified=item.get("identified") is not False))
    return tuple(rows)


def cooldown(headers,*,include_windows=True):
    """Stop when a server-provided window is exhausted, including long IP windows."""
    wait=0
    for key in ("ip","client","account"):
        base="x-rate-limit-"+key
        for rule,state in zip(headers.get(base,"").split(","),headers.get(base+"-state","").split(",")):
            try:
                limit,window,_=map(int,rule.split(":"))
                count,_,blocked=map(int,state.split(":"))
            except ValueError:
                continue
            wait=max(wait,blocked,window if include_windows and count>=limit else 0)
    return wait


class PublicTrade:
    def __init__(self):
        self.cache={}
        self.lock=threading.Lock()
        self.until={}

    def check(self,kind):
        delay=math.ceil(self.until.get(kind,0)-time.monotonic())
        if delay>0:
            raise Unavailable("limit",delay)

    def request(self,kind,path,body=None):
        self.check(kind)
        conn=http.client.HTTPSConnection(HOST,timeout=8,context=tls_context())
        headers={"User-Agent":AGENT,"Accept":"application/json","Content-Type":"application/json"}
        try:
            conn.request("POST" if body else "GET","/api/trade2/"+path,body,headers)
            response=conn.getresponse()
            meta={k.lower():v for k,v in response.getheaders()}
            delay=cooldown(meta)
            if response.status==429:
                retry=meta.get("retry-after","")
                # Retry-After gives the remaining time. A rate window is
                # the full accounting interval, not the remaining cooldown.
                if retry.isdecimal():
                    delay=max(1,int(retry),cooldown(meta,include_windows=False))
                else:
                    delay=max(60,delay)
            self.until[kind]=time.monotonic()+max(2.1,delay)
            if response.status==429:
                raise Unavailable("limit",delay)
            if response.status in (401,403) or 300<=response.status<400:
                raise Unavailable("access")
            if response.status in (400,404):
                raise Unavailable("filters")
            if response.status!=200 or "application/json" not in meta.get("content-type",""):
                raise Unavailable("offline")
            raw=response.read(2_000_001)
            if len(raw)>2_000_000:
                raise Unavailable("format")
            data=json.loads(raw)
            if not isinstance(data,dict) or not isinstance(data.get("result"),list):
                raise Unavailable("format")
            return data
        finally:
            conn.close()

    def find(self,league,item,minimums,exact,*,more=False,**options):
        try:
            query=search_query(item,minimums,exact,**options)
        except ValueError:
            raise Unavailable("filters") from None
        query.setdefault("stats",[{"type":"and","filters":[]}])
        query["filters"].setdefault("trade_filters",{"filters":{}})["filters"]["collapse"]={"option":"true"}
        body=json.dumps({"query":query,"sort":{"price":"asc"}},separators=(",",":")).encode()
        key=(league,body)
        if not self.lock.acquire(False):
            raise Unavailable("busy")
        try:
            now=time.monotonic()
            self.cache={k:v for k,v in self.cache.items() if now-v[0]<90}
            if key in self.cache:
                created,batch,token,ids,sellers=self.cache[key]
                if not more or not ids:
                    return batch,True
                rows=list(batch)
                total=batch.total
            else:
                if more:
                    raise Unavailable("expired")
                self.check("fetch")
                data=self.request("search","search/poe2/"+quote(league,safe=""),body)
                ids=data["result"][:100]
                token=data.get("id","")
                total=int(data.get("total",len(ids)))
                rows=[]
                sellers={}
                created=now
            if ids:
                page=ids[:10]
                if not TOKEN.fullmatch(token) or not all(re.fullmatch(r"[a-zA-Z0-9_-]{1,100}",s) for s in page):
                    raise Unavailable("format")
                fetched=self.request("fetch","fetch/"+",".join(page)+"?query="+quote(token,safe=""))
                rows.extend(parse_rows(fetched["result"],sellers))
                ids=ids[len(page):]
                if not rows and not ids:
                    raise Unavailable("currency")
            batch=Batch(rows,len(ids),total)
            self.cache[key]=(created,batch,token,ids,sellers)
            return batch,False
        except (OSError,http.client.HTTPException):
            raise Unavailable("offline") from None
        except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
            raise Unavailable("format") from None
        finally:
            self.lock.release()


market=PublicTrade()


def message(error,t):
    if error.reason=="limit":
        seconds=error.delay
        if seconds>=3600:
            minutes=math.ceil(seconds/60)
            duration=f"{minutes//60}"+t(" ч "," h ")+f"{minutes%60}"+t(" мин"," min")
        elif seconds>=60:
            duration=f"{math.ceil(seconds/60)}"+t(" мин"," min")
        else:
            duration=str(seconds)+t(" с"," s")
        return t("Лимит рынка · повторите через ","Trade limit · retry in ")+duration
    return {
        "expired":t("Поиск устарел. Нажмите «Найти цены».","Search expired. Search again."),
        "busy":t("Другой поиск ещё выполняется","Another search is running"),
        "access":t("Сайт ограничил гостевой доступ","Guest access restricted by the site"),
        "currency":t("Нет доступных цен в выбранных валютах","No supported prices available"),
        "filters":t("Проверьте лигу, базу и фильтры","Check league, base and filters"),
        "format":t("Не удалось прочитать ответ рынка","Unexpected market response"),
    }.get(error.reason,t("Рынок временно недоступен","Market temporarily unavailable"))

