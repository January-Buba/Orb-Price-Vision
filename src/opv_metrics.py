"""Bounded in-memory timings. Never record item or screen data."""
from collections import defaultdict, deque
from contextlib import contextmanager
from statistics import median
from threading import Lock
from time import perf_counter

_lock = Lock()
_samples = defaultdict(lambda: deque(maxlen=100))


@contextmanager
def measure(name):
    start = perf_counter()
    status = {"hit": False}
    yield status
    elapsed = (perf_counter() - start) * 1000
    with _lock:
        _samples[name].append((elapsed, status["hit"]))


def summary(name):
    with _lock:
        rows = list(_samples.get(name, ()))
    if not rows:
        return "—"
    times = sorted(t for t, _ in rows)
    p95 = times[(95 * len(times) - 1) // 100]
    return f"{median(times):.2f} / {p95:.2f} ms   ·   {sum(hit for _, hit in rows)}/{len(rows)}"
