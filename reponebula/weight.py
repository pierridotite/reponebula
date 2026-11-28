"""How much an item weighs on the map: traction, momentum, activity, reuse."""
from __future__ import annotations

import math
from datetime import datetime, timezone

OPEN_LICENSES = {
    "mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "mpl-2.0", "unlicense",
    "gpl-2.0", "gpl-3.0", "lgpl-2.1", "lgpl-3.0", "agpl-3.0", "0bsd", "cc0-1.0",
}

# Share of each signal in the final weight. Sum is 1.
SHARES = {"stars": 0.40, "momentum": 0.25, "activity": 0.20, "forks": 0.05, "license": 0.10}


def _days_since(iso: str | None, now: datetime) -> float:
    if not iso:
        return 3650.0
    t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return max((now - t).total_seconds() / 86400.0, 0.0)


def momentum(item: dict, previous: dict | None, now: datetime) -> float:
    """Stars gained per week. Uses last snapshot when known, else lifetime average."""
    stars = item.get("stars", 0)
    if previous and previous.get("stars") is not None and previous.get("seen"):
        days = _days_since(previous["seen"], now)
        if days >= 1:
            return max(stars - previous["stars"], 0) * 7.0 / days
    age = max(_days_since(item.get("created"), now), 7.0)
    return stars * 7.0 / age


def signals(item: dict, previous: dict | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    m = momentum(item, previous, now)
    idle = _days_since(item.get("pushed"), now)
    return {
        "stars": min(math.log10(1 + item.get("stars", 0)) / 5.0, 1.0),  # 100k stars = 1
        "momentum": min(math.log10(1 + m) / 3.0, 1.0),  # 1000 stars/week = 1
        "activity": math.exp(-idle / 120.0),  # pushed today = 1, four months idle = 0.37
        "forks": min(math.log10(1 + item.get("forks", 0)) / 4.0, 1.0),
        "license": 1.0 if (item.get("license") or "").lower() in OPEN_LICENSES else 0.0,
        "stars_per_week": round(m, 1),
    }


def weight(sig: dict) -> float:
    return round(sum(SHARES[k] * sig[k] for k in SHARES), 4)
