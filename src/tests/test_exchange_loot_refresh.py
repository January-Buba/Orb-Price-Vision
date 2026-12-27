"""Exchange helper, per-map loot, price refresh/age (pure logic)."""
import sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
for _m in ("keyboard", "tkinter"):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay
from price_sources import (BACKGROUND_REVALIDATE_SECONDS,
                           EXCHANGE_CATEGORIES, NinjaClient,
                           NinjaPrices, RateLimited, price_age_text)

def fake_ninja():
    n = NinjaPrices(league="L", rates={"chaos": 22.0, "exalted": 310.0},
                    fetched_at=time.time() - 180)
    n.categories = {
        "Currency": [("Divine Orb", 1.0), ("Chaos Orb", 1/22),
                     ("Exalted Orb", 1/310), ("Vaal Orb", 0.014)],
        "Ritual": [("Omen of Light", 2.5), ("Omen of Chance", 0.07)],
        "UniqueJewels": [("Voices", 270.0)],
    }
    return n

def test_exchange_lines():
    text = "\n".join(overlay.exchange_lines(fake_ninja()))
    assert "1 div = 22.0 chaos = 310 ex" in text
    assert "What 1 div buys" in text and "Chaos Orb" in text
    assert "Omen of Light" in text and "Voices" not in text  # uniques excluded
    assert "Best to sell for chaos" in text
    assert "3 min old" in text

def test_loot_per_map():
    with tempfile.TemporaryDirectory() as d:
        loot = overlay.LootTracker(path=Path(d) / "loot.json")
        t0 = loot.session_start
        loot.add("A", 1.0); loot.add("B", 0.5)
        closed = loot.new_map(now=t0 + 600)
        assert closed["items"] == 2 and closed["divine"] == 1.5
        loot.add("C", 2.0)
        st = loot.stats(now=t0 + 1200)
        assert st["maps_completed"] == 1 and st["current_map"] == 2
        assert abs(st["div_per_hour"] - 10.5) < 0.01
        assert st["best_drop"]["name"] == "C"
        assert loot.map_total_divine == 2.0
        text = "\n".join(overlay.loot_lines(
            loot, {"chaos": 22, "exalted": 310}, now=t0 + 1200))
        assert "Map #2" in text and "div/h" in text and "Best drop: C" in text
        # persistence round-trip
        loot2 = overlay.LootTracker(path=Path(d) / "loot.json")
        assert loot2.current_map == 2 and len(loot2.maps) == 1
        loot2.reset(); assert loot2.entries == [] and loot2.current_map == 1

def test_ttl_cap_and_age():
    assert NinjaClient("L", 900).ttl == 300   # legacy config capped
    assert NinjaClient("L", 120).ttl == 120   # smaller honored
    assert price_age_text(0) == "not fetched yet"
    assert price_age_text(time.time() - 10) == "just now"
    assert price_age_text(time.time() - 600) == "10 min old"

def test_manual_refresh_guard():
    c = NinjaClient("L", 300)
    c._cache = fake_ninja()
    c._last_manual_refresh = time.time()
    prices, did = c.refresh()
    assert did is False and prices is c._cache  # no network hammering

def test_forgemarks_league_resources_priced():
    # Conquerors resources live in poe.ninja's Forgemarks exchange
    # category; slug ids keep pre-rename names (crimson-leather)
    # while items[] carries the display name (Sanguar Thread).
    assert "Forgemarks" in EXCHANGE_CATEGORIES
    c = NinjaClient("Conquerors of Wraeclast", 300)
    c._fetch_all = lambda: {("exchange", "Forgemarks"): {
        "core": {"rates": {"exalted": 331.2, "chaos": 24.96}, "items": []},
        "items": [{"id": "crimson-leather", "name": "Sanguar Thread"},
                  {"id": "crimson-copper", "name": "Sanguar Resin"}],
        "lines": [{"id": "crimson-leather", "primaryValue": 0.003223},
                  {"id": "crimson-copper", "primaryValue": 0.01519}]}}
    prices = c.prices(force=True)
    assert prices.lookup("Sanguar Thread") == 0.003223
    assert prices.by_name["sanguar resin"][1] == "Forgemarks"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)



def test_background_revalidate_and_backoff():
    """Prices refresh as often as safely possible: background
    ETag revalidation every 2 min, manual guard 30s, 429
    Retry-After backoff, honest data age on all-304."""
    assert BACKGROUND_REVALIDATE_SECONDS == 120
    assert price_age_text(time.time() - 90) == "90s old"
    c = NinjaClient("L", 120)
    assert c.ttl == 120
    c._cache = fake_ninja()
    # 429 during fetch -> backoff set, stale cache served.
    def boom(kind, cat):
        raise RateLimited(240)
    c._overview = boom
    out = c._fetch_all()
    assert out == {}
    assert c._backoff_until > time.time() + 200
    assert c.prices() is c._cache  # no hammering during backoff
    # All-304 revalidation keeps original fetched_at (data age),
    # updates last_checked_at.
    c2 = NinjaClient("L", 120)
    old = fake_ninja()
    old.fetched_at = time.time() - 1800
    c2._cache = old
    raw = {("exchange", "Currency"): {"core": {"rates": {
        "exalted": 300, "chaos": 20}, "items": []}, "items": [],
        "lines": [{"id": "divine", "primaryValue": 1.0}]}}
    c2._raw = dict(raw)
    c2._fetch_all = lambda: dict(raw)
    # _prices_locked compares _raw identity: unchanged -> age kept.
    c2._raw = raw
    out2 = c2._prices_locked()
    assert out2.fetched_at == old.fetched_at, out2.fetched_at
    assert c2.last_checked_at > time.time() - 5


def test_startup_checks_fresh_snapshot_only_when_enabled(monkeypatch):
    client=NinjaClient("Check startup")
    cached=client._cache=fake_ninja()
    cached.fetched_at=time.time()
    calls=[]
    monkeypatch.setattr(client,"_refresh_in_background",lambda:calls.append(1))
    client.enabled=False
    assert client.startup_prices() is cached and not calls
    client.enabled=True
    assert client.startup_prices() is cached and calls==[1]
    client._cache=None
    monkeypatch.setattr(client,"_prices_locked",lambda:cached)
    assert client.startup_prices() is cached and calls==[1]
