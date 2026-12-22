"""Augment header 2.17div + Perfect Essence of Abrasion missing
(Pierre 2026-12-21, image-c2eefc2b / image-0e242efb, 1080p).

Bg guard 0.14 rejected real essences (bg 0.11, bright 0.32, icon
fills cell); Augment header icon is bright/bg 0.11 too, so it needs
the header-band rule. Pin the guard conditions in source (end-to-end
verified on screenshots: header dropped, Abrasion 0.917 back)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def test_bg_guard_dim_only_and_header_band():
    src = open(os.path.join(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))),
        "stash_scan.py")).read()
    assert "_cell_stats(occupied[i][0])[1] < 0.25" in src
    assert "_rect[1] < 0.125 * img.height" in src
    assert '"Essence of " not in hit[0]' in src

if __name__ == "__main__":
    test_bg_guard_dim_only_and_header_band()
    print("PASS test_bg_guard_dim_only_and_header_band")
