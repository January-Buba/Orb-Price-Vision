"""Bounded local history of first-page seller medians."""
from dataclasses import dataclass
import json
import math
from statistics import median
import threading
import time
import storage

DAY=86400
LIMIT=2048
_lock=threading.Lock()


def series(league,query):
    # The order of AND filters has no effect on a search.
    groups=[dict(group,filters=sorted(group["filters"],key=lambda f:f["id"]))
            for group in query.get("stats",[])]
    return storage.key(json.dumps([league,dict(query,stats=groups)],sort_keys=True))


@dataclass(frozen=True)
class Sample:
    stamp: int
    median: float
    count: int
    confidence: int | None = None
    partial: bool = False
    minimum: float | None = None
    average: float | None = None

    def change(self, previous):
        """Percentage change in asking prices, never a forecast."""
        return (self.median - previous.median) / previous.median * 100

    def reliability(self, previous):
        """Only report confidence supported by both observations."""
        if self.confidence is None or previous.confidence is None:
            return None
        if self.partial or previous.partial or min(self.count, previous.count) < 4:
            return 0
        return min(self.confidence, previous.confidence)


def _read(now):
    rows = storage.read(storage.HOME / "market-history.json", [])
    # Legacy rows end after the count (5) or the minimum and mean (7).
    valid = [r for r in rows if isinstance(r, list) and len(r) in (5, 7, 9)
             and isinstance(r[0], str) and isinstance(r[1], str)
             and type(r[2]) is int and now - 30 * DAY <= r[2] <= now
             and type(r[3]) in (int, float) and 0 < r[3] < 1e20
             and type(r[4]) is int and r[4] > 0
             and all(type(x) in (int, float) and 0 < x < 1e20 for x in r[5:7])
             and (len(r) < 9 or (type(r[7]) is int and 0 <= r[7] <= 2
                                 and type(r[8]) is bool))]
    return sorted(valid, key=lambda row: row[2])


def record(key, bands, now=None, *, partial=False):
    now = int(time.time() if now is None else now)
    points = []
    for unit, band in bands:
        if not band.used or not math.isfinite(band.middle) or band.middle <= 0:
            continue
        row = [key, unit, now, band.middle, band.used]
        if getattr(band, "minimum", None) and getattr(band, "average", None):
            row.extend([band.minimum, band.average])
            if getattr(band, "confidence", None) is not None:
                row.extend([band.confidence, partial])
        points.append(row)
    if not points:
        return
    with _lock:
        rows = [r for r in _read(now) if not (
            r[2] // 900 == now // 900 and any(r[:2] == p[:2] for p in points))]
        storage.write(storage.HOME / "market-history.json", (rows + points)[-LIMIT:])


def timeline(key, days=30, now=None):
    now = int(time.time() if now is None else now)
    groups = {}
    for row in _read(now):
        k, unit, stamp, value, count = row[:5]
        if k == key and stamp >= now - days * DAY:
            groups.setdefault(unit, []).append(Sample(stamp, value, count, *row[7:],
                minimum=row[5] if len(row)>=7 else None, average=row[6] if len(row)>=7 else None))
    return groups


def lookup(key, days=30, now=None):
    return {unit: [(p.stamp, p.median, p.count) for p in points]
            for unit, points in timeline(key, days, now).items()}


def latest(key,now=None):
    """Only reuse the latest matching league and query, at most seven days old."""
    now=int(time.time() if now is None else now)
    if not key:return []
    rows=[r for r in _read(now) if r[0]==key and r[2]>=now-7*DAY]
    stamp=max((r[2] for r in rows),default=None)
    return [r[1:7] for r in rows if r[2]==stamp]


def local_reference(points,now=None):
    """Robust baseline from distinct recent time bins, never mixed currencies."""
    if not points:return None
    now=int(time.time() if now is None else now)
    recent=[p for p in points if now-DAY<=p.stamp<=now and
            p.count>=4 and p.confidence and not p.partial][-12:]
    if len(recent)<3:return None
    center=median(p.median for p in recent)
    # Withhold the baseline when the typical dispersion is too high.
    if median(abs(p.median-center) for p in recent) > .25*center:return None
    return center,len(recent)
