"""Price history across repeated searches, legacy records and HUD navigation."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import market_history as history
import trade_hud


NOW = 50 * history.DAY


@pytest.fixture
def local_history(tmp_path, monkeypatch):
    monkeypatch.setattr(history.storage, "HOME", tmp_path)
    return tmp_path / "market-history.json"


def band(value, confidence=2, count=9):
    return SimpleNamespace(middle=value, minimum=value/2, average=value,
                           confidence=confidence, used=count)


@pytest.mark.parametrize("value,expected", [(15, 50), (8, -20), (10, 0), (10.001, .01)])
def test_comparison_is_per_query_league_and_currency(local_history, value, expected):
    key = history.series("League", {"type": "Gold Ring"})
    history.record(key, [("ex", band(100)), ("chaos", band(1))], NOW - 1800)
    history.record(key, [("chaos", band(10))], NOW - 1799)
    history.record(history.series("League", {"type": "Iron Ring"}), [("chaos", band(30))], NOW - 900)
    history.record(history.series("Other", {"type": "Gold Ring"}), [("chaos", band(40))], NOW - 900)
    history.record(key, [("chaos", band(value))], NOW)
    groups = history.timeline(key, now=NOW)
    previous, current = groups["chaos"]
    assert current.change(previous) == pytest.approx(expected)
    assert current.reliability(previous) == 2
    assert len(groups["ex"]) == 1
    assert history.latest(key, NOW) == [["chaos", NOW, value, 9, value/2, value]]
    assert "Gold Ring" not in local_history.read_text()


@pytest.mark.parametrize("confidence,partial,count,want", [
    (2, False, 9, 2), (1, False, 5, 1), (0, False, 10, 0),
    (2, True, 9, 0), (2, False, 3, 0),
])
def test_weaker_sample_limits_confidence(local_history, confidence, partial, count, want):
    history.record("a", [("div", band(5, confidence, count))], NOW-900, partial=partial)
    history.record("a", [("div", band(10))], NOW)
    first, last = history.timeline("a", now=NOW)["div"]
    assert first.reliability(last) == last.reliability(first) == want


def test_legacy_rows_order_dates_and_corruption(local_history):
    history.storage.write(local_history, [
        ["a", "ex", NOW-900, 8, 4, 5, 9],
        ["a", "ex", NOW-1800, 4, 5],
        ["a", "ex", NOW-30*history.DAY-1, 2, 5],
        ["a", "ex", NOW-100, 8, 4, 5, 9, 3, False],
        ["a", "ex", NOW-99, 8, 4, 5, 9, 1, 1],
        ["a", "ex", NOW-98, 0, 5],
        ["a", "ex", NOW+100, 99, 9],
    ])
    history.record("a", [("ex", band(6))], NOW)
    a, b, c = history.timeline("a", now=NOW)["ex"]
    assert b.change(a) == 100
    assert c.change(b) == -25
    assert c.reliability(b) is None
    assert not history.timeline("a", days=1, now=NOW+history.DAY+1)


@pytest.mark.parametrize("ru", [True, False])
def test_hud_hover_restores_latest_and_marks_gaps(local_history, monkeypatch, ru):
    for seconds, value in [(3600, 10), (900, 15), (0, 12)]:
        history.record("a", [("chaos", band(value))], NOW-seconds, partial=seconds==0)
    monkeypatch.setattr(history.time, "time", lambda: NOW)
    canvas = Mock()
    monkeypatch.setattr(trade_hud.tk, "Canvas", Mock(return_value=canvas), raising=False)
    hud = Mock(width=510, scale=1, history_key="a")
    hud.t = lambda russian, english: russian if ru else english
    labels = []
    def label(parent, text, *args, **kwargs):
        widget = Mock()
        labels.append(widget)
        return widget
    hud.label = label
    trade_hud.TradeHUD.history(hud, days=1)
    info, delta, quality = labels[-4:-1]
    assert "↓ 20.0%" in delta.config.call_args.kwargs["text"]
    assert ("часть рынка" if ru else "partial sample") in quality.config.call_args.kwargs["text"]
    assert sum(bool(call.kwargs.get("dash")) for call in canvas.create_line.call_args_list) == 1
    callbacks = dict(call.args for call in canvas.bind.call_args_list)
    callbacks["<Motion>"](SimpleNamespace(x=0))
    assert quality.config.call_args.kwargs["text"] == ""
    assert "%" not in delta.config.call_args.kwargs["text"]
    callbacks["<Motion>"](SimpleNamespace(x=494-418/96))
    assert "↑ 50.0%" in delta.config.call_args.kwargs["text"]
    callbacks["<Leave>"](None)
    assert "12 " in info.config.call_args.kwargs["text"]
    assert "↓ 20.0%" in delta.config.call_args.kwargs["text"]


@pytest.mark.parametrize("cached,more", [(False, False), (True, False), (False, True)])
def test_search_records_only_fresh_first_page(local_history, monkeypatch, cached, more):
    from guest_trade import Batch, Quote
    from item_parser import parse_item
    item = parse_item("Item Class: Rings\nRarity: Rare\nStorm\nGold Ring\n--------\nItem Level: 80")
    batch = Batch([Quote(f"{amount} chaos", i, "Storm", "Gold Ring", 80, (), (), ())
                   for i, amount in enumerate([8, 9, 10, 11, 12], 1)], remaining=3, total=8)
    hud = Mock(item=item, mods=[], options={}, pending=False, history_key="prior",
               league="Test", exact=True)
    monkeypatch.setattr(trade_hud.market, "find", lambda *a, **k: (batch, cached))
    monkeypatch.setattr(trade_hud.affix_prices, "record", Mock())
    monkeypatch.setattr(trade_hud.threading, "Thread",
                        lambda target, daemon: SimpleNamespace(start=target))
    trade_hud.TradeHUD.start(hud, more)
    groups = history.timeline(hud.history_key)
    if cached or more:
        assert not groups
    else:
        point, = groups["chaos"]
        assert (point.median, point.count, point.confidence, point.partial) == (10, 5, 1, True)
