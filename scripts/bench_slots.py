"""Measure native masks and end-to-end slot detection on synthetic frames."""
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import native_scan
import stash_scan


def measure(label, operation):
    operation()  # warm up
    samples = []
    for _ in range(25):
        start = time.perf_counter()
        operation()
        samples.append(1000 * (time.perf_counter() - start))
    # Nearest-rank P95 is the 24th of 25 samples.
    print(f"{label}: median {statistics.median(samples):.2f} ms, "
          f"P95 {sorted(samples)[23]:.2f} ms", flush=True)


def main():
    if not native_scan.scanner():
        sys.exit("Build the release orb_scan library first")
    rng = np.random.default_rng(42)
    for width, height in [(1920, 1080), (2560, 1440)]:
        print(f"{width}x{height}")
        pixels = rng.integers(0, 256, (height, width, 3), dtype=np.uint8)
        for navy in (False, True):
            for summed in (False, True):
                def classify():
                    if native_scan.background(pixels, summed, navy) is None:
                        raise RuntimeError("Native background classification unavailable")
                measure(f"navy={navy} summed={summed}", classify)

        # Same fixed-size pattern as bench.py. Copy to avoid per-frame cache hits.
        img = Image.new("RGB", (width, height), (18, 16, 14))
        draw = ImageDraw.Draw(img)
        for i in range(24):
            x, y = 40 + i % 8 * 60, 160 + i // 8 * 63
            draw.rectangle((x, y, x + 51, y + 50), fill=(8, 10, 38))
        # Time each stage independently on the same panel and compare masks
        # and rectangles before interpreting performance numbers.
        right = max(int(width * .262), stash_scan.stash_region_right(width, height))
        box = (0, int(height * .105), right, int(height * .86))
        panel = np.asarray(img.crop(box))
        mask = native_scan.background(panel)
        np.testing.assert_array_equal(mask, stash_scan._slot_bg_mask_array(panel))
        kernel = max(5, round(15 * height / stash_scan._REF_H) | 1)
        full = np.asarray(img)
        slots = stash_scan.detect_slots(img)
        if not slots or stash_scan.detect_slots(img.copy()) != slots:
            raise RuntimeError("Unstable or empty slot detection")
        measure("copy frame", img.copy)
        measure("full frame to array", lambda: np.asarray(img))
        measure("panel to array", lambda: np.asarray(img.crop(box)))
        measure("panel mask", lambda: native_scan.background(panel))
        measure("components", lambda: native_scan.components(mask, kernel))
        measure("full integral", lambda: native_scan.background(full, True))
        measure(f"repeat ({len(slots)} slots)", lambda: stash_scan.detect_slots(img.copy()))

        def changed():
            # Toggle a single mask bit so the component cache must miss.
            color = (0, 0, 0) if img.getpixel((50, 200))[2] == 38 else (8, 10, 38)
            img.putpixel((50, 200), color)
            return stash_scan.detect_slots(img.copy())

        measure("changed mask", changed)


if __name__ == "__main__":
    main()
