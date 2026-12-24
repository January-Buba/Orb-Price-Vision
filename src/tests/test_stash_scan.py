"""Synthetic tests for stash slot detection + icon matching.

Builds a fake 3440x1440 stash panel: navy slots at currency-tab-like
positions (geometry measured from Pierre's real screenshot), pastes
downloaded poe.ninja icons into some, leaves others empty/grey, then
checks detect_slots + scan_slots identify the right items.
Requires icons/ to be populated (skips otherwise) and Pillow+numpy.
Run: python -m pytest tests/test_stash_scan.py  (or plain python3)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from PIL import Image  # noqa: E402

import stash_scan as ss  # noqa: E402

NAVY = (8, 10, 38)
GREY = (26, 24, 22)
PANEL = (32, 29, 25)


def build_fake_stash(names_icons):
    """names_icons: list of (name, icon_path) placed in a 3x2 group + 1x2."""
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    d.rectangle([35, 175, 865, 1015], fill=PANEL)
    placed = []
    positions = [(51, 207), (130, 207), (210, 207),
                 (51, 297), (130, 297), (210, 297),
                 (609, 207), (688, 207)]
    for (name, path), (x, y) in zip(names_icons, positions):
        d.rectangle([x, y, x + 69, y + 67], fill=NAVY)
        icon = Image.open(path).convert("RGBA").resize((64, 64))
        img.paste(icon, (x + 3, y + 2), icon)
        placed.append(name)
    # One empty grey slot next to them — must NOT be detected/matched.
    d.rectangle([289, 207, 358, 274], fill=GREY)
    return img, placed


def main():
    manifest = ss._load_manifest()
    if not manifest or len(manifest["items"]) < 100:
        print("SKIP: icons/ not populated yet")
        return
    wanted = ["Divine Orb", "Exalted Orb", "Chaos Orb", "Orb of Alchemy",
              "Regal Orb", "Vaal Orb", "Ancient Jawbone", "Breachstone"]
    pairs = [(n, ss.ICONS_DIR / manifest["items"][n]["file"])
             for n in wanted if n in manifest["items"]]
    assert len(pairs) >= 6, f"missing icons: {wanted} vs {list(manifest['items'])[:5]}"
    img, placed = build_fake_stash(pairs)
    slots = ss.detect_slots(img)
    print(f"detected {len(slots)} slots, placed {len(placed)}")
    names, matrix, coarse = ss.load_templates(manifest)
    result = ss.scan_slots(img, slots, names, matrix,
                           price_lookup=lambda n: 1.0, ocr_counts=False,
                           coarse=coarse)
    found = {m["name"] for m in result["matches"]}
    print("found:", sorted(found))
    print("occupied:", result["occupied_cells"],
          "unmatched:", result["unmatched_cells"])
    correct = found & set(placed)
    print(f"accuracy: {len(correct)}/{len(placed)}")
    assert len(correct) >= len(placed) - 1, "too many misses"
    print("PASS")


def test_degenerate_cells():
    """Regression: tiny/odd cells crashed _ocr_stack_count with PIL
    ValueError ('lower' less than 'upper') and hung the panel."""
    for size in [(1, 1), (4, 4), (7, 7), (8, 3), (3, 8), (69, 2), (2, 67)]:
        cell = Image.new("RGB", size, (20, 20, 60))
        assert ss._stack_crop(cell, "tl") is None or size[0] >= 8
        assert ss._ocr_stack_count(cell) == 1
        assert ss._cell_occupied(cell) in (True, False)
        assert ss.match_cell(cell, ["x"], None) is None if size[0] < 8 else True
    # Degenerate slot rects are clamped/skipped, never raise.
    img = Image.new("RGB", (800, 600), (18, 16, 14))
    manifest = ss._load_manifest()
    names, matrix, coarse = ss.load_templates(manifest)
    result = ss.scan_slots(
        img, [(0, 0, 2, 2), (-50, -50, 60, 60), (790, 590, 100, 100),
              (100, 100, 0, 0), (100, 100, -5, 50)],
        names, matrix, price_lookup=lambda n: 1.0, coarse=coarse)
    assert result["occupied_cells"] == 0
    # Batched count OCR: fake backend returns boxes; mapping by center.
    cells = [Image.new("RGB", (69, 67), (8, 10, 38)) for _ in range(3)]

    calls = []

    def fake_ocr(sheet):
        # Tile pitch: crop 42x22 binarized x4 = 168x88, +40 pad
        # = 208x128; sheet is ALWAYS padded/repeated to 5x5 tiles
        # (1040x640) — sparse sheets return 0 words from Windows OCR.
        # Word boxes like winrt returns (per-word bounding rects).
        # Later passes (tl-denoised/bl) read nothing here.
        assert sheet.size == (1040, 640), sheet.size
        calls.append(1)
        if len(calls) > 1:
            return []
        return [("65", 30, 30, 60, 50), ("8", 238, 30, 30, 50)]

    counts = ss.ocr_stack_counts(cells, ocr_boxes_fn=fake_ocr)
    assert counts == [65, 8, 1], counts
    # Digit fragments split into separate words join left-to-right.
    calls.clear()
    def frag_ocr(sheet):
        calls.append(1)
        if len(calls) > 1:
            return []
        return [("6", 30, 30, 25, 50), ("5", 60, 30, 25, 50),
                ("11", 238, 30, 45, 50)]
    counts = ss.ocr_stack_counts(cells, ocr_boxes_fn=frag_ocr)
    assert counts == [65, 11, 1], counts
    # Batched OCR reading nothing -> per-slot fallback (priority only).
    # Per-slot OCR now repeats the tile into a full 5x5 sheet and
    # reads word boxes (a lone 212x132 tile returns 0 words live).
    import screen_scan
    orig_ocr_boxes = screen_scan.ocr_image_boxes

    def fake_single(sheet, lossless=False):
        assert sheet.size == (1040, 640), sheet.size
        return [("42", 30, 30, 60, 50)]

    screen_scan.ocr_image_boxes = fake_single
    try:
        counts = ss.ocr_stack_counts(cells, ocr_boxes_fn=lambda s: [],
                                     priority=[1])
        assert counts == [1, 42, 1], counts
    finally:
        screen_scan.ocr_image_boxes = orig_ocr_boxes
    # OCR backend raising -> per-slot fallback also fails -> 1s.
    def bad_ocr(sheet):
        raise RuntimeError("winrt exploded")
    assert ss.ocr_stack_counts(cells, ocr_boxes_fn=bad_ocr,
                               priority=[]) == [1, 1, 1]
    print("degenerate-cell regression PASS")


def test_count_denoise_retry():
    """Regression 2026-12-19: Divine x11 / Exalted x855 / Chaos x21
    stayed count 1 while clean tiles read fine — bright-icon
    highlight blobs next to the digits make OCR reject those tiles.
    Mapping/aggregation were proven correct with fake OCR returning
    the sheet values; the fix is a denoised retry pass for priced
    stacks still unread, before the bottom-left pass."""
    # Denoise keeps digit-shaped components, drops highlight blobs.
    crop = Image.new("RGB", (42, 22), (8, 10, 38))
    from PIL import ImageDraw
    d = ImageDraw.Draw(crop)
    d.rectangle([8, 5, 11, 18], fill=(240, 240, 240))    # digit "1"
    d.rectangle([18, 5, 21, 18], fill=(240, 240, 240))   # digit "1"
    d.rectangle([28, 13, 38, 17], fill=(235, 235, 235))  # noise blob
    plain = ss._prep_count_crop(crop)
    denoised = ss._prep_count_crop(crop, denoise=True)
    import numpy as np
    plain_ink = (np.asarray(plain.convert("L")) < 128).sum()
    denoised_ink = (np.asarray(denoised.convert("L")) < 128).sum()
    assert 0 < denoised_ink < plain_ink, (plain_ink, denoised_ink)
    # Batched passes: tl reads only cell 0, misread x110 (noise digit,
    # Pierre's Regal); tl-denoised covers ALL cells in order and its
    # reads overwrite (110 -> 10) plus fill Divine/Exalted/Chaos.
    # Every sheet is full 5x5 size. bl must not run/overwrite.
    cells = [Image.new("RGB", (69, 67), (8, 10, 38)) for _ in range(4)]
    calls = []

    def fake_ocr(sheet):
        calls.append(sheet.size)
        assert sheet.size == (1040, 640), sheet.size
        if len(calls) == 1:      # tl: only cell 0, inflated x110
            return [("110", 30, 30, 70, 50)]
        if len(calls) == 2:      # tl-denoised: all 4 cells in order
            return [("10", 30, 30, 50, 50),
                    ("11", 238, 30, 45, 50),
                    ("855", 446, 30, 80, 50),
                    ("21", 654, 30, 50, 50)]
        return [("99", 30, 30, 50, 50)]  # bl garbage, must not apply

    counts = ss.ocr_stack_counts(cells, ocr_boxes_fn=fake_ocr,
                                 priority=[1, 2, 3])
    assert counts == [10, 11, 855, 21], counts
    assert len(calls) == 2, calls  # pending empty -> bl passes skipped
    print("count denoise-retry regression PASS")


def test_count_sheet_padding():
    """Regression 2026-12-19 (Pierre's console): tl full sheet
    1060x660 read 11 words, but tl-denoised 1060x264, bl, and every
    per-slot 212x132 tile returned 0 words — Windows OCR ignores
    sparse/small sheets. Every count sheet must be padded/repeated
    to 5 tile rows with first-row tile positions unchanged, and
    replica-row words must map back to their cell (majority vote)."""
    crop = Image.new("RGB", (168, 88), (0, 0, 0))
    for n_tiles, content_rows in [(1, 1), (2, 1), (5, 1), (6, 2),
                                  (10, 2), (23, 5), (26, 6)]:
        prepped = [(i, crop) for i in range(n_tiles)]
        sheet, tile_w, tile_h, cols, rows = ss._build_count_sheet(prepped)
        assert (tile_w, tile_h, cols) == (208, 128, 5)
        assert rows == content_rows, (n_tiles, rows)
        assert sheet.size == (1040, max(5, content_rows) * 128), \
            (n_tiles, sheet.size)
        # First tile anchored top-left at pad offset, as before.
        assert sheet.getpixel((20, 20)) == (0, 0, 0)
        assert sheet.getpixel((19, 19)) == (255, 255, 255)
    # Replica rows repeat content: 6 tiles -> row 2 == row 0, row 3
    # == row 1 (partial row keeps its single tile at col 0 only).
    prepped = [(i, crop) for i in range(6)]
    sheet, tile_w, tile_h, cols, rows = ss._build_count_sheet(prepped)
    assert sheet.getpixel((20, 2 * 128 + 20)) == (0, 0, 0)
    assert sheet.getpixel((20, 3 * 128 + 20)) == (0, 0, 0)
    assert sheet.getpixel((208 + 20, 3 * 128 + 20)) == (255, 255, 255)
    # Replica mapping + majority: cell 10 read 11/11/17 across
    # replica rows -> 11; cell 11 read only in a replica row -> 841.
    prepped = [(10, crop), (11, crop)]
    sheet, tile_w, tile_h, cols, rows = ss._build_count_sheet(prepped)
    boxes = [("11", 30, 30, 45, 50),
             ("11", 30, 128 + 30, 45, 50),
             ("17", 30, 256 + 30, 45, 50),
             ("841", 238, 384 + 30, 80, 50)]
    found = ss._counts_from_boxes(boxes, prepped, tile_w, tile_h,
                                  cols, rows)
    assert found == {10: 11, 11: 841}, found
    # End-to-end: 2-cell scan, tl reads nothing, tl-denoised reads
    # Divine/Exalted from replica rows of a full-size sheet.
    cells = [Image.new("RGB", (69, 67), (8, 10, 38)) for _ in range(2)]
    calls = []

    def fake_ocr(sheet):
        calls.append(sheet.size)
        if len(calls) == 1:
            return []
        return [("11", 30, 256 + 30, 45, 50),
                ("841", 238, 384 + 30, 80, 50)]

    counts = ss.ocr_stack_counts(cells, ocr_boxes_fn=fake_ocr,
                                 priority=[0, 1])
    assert counts == [11, 841], counts
    assert all(size == (1040, 640) for size in calls), calls
    print("count sheet padding regression PASS")


def test_winrt_ocr_shape():
    """Fake winrt modules shaped exactly like the real .pyi stubs.

    Regression for 2026-12-19 counts=1: (a) bitmap must be requested
    as BGRA8 (OcrEngine rejects other formats), (b) engine creation
    must fall back when user-profile languages have no OCR pack,
    (c) word geometry comes from OcrWord.bounding_rect."""
    import asyncio
    import sys
    import types

    import screen_scan

    calls = {}

    class Rect:
        def __init__(self, x, y, width, height):
            self.x, self.y, self.width, self.height = x, y, width, height

    class Word:
        def __init__(self, text, rect):
            self.text, self.bounding_rect = text, rect

    class Line:
        def __init__(self, words):
            self.words = words
            self.text = " ".join(w.text for w in words)
            # NOTE: no bounding_rect — matches real OcrLine stub.

    class Result:
        lines = [Line([Word("65", Rect(30, 30, 60, 50)),
                       Word("11", Rect(238, 30, 45, 50))])]
        text = "65 11"

    class Lang:
        def __init__(self, tag):
            self.language_tag = tag

    class Engine:
        recognizer_language = Lang("en-US")

        async def recognize_async(self, bitmap):
            calls["bitmap"] = bitmap
            return Result()

    class OcrEngine:
        available_recognizer_languages = [Lang("en-US")]

        @staticmethod
        def try_create_from_user_profile_languages():
            return None  # fr-CA profile, no OCR pack (Pierre's case)

        @staticmethod
        def try_create_from_language(lang):
            calls["engine_lang"] = lang.language_tag
            return Engine() if lang.language_tag == "en-US" else None

    class FakeBitmap:
        pixel_width = 1060
        pixel_height = 660
        bitmap_pixel_format = "BGRA8"
        bitmap_alpha_mode = "IGNORE"

    class SoftwareBitmap:
        @staticmethod
        def create_copy_from_buffer(buffer, fmt, w, h, alpha):
            calls["pixel_format"] = fmt
            calls["alpha_mode"] = alpha
            calls["dims"] = (w, h)
            calls["buffer_len"] = buffer.length
            return FakeBitmap()

    class BitmapDecoder:
        @staticmethod
        async def create_async(stream):
            raise AssertionError("decoder path must not run when "
                                 "raw-pixel OCR returns words")

    class FakeBuffer:
        def __init__(self, n):
            self.length = n

    class Writer:
        def __init__(self, stream=None):
            self._n = 0

        def write_bytes(self, b):
            self._n = len(b)
            calls["bytes"] = len(b)

        def detach_buffer(self):
            return FakeBuffer(self._n)

        async def store_async(self):
            return self._n

        async def flush_async(self):
            return True

        def detach_stream(self):
            return None

    class Stream:
        def seek(self, pos):
            pass

    def mod(name, **attrs):
        m = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(m, k, v)
        sys.modules[name] = m
        return m

    import enum

    class BitmapPixelFormat(enum.IntEnum):
        BGRA8 = 87
        GRAY8 = 62
        RGBA8 = 30

    class BitmapAlphaMode(enum.IntEnum):
        PREMULTIPLIED = 0
        IGNORE = 2

    saved = {k: sys.modules.get(k) for k in list(sys.modules)
             if k.startswith("winrt")}
    try:
        mod("winrt")
        mod("winrt.windows")
        mod("winrt.windows.graphics")
        mod("winrt.windows.graphics.imaging",
            BitmapDecoder=BitmapDecoder,
            BitmapPixelFormat=BitmapPixelFormat,
            BitmapAlphaMode=BitmapAlphaMode,
            SoftwareBitmap=SoftwareBitmap)
        mod("winrt.windows.media")
        mod("winrt.windows.media.ocr", OcrEngine=OcrEngine)
        mod("winrt.windows.storage")
        mod("winrt.windows.storage.streams",
            DataWriter=Writer, InMemoryRandomAccessStream=Stream)
        mod("winrt.windows.globalization", Language=Lang)
        from PIL import Image
        boxes = asyncio.run(screen_scan._ocr_tile_winrt(
            Image.new("RGB", (1060, 660), "white")))
    finally:
        for k in [k for k in sys.modules if k.startswith("winrt")]:
            del sys.modules[k]
        sys.modules.update(saved)
    assert calls["pixel_format"] == BitmapPixelFormat.BGRA8, calls
    assert calls["alpha_mode"] == BitmapAlphaMode.IGNORE, calls
    assert calls["dims"] == (1060, 660), calls
    assert calls["buffer_len"] == 1060 * 660 * 4, calls
    assert calls["engine_lang"] == "en-US", calls
    assert boxes == [("65", 30.0, 30.0, 60.0, 50.0),
                     ("11", 238.0, 30.0, 45.0, 50.0)], boxes
    print("winrt-shape OCR regression PASS")


def test_uncut_gem_level_and_slug():
    """Roman-numeral level reading + poe.ninja slug name mapping.

    Synthetic cell: navy background, white XVIII/XIV glyphs drawn as
    strokes in the numeral band (right-aligned, like the game).
    """
    from PIL import Image, ImageDraw
    import stash_scan as ss

    def cell_with(numeral):
        img = Image.new("RGB", (74, 72), (8, 10, 38))
        d = ImageDraw.Draw(img)
        # Glyph strokes: X = both diagonals, V = converging, I = bar.
        gw, gh, gap = 10, 14, 3
        total = len(numeral) * (gw + gap) - gap
        x = 74 - 6 - total
        y = 72 - 22
        for ch in numeral:
            if ch == "X":
                d.line([(x, y), (x + gw, y + gh)], fill="white", width=2)
                d.line([(x + gw, y), (x, y + gh)], fill="white", width=2)
            elif ch == "V":
                d.line([(x, y), (x + gw // 2, y + gh)],
                       fill="white", width=2)
                d.line([(x + gw, y), (x + gw // 2, y + gh)],
                       fill="white", width=2)
            else:  # I
                d.line([(x + gw // 2, y), (x + gw // 2, y + gh)],
                       fill="white", width=2)
            x += gw + gap
        return img

    for numeral, level in [("XVIII", 18), ("XVII", 17), ("XVI", 16),
                           ("XV", 15), ("XIV", 14), ("XIII", 13)]:
        got = ss.gem_level(cell_with(numeral))
        assert got == level, (numeral, got)
        # Scale invariance: half-res shared screenshot and 2x cells
        # must read the same (live full-res failure, 2026-12-19).
        for size in [(37, 36), (148, 144)]:
            got = ss.gem_level(cell_with(numeral).resize(size))
            assert got == level, (numeral, size, got)
    print("uncut gem level regression PASS")


def test_gem_level_labels_and_sweep():
    """LEVEL label OCR parsing, sparse-row assignment, gem sweep.

    Pierre 2026-12-19: Level 14 row (4 gems) unread/unpriced — no
    glyph consensus in a sparse row — and columns 3/8 got no label
    at all because stash-pitch slot splitting drifts over the
    tighter gem-tab pitch (64px vs 80px at 1440p).
    """
    from PIL import Image, ImageDraw
    import stash_scan as ss

    # Label parsing: LEVEL token required, OCR variants tolerated,
    # price labels in the strip ignored.
    boxes = [("LEVEL", 10, 100, 60, 20), ("19", 80, 100, 25, 20),
             ("1.8", 10, 160, 30, 20), ("chaos", 45, 160, 50, 20),
             ("LEVE1", 10, 300, 60, 20), ("I4", 80, 300, 25, 20),
             ("LEVEL18", 10, 500, 90, 20)]
    labels = ss._parse_level_label_boxes(boxes, factor=2.0, y0=50,
                                         scale=1.0)
    assert labels == [(50 + 110 / 2, 19), (50 + 310 / 2, 14),
                      (50 + 510 / 2, 18)], labels

    # Sparse row: 4 unread gems under a LEVEL 14 label get Level 14;
    # strong glyph consensus beats a misread label.
    def fake_row(names, y):
        occupied = [(None, (40 + 64 * i, y, 63, 63))
                    for i in range(len(names))]
        hits = [(n, 0.9) for n in names]
        return occupied, hits
    occupied, hits = fake_row(
        ["Uncut Skill Gem (level unread)"] * 4, y=600)
    ss._apply_gem_row_levels(occupied, hits, [(550.0, 14)],
                             img_width=3440, scale=1.0)
    assert all(h[0] == "Uncut Skill Gem (Level 14)" for h in hits), hits
    occupied, hits = fake_row(
        ["Uncut Skill Gem (Level 18)"] * 4
        + ["Uncut Skill Gem (level unread)"], y=600)
    ss._apply_gem_row_levels(occupied, hits, [(550.0, 11)],
                             img_width=3440, scale=1.0)
    assert all(h[0] == "Uncut Skill Gem (Level 18)" for h in hits), hits

    # Sweep: 12 gem columns at gem pitch; initial hits only in
    # columns 1,2,4,5 (drifted slots) — sweep must label all 12,
    # including columns 3 and 8.
    icon_path = ss.ICONS_DIR / "uncut-skill-gem-level-18.webp"
    if not icon_path.exists():
        print("gem label/sweep regression PASS (sweep skipped, no icon)")
        return
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    d = ImageDraw.Draw(img)
    icon = Image.open(icon_path).convert("RGBA").resize((60, 60))
    row_y = 463
    for col in range(12):
        x = 41 + 64 * col
        d.rectangle([x, row_y, x + 62, row_y + 62], fill=NAVY)
        img.paste(icon, (x + 1, row_y + 1), icon)
    occupied, hits = [], []
    for col in (0, 1, 3, 4):
        rect = (41 + 64 * col, row_y, 63, 63)
        occupied.append((img.crop((rect[0], rect[1],
                                   rect[0] + 63, rect[1] + 63)), rect))
        hits.append(("Uncut Skill Gem (level unread)", 0.9))
    occupied, hits = ss._gem_grid_sweep(
        img, occupied, hits, [(400.0, 18), (600.0, 17)])
    gem_rects = sorted(r for (_c, r), h in zip(occupied, hits)
                       if h and h[0].startswith("Uncut "))
    assert len(gem_rects) == 12, gem_rects
    cols = [round((r[0] + r[2] / 2 - 72) / 64) + 1 for r in gem_rects]
    assert cols == list(range(1, 13)), cols
    print("gem label/sweep regression PASS")


def test_ghost_dim():
    """Ghost placeholder art vs dim real item (Augment/Essence tabs)."""
    from PIL import Image, ImageDraw
    import stash_scan as ss
    ghost = Image.new("RGB", (70, 68), (10, 12, 30))
    d = ImageDraw.Draw(ghost)
    d.ellipse([15, 10, 55, 55], fill=(45, 48, 60))  # dim placeholder
    assert ss._ghost_dim(ghost)
    real = Image.new("RGB", (70, 68), (10, 12, 30))
    d = ImageDraw.Draw(real)
    d.ellipse([15, 10, 55, 55], fill=(150, 140, 120))  # dim real essence
    assert not ss._ghost_dim(real)
    # Sparse line-art omen (Pierre's Ritual Omen of Amelioration,
    # 2026-12-19): matched 0.762 but bright 0.009 / p95 68 — the
    # old ghost bar (bright < 0.02 and p95 < 75) rejected it.
    # Thin bright twigs on navy must NOT read as a ghost.
    sparse = Image.new("RGB", (72, 72), (16, 20, 58))
    d = ImageDraw.Draw(sparse)
    for x0, y0, x1, y1 in [(10, 50, 35, 15), (35, 15, 60, 30),
                           (20, 60, 55, 40)]:
        d.line([x0, y0, x1, y1], fill=(100, 110, 105), width=2)
    _std, bright, p95 = ss._cell_stats(sparse)
    assert bright < 0.02 and p95 < 90, (bright, p95)  # sparse/dim
    assert not ss._ghost_dim(sparse), (bright, p95)
    # Expedition ghost omen (Pierre 2026-12-20): placeholder arc,
    # bright 0.000 but offset crop p95 in the 60s — omen bar must
    # still reject; the sparse real omen above must not.
    ghost_omen = Image.new("RGB", (72, 72), (16, 20, 58))
    d = ImageDraw.Draw(ghost_omen)
    d.arc([10, 10, 62, 62], 200, 340, fill=(66, 70, 80), width=3)
    _s, b, p = ss._cell_stats(ghost_omen)
    assert b < 0.005, (b, p)
    assert ss._ghost_dim(ghost_omen, "Omen of Amelioration"), (b, p)
    assert not ss._ghost_dim(sparse, "Omen of Amelioration")
    # Essence ghost 2026-12-20: 2.9 ex pill on unowned slot
    # left of 8.1 ex (bottom-right Essence tab). Placeholder
    # measured bright 0.007 / p95 34 — over the generic
    # bright < 0.005 bar. Essence bar must reject it while
    # the dimmest real essence (bright ~0.07 / p95 ~107,
    # the x1 slot beside the ghost) still passes.
    ghost_ess = Image.new("RGB", (70, 68), (8, 10, 18))
    d = ImageDraw.Draw(ghost_ess)
    d.ellipse([18, 12, 52, 52], fill=(38, 44, 40))  # dim art
    d.line([25, 45, 45, 18], fill=(120, 110, 90), width=2)
    _s, b, p = ss._cell_stats(ghost_ess)
    assert 0.005 < b < 0.03 and p < 90, (b, p)
    assert not ss._ghost_dim(ghost_ess), (b, p)  # generic bar
    assert ss._ghost_dim(ghost_ess, "Essence of Abrasion"), (b, p)
    assert ss._ghost_dim(ghost_ess, "Greater Essence of Abrasion")
    dim_ess = Image.new("RGB", (70, 68), (10, 12, 40))
    d = ImageDraw.Draw(dim_ess)
    d.ellipse([15, 10, 55, 55], fill=(130, 120, 100))
    _s, b, p = ss._cell_stats(dim_ess)
    assert b >= 0.03 or p >= 90, (b, p)
    assert not ss._ghost_dim(dim_ess, "Essence of Abrasion"), (b, p)
    print("ghost dim regression PASS")


def test_essence_grid_sweep():
    """Essence tab sweep: two tier blocks at offset grid phases.

    Regression 2026-12-19: generic stash-pitch slot splitting
    drifted on the Essence tab (true pitch ~78x83, cell ~64 at
    1440p) and dropped mostly Perfect-tier essences (9
    unrecognized live). Synthetic 3440x1440 tab: left block phase
    x=95, right block phase x=553 (+11px vs left continuation),
    rows pitch 83; real essences in most cells, dim ghost
    placeholders in the rest. Anchors given for a subset only;
    sweep must find every real essence and no ghost.
    """
    manifest = ss._load_manifest()
    if not manifest or len(manifest["items"]) < 100:
        print("SKIP essence sweep test: icons/ not populated")
        return
    from PIL import Image, ImageDraw
    names, matrix, coarse, metas = ss.load_templates_with_meta(manifest)
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    d = ImageDraw.Draw(img)
    d.rectangle([20, 120, 900, 1100], fill=PANEL)
    placed = []  # (name, cx, cy)
    ghost_centers = []
    rows = [220, 303, 386, 469]
    essence_names = [
        "Greater Essence of Ice", "Perfect Essence of Ice",
        "Greater Essence of Flames", "Perfect Essence of Flames",
        "Greater Essence of Ruin", "Perfect Essence of Ruin",
        "Greater Essence of Haste", "Perfect Essence of Haste",
        "Greater Essence of Battle", "Perfect Essence of Battle",
        "Greater Essence of Seeking", "Perfect Essence of Seeking",
        "Greater Essence of Opulence", "Perfect Essence of Opulence",
        "Greater Essence of Alacrity", "Perfect Essence of Alacrity",
    ]
    k = 0
    for block_x in (95, 553):
        for ri, cy in enumerate(rows):
            for ci in range(4):
                cx = block_x + ci * 78
                d.rectangle([cx - 35, cy - 34, cx + 35, cy + 34],
                            fill=NAVY)
                if ci < 2:
                    # Dim ghost placeholder (empty Lesser/normal).
                    ghost = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
                    gd = ImageDraw.Draw(ghost)
                    gd.ellipse([12, 8, 52, 56], fill=(45, 48, 60, 255))
                    img.paste(ghost, (cx - 32, cy - 32), ghost)
                    ghost_centers.append((cx, cy))
                else:
                    name = essence_names[k]
                    k += 1
                    icon = Image.open(
                        ss.ICONS_DIR / manifest["items"][name]["file"]
                    ).convert("RGBA").resize((64, 64))
                    img.paste(icon, (cx - 32, cy - 32), icon)
                    placed.append((name, cx, cy))
    # Anchors: Greater column only, rects drifted +6/-4px like
    # generic slot detection.
    occupied, hits = [], []
    for name, cx, cy in placed:
        if name.startswith("Greater "):
            rect = (cx - 35 + 6, cy - 34 - 4, 70, 68)
            occupied.append((img.crop((rect[0], rect[1],
                                       rect[0] + 70, rect[1] + 68)),
                             rect))
            hits.append((name, 0.85))
    occupied, hits = ss._essence_grid_sweep(
        img, occupied, hits, names, matrix, coarse, metas)
    found = [(h[0], r[0] + r[2] / 2, r[1] + r[3] / 2)
             for (_c, r), h in zip(occupied, hits) if h]
    for name, cx, cy in placed:
        assert any(fn == name and abs(fx - cx) < 20
                   and abs(fy - cy) < 20 for fn, fx, fy in found), \
            (name, cx, cy, found)
    for gx, gy in ghost_centers:
        assert not any(abs(fx - gx) < 20 and abs(fy - gy) < 20
                       for _fn, fx, fy in found), (gx, gy, found)
    print("essence grid sweep regression PASS")


if __name__ == "__main__":
    main()
    test_degenerate_cells()
    test_count_denoise_retry()
    test_count_sheet_padding()
    test_winrt_ocr_shape()
    test_uncut_gem_level_and_slug()
    test_gem_level_labels_and_sweep()
    test_ghost_dim()
    test_essence_grid_sweep()


def test_digit_template_counts():
    """Digit-template count reader (OCR bypass).

    Synthetic cells: render each digit template back into a cell's
    top-left corner at game size (~8x14px glyphs, white on navy,
    with a saturated gold blob next to it like Divine/Exalted icon
    highlights) and assert the reader returns the right count,
    including the stacks OCR kept missing (11, 841, 21, 10).
    """
    import base64

    import numpy as np
    from PIL import Image
    import stash_scan as ss

    templates = ss._digit_templates()

    def cell_with_count(text):
        img = Image.new("RGB", (69, 67), (8, 10, 38))
        a = np.asarray(img).copy()
        x = 8
        for ch in text:
            glyph = templates[int(ch)].reshape(16, 12)
            small = np.asarray(Image.fromarray(
                (glyph * 255).astype(np.uint8)).resize(
                    (8, 14), Image.BILINEAR))
            ink = small > 110
            region = a[5:19, x:x + 8]
            region[ink] = (245, 245, 245)
            a[5:19, x:x + 8] = region
            x += 10
        # Saturated gold highlight blob right of the digits.
        a[8:16, x + 2:x + 12] = (240, 190, 60)
        return Image.fromarray(a)

    for text in ["11", "841", "21", "10", "65", "631", "1", "46"]:
        got = ss.read_stack_count(cell_with_count(text))
        assert got == int(text), (text, got)
    # Grey bits of a bright icon, above or below the digits' line, are not digits
    # (Annulment x8 and Perfect Jeweller's x3 were read as 1).
    for text in ["8", "3", "21"]:
        for rows in (slice(2, 13), slice(12, 22)):
            a = np.asarray(cell_with_count(text)).copy()
            x = 10 + 10 * len(text)
            a[rows, x:x + 9] = (190, 190, 200)
            got = ss.read_stack_count(Image.fromarray(a))
            assert got == int(text), (text, rows, got)
    # Blank cell: no digits -> None (falls through to OCR / 1).
    assert ss.read_stack_count(
        Image.new("RGB", (69, 67), (8, 10, 38))) is None
    print("digit-template count regression PASS")

if __name__ == "__main__": test_digit_template_counts()


def test_reward_window_scan():
    """Ctrl+F reward pass: Ritual Favours grid icon matching.

    Regression 2026-12-19: Pierre's Ritual rewards (Omen of
    Bartering among gear) scanned as "No priced item names" —
    reward windows show bare icons, OCR sees no names. Synthetic
    3440x1440 reward grid at measured geometry (72px cells, 74px
    pitch, center-left) with an omen + currency + empty slots;
    scan_reward_window must recognize both, and the merged panel
    logic must dedupe OCR/icon sightings and star the best label.
    """
    manifest = ss._load_manifest()
    if not manifest or len(manifest["items"]) < 100:
        print("SKIP reward test: icons/ not populated")
        return
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    d = ImageDraw.Draw(img)
    d.rectangle([760, 180, 1750, 1250], fill=PANEL)
    placed = {}
    # (name, col, row): omen + divine in the grid, rest empty navy.
    for name, col, row in [("Omen of Bartering", 1, 2),
                           ("Divine Orb", 3, 2)]:
        x, y = 830 + col * 74, 330 + row * 74
        d.rectangle([x, y, x + 71, y + 71], fill=NAVY)
        icon = Image.open(ss.ICONS_DIR / manifest["items"][name]["file"]
                          ).convert("RGBA").resize((68, 68))
        img.paste(icon, (x + 2, y + 2), icon)
        placed[name] = (x, y)
    for col, row in [(0, 0), (1, 0), (2, 2), (4, 2), (1, 3)]:
        x, y = 830 + col * 74, 330 + row * 74
        d.rectangle([x, y, x + 71, y + 71], fill=NAVY)
    names, matrix, coarse = ss.load_templates(manifest)
    prices = {"Omen of Bartering": 0.05, "Divine Orb": 1.0}
    result = ss.scan_reward_window(
        img, names, matrix, price_lookup=lambda n: prices.get(n),
        coarse=coarse)
    found = {m["name"]: m for m in result["matches"]}
    print("reward found:", sorted(found),
          "occupied:", result["occupied_cells"])
    assert set(found) == set(placed), found
    assert result["slots"], "label rects missing"
    # Merge + best-pick label logic (overlay imports keyboard/tk —
    # stub them; the functions under test are pure).
    import sys
    import types
    for mod in ("keyboard", "tkinter"):
        sys.modules.setdefault(mod, types.ModuleType(mod))
    import overlay
    merged = overlay.merge_scan_matches(
        [{"name": "Omen of Bartering", "count": 1,
          "unit_value": 0.05, "total": 0.05},
         {"name": "Chaos Orb", "count": 2,
          "unit_value": 0.05, "total": 0.10}],
        result["matches"])
    assert [m["name"] for m in merged] == \
        ["Divine Orb", "Chaos Orb", "Omen of Bartering"], merged
    specs = overlay.label_specs(result["slots"],
                                {"chaos": 21.0, "exalted": 300.0},
                                highlight_best=True)
    assert len(specs) == 2 and any(t.startswith("★")
                                   for _x, _y, t, _c in specs), specs
    print("reward window scan regression PASS")


if __name__ == "__main__": test_reward_window_scan()


def test_reward_sparse_omen_not_ghost():
    """Darkened sparse omen in a reward grid must be labeled.

    Regression 2026-12-19: Pierre's Ritual Favours Omen of
    Amelioration matched (0.762) but _ghost_dim rejected it —
    in-game sparse line-art omens are much dimmer than their
    poe.ninja icons. It was worth 0.14 div, the real best pick
    over the starred Omen of Bartering (9.1 ex).
    """
    manifest = ss._load_manifest()
    if not manifest or len(manifest["items"]) < 100:
        print("SKIP sparse omen test: icons/ not populated")
        return
    from PIL import Image, ImageDraw, ImageEnhance
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    d = ImageDraw.Draw(img)
    d.rectangle([760, 180, 1750, 1250], fill=PANEL)
    for name, col in [("Omen of Amelioration", 0),
                      ("Omen of Bartering", 1)]:
        x, y = 830 + col * 74, 330
        d.rectangle([x, y, x + 71, y + 71], fill=NAVY)
        icon = Image.open(ss.ICONS_DIR / manifest["items"][name]["file"]
                          ).convert("RGBA").resize((68, 68))
        img.paste(icon, (x + 2, y + 2), icon)
    # In-game reward cells render much darker than poe.ninja icons
    # (Pierre's Amelioration cell: bright 0.009 / p95 68). Darken
    # the whole grid region (icon + navy together, like the game)
    # so cell stats go ghost-range while NCC still matches.
    region = img.crop((830, 330, 830 + 2 * 74, 330 + 72))
    img.paste(ImageEnhance.Brightness(region).enhance(0.7),
              (830, 330))
    names, matrix, coarse, metas = ss.load_templates_with_meta(manifest)
    result = ss.scan_reward_window(
        img, names, matrix, price_lookup=lambda n: 0.1,
        coarse=coarse, template_meta=metas)
    found = {m["name"] for m in result["matches"]}
    print("sparse omen found:", sorted(found))
    assert "Omen of Amelioration" in found, found
    assert "Omen of Bartering" in found, found
    print("reward sparse omen regression PASS")


if __name__ == "__main__": test_reward_sparse_omen_not_ghost()


def test_reward_favours_bottom_row_omens():
    """Tall Favours grid: bottom-row omens must be recognized.

    Regression 2026-12-19 (Pierre, live, after ghost fix): Omen of
    Amelioration at the Favours bottom row still unlabeled. Causes:
    grid pitch is ~72 not 74 (split rows drift ~20px by the bottom
    row), refined matches needed 0.80 while the sparse omen
    ceilings ~0.76 aligned, and the refine offset grid's parity
    made the exact alignment unreachable. Synthetic 10-row navy
    column at pitch 72 with darkened omens in the bottom row.
    """
    manifest = ss._load_manifest()
    if not manifest or len(manifest["items"]) < 100:
        print("SKIP favours bottom row test: icons/ not populated")
        return
    from PIL import Image, ImageDraw, ImageEnhance
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    d = ImageDraw.Draw(img)
    d.rectangle([760, 180, 1750, 1250], fill=PANEL)
    ox, oy, pitch = 851, 301, 72
    for row in range(10):
        for col in range(2):
            x, y = ox + col * pitch, oy + row * pitch
            d.rectangle([x, y, x + 71, y + 71], fill=NAVY)
    for name, col in [("Omen of Amelioration", 0),
                      ("Omen of Bartering", 1)]:
        x, y = ox + col * pitch, oy + 9 * pitch
        icon = Image.open(ss.ICONS_DIR / manifest["items"][name]["file"]
                          ).convert("RGBA").resize((72, 72))
        img.paste(icon, (x, y), icon)
    region = img.crop((ox, oy + 9 * pitch, ox + 2 * pitch,
                       oy + 10 * pitch))
    img.paste(ImageEnhance.Brightness(region).enhance(0.65),
              (ox, oy + 9 * pitch))
    names, matrix, coarse, metas = ss.load_templates_with_meta(manifest)
    result = ss.scan_reward_window(
        img, names, matrix, price_lookup=lambda n: 0.1,
        coarse=coarse, template_meta=metas)
    found = {m["name"] for m in result["matches"]}
    print("favours bottom row found:", sorted(found))
    assert "Omen of Amelioration" in found, found
    assert "Omen of Bartering" in found, found
    print("reward favours bottom row regression PASS")


if __name__ == "__main__": test_reward_favours_bottom_row_omens()


def test_reward_window_geometries():
    """Ctrl+F reward pass across mechanic window geometries.

    Synthetic reward grids at stash/inventory/compact/large cell
    sizes and different screen positions (vendor left, choice
    center, loot center-left) with omen/currency/tablet/essence
    icons + empty navy + grey gear cells: scan_reward_window must
    recognize exactly the placed priced items, no false positives,
    one label slot per item (multi-geometry dedupe).
    """
    manifest = ss._load_manifest()
    if not manifest or len(manifest["items"]) < 100:
        print("SKIP reward geometries test: icons/ not populated")
        return
    from PIL import Image, ImageDraw
    names, matrix, coarse = ss.load_templates(manifest)
    cases = [
        # (geometry slot/pitch, origin, items)
        ((70, 68, 80, 90), (120, 220),
         ["Omen of Bartering", "Divine Orb", "Breach Tablet"]),
        ((70, 68, 70.5, 70), (900, 300),
         ["Chaos Orb", "Greater Essence of Haste", "Omen of Gambling"]),
        ((66, 66, 68, 68), (1500, 500),
         ["Exalted Orb", "Omen of Refreshment", "Breachstone"]),
        ((84, 84, 86, 86), (600, 700),
         ["Divine Orb", "Omen of Resurgence", "Abyss Tablet"]),
    ]
    for (sw, sh, px, py), (ox, oy), items in cases:
        img = Image.new("RGB", (3440, 1440), (18, 16, 14))
        d = ImageDraw.Draw(img)
        d.rectangle([ox - 60, oy - 60, ox + 900, oy + 500], fill=PANEL)
        for i, name in enumerate(items):
            x, y = int(ox + i * px), oy
            d.rectangle([x + 4, y + 4, x + sw - 5, y + sh - 5], fill=NAVY)
            icon = Image.open(
                ss.ICONS_DIR / manifest["items"][name]["file"]
            ).convert("RGBA").resize((sw - 16, sh - 16))
            img.paste(icon, (x + 8, y + 8), icon)
        # Empty navy + grey gear cells: must not false-positive.
        for j, fill in enumerate([NAVY, GREY, NAVY]):
            x, y = int(ox + j * px), int(oy + py)
            d.rectangle([x + 4, y + 4, x + sw - 5, y + sh - 5], fill=fill)
        result = ss.scan_reward_window(
            img, names, matrix, price_lookup=lambda n: 1.0,
            coarse=coarse)
        found = {m["name"] for m in result["matches"]}
        print(f"geometry {sw}x{sh}@{px}x{py} origin {(ox, oy)}: "
              f"found {sorted(found)} slots {len(result['slots'])}")
        assert found == set(items), (found, items)
        assert len(result["slots"]) == len(items), result["slots"]
    print("reward window geometries PASS")


if __name__ == "__main__": test_reward_window_geometries()


def test_all_uniques_and_inventory():
    """All-uniques DB + multi-cell match + fixed inventory grid.

    Manifest v4 must contain every unique category; a darkened
    Grip of Winter icon pasted over a 2x2 inventory footprint must
    match by name (gamma+margin matcher), currency in fixed
    inventory cells must match, and empty/grey cells must not
    false-positive as uniques.
    """
    manifest = ss._load_manifest()
    if not manifest or manifest.get("version", 1) < 4:
        print("SKIP uniques test: manifest v4 not downloaded")
        return
    cats = {m["category"] for m in manifest["items"].values()}
    for cat in ("UniqueWeapons", "UniqueArmours", "UniqueAccessories",
                "UniqueFlasks", "UniqueJewels", "UniqueCharms",
                "UniqueSanctumRelics", "UniqueTablets"):
        assert cat in cats, (cat, cats)
    names, matrix, coarse, metas = ss.load_templates_with_meta(manifest)
    assert len(names) == len(metas) > 1000, len(names)
    # Synthetic 3440x1440 inventory: fixed grid anchor cells.
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    from PIL import ImageDraw, ImageEnhance
    d = ImageDraw.Draw(img)
    # Paint the panel grid first (detect validates navy presence):
    # anchor x=3440-21-12*70.5, y=786, pitch 70.5 at 1440p.
    for r in range(5):
        for c in range(12):
            x, y = 2573 + c * 70.5, 786 + r * 70.5
            d.rectangle([x, y, x + 69, y + 69], fill=GREY,
                        outline=(120, 105, 70))
    # Occupied cells are navy in game; paint those before detect
    # (detect validates navy presence to confirm panel is open).
    for (r, c) in [(0, 0), (0, 5), (3, 3), (3, 4), (4, 3), (4, 4)]:
        x, y = 2573 + c * 70.5, 786 + r * 70.5
        d.rectangle([x, y, x + 69, y + 69], fill=NAVY)
    slots = ss.detect_inventory_slots(img)
    assert len(slots) == 60, slots
    # Navy occupied cells: currency (0,0), Grip 2x2 at (3,3),
    # empty navy (0,5), grey gear (4,0).
    def navy_cell(r, c):
        x, y, w, h = slots[r * 12 + c]
        d.rectangle([x, y, x + w - 1, y + h - 1], fill=NAVY)
        return x, y, w, h
    x, y, w, h = navy_cell(0, 0)
    icon = Image.open(ss.ICONS_DIR /
                      manifest["items"]["Chaos Orb"]["file"]
                      ).convert("RGBA").resize((w - 8, h - 8))
    img.paste(icon, (x + 4, y + 4), icon)
    for r in (3, 4):
        for c in (3, 4):
            navy_cell(r, c)
    x, y, w, h = slots[3 * 12 + 3]
    grip = Image.open(ss.ICONS_DIR /
                      manifest["items"]["Grip of Winter"]["file"]
                      ).convert("RGBA").resize((2 * w - 6, 2 * h - 6))
    grip = ImageEnhance.Brightness(grip).enhance(0.7)  # in-game dark
    img.paste(grip, (x + 3, y + 3), grip)
    navy_cell(0, 5)
    x, y, w, h = slots[4 * 12 + 0]
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=GREY)
    result = ss.scan_inventory(
        img, names, matrix, price_lookup=lambda n: 1.0,
        coarse=coarse, template_meta=metas)
    found = {m["name"] for m in result["matches"]}
    print("uniques/inventory found:", sorted(found),
          "occupied", result["occupied_cells"],
          "unmatched", result["unmatched_cells"])
    assert "Chaos Orb" in found, found
    assert "Grip of Winter" in found, found
    assert len(found) == 2, found  # no false positives
    print("all uniques + inventory PASS")


if __name__ == "__main__": test_all_uniques_and_inventory()


def test_unique_multi_cell_bar():
    """Multi-cell unique bar 0.60/0.14 (rare-shield false positive).

    Pierre's rare Aureate Targe false-matched as the 1x2 unique
    flask Opportunity at the old 0.55/0.12 bar (sub-footprint crop
    of the shield, wide margin). True multi-cell uniques on his
    screenshots score >=0.604 with margin >=0.154 (Grip of Winter,
    Liminal Coil, Dreadfist, Silverthorne, Jarngreipr).
    """
    manifest = ss._load_manifest()
    if not manifest or manifest.get("version", 1) < 4:
        print("SKIP unique bar test: manifest v4 not downloaded")
        return
    names, _matrix, _coarse, metas = ss.load_templates_with_meta(manifest)
    from PIL import ImageEnhance

    def icon_img(name, w, h, bright=0.55):
        icon = Image.open(ss.ICONS_DIR / manifest["items"][name]["file"]
                          ).convert("RGBA").resize((w - 6, h - 6))
        icon = ImageEnhance.Brightness(icon).enhance(bright)
        bg = Image.new("RGBA", (w, h), (8, 10, 38, 255))
        bg.paste(icon, (3, 3), icon)
        return bg.convert("RGB")

    # True positives: darkened in-game-style icons still match.
    for name, fp in [("Grip of Winter", (2, 2)),
                     ("Dreadfist", (2, 2)),
                     ("Jarngreipr", (2, 2)),
                     ("Silverthorne", (2, 2)),
                     ("Liminal Coil", (1, 3))]:
        crop = icon_img(name, fp[0] * 70, fp[1] * 70)
        hit = ss.match_unique(crop, names, metas, fp)
        assert hit is not None and hit[0] == name, (name, hit)
    # Rare-lookalike negatives: mirrored unique art (similar shape,
    # wrong item) must not match at any footprint.
    for name, fp in [("Silverthorne", (2, 2)),
                     ("Rise of the Phoenix", (2, 3)),
                     ("Grip of Winter", (2, 2))]:
        crop = icon_img(name, fp[0] * 70, fp[1] * 70).transpose(
            Image.FLIP_LEFT_RIGHT)
        assert ss.match_unique(crop, names, metas, fp) is None, name
    # Sub-footprint crop of a larger item (shield half as a flask):
    shield = icon_img("Rise of the Phoenix", 140, 210)
    assert ss.match_unique(shield.crop((70, 0, 140, 140)),
                           names, metas, (1, 2)) is None
    # Bar logic: a mid-score wide-margin multi-cell candidate (the
    # shield/Opportunity shape: ~0.57, margin ~0.17) is rejected,
    # a true-positive-shaped one (0.61/0.15) accepted, and 1x1
    # uniques keep the lower bar.
    orig = ss._unique_best
    try:
        ss._unique_best = lambda *a: ("Opportunity", 0.57, 0.40)
        assert ss.match_unique(None, names, metas, (1, 2)) is None
        assert ss.match_unique(None, names, metas, (1, 1)) is not None
        ss._unique_best = lambda *a: ("Grip of Winter", 0.61, 0.46)
        assert ss.match_unique(None, names, metas, (2, 2)) is not None
        ss._unique_best = lambda *a: ("Nightfall", 0.559, 0.427)
        assert ss.match_unique(None, names, metas, (2, 4)) is None
        # Flask bar 0.50/0.28 (Pierre's Ritual Blood of the
        # Warrior: 0.594 aligned on the downscaled shot, but
        # unaffordable Favours items render dimmed/desaturated
        # and live native score sat at/below the old 0.55 bar —
        # margin over the other 6 flasks stays runaway).
        # Same score with shield-like margin rejected above;
        # runaway margin accepted, incl. a dimmed 0.52.
        ss._unique_best = lambda *a: ("Blood of the Warrior",
                                      0.594, 0.204)
        assert ss.match_unique(None, names, metas, (1, 2)) is not None
        ss._unique_best = lambda *a: ("Blood of the Warrior",
                                      0.52, 0.20)
        assert ss.match_unique(None, names, metas, (1, 2)) is not None
        ss._unique_best = lambda *a: ("Blood of the Warrior",
                                      0.52, 0.30)
        assert ss.match_unique(None, names, metas, (1, 2)) is None
    finally:
        ss._unique_best = orig
    print("unique multi-cell bar PASS")


if __name__ == "__main__": test_unique_multi_cell_bar()


def test_reward_unique_flask():
    """Ritual Favours unique flask must be labeled.

    Regression 2026-12-19 (Pierre): Blood of the Warrior in the
    Favours window got no label while omens/gear around it did.
    Stacked causes: flask ceilings ~0.594 aligned (under the
    0.60 multi-cell bar, margin 0.39), navy-snap cells sat ~half
    a pitch above the item, score has a 1px alignment cliff, and
    the flask top cell false-matched as an uncut gem (0.706,
    level unread) blocking the candidate. Synthetic Favours
    column: darkened flask icon spanning 2 rows.
    """
    manifest = ss._load_manifest()
    if not manifest or len(manifest["items"]) < 100:
        print("SKIP reward flask test: icons/ not populated")
        return
    from PIL import Image, ImageDraw, ImageEnhance
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    d = ImageDraw.Draw(img)
    d.rectangle([760, 180, 1750, 1250], fill=PANEL)
    ox, oy, pitch = 851, 301, 72
    for row in range(8):
        for col in range(2):
            x, y = ox + col * pitch, oy + row * pitch
            d.rectangle([x, y, x + 71, y + 71], fill=NAVY)
    icon = Image.open(
        ss.ICONS_DIR / manifest["items"]["Blood of the Warrior"]["file"]
    ).convert("RGBA").resize((76, 152))
    # Unaffordable Favours rendering: dimmed AND desaturated
    # (cost 1,485 tribute vs Pierre's 956, 2026-12-19 — the
    # flask still missed live after the first flask fix).
    icon = ImageEnhance.Color(
        ImageEnhance.Brightness(icon).enhance(0.45)).enhance(0.35)
    img.paste(icon, (ox - 2, oy + 2 * pitch - 4), icon)
    names, matrix, coarse, metas = ss.load_templates_with_meta(manifest)
    result = ss.scan_reward_window(
        img, names, matrix, price_lookup=lambda n: 0.1,
        coarse=coarse, template_meta=metas)
    found = {m["name"] for m in result["matches"]}
    print("reward flask found:", sorted(found))
    assert "Blood of the Warrior" in found, found
    print("reward unique flask regression PASS")


if __name__ == "__main__": test_reward_unique_flask()


def test_reward_flask_contiguous_block_snap_pull():
    """Flask between adjacent uniques in one merged navy block.

    Regression 2026-12-19 (Pierre, live, after the desaturated-
    template flask fix; his uploaded folder was byte-identical to
    the latest build): Blood of the Warrior still unlabeled.
    Root cause was slot detection, not matching: the Favours
    items form one contiguous navy component, the raw split grid
    is perfectly aligned, but _refine_slots' navy snap maximizes
    navy interior and pulls the dark flask's slot ~half a cell
    toward neighbouring navy (true origin 851,502 -> snapped
    874,477 at 1440p). No candidate origin near the true
    top-left remained; the nearest candidate's initial flask
    score was 0.07, below the 0.30 alignment gate, so the wide
    flask alignment search never ran — while the true rect
    scores 0.52-0.54 with margin 0.34+. Fix: reward scan also
    keeps the raw unsnapped grid slots (detect_slots
    include_unsnapped). Synthetic contiguous block mirroring
    Pierre's Favours column.
    """
    manifest = ss._load_manifest()
    if not manifest or len(manifest["items"]) < 100:
        print("SKIP contiguous flask test: icons/ not populated")
        return
    from PIL import Image, ImageDraw, ImageEnhance
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    d = ImageDraw.Draw(img)
    d.rectangle([760, 180, 1750, 1250], fill=PANEL)
    ox, oy, pitch = 851, 358, 72
    d.rectangle([ox, oy, ox + 3 * pitch - 1, oy + 9 * pitch - 1],
                fill=NAVY)

    def paste(name, col, row, w, h, bright=0.55, desat=None):
        icon = Image.open(
            ss.ICONS_DIR / manifest["items"][name]["file"]
        ).convert("RGBA").resize((w, h))
        icon = ImageEnhance.Brightness(icon).enhance(bright)
        if desat:
            icon = ImageEnhance.Color(icon).enhance(desat)
        img.paste(icon, (ox + col * pitch, oy + row * pitch), icon)

    paste("Atziri's Disdain", 0, 0, 144, 144)
    paste("Blood of the Warrior", 0, 2, 72, 144,
          bright=0.45, desat=0.35)  # unaffordable dim/desat
    paste("Lochtonial Caress", 1, 2, 144, 144)
    paste("Vow of Naoma", 0, 4, 144, 216)
    paste("Grip of Winter", 0, 7, 144, 144)
    flask_origin = (ox, oy + 2 * pitch, pitch, pitch)
    snapped = ss.detect_slots(img, region=ss.REWARD_REGION,
                              geometry=(72.0, 72.0, 72.0, 72.0))
    union = ss.detect_slots(img, region=ss.REWARD_REGION,
                            geometry=(72.0, 72.0, 72.0, 72.0),
                            include_unsnapped=True)
    print("flask origin in snapped:", flask_origin in snapped,
          "in union:", flask_origin in union)
    assert flask_origin in union, union
    names, matrix, coarse, metas = ss.load_templates_with_meta(manifest)
    result = ss.scan_reward_window(
        img, names, matrix, price_lookup=lambda n: 0.1,
        coarse=coarse, template_meta=metas)
    found = {m["name"] for m in result["matches"]}
    print("contiguous flask found:", sorted(found))
    assert "Blood of the Warrior" in found, found
    assert "Lochtonial Caress" in found, found
    print("reward flask contiguous-block regression PASS")


if __name__ == "__main__": test_reward_flask_contiguous_block_snap_pull()


def test_reward_topleft_unique_zero_tribute():
    """Top-left unique at 0 tribute + rares not priced + star.

    Regression 2026-12-19 (Pierre video): Favours at 0 Tribute,
    every item dimmed/desaturated grey, labels in ~3s but the
    top-left 2x2 unique (Atziri's Disdain) got no label while
    flask/gloves/body/boots/omen did. Offline the true rect
    scores 0.70+ — live miss class: generic 1x1 hit inside the
    footprint blocking the unique candidate and/or first-kept
    twin dedupe dropping the true origin. Fixes: desaturated
    template variants for ALL uniques, reward-mode unique
    candidates override generic gear-cell hits, twin dedupe
    keeps best-initial. Pierre also asked: no rare-gear floor
    labels in reward scan (uniques + omens/stackables only,
    Ctrl+E for rares), star among those.
    """
    manifest = ss._load_manifest()
    if not manifest or len(manifest["items"]) < 100:
        print("SKIP zero-tribute test: icons/ not populated")
        return
    from PIL import Image, ImageDraw, ImageEnhance
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    d = ImageDraw.Draw(img)
    d.rectangle([760, 180, 1750, 1250], fill=PANEL)
    ox, oy, pitch = 851, 358, 72
    d.rectangle([ox, oy, ox + 3 * pitch - 1, oy + 10 * pitch - 1],
                fill=NAVY)

    def paste(name, col, row, w, h, bright=0.45, desat=0.35):
        icon = Image.open(
            ss.ICONS_DIR / manifest["items"][name]["file"]
        ).convert("RGBA").resize((w, h))
        # 0-tribute rendering: everything unaffordable.
        icon = ImageEnhance.Color(
            ImageEnhance.Brightness(icon).enhance(bright)).enhance(desat)
        img.paste(icon, (ox + col * pitch, oy + row * pitch), icon)

    paste("Atziri's Disdain", 0, 0, 144, 144)
    paste("Blood of the Warrior", 0, 2, 72, 144)
    paste("Lochtonial Caress", 1, 2, 144, 144)
    paste("Vow of Naoma", 0, 4, 144, 216)
    paste("Grip of Winter", 0, 7, 144, 144)
    paste("Omen of Amelioration", 0, 9, 72, 72,
          bright=0.8, desat=0.6)  # sparse art, ghost bar
    prices = {"Atziri's Disdain": 0.0032, "Blood of the Warrior": 0.0065,
              "Lochtonial Caress": 0.0037, "Vow of Naoma": 0.0037,
              "Grip of Winter": 0.0028, "Omen of Amelioration": 0.15}
    names, matrix, coarse, metas = ss.load_templates_with_meta(manifest)
    result = ss.scan_reward_window(
        img, names, matrix, price_lookup=lambda n: prices.get(n),
        coarse=coarse, template_meta=metas)
    found = {m["name"] for m in result["matches"]}
    print("zero-tribute found:", sorted(found))
    for want in prices:
        assert want in found, (want, found)
    # No label outside uniques/omens: every slot is priced from
    # the map above (a rare/floor label would be unpriced here
    # or a name outside the placed set).
    assert found <= set(prices), found
    import overlay
    specs = overlay.label_specs(
        result["slots"], {"chaos": 21.6, "exalted": 308},
        highlight_best=True)
    starred = [t for _x, _y, t, _c in specs if t.startswith("★")]
    print("starred:", starred)
    assert len(starred) == 1 and "chaos" in starred[0], specs
    print("reward top-left unique zero-tribute PASS")


if __name__ == "__main__": test_reward_topleft_unique_zero_tribute()


def test_reward_red_bg_gloves_and_offset_charm():
    """Red-background unique + upward-offset 1x1 charm.

    Regression 2026-12-19 (Pierre Favours, 1,423 tribute): missed
    top-left Empire's Grasp gloves on a dark-red background
    (~RGB 42,3,3 — navy-only slot detection never produced its
    cells, and navy-composited templates scored 0.39) and
    bottom-left Beira's Anguish charm whose art sits ~16px above
    its cell origin (0.26 at the detected cell, 0.72 aligned).
    Fixes: dark-red slot-bg detection + red->navy crop
    normalization, and a coarse+fine alignment search for reward
    1x1 uniques. Synthetic Favours column mirroring his layout.
    """
    manifest = ss._load_manifest()
    if not manifest or len(manifest["items"]) < 100:
        print("SKIP red-bg test: icons/ not populated")
        return
    from PIL import Image, ImageDraw, ImageEnhance
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    d = ImageDraw.Draw(img)
    d.rectangle([760, 180, 1750, 1250], fill=PANEL)
    ox, oy, pitch = 851, 358, 72
    d.rectangle([ox, oy, ox + 3 * pitch - 1, oy + 10 * pitch - 1],
                fill=NAVY)
    # Empire's Grasp 2x2 on dark red, dimmed/desaturated.
    d.rectangle([ox, oy, ox + 2 * pitch - 1, oy + 2 * pitch - 1],
                fill=(42, 3, 3))

    def paste(name, x, y, w, h, bright=0.55, desat=0.45):
        icon = Image.open(
            ss.ICONS_DIR / manifest["items"][name]["file"]
        ).convert("RGBA").resize((w, h))
        icon = ImageEnhance.Color(
            ImageEnhance.Brightness(icon).enhance(bright)).enhance(desat)
        img.paste(icon, (x, y), icon)

    paste("Empire's Grasp", ox, oy, 144, 144)
    paste("Painter's Servant", ox, oy + 3 * pitch, 144, 144)
    # Charm art shifted 16px above its row-9 cell origin.
    paste("Beira's Anguish", ox, oy + 9 * pitch - 16, 72, 72,
          bright=1.0, desat=1.0)
    paste("Omen of Bartering", ox + pitch, oy + 9 * pitch, 72, 72,
          bright=0.8, desat=0.6)
    prices = {"Empire's Grasp": 0.01, "Painter's Servant": 0.01,
              "Beira's Anguish": 0.01, "Omen of Bartering": 0.03}
    names, matrix, coarse, metas = ss.load_templates_with_meta(manifest)
    result = ss.scan_reward_window(
        img, names, matrix, price_lookup=lambda n: prices.get(n),
        coarse=coarse, template_meta=metas)
    found = {m["name"] for m in result["matches"]}
    print("red-bg/offset-charm found:", sorted(found))
    for want in prices:
        assert want in found, (want, found)
    assert found <= set(prices), found
    print("reward red-bg gloves + offset charm PASS")


if __name__ == "__main__": test_reward_red_bg_gloves_and_offset_charm()


def test_unique_tab_brown_slots_16x9_region():
    """Regression 2026-12-20 (Dimityr, Linux): Unique Collection
    tab scanned as empty. Owned-unique slots sit on brown/gold
    rarity background (not navy), the stash panel edge scales
    with screen height (0.262 of width cuts it on 16:9), and
    tall special-tab pages run below 0.72 of height. Synthetic
    1920x1080: brown slot at x=600 (>0.262*1920=503), y=850
    (>0.72*1080=778) must be detected; grey empty must not."""
    from PIL import ImageDraw
    img = Image.new("RGB", (1920, 1080), (18, 16, 14))
    d = ImageDraw.Draw(img)
    d.rectangle([20, 110, 680, 940], fill=PANEL)
    d.rectangle([100, 200, 151, 250], fill=NAVY)        # currency slot
    d.rectangle([600, 850, 651, 900], fill=(72, 46, 24))  # unique slot
    d.rectangle([300, 850, 351, 900], fill=GREY)        # empty slot
    slots = ss.detect_slots(img)
    assert any(abs(x - 600) <= 6 and abs(y - 850) <= 6
               for x, y, _w, _h in slots), slots
    assert any(abs(x - 100) <= 6 and abs(y - 200) <= 6
               for x, y, _w, _h in slots), slots
    assert not any(abs(x - 300) <= 6 and abs(y - 850) <= 6
                   for x, y, _w, _h in slots), slots
    print("unique-tab brown slot 16:9 region PASS")


if __name__ == "__main__": test_unique_tab_brown_slots_16x9_region()


def test_reward_geometry_caps():
    """Pierre 2026-12-20 log: reward scan 16.99s (geo0 matched 2,
    geo1 new=0, geos 2-5 added nothing) and 3-4s no-label scans
    with 293-378 false slots. Caps: stop after 2 geometries when
    matched + no-new, huge slot counts cap at 2 geometries, hard
    time budget bounds the rest."""
    from PIL import Image
    img = Image.new("RGB", (3440, 1440), (18, 16, 14))
    orig_detect, orig_scan = ss.detect_slots, ss.scan_slots
    calls = []
    try:
        # Huge false slots + matched geo0, nothing new geo1 ->
        # stop (2 calls): the 16.99s log shape.
        ss.detect_slots = lambda *a, **k: [(i * 10, 100, 72, 72)
                                           for i in range(300)]
        def fake_scan(img_, slots, *a, **k):
            calls.append(1)
            slots_out = [{"name": "Coat of Red",
                          "rect": (100 + i * 100, 100, 72, 72),
                          "score": 0.9, "unit_value": 1.0, "count": 1,
                          "total": 1.0, "unique": True}
                         for i in range(2)]
            return {"matches": [], "slots": slots_out,
                    "unrecognized_rects": [], "tried_rects": []}
        ss.scan_slots = fake_scan
        ss.scan_reward_window(img, [], None, lambda n: 1.0)
        assert len(calls) == 2, calls
        # Huge false-slot count, no matches -> cap at 2 geometries.
        calls.clear()
        ss.detect_slots = lambda *a, **k: [(i * 10, 100, 72, 72)
                                           for i in range(300)]
        ss.scan_slots = lambda *a, **k: calls.append(1) or {
            "matches": [], "slots": [],
            "unrecognized_rects": [(0, 0, 72, 72)], "tried_rects": []}
        ss.scan_reward_window(img, [], None, lambda n: 1.0)
        assert len(calls) == 2, calls
        # Time budget: slow geometries stop after budget exceeded.
        calls.clear()
        ss.detect_slots = lambda *a, **k: [(100, 100, 72, 72)]
        def slow_scan(*a, **k):
            calls.append(1)
            import time as _time
            _time.sleep(0.06)
            return {"matches": [], "slots": [],
                    "unrecognized_rects": [(0, 0, 72, 72)],
                    "tried_rects": []}
        ss.scan_slots = slow_scan
        ss.scan_reward_window(img, [], None, lambda n: 1.0,
                              time_budget=0.05)
        assert len(calls) == 1, calls
    finally:
        ss.detect_slots, ss.scan_slots = orig_detect, orig_scan


if __name__ == "__main__": test_reward_geometry_caps()


def test_inventory_grid_alignment_sparse():
    """image-6ff3cd49: sparse dark inventory (navy frac <0.03),
    true grid ~5px off anchor, Armourer's Scrap/Abyss Tablet
    row missed. Grid-line alignment must find the offset and
    panel presence must not require navy."""
    from PIL import ImageDraw
    img = Image.new("RGB", (3440, 1440), (12, 12, 16))
    d = ImageDraw.Draw(img)
    x0, y0, pitch = 2573 + 5, 786 + 5, 70.5
    for r in range(5):
        for c in range(12):
            x, y = x0 + c * pitch, y0 + r * pitch
            d.rectangle([x, y, x + pitch - 1, y + pitch - 1],
                        fill=(16, 18, 28), outline=(120, 105, 70))
    slots = ss.detect_inventory_slots(img)
    assert len(slots) == 60, slots
    assert abs(slots[0][0] - x0) <= 2, slots[0]
    assert abs(slots[0][1] - y0) <= 2, slots[0]
    # No panel: no grid lines, no navy -> [].
    assert ss.detect_inventory_slots(
        Image.new("RGB", (3440, 1440), (12, 12, 16))) == []
    # Navy world scenery (video c7b7): dark-blue fill, no grid
    # lines -> NOT a panel, however navy it is.
    assert ss.detect_inventory_slots(
        Image.new("RGB", (3440, 1440), (10, 14, 60))) == []
    print("inventory grid alignment PASS")


if __name__ == "__main__": test_inventory_grid_alignment_sparse()


def test_ocr_count_plausibility():
    """Regression 2026-12-20: 38x Greater Essence of Abrasion
    pill read 1.36 div = unit 0.01522 x count ~89 — OCR had
    inflated 38 to 89 and nothing validated it. OCR counts now
    cross-check digit templates: a digit that template-matches
    far worse than the best digit for its component is rejected
    (count falls through to next pass / 1, never an inflated
    stack total)."""
    import numpy as np
    from PIL import Image
    templates = ss._digit_templates()

    def cell_with_count(text):
        img = Image.new("RGB", (69, 67), (8, 10, 38))
        a = np.asarray(img).copy()
        x = 8
        for ch in text:
            glyph = templates[int(ch)].reshape(16, 12)
            small = np.asarray(Image.fromarray(
                (glyph * 255).astype(np.uint8)).resize(
                    (8, 14), Image.BILINEAR))
            ink = small > 110
            region = a[5:19, x:x + 8]
            region[ink] = (245, 245, 245)
            a[5:19, x:x + 8] = region
            x += 10
        return Image.fromarray(a)

    cell = cell_with_count("38")
    assert ss._ocr_count_plausible(cell, 38)
    assert not ss._ocr_count_plausible(cell, 89), "38->89 must reject"
    assert not ss._ocr_count_plausible(cell, 88)
    # Length mismatch / no components: accept (noise-digit and
    # blank-cell cases are guarded elsewhere).
    assert ss._ocr_count_plausible(cell, 138)
    assert ss._ocr_count_plausible(
        Image.new("RGB", (69, 67), (8, 10, 38)), 89)
    # End-to-end: plain OCR says 89, denoised says 38 -> 38 wins;
    # plain 89 with denoised silent -> rejected, count stays 1.
    cells = [cell]
    calls = []

    def fake_ocr(sheet):
        calls.append(1)
        if len(calls) == 1:
            return [("89", 30, 30, 50, 50)]
        if len(calls) == 2:
            return [("38", 30, 30, 50, 50)]
        return []

    # Force the OCR path (template reader unsure, as live).
    orig = ss.read_stack_count
    ss.read_stack_count = lambda cell: None
    try:
        counts = ss.ocr_stack_counts(cells, ocr_boxes_fn=fake_ocr,
                                     priority=[0])
    finally:
        ss.read_stack_count = orig
    assert counts == [38], counts
    print("ocr count plausibility regression PASS")
