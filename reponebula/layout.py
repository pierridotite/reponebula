"""3D positions for the map page, computed once at build time so the page stays fast.

Each branch is a ball. Its children sit inside it on a Fibonacci sphere, each with a radius in
proportion to the cube root of what it holds; the items of a leaf fill its ball, heaviest at the
centre. Deterministic: same tree, same picture.
"""
from __future__ import annotations

import math

GOLDEN = math.pi * (3 - math.sqrt(5))


def fibonacci_sphere(n: int) -> list[tuple[float, float, float]]:
    if n == 1:
        return [(0.0, 0.0, 0.0)]
    pts = []
    for i in range(n):
        y = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(max(0.0, 1 - y * y))
        a = GOLDEN * i
        pts.append((math.cos(a) * r, y, math.sin(a) * r))
    return pts


def place(tree: dict, weights: dict[str, float], radius: float = 1000.0):
    """Return ({branch id: (center, radius)}, {item id: (x, y, z)})."""
    branches: dict[str, tuple[tuple[float, float, float], float]] = {}
    points: dict[str, tuple[float, float, float]] = {}

    def visit(node, center, r):
        branches[node["id"]] = (center, r)
        children = node.get("children") or []
        if children:
            sizes = [max(c["size"], 1) for c in children]
            dirs = fibonacci_sphere(len(children))
            total = sum(s ** (1 / 3) for s in sizes)
            shell = 0.0 if len(children) == 1 else 0.6
            for c, s, d in zip(children, sizes, dirs):
                cr = r * min(0.55, 1.9 * s ** (1 / 3) / total) if len(children) > 1 else r * 0.8
                visit(c, tuple(center[k] + d[k] * r * shell for k in range(3)), cr)
            return
        ids = node.get("items", [])
        n = len(ids)
        for i, iid in enumerate(ids):  # leaf items come heaviest first
            if n == 1:
                points[iid] = center
                continue
            y = 1 - 2 * (i + 0.5) / n
            ring = math.sqrt(max(0.0, 1 - y * y))
            a = GOLDEN * i
            depth = r * 0.85 * ((i + 0.5) / n) ** (1 / 3)
            points[iid] = (center[0] + math.cos(a) * ring * depth,
                           center[1] + y * depth,
                           center[2] + math.sin(a) * ring * depth)

    visit(tree, (0.0, 0.0, 0.0), radius)
    return branches, points


def site_data(nebula: dict, now_iso: str | None = None) -> dict:
    """Compact data for the 3D page: one array per item, positions included."""
    from datetime import datetime, timezone
    now = datetime.fromisoformat(now_iso) if now_iso else datetime.now(timezone.utc)
    items = nebula["items"]
    index = {it["id"]: i for i, it in enumerate(items)}
    branches, points = place(nebula["tree"], {it["id"]: it["weight"] for it in items})

    flat, leaf_of = [], {}

    def walk(node, parent):
        bi = len(flat)
        (cx, cy, cz), r = branches[node["id"]]
        flat.append({"id": node["id"], "label": node["label"], "parent": parent, "size": node["size"],
                     "terms": node.get("terms", []), "c": [round(cx, 1), round(cy, 1), round(cz, 1)],
                     "r": round(r, 1)})
        for iid in node.get("items", []):
            leaf_of[iid] = bi
        for ch in node.get("children", []):
            walk(ch, bi)

    walk(nebula["tree"], -1)

    near: dict[int, list[int]] = {}
    for link in nebula["links"]:
        a, b = index.get(link["source"]), index.get(link["target"])
        if a is None or b is None:
            continue
        for x, y in ((a, b), (b, a)):
            lst = near.setdefault(x, [])
            if len(lst) < 5:
                lst.append(y)

    kinds = ["repo", "skill", "mcp", "list"]
    rows = []
    for i, it in enumerate(items):
        x, y, z = points.get(it["id"], (0.0, 0.0, 0.0))
        pushed = it.get("pushed")
        idle = (now - datetime.fromisoformat(pushed.replace("Z", "+00:00"))).days if pushed else 9999
        card = it.get("card") or {}
        rows.append([
            it["name"], kinds.index(it["kind"]), it.get("stars", 0), it["weight"], leaf_of.get(it["id"], 0),
            round(x, 1), round(y, 1), round(z, 1), idle, int(bool(it["signals"].get("license"))),
            (card.get("summary") or it.get("description", ""))[:220], " ".join(it.get("topics", [])[:8]),
            it.get("forks", 0), it["signals"]["stars_per_week"], it.get("language") or "",
            near.get(i, []), [p.replace("SKILL.md", "").strip("/") for p in it.get("skills", [])[:6]],
            card.get("useful_for", []),
        ])
    return {
        "version": nebula["version"], "built": nebula["built"], "counts": nebula["counts"], "kinds": kinds,
        "fields": ["name", "kind", "stars", "weight", "branch", "x", "y", "z", "idle_days", "open_license",
                   "summary", "topics", "forks", "stars_per_week", "language", "near", "skills", "useful_for"],
        "branches": flat, "items": rows,
    }
