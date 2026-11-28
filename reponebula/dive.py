"""Answer a request by diving down the tree, branch by branch, to the best leaves."""
from __future__ import annotations

from .text import Vocab, cosine, shared_terms, tokens

# How close two branches must score before the dive explores both.
TIE_MARGIN = 0.15


def _branch_score(query, node) -> float:
    return cosine(query, node["centroid"])


def dive(nebula: dict, request: str, top: int = 8, kinds: set[str] | None = None,
         min_stars: int = 0, beam: int = 2) -> dict:
    items = {it["id"]: it for it in nebula["items"]}
    vocab = Vocab([])
    vocab.idf = nebula["idf"]
    vocab.default_idf = max(nebula["idf"].values(), default=1.0)
    query = vocab.vector(tokens(request))
    if not query:
        return {"request": request, "paths": [], "picks": []}

    frontier = [(nebula["tree"], [nebula["tree"]["label"]])]
    leaves = []
    while frontier:
        node, path = frontier.pop(0)
        children = node.get("children")
        if not children:
            leaves.append((node, path))
            continue
        scored = sorted(((_branch_score(query, c), c) for c in children), key=lambda p: -p[0])
        best = scored[0][0]
        for s, c in scored[:beam]:
            if s >= best - TIE_MARGIN * max(best, 1e-9) and s > 0:
                frontier.append((c, path + [c["label"]]))
        if best <= 0:  # nothing matches below: stay here and rank everything under this node
            leaves.append((node, path))

    picks = []
    seen = set()
    for leaf, path in leaves:
        for iid in _ids_under(leaf):
            if iid in seen:
                continue
            seen.add(iid)
            it = items[iid]
            if kinds and it["kind"] not in kinds:
                continue
            if it.get("stars", 0) < min_stars:
                continue
            sim = cosine(query, it["vector"])
            if sim <= 0:
                continue
            score = 0.7 * sim + 0.3 * it["weight"]
            picks.append({
                "id": iid, "name": it["name"], "url": it["url"], "kind": it["kind"],
                "stars": it.get("stars", 0), "stars_per_week": it["signals"]["stars_per_week"],
                "score": round(score, 4), "similarity": round(sim, 3), "weight": it["weight"],
                "branch": " > ".join(path),
                "why": _why(query, it, sim),
                "summary": (it.get("card") or {}).get("summary") or it.get("description", ""),
            })
    picks.sort(key=lambda p: (-p["score"], p["id"]))
    return {"request": request, "paths": [" > ".join(p) for _, p in leaves], "picks": picks[:top]}


def _ids_under(node):
    if "items" in node:
        yield from node["items"]
    for c in node.get("children", []):
        yield from _ids_under(c)


def _why(query, it, sim) -> str:
    terms = shared_terms(query, it["vector"], 3)
    parts = []
    if terms:
        parts.append("matches " + ", ".join(terms))
    parts.append(f"{it.get('stars', 0):,} stars")
    if it["signals"]["stars_per_week"] >= 5:
        parts.append(f"+{it['signals']['stars_per_week']:.0f} stars/week")
    return "; ".join(parts)
