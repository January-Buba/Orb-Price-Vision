import strategy
from PIL import Image
from unittest.mock import patch


def test_cache_inputs_and_isolation(monkeypatch):
    monkeypatch.setattr(strategy, "_cache", {})
    with patch.object(strategy, "_run", return_value=b'{"items":[]}') as run:
        strategy.execute("battle", {"n": 1})["items"].append(1)
        assert not strategy.execute("battle", {"n": 1})["items"]
        strategy.execute("battle", {"n": 2})
        strategy.execute("temple", {"n": 2})
        assert run.call_count == 3


def test_rgb_frame_change(monkeypatch):
    monkeypatch.setattr(strategy, "_cache", {})
    with patch.object(strategy, "_run", return_value=b"{}") as run:
        image = Image.new("RGB", (640, 480))
        strategy.scan(image)
        strategy.scan(image.copy())
        image.putpixel((639, 479), (0, 0, 1))
        strategy.scan(image)
        assert run.call_count == 2
        assert len(run.call_args.args[-1]) == 640*480*3 + len(strategy.marks())


def test_army_scaled_frames_and_partial_lineup(monkeypatch):
    import army_field
    monkeypatch.setattr(strategy, "_cache", {})
    monkeypatch.setattr(army_field, "templates", lambda: (["archer"], b"model"))
    with patch.object(strategy, "_run", return_value=b'[[[0,1,2,3],null],[null,null]]') as run:
        img = Image.new("RGB", (320, 720))
        teams = army_field.scan(img)
        teams[0][0] = None
        assert army_field.scan(img.resize((640, 1440)))[0][0].count == 3
        assert run.call_count == 1
        img.putpixel((12, 12), (255, 255, 255))
        army_field.scan(img)
        assert run.call_count == 2
        assert len(strategy._cache) == 1


def test_temple_comparison_refreshes_after_manual_edit(monkeypatch):
    import temple
    monkeypatch.setattr(strategy, "_cache", {})
    state = dict(temple.empty(), hand=[{"k": "path"}]*3)
    state["board"][40]="architect"
    with patch.object(strategy, "_run", wraps=strategy._run) as run:
        plans = temple.compare_plans(state)
        first = plans["rush"]["steps"][0]["i"]
        plans["rush"]["steps"].clear()
        assert temple.compare_plans(state)["rush"]["steps"]
        assert run.call_count == 3
        state["board"][first] = "mountain"
        updated = temple.compare_plans(state)
        assert run.call_count == 6
        assert all(step["i"] != first for p in updated.values() for step in p["steps"])
        assert state["board"][first] == "mountain"
        assert len(strategy._cache) == 3
