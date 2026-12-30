from dataclasses import replace
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import affix_prices
import guest_trade
import rare_advisor
import trade_search as trade
from item_parser import parse_item


def bow(physical, elemental):
    props = ["Attacks per Second: 1.50"]
    if physical:
        props.append(f"Physical Damage: {physical}-{physical}")
    if elemental:
        props.append(f"Elemental Damage: {elemental}-{elemental}")
    return guest_trade.Quote("10 chaos", 1, "Storm", "Test Bow", 80, (), (), tuple(props))


def target(q):
    return parse_item("Item Class: Bows\nRarity: Rare\nStorm\nTest Bow\n--------\n"
                      + "\n".join(q.properties) + "\n--------\nItem Level: 80")


def test_same_dps_different_damage():
    physical = bow(150, 0)
    item = target(physical)
    other = bow(0, 150)
    assert not rare_advisor.matches(item, [other])
    assert not rare_advisor.matches(target(other), [physical])
    assert [m.key for m in rare_advisor.drivers(item)] == ["prop.dps", "prop.aps"]


def test_mixed_damage_and_boundary():
    item = target(bow(80, 20))
    exact, close, far = bow(80, 20), bow(60, 40), bow(20, 80)
    rows = rare_advisor.matches(item, [far, close, exact])
    assert [r[2] for r in rows] == [exact, close]
    assert rows[0][:2] == (1, 2)
    assert rows[1][0] == pytest.approx((6 * .8 + 1) / 7)


def test_offline_damage_matches_online(monkeypatch):
    item = target(bow(150, 0))
    quotes = [replace(bow(0, 150), listing_seller=i) for i in range(1, 5)]
    pages = affix_prices.samples("League", item, quotes)
    assert pages
    monkeypatch.setattr(affix_prices, "history", lambda *_: pages)
    assert affix_prices.estimate("League", item) is None
    pages[:] = affix_prices.samples("League", item, [replace(bow(150, 0), listing_seller=i)
                                                   for i in range(1, 5)])
    assert affix_prices.estimate("League", item)[0].middle == 10


def test_rare_summary_and_flags_use_same_sample():
    q = bow(150, 0)
    quotes = [replace(q, listing_seller=i, price=f"{p} chaos")
              for i, p in enumerate([1, 10, 11, 12, 13, 1000], 1)]
    quotes.extend([replace(q, listing_seller=2, price="12 chaos"),
                   replace(q, listing_seller=None, price="3 chaos")])
    rows = rare_advisor.matches(target(q), quotes)
    assert len(rows) == len(quotes)
    band, unit = rare_advisor.guidance(rows, {})
    assert (unit, band.used, band.excluded) == ("chaos", 4, 2)
    assert (band.minimum, band.middle, band.average) == (10, 11.5, 11.5)
    assert [rare_advisor.price_side(row, band, unit, {}) for row in quotes] == [
        -1, 0, 0, 0, 0, 1, 0, 0]
    raw = trade.market_range([(r, r.price) for r in quotes[:-1]], {"chaos": 1}, {})
    assert (raw.minimum, raw.average) == (1, 174.5)


def test_prices_normalized_before_seller_deduplication():
    q = bow(150, 0)
    quotes = [replace(q, listing_seller=i, price=p) for i, p in
              [(1, "1 div"), (1, "10 chaos"), (2, "12 chaos"), (3, "14 chaos"),
               (4, "16 chaos"), (5, "80 div")]]
    rows = rare_advisor.matches(target(q), quotes)
    rates = {"chaos": 20}
    band, unit = rare_advisor.guidance(rows, rates)
    assert unit == "div" and band.used == 4 and band.excluded == 1
    assert band.average == pytest.approx(.65)
    assert rare_advisor.price_side(quotes[1], band, unit, rates) == 0
    assert rare_advisor.price_side(quotes[-1], band, unit, rates) == 1
    for rate in [None, 0, -1, float("inf"), "20", True]:
        assert rare_advisor.guidance(rows, {"chaos": rate}) is None


def test_converted_boundary_survives_native_round_trip():
    quotes = [replace(bow(150, 0), listing_seller=i, price="21 chaos") for i in range(1, 5)]
    quotes.append(replace(quotes[0], price="100 div"))
    rates = {"chaos": 23}
    band, unit = rare_advisor.guidance(rare_advisor.matches(target(quotes[0]), quotes), rates)
    assert band.average == pytest.approx(21 / 23)
    assert rare_advisor.price_side(quotes[0], band, unit, rates) == 0


def test_listing_metadata_excludes_unidentified_and_wrong_rarity():
    item = target(bow(150, 0))
    def listing(**fields):
        return {"listing": {"price": {"amount": 10, "currency": "chaos"}},
                "item": {"baseType": "Test Bow", "name": "Storm", **fields,
                         "properties": [{"name": "Physical Damage", "values": [["150-150"]]},
                                        {"name": "Attacks per Second", "values": [["1.50"]]}]}}
    quotes = guest_trade.parse_rows([listing(rarity="Magic"), listing(identified=False),
                                     listing(rarity="rare"), listing()])
    assert len(quotes) == 4
    assert [row[2] for row in rare_advisor.matches(item, quotes)] == list(quotes[2:])


@pytest.mark.parametrize("ru", [True, False])
def test_analysis_panel_marks_prices_without_removing_listings(monkeypatch, ru):
    from unittest.mock import Mock
    import trade_hud
    monkeypatch.setattr(trade_hud.tk, "Frame", Mock(), raising=False)
    hud = Mock(width=510, ru=ru, prices=None, mods=[])
    hud.t = lambda russian, english: russian if ru else english
    hud.item = target(bow(150, 0))
    hud.batch = [replace(bow(150, 0), listing_seller=i, price=f"{p} chaos")
                 for i, p in enumerate([1, 1000, 10, 11, 12, 13], 1)]
    trade_hud.TradeHUD.rare_analysis(hud)
    titles = [call.args[1] for call in hud.line.call_args_list]
    assert len(titles) == 4
    assert titles[0].startswith("↓") and titles[1].startswith("↑")
    assert titles[2].startswith("100%")
    assert hud.valuation.call_args.args[0].used == 4
    assert any("10–13" in call.args[1] for call in hud.label.call_args_list)
