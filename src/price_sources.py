"""PoE2 price snapshots from poe.ninja."""
from __future__ import annotations

import http.client
import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
import storage
from dataclasses import asdict

USER_AGENT = "OrbPriceVision/1.2 (independent PoE2 price overlay)"


retry_until=0.0


def pause(headers):
    global retry_until
    try:
        delay=max(60,float(headers.get("Retry-After","60")))
    except ValueError:
        from email.utils import parsedate_to_datetime
        try:
            delay=max(60,parsedate_to_datetime(headers["Retry-After"]).timestamp()-time.time())
        except (ValueError,TypeError,OverflowError):
            delay=120
    retry_until=max(retry_until,time.time()+delay)
    return delay


@cache
def tls_context():
    """Normal certificate checks, minus expired CAs from the Windows store.

    An expired copy of a root (ISRG Root X2, 2025) can shadow the valid
    one the server sends, so OpenSSL rejects a good certificate."""
    context=ssl.create_default_context()
    valid=[der for der,info in zip(context.get_ca_certs(True),context.get_ca_certs())
           if ssl.cert_time_to_seconds(info["notAfter"])>time.time()]
    return ssl.create_default_context(cadata=b"".join(valid)) if valid else context


class RateLimited(Exception):
    def __init__(self, retry_after: float):
        self.retry_after = retry_after
        super().__init__(f"Rate limited, retry in {retry_after:.0f}s")


class TradeUnavailable(Exception):
    pass


def _http_json(url: str, 
               timeout: float = 30,
               etag: str = "") -> tuple[dict | None, dict]:
    """GET (or POST if body) JSON. Returns (data, response headers);
    data is None on HTTP 304 (ETag unchanged — poe.ninja responses
    are HTTP-cached ~5 min, ETag-based; docs at poe.ninja/docs/api)."""
    if time.time()<retry_until:
        raise RateLimited(retry_until-time.time())
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if etag:
        headers["If-None-Match"] = etag
    data = None
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=tls_context()) as resp:
            return json.loads(resp.read().decode("utf-8")), dict(resp.headers)
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None, dict(e.headers)
        if e.code == 429:
            retry = pause(e.headers)
            raise RateLimited(retry) from e
        raise TradeUnavailable(f"HTTP {e.code} from {urllib.parse.urlparse(url).netloc}") from e
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError,
            http.client.HTTPException) as e:
        raise TradeUnavailable(str(e)) from e


# --------------------------------------------------------------------------
# poe.ninja aggregated prices
# --------------------------------------------------------------------------

# Exchange categories verified to return lines for the current league.
EXCHANGE_CATEGORIES = [
    "Currency", "Fragments", "Runes", "Essences", "Expedition", "Ritual",
    "UncutGems", "SoulCores", "Idols", "Breach", "Delirium", "Abyss",
    # Verisium/alloys/crests/starlit ore (Expedition tab contents;
    # verified live 2026-12-19: 24 priced items with icons). The
    # Expedition category itself only prices flux + logbooks.
    "Verisium",
    # Conquerors of Wraeclast league resources (verified live
    # 2026-12-20: 17 priced items with icons — Sanguar
    # Resin/Thread/Oil, Crimson/Scarlet/Vermilion tiers,
    # Bloodvials, Raw Bloodstone). Pierre's inventory stacks
    # were unlabeled and Ctrl+E showed no price without it.
    "Forgemarks",
]
LINEAGE = "LineageSupportGems"

# Names only, from the poe.ninja exchange catalogue. Allows a cold first
# lookup before any prices are cached. Values always come from this league.
_LINEAGE_NAMES=frozenset(name.casefold() for name in (
    "Ahn's Citadel",
    "Ailith's Chimes",
    "Amanamu's Tithe",
    "Arakaali's Lust",
    "Arbiter's Ignition",
    "Arbiter's Reach",
    "Arjun's Medal",
    "Atalui's Bloodletting",
    "Atziri's Allure",
    "Atziri's Communion",
    "Atziri's Impatience",
    "Bhatair's Vengeance",
    "Breachlord's Amalgam",
    "Breachlord's Rift",
    "Cirel's Cultivation",
    "Daresso's Passion",
    "Darktongue's Reproach",
    "Dialla's Desire",
    "Doedre's Undoing",
    "Dominus' Grasp",
    "Einhar's Beastrite",
    "Eonyr's Thunder",
    "Esh's Prowess",
    "Esh's Radiance",
    "Garukhan's Resolve",
    "Greatwolf's Bane",
    "Guatelitzi's Ablation",
    "Hayoxi's Fulmination",
    "Helbrym's Hide",
    'Her Declaration',
    "Hyrri's Draw",
    "Innocence's Ambition",
    "Ixchel's Torment",
    "Kalisa's Crescendo",
    "Kaom's Madness",
    "Khatal's Rejuvenation",
    "Kulemak's Dominion",
    "Kurgal's Leash",
    "Lundara's Gale",
    "Medved's Felling",
    "Meginord's Pride",
    "Morgana's Tempest",
    "Mórrigan's Insight",
    "Ngamahu's Fire",
    "Oisín's Oath",
    "Olroth's Conviction",
    "Olroth's Hubris",
    "Paquate's Pact",
    'Prototype Seventeen',
    "Rakiata's Flow",
    "Ratha's Assault",
    "Rigwald's Ferocity",
    "Romira's Requital",
    "Seraph's Heart",
    "Sevira's Devotion",
    "Sevira's Malice",
    "Silas' Hunger",
    "Sin's Lament",
    "Sione's Temper",
    "Solerai's Spite",
    "Styrn's Ferocity",
    "Styrn's Mountain",
    "Tacati's Ire",
    "Tangmazu's Thurible",
    "Tasalio's Rhythm",
    "Tawhoa's Tending",
    "Tecrod's Revenge",
    "Trickster's Shard",
    "Tul's Avalanche",
    "Tul's Stillness",
    "Uhtred's Augury",
    "Uhtred's Constellation",
    "Uhtred's Exodus",
    "Uhtred's Omen",
    "Uhtred's Rite",
    "Uruk's Smelting",
    "Uul-Netol's Embrace",
    "Varashta's Blessing",
    "Vilenta's Propulsion",
    "Viridi's Lead",
    "Vorana's Siege",
    "Vruun's Aftermath",
    "Vruun's Inevitability",
    "Xibaqua's Rending",
    "Xoph's Pyre",
    "Zarokh's Refrain",
    "Zarokh's Revolt",
    "Zerphi's Infamy",
))


def exchange_gem(item,prices=None):
    if item.rarity!="Gem" or item.unidentified:return False
    name=item.base_type.strip().replace("’","'").casefold()
    hit=prices.by_name.get(name) if prices else None
    return (hit[1]==LINEAGE if hit else name in _LINEAGE_NAMES)

# Stash-style overviews also include non-unique items such as tablets.
UNIQUE_CATEGORIES = [
    LINEAGE,
    "UniqueWeapons", "UniqueArmours", "UniqueAccessories",
    "UniqueFlasks", "UniqueJewels", "UniqueCharms",
    "UniqueSanctumRelics",
    # Tablets are priced in the stash overviews (verified live
    # 2026-12-19): UniqueTablets = 9 unique tablets by name;
    # PrecursorTablets = regular tablet bases by type (variants
    # collapsed to cheapest by the unique-price logic below).
    "UniqueTablets", "PrecursorTablets",
]


_lineage_source = {}
_lineage_retry = {}


def lineage_overview(league, fetch):
    """Adapt both overview shapes to named, individually priced gems."""
    import lexicon
    if time.monotonic() < _lineage_retry.get(league, 0):
        return {"lines": []}
    sources = [(kind, category) for category in (LINEAGE, "LineageGems", "LineageSupports")
               for kind in ("stash", "exchange")]
    preferred = _lineage_source.get(league)
    if preferred:
        sources.remove(preferred)
        sources.insert(0, preferred)
    for source in sources:
        try:
            data = fetch(*source)
        except TradeUnavailable as exc:
            # Only try a different category on a missing/unsupported type.
            if not isinstance(exc.__cause__, urllib.error.HTTPError) or exc.__cause__.code not in (400, 404):
                raise
            continue
        items = {i["id"]: i for i in (data.get("items") or []) if isinstance(i, dict) and i.get("id")}
        rows = []
        icons = {}
        for line in data.get("lines", []):
            info = items.get(line.get("id"), {})
            name = info.get("name") or line.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            name = lexicon.canonical(name.strip().replace("’", "'"), "GEM")
            icon = info.get("image") or line.get("icon") or line.get("image")
            if isinstance(icon, str) and icon:
                icons.setdefault(icon, set()).add(name)
            else:
                icon = None
            value = line.get("primaryValue", line.get("divineValue"))
            if type(value) not in (float, int) or not 0 < value < 1e20:
                continue
            rows.append(dict(line, name=name, icon=icon, primaryValue=value))
        if rows:
            # A shared icon cannot identify one specific gem. Keep text pricing.
            for row in rows:
                if row["icon"] and len(icons[row["icon"]]) > 1:
                    row["icon"] = None
            _lineage_retry.pop(league, None)
            _lineage_source[league] = source
            return {"lines": rows}
    # Avoid probing unsupported categories on every background refresh.
    _lineage_retry[league] = time.monotonic() + 3600
    return {"lines": []}


def category_overview(league, fetch, kind, category):
    if category == LINEAGE:
        return lineage_overview(league, fetch)
    return fetch(kind, category)


@dataclass
class NinjaPrices:
    league: str
    rates: dict = field(default_factory=dict)      # currency -> units per Divine
    by_name: dict = field(default_factory=dict)    # lower name -> (divine value, category)
    categories: dict = field(default_factory=dict) # category -> [(name, divine value)]
    fetched_at: float = 0.0
    trends: dict = field(default_factory=dict)

    def trend(self,name,line):
        import math
        spark=line.get("sparkLine") or line.get("sparkline")
        if not isinstance(spark,dict) or not isinstance(spark.get("data"),list):
            return
        points=[float(v) if type(v) in (float,int) and math.isfinite(v) else None for v in spark["data"][-7:]]
        if sum(v is not None for v in points)>1:
            self.trends[name.lower()]=points
    changes: dict = field(default_factory=dict)    # lower name -> price change in 7 days, %

    def lookup(self, name: str) -> float | None:
        hit = self.by_name.get(name.strip().lower())
        return hit[0] if hit else None

    def to_exalted(self, divine: float) -> float:
        return divine * self.rates.get("exalted", 0) if self.rates.get("exalted") else 0.0


# poe.ninja PoE2 economy data refreshes roughly hourly upstream and
# responses are HTTP-cached ~5 minutes (ETag) — polling faster than
# 5 min only re-downloads identical data (poe.ninja/docs/api).
# TTL is therefore capped at 300s; ETag revalidation makes a
# refresh that finds no change nearly free (304, no body).
MAX_TTL_SECONDS = 300
MIN_MANUAL_REFRESH_SECONDS = 30
# Background ETag revalidation cadence. poe.ninja responses are
# CDN-cached (observed Cache-Control max-age=600, Age header,
# ETag; docs: ~5 min HTTP cache, PoE2 data ~hourly upstream),
# so conditional requests are cheap 304s until the cache rolls
# — revalidating every 2 min catches the hourly update within
# ~2 min without hammering origin. A 429 sets a backoff from
# Retry-After and pauses all refresh until it expires.
BACKGROUND_REVALIDATE_SECONDS = 120


def price_age_text(fetched_at: float, now: float | None = None) -> str:
    """'just now' / '3 min old' / '1.2 h old' for panel footers."""
    if not fetched_at:
        return "not fetched yet"
    age = max(0.0, (now or time.time()) - fetched_at)
    if age < 45:
        return "just now"
    if age < 120:
        return f"{age:.0f}s old"
    if age < 3600:
        return f"{age / 60:.0f} min old"
    return f"{age / 3600:.1f} h old"


def week_change(line: dict) -> float:
    trend = line.get("sparkline") or line.get("sparkLine") or {}
    change = trend.get("totalChange")
    return float(change) if isinstance(change, (int, float)) else 0.0


class NinjaClient:
    def __init__(self, league: str, ttl_seconds: int = 300):
        self.league = league
        # Cap: an old config's 900 becomes 300 (see above); a
        # smaller explicit value is honored.
        self.ttl = max(30, min(int(ttl_seconds), MAX_TTL_SECONDS))
        self._cache: NinjaPrices | None = None
        self.previous=None
        self._lock = threading.Lock()
        self._refreshing = False
        self._etags: dict = {}       # (kind, cat) -> ETag
        self._raw: dict = {}         # (kind, cat) -> last JSON body
        self._last_manual_refresh = 0.0
        self._last_checked_at = 0.0  # last ETag revalidation
        self._backoff_until = 0.0    # 429 Retry-After horizon
        self._bg_started = False
        self.enabled = True
        self.stop = threading.Event()
        self.snapshot = storage.HOME / ("market-" + storage.key(league) + ".json")
        self.status = "offline"
        saved = storage.read(self.snapshot, {})
        if saved.get("league") == league:
            try:
                price = NinjaPrices(**saved)
                if isinstance(price.by_name, dict) and isinstance(price.categories, dict) and isinstance(price.fetched_at, (int,float)):
                    self._cache = price
            except TypeError as exc:
                print(exc)

    @property
    def fetched_at(self) -> float:
        return self._cache.fetched_at if self._cache else 0.0

    @property
    def last_checked_at(self) -> float:
        return self._last_checked_at

    def start_background_refresh(self) -> None:
        """Daemon thread: ETag-revalidate every
        BACKGROUND_REVALIDATE_SECONDS once prices exist, so the
        hourly poe.ninja update lands within ~2 min even if
        Pierre doesn't scan/press Ctrl+Shift+R. Scans still
        serve stale-while-revalidate; 429 backoff pauses it."""
        with self._lock:
            if self._bg_started:
                return
            self._bg_started = True
        def run():
            while not self.stop.wait(30):
                try:
                    if not self.enabled or not self._cache:
                        continue
                    now = time.time()
                    if now < self._backoff_until:
                        continue
                    due = max(self._last_checked_at,
                              self._cache.fetched_at) + \
                        BACKGROUND_REVALIDATE_SECONDS
                    if now >= due:
                        self._refresh_in_background()
                except Exception:  # noqa: BLE001 - keep thread alive
                    pass
        threading.Thread(target=run, daemon=True).start()

    def age_text(self) -> str:
        return price_age_text(self.fetched_at)

    def refresh(self, *, reconnect=False) -> tuple[NinjaPrices, bool]:
        """Manual refresh (hotkey). Returns (prices, did_fetch).
        Guarded to once per MIN_MANUAL_REFRESH_SECONDS so mashing
        the key can't hammer poe.ninja; ETags make the fetch cheap
        when nothing changed upstream."""
        now = time.time()
        if now - self._last_manual_refresh < \
                MIN_MANUAL_REFRESH_SECONDS:
            if not self._cache:
                raise TradeUnavailable("Retry after 30 s")
            return self._cache, False
        self._last_manual_refresh = now
        if reconnect:
            with self._lock:
                if not self.enabled or self.stop.is_set() or now<max(self._backoff_until,retry_until):
                    raise TradeUnavailable("Paused")
                self._etags.clear()
                return self._prices_locked(), True
        return self.prices(force=True), True

    def _overview(self, kind: str, category: str) -> dict:
        q = urllib.parse.urlencode({"league": self.league, "type": category})
        if kind == "stash":
            url = f"https://poe.ninja/poe2/api/economy/stash/current/item/overview?{q}"
        else:
            url = f"https://poe.ninja/poe2/api/economy/exchange/current/overview?{q}"
        # 10s cap: 17 categories are fetched in parallel, so a hung
        # connection must not stall a scan for the old 30s-per-request.
        # ETag revalidation: unchanged categories answer 304 with no
        # body and we reuse the last JSON.
        key = (kind, category)
        if self.stop.is_set() or time.time()<self._backoff_until:
            raise TradeUnavailable("Paused")
        data, headers = _http_json(url, timeout=10,
                                   etag=self._etags.get(key, ""))
        if data is None:  # 304 Not Modified
            return self._raw[key]
        import math
        if not isinstance(data,dict) or not isinstance(data.get("lines"),list):
            raise TradeUnavailable("Invalid category")
        for line in data["lines"]:
            value=line.get("primaryValue")
            if value is not None and (not math.isfinite(float(value)) or float(value)<0):
                raise TradeUnavailable("Invalid value")
        etag = headers.get("ETag") or headers.get("etag")
        if etag:
            self._etags[key] = etag
        self._raw[key] = data
        return data

    def _fetch_all(self) -> dict:
        """All category overviews in parallel: {(kind, cat): data}.

        Sequential fetching was 17 round-trips back to back — easily
        5-30s on a slow connection, and it blocked the first scan.
        Results are still processed in category order by prices().
        """
        from concurrent.futures import ThreadPoolExecutor
        jobs = ([("exchange", c) for c in EXCHANGE_CATEGORIES]
                + [("stash", c) for c in UNIQUE_CATEGORIES])
        out: dict = {}
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = {pool.submit(category_overview, self.league, self._overview, kind, cat): (kind, cat)
                       for kind, cat in jobs}
            for fut, key in futures.items():
                try:
                    data = fut.result(timeout=20)
                    if (key[1] == LINEAGE and not data["lines"] and self._cache
                            and LINEAGE in self._cache.categories):
                        continue  # preserve previously priced gems on partial refresh
                    out[key] = data
                except RateLimited as e:
                    # Respect Retry-After: pause every refresh
                    # (background, TTL, manual) until it expires;
                    # stale cache keeps serving meanwhile.
                    self._backoff_until = max(
                        self._backoff_until,
                        time.time() + max(60.0, e.retry_after))
                    print(f"[prices] poe.ninja 429, backing off "
                          f"{e.retry_after:.0f}s")
                    continue
                except Exception:  # noqa: BLE001 - skip failed category
                    continue
        return out

    def startup_prices(self):
        """Check even a fresh disk snapshot once, without blocking cached scans."""
        if self.enabled and not self.stop.is_set() and self._cache:
            self._refresh_in_background()
            return self._cache
        return self.prices()

    def prices(self, force: bool = False) -> NinjaPrices:
        if not force and self._cache:
            if time.time() < self._backoff_until:
                return self._cache
            if not self.enabled or time.time() - max(self._last_checked_at,self._cache.fetched_at) < self.ttl:
                return self._cache
            # Stale-while-revalidate: once prices exist, a scan never
            # waits on the network just because the TTL expired.
            # Serve the stale copy now; one background thread
            # refreshes for the next scan.
            self._refresh_in_background()
            return self._cache
        with self._lock:
            # Another thread may have refreshed while we waited.
            if (not force and self._cache
                    and time.time() - self._cache.fetched_at < self.ttl):
                return self._cache
            if time.time() < self._backoff_until:
                if not self._cache:
                    raise TradeUnavailable("Retry later")
                return self._cache
            return self._prices_locked()

    def _refresh_in_background(self):
        if self._refreshing:
            return
        with self._lock:
            if self._refreshing:
                return
            self._refreshing = True
        def run():
            try:
                with self._lock:
                    self._prices_locked()
            except Exception:  # noqa: BLE001 - stale cache still serves
                pass
            finally:
                with self._lock:
                    self._refreshing = False
        threading.Thread(target=run, daemon=True).start()

    def _prices_locked(self) -> NinjaPrices:
        self.status = "offline"
        if not self.enabled or self.stop.is_set():
            if self._cache:
                return self._cache
            raise TradeUnavailable("Offline · Нет локальных цен")
        before = {k: id(v) for k, v in self._raw.items()}
        fetched = self._fetch_all()
        self._last_checked_at = time.time()
        # All-304 revalidation: data didn't change, keep the
        # original fetched_at so price age stays honest (the
        # hourly upstream age, not "just now" every 2 min).
        unchanged = bool(before) and len(before) == len(self._raw) and all(
            id(self._raw.get(k)) == v for k, v in before.items())
        if fetched:
            self.status = "online" if len(fetched) == len(EXCHANGE_CATEGORIES)+len(UNIQUE_CATEGORIES) else "partial"
        if unchanged and self._cache and len(fetched) >= len(before):
            return self._cache
        fetched_at = (self._cache.fetched_at
                      if unchanged and self._cache else time.time())
        out = NinjaPrices(league=self.league, fetched_at=fetched_at)
        for cat in EXCHANGE_CATEGORIES:
            data = fetched.get(("exchange", cat))
            if data is None:
                continue
            core = data.get("core", {})
            if core.get("rates"):
                out.rates = {k: float(v) for k, v in core["rates"].items()}
            # Full item list is top-level "items" (id -> display
            # name, e.g. "alch" -> "Orb of Alchemy", "vaal" ->
            # "Vaal Orb"); core.items only has divine/exalted/chaos.
            # Ignoring it left all basic currency "no poe.ninja
            # price" despite priced lines (2026-12-19).
            names = {i["id"]: i["name"]
                     for i in data.get("items", []) + core.get("items", [])}
            # Most exchange lines only have a slug id ("omen-of-light");
            # title-casing it recovers the display name reliably enough.
            def slug_name(slug: str) -> str:
                # Uncut gems: slug "uncut-skill-gem-18" must become the
                # display/icon name "Uncut Skill Gem (Level 18)" or the
                # stash scan's price lookup by icon name misses.
                m = re.fullmatch(r"uncut-(skill|spirit|support)-gem-(\d+)",
                                 slug)
                if m:
                    return (f"Uncut {m.group(1).capitalize()} Gem "
                            f"(Level {m.group(2)})")
                small = {"of", "the", "to", "and"}
                # Possessives lose their apostrophe in slugs
                # ("medveds-crest..." -> "Medved's Crest...", matching
                # the icon/display name or price lookup misses).
                possessive = {"jewellers": "Jeweller's",
                              "medveds": "Medved's", "olroths": "Olroth's",
                              "uhtreds": "Uhtred's", "voranas": "Vorana's",
                              "runefathers": "Runefather's",
                              "runebinders": "Runebinder's"}
                return " ".join(possessive.get(w, w if w in small
                                               else w.capitalize())
                                for w in slug.split("-"))
            rows = []
            for line in data.get("lines", []):
                name = names.get(line.get("id")) or slug_name(line.get("id", ""))
                value = line.get("primaryValue")
                if name and value is not None:
                    rows.append((name, float(value)))
                    if name.lower() not in out.by_name:
                        out.trend(name,line)
                    out.by_name.setdefault(name.lower(), (float(value), cat))
                    out.changes.setdefault(name.lower(), week_change(line))
            if rows:
                out.categories[cat] = sorted(rows, key=lambda r: -r[1])
        for cat in UNIQUE_CATEGORIES:
            data = fetched.get(("stash", cat))
            if data is None:
                continue
            rows = []
            for line in data.get("lines", []):
                name, value = line.get("name"), line.get("primaryValue")
                if name and value is not None:
                    rows.append((name, float(value)))
                    # Keep the cheapest variant as the headline price.
                    prev = out.by_name.get(name.lower())
                    if prev is None or float(value) < prev[0]:
                        out.by_name[name.lower()] = (float(value), cat)
                        out.trends.pop(name.lower(),None)
                        out.trend(name,line)
                        out.changes[name.lower()] = week_change(line)
            if rows:
                out.categories[cat] = sorted(rows, key=lambda r: -r[1])
        if not out.by_name:
            self.status="offline"
            self._backoff_until=max(self._backoff_until,time.time()+30)
            if self._cache is not None:
                return self._cache  # stale prices beat no prices
            raise TradeUnavailable("poe.ninja returned no price data")
        if self._cache and self.status == "partial":
            for cat, rows in self._cache.categories.items():
                if cat not in out.categories:
                    out.categories[cat] = rows
                    out.fetched_at = min(out.fetched_at, self._cache.fetched_at)
                    for name, value in rows:
                        out.by_name.setdefault(name.lower(), (value, cat))
                        if name.lower() in self._cache.trends:
                            out.trends.setdefault(name.lower(),self._cache.trends[name.lower()])
            out.rates = out.rates or self._cache.rates
            out.changes = {**self._cache.changes, **out.changes}
        self.previous=self._cache
        self._cache = out
        try:
            storage.write(self.snapshot, asdict(out))
        except OSError as exc:
            print(exc)
        return out


# --------------------------------------------------------------------------
def format_price(divine: float | None, rates: dict) -> str:
    """Human price, Pierre's rule (base currency = Divine Orb):
    >= 1 div -> divines; else >= 1 chaos worth -> chaos; else exalted.
    rates = units per Divine ({"exalted": ~305, "chaos": ~21}).
    Precision: div 2 decimals, chaos/ex whole >= 10, 1 decimal < 10.
    Used everywhere: labels, stash/screen summaries, price check,
    category panels, loot session, totals."""
    if divine is None:
        return "?"
    if divine < 1 and not rates.get("exalted"):
        return f"{divine:.5g} div"
    if divine >= 1:
        if divine >= 100:
            return f"{divine:.0f} div"
        text = f"{divine:.2f}".rstrip("0").rstrip(".")
        return f"{text} div"
    chaos = divine * rates.get("chaos", 0)
    if chaos >= 1:
        return f"{chaos:.0f} chaos" if chaos >= 10 else f"{chaos:.1f} chaos"
    ex = divine * rates.get("exalted", 0)
    if ex >= 10:
        return f"{ex:.0f} ex"
    if ex >= 0.95:
        return f"{ex:.1f} ex"
    if ex >= 0.01:
        return f"{ex:.2f} ex"
    return "<0.01 ex"


def format_total_price(divine: float | None, rates: dict) -> str:
    """Total-worth format: like format_price, but sub-divine totals
    also show the exalted equivalent.

    Screenshot 2026-12-20 (Expedition tab): pills 6.1+7.6+9.7+3.0 ex
    and 1.9+7.8 chaos summed to "Stash: 12 chaos" — arithmetically
    right (1 chaos ~= 13 ex at ~334 ex / 25.3 chaos per div, so the
    26.4 ex of pills is only ~2 chaos), but it read as wrong next to
    ex-denominated pills bigger than the total. Showing both
    ("12 chaos \u00b7 154 ex") makes the conversion checkable at a
    glance. >= 1 div stays div-only; < 1 chaos stays ex-only."""
    text = format_price(divine, rates)
    if divine is None or divine >= 1:
        return text
    chaos = divine * rates.get("chaos", 0)
    ex = divine * rates.get("exalted", 0)
    if chaos >= 1 and ex >= 10:
        return f"{text} \u00b7 {ex:.0f} ex"
    return text
