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
