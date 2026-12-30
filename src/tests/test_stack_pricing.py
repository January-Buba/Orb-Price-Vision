"""Printed reward lines and clipboard stacks, independent of Windows OCR."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from item_parser import parse_item
from screen_scan import group_ocr_boxes, match_lines

PRICES = {"Chaos Orb": 0.25, "Greater Chaos Orb": 2.5}


@pytest.mark.parametrize("line,count", [
    ("3xGreater Chaos Orb", 3),
    ("Greater Chaos Orbx3", 3),
    ("×3Greater Chaos Orb", 3),
    ("Большая сфера хаосах5", 5),
    ("5ХБольшая сфера хаоса", 5),
    ("Большая сфера хаоса х1\u202f234", 1234),
    ("1\xa0234× Большая сфера хаоса", 1234),
    ("Greater Chaos Orb (x1,234)", 1234),
    ("1,234x Greater Chaos Orb", 1234),
    ("Greater Chaos Orb x1 234", 1234),
])
def test_printed_tier_and_stack(line, count):
    hit, = match_lines([(line, 20, 40, 260, 18)], PRICES)
    assert hit["name"] == "Greater Chaos Orb"
    assert hit["count"] == count
    assert hit["total"] == 2.5 * count
    assert hit["rect"] == (20, 40, 260, 18)


def test_grouped_words_keep_separate_rows_and_totals():
    lines = group_ocr_boxes([
        ("1", 10, 10, 8, 18), ("234x", 21, 10, 40, 18),
        ("Chaos", 66, 10, 50, 18), ("Orb", 120, 10, 30, 18),
        ("3xGreater", 10, 60, 82, 18), ("Chaos", 98, 60, 50, 18),
        ("Orb", 153, 60, 30, 18),
    ])
    hits = match_lines(lines, PRICES)
    assert [(h["name"], h["total"]) for h in hits] == [
        ("Chaos Orb", 308.5), ("Greater Chaos Orb", 7.5)]


@pytest.mark.parametrize("line", [
    "2.5x Chaos Orb", "Chaos Orb x2,5", "Chaos Orb 12x12",
    "Chaos Orb x1234567", "Chaos Orb 7/10x", "Chaos Orb Box3",
    "Chaos Orb 2 x 3", "Chaos Orb x1 234 567", "1 234 567x Chaos Orb",
    "Chaos Orb 3xDamage", "Chaos Orb x1,234,567",
])
def test_no_partial_or_unrelated_multiplier(line):
    hit, = match_lines([line], PRICES)
    assert hit["count"] == 1
    assert hit["total"] == .25


@pytest.mark.parametrize("amount", ["1,234", "1\u202f234", "1 234", "1234"])
def test_clipboard_grouped_numbers(amount):
    text = ("Item Class: Currency\nRarity: Currency\nGreater Chaos Orb\n"
            f"--------\nStack Size: {amount} / 5,000")
    item = parse_item(text)
    assert item.stack_size == 1234
    assert item.market_name == "Greater Chaos Orb"
    assert item.raw == text


@pytest.mark.parametrize("amount", ["1,5", "1 23", "3.5", "0"])
def test_invalid_clipboard_count_is_not_inflated(amount):
    for header in ("Stack Size", "Размер стопки"):
        text = ("Item Class: Currency\nRarity: Currency\nChaos Orb\n"
                f"--------\n{header}: {amount}/5000")
        assert parse_item(text) is None


def test_single_items_vote_against_spurious_ocr_counts():
    from stash_scan import _counts_from_boxes
    # Three repeated rows. The third column has two separate digit boxes.
    boxes = []
    for row, readings in enumerate([("1", "11"), ("11", "1"), ("1", "11")]):
        for col, value in enumerate(readings):
            boxes.append((value, col * 100 + 5, row * 50 + 5, 15, 20))
    boxes.extend([("5", 220, 5, 10, 20), ("6", 205, 5, 10, 20)])
    prepped = [(i, None) for i in range(3)]
    found = _counts_from_boxes(boxes, prepped, 100, 50, 3, 1)
    assert found.get(0, 1) == 1
    assert found[1] == 11
    assert found[2] == 65


@pytest.mark.parametrize("parts", [("7/10",), ("7", "/", "10"), ("2.5",)])
def test_ocr_does_not_concatenate_fractions(parts):
    from stash_scan import _counts_from_boxes
    boxes = [(value, 5 + 15 * i, 5, 12, 20) for i, value in enumerate(parts)]
    assert not _counts_from_boxes(boxes, [(0, None)], 100, 50, 1, 1)


def test_fallback_only_retries_unread_slots(monkeypatch):
    from PIL import Image
    import stash_scan as scan
    cells = [Image.new("RGB", (69, 67), (8, 10, 38)) for _ in range(2)]
    sheets = iter([[("1", 30, 30, 20, 50), ("1", 30, 158, 20, 50)], [], [], []])
    monkeypatch.setattr(scan, "_ocr_stack_count", lambda cell, **kw: 42)
    assert scan.ocr_stack_counts(cells, lambda sheet: next(sheets), priority=[0, 1]) == [1, 42]
