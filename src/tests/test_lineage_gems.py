"""Offline Ctrl+F coverage with synthetic catalogues and 1x1 gem art."""
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageDraw
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import price_sources as prices
import screen_scan
import stash_scan as scan

NAME = "Rakiata's Flow"
URL = "https://assets.poe.ninja/test-gem.webp"


@pytest.fixture(autouse=True)
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(prices.storage, "HOME", tmp_path)
    monkeypatch.setattr(prices, "_lineage_source", {})
    monkeypatch.setattr(prices, "_lineage_retry", {})
    monkeypatch.setattr(prices, "retry_until", 0)
    monkeypatch.setattr(scan, "ICONS_DIR", tmp_path)
    monkeypatch.setattr(scan, "MANIFEST_PATH", tmp_path / "manifest.json")
    monkeypatch.setattr(scan, "TEMPLATES_PATH", tmp_path / "templates.npz")


def test_catalog_to_ctrl_f(tmp_path, monkeypatch):
    def overview(url, **kwargs):
        category = parse_qs(urlsplit(url).query)["type"][0]
        if category == prices.LINEAGE:
            return {"lines": [
                {"name": NAME, "primaryValue": 4, "icon": URL},
                {"name": NAME, "primaryValue": 2.5, "icon": URL}]}, {}
        if category == "Currency":
            return {"lines": [], "items": [
                {"name": f"Token {i}", "id": str(i), "image": f"{URL}/{i}"}
                for i in range(100)]}, {}
        return {"lines": []}, {}

    monkeypatch.setattr(prices, "_http_json", overview)
    monkeypatch.setattr(scan, "_http_json", overview)
    client = prices.NinjaClient("Test")
    market = client.prices(force=True)
    assert market.lookup(NAME) == 2.5
    index = screen_scan.build_name_index(market.categories)
    for line in (NAME, "Rakiata’s Flow", "Поток Ракиаты"):
        hit, = screen_scan.match_lines([line], index)
        assert hit["name"] == NAME and hit["total"] == 2.5

    # Existing dummy files provide unrelated templates for the batched matcher.
    for i in range(100):
        Image.new("RGB", (32, 32), "grey").save(tmp_path / f"token-{i}.webp", lossless=True)
    gem = Image.new("RGB", (54, 54), scan._BG)
    draw = ImageDraw.Draw(gem)
    draw.polygon([(27, 4), (47, 21), (33, 47), (10, 36)], fill="cyan")
    draw.ellipse((17, 15, 33, 34), fill="purple")
    gem.save(tmp_path / (scan._slug(NAME) + ".webp"), lossless=True)
    manifest = scan.ensure_icons("Test")
    assert manifest["items"][NAME]["category"] == prices.LINEAGE
    assert not scan._manifest_fresh(dict(manifest, version=7), "Test")
    names, matrix, coarse, meta = scan.load_templates_with_meta(manifest)
    monkeypatch.setattr(scan, "ocr_stack_counts", lambda *a, **k: pytest.fail("Gems never stack"))
    frame = Image.new("RGB", (800, 600))
    frame.paste(gem, (0, 144))
    frame.paste(gem, (54, 144))
    result = scan.scan_stash(frame, dict(x=0, y=144, cols=2, rows=1, cell_size=54),
                             names, matrix, market.lookup, coarse=coarse, template_meta=meta)
    assert [(s["name"], s["count"]) for s in result["slots"]] == [(NAME, 1)] * 2
    assert result["total_value"] == 5
    for reward in (True, False):
        result = scan.scan_slots(frame, [(0, 144, 54, 54)], names, matrix, market.lookup,
                                 coarse=coarse, template_meta=meta, reward=reward)
        assert result["total_value"] == 2.5


def test_dense_lineage_slot_and_dim_placeholder(tmp_path):
    import numpy as np
    # Dense icon, bright centre, very little uncovered cell background.
    gem = Image.new("RGB", (54, 54), (49, 56, 49))
    pen = ImageDraw.Draw(gem)
    pen.rectangle((0, 0, 53, 1), fill=scan._BG)
    pen.ellipse((18, 18, 36, 36), fill=(240, 218, 180))
    pen.polygon([(5, 28), (13, 7), (40, 4)], fill=(110, 50, 30))
    gem.save(tmp_path/"dense.webp", lossless=True)
    items = {NAME:dict(file="dense.webp", name=NAME, category=prices.LINEAGE, w=1, h=1)}
    names, matrix, coarse, meta = scan.build_templates({"items":items})
    frame = Image.new("RGB", (800, 600), scan._BG)
    frame.paste(gem, (0, 144))
    frame.paste(Image.fromarray((np.asarray(gem)*.18).astype("uint8")), (54,144))
    assert .01 <= scan._slot_bg_fraction(frame,(0,144,54,54)) < .14
    result = scan.scan_stash(frame,dict(x=0,y=144,cols=3,rows=1,cell_size=54),
                             names,matrix,lambda n:2.5,coarse=coarse,template_meta=meta)
    assert [(s["name"],s["count"]) for s in result["slots"]] == [(NAME,1)]
    assert result["total_value"] == 2.5


def test_exchange_names_and_ambiguous_icon():
    def fetch(kind, cat):
        if kind != "exchange":
            return {"lines": []}
        return {"items": [{"id": "r", "name": NAME, "image": URL},
                          {"id": "d", "name": "Dialla's Desire", "image": URL}],
                "lines": [{"id": "r", "primaryValue": 1}, {"id": "d", "primaryValue": 2}]}
    rows = prices.lineage_overview("Test", fetch)["lines"]
    assert [r["name"] for r in rows] == [NAME, "Dialla's Desire"]
    assert not any(r["icon"] for r in rows)


def test_lineage_respects_backoff():
    calls = []
    def limited(*args):
        calls.append(args)
        raise prices.RateLimited(90)
    with pytest.raises(prices.RateLimited):
        prices.lineage_overview("Test", limited)
    assert len(calls) == 1


def test_missing_category_retry_is_per_league(monkeypatch):
    calls = []
    def fetch(kind, cat):
        calls.append((kind, cat))
        return {"lines": []}

    for _ in range(2):
        assert not prices.lineage_overview("Empty", fetch)["lines"]
    assert len(calls) == 6
    def available(kind, cat):
        calls.append((kind, cat))
        return {"lines": [{"name": NAME, "divineValue": 2}] if cat == "LineageGems" else []}

    assert prices.lineage_overview("Other", available)["lines"][0]["primaryValue"] == 2
    calls.clear()
    prices.lineage_overview("Other", available)
    assert calls == [("stash", "LineageGems")]
    monkeypatch.setitem(prices._lineage_retry, "Empty", 0)
    assert prices.lineage_overview("Empty", available)["lines"]


def test_shifted_gem_and_ambiguous_neighbour():
    import numpy as np
    icon=Image.new("RGB",(54,54),scan._BG)
    draw=ImageDraw.Draw(icon)
    draw.ellipse((9,9,44,44),fill="turquoise")
    draw.polygon([(9,25),(26,14),(32,44)],fill="purple")
    cell=Image.new("RGB",icon.size,scan._BG)
    cell.paste(icon,(3,-3))
    vec=scan._to_vector(icon)
    meta=[dict(category=prices.LINEAGE)]
    hits=[None]
    scan._recover_lineage([cell],hits,[NAME],np.stack([vec]),meta)
    assert hits[0] and hits[0][0]==NAME
    hits=[None]
    scan._recover_lineage([cell],hits,[NAME,"Other"],np.stack([vec,vec]),meta*2)
    assert hits==[None]
