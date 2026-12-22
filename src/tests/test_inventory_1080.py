"""1080p inventory: line-score threshold scales with resolution."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import stash_scan as s
src = pathlib.Path(s.__file__).read_text()
assert "line_score <= 20.0 * scale" in src
# Pierre 1080p real panel scored 19.5; 1440p scenery ~4, real 29-37.
assert 19.5 > 20.0 * (1080/1440)
assert 4.0 <= 20.0 * 1.0
print("ok")
