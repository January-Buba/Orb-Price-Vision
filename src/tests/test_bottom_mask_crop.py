"""Bottom-masked crop: Gemcutter clean-capture regression 2026-12-21."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import stash_scan as s
from PIL import Image
cell = Image.new("RGB", (52, 52), (200, 200, 200))
crops = s._cell_crops(cell)
masked = crops[1]
assert masked.size == (52, 52)
assert masked.getpixel((26, 51)) == s._BG
assert masked.getpixel((26, 30)) == (200, 200, 200)
print("ok")
