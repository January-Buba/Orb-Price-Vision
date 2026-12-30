"""Offline shortlist experiment. Uses bundled art, not captured game frames."""
import base64
import io
from functools import partial
import json
import os
from pathlib import Path
import statistics
import sys
import time

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
from PIL import Image, ImageEnhance

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import stash_scan as scan


def dataset():
    assets = ROOT / "assets"
    raw = json.loads((assets / "temple-icons.json").read_text())
    icons = {name: Image.open(io.BytesIO(base64.b64decode(data))) for name, data in raw.items()}
    for path in sorted(assets.glob("*-orb.webp")):
        icons[path.stem] = Image.open(path)
    templates, cells, labels = [], [], []
    for name, icon in icons.items():
        rgba = icon.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, scan._BG + (255,))
        template = Image.alpha_composite(bg, rgba).convert("RGB")
        templates.append(template)
        normal = template.resize((52, 52))
        padded = Image.new("RGB", normal.size, scan._BG)
        padded.paste(template.resize((40, 40)), (6, 6))
        marked = normal.copy()
        marked.paste((225, 225, 225), (3, 3, 14, 11))
        cells.extend([normal, padded, marked, ImageEnhance.Brightness(normal).enhance(.65)])
        labels.extend([name] * 4)
    for color in [scan._BG, (0, 0, 0), (42, 3, 3), (60, 33, 12)]:
        cells.append(Image.new("RGB", (52, 52), color))
        labels.append(None)
    return list(icons), templates, cells, labels


def features(images, combined=True):
    # 4 bins per RGB channel, 64 joint colours. A 64-bit average hash
    # captures spatial differences between icons with similar palettes.
    rgb = np.stack([np.asarray(i.resize((8, 8))) for i in images])
    bins = (rgb >> 6) @ np.array([16, 4, 1], dtype=int)
    indices = bins + 64 * np.arange(len(images))[:, None, None]
    hist = np.bincount(indices.ravel(), minlength=64 * len(images)).reshape(-1, 64) / 64
    entropy = -(hist * np.log2(np.maximum(hist, 1/64))).sum(axis=1)
    if not combined:
        return entropy, None, None
    gray = rgb.reshape(len(images), 64, 3).mean(axis=2)
    bits = (gray > gray.mean(axis=1, keepdims=True)).astype(np.float32)
    return entropy, hist, bits


def experiment(cells, names, matrix, coarse, reference, combined, limit):
    crops = [crop for cell in cells for crop in scan._cell_crops(cell)]
    # All benchmark cells are 52x52 and have five crop variants.
    assert len(crops) == 5 * len(cells)
    full, small = scan._full_and_coarse_vectors(crops)
    e, hist, bits = features(crops, combined)
    re, rh, rb = reference
    distance = abs(e[:, None] - re)
    if combined:
        distance += abs(hist[:, None] - rh).sum(axis=2)
        distance += (bits.sum(1)[:, None] + rb.sum(1) - 2 * bits @ rb.T) / 64
    # Keep the requested candidates per crop, then use the normal coarse ranking
    # and full-resolution normalized correlation for the finalists.
    shortlist = np.argpartition(distance, limit - 1, axis=1)[:, :limit]
    scores = small @ coarse.T
    order = np.argsort(-np.take_along_axis(scores, shortlist, axis=1), axis=1)
    shortlist = np.take_along_axis(shortlist, order, axis=1)
    result = []
    for start in range(0, len(crops), 50):
        ids = shortlist[start:start + 50]
        corr = np.einsum("pkd,pd->pk", matrix[ids], full[start:start + 50])
        for offset in range(0, len(ids), 5):
            best, candidates = scan.MATCH_THRESHOLD, []
            for row, values in zip(ids[offset:offset+5], corr[offset:offset+5]):
                top = float(values.max())
                if top > best + .005:
                    best = top
                    candidates = [names[i] for i in row[values >= top - .005]]
            result.append(scan._resolve_tier(candidates, cells[len(result)]) if candidates else None)
    return result


def main():
    names, templates, cells, labels = dataset()
    matrix = np.stack([scan._to_vector(t) for t in templates])
    coarse = np.stack([scan._to_coarse_vector(t) for t in templates])
    reference = features(templates)

    def baseline():
        return [hit[0] if hit else None for hit in scan.match_cells(cells, names, matrix, coarse)]

    runs = {"current": baseline}
    for limit in (8, 16, 24):
        for kind in ("entropy", "combined"):
            runs[f"{kind}-{limit}"] = partial(experiment, cells, names, matrix, coarse,
                                              reference, kind == "combined", limit)
    expected = baseline()
    timings = {key: [] for key in runs}
    for key, run in runs.items():
        result = run()
        assert len(result) == len(labels)
        print(key, "correct", sum(a == b for a, b in zip(result, labels)), "/", len(labels),
              "changed", sum(a != b for a, b in zip(result, expected)))
    for i in range(15):
        for key in np.roll(list(runs), i):
            start = time.perf_counter()
            runs[key]()
            timings[key].append((time.perf_counter() - start) * 1000)
    for key, samples in timings.items():
        print(key, "median ms", round(statistics.median(samples), 2))


if __name__ == "__main__":
    main()
