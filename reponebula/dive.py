"""Answer a request by diving down the tree, branch by branch, to the best leaves."""
from __future__ import annotations

import re

from .synonyms import related
from .text import Vocab, cosine, normalize, shared_terms, tokens

# How close two branches must score before the dive explores both.
TIE_MARGIN = 0.5
# Score bonus for items inside the branches the dive chose.
BRANCH_BONUS = 0.05
# Curated lists only come back when asked for, so they never push tools out of the picks.
LIST_WORDS = {"list", "awesome"}
# Weight of the synonyms a request pulls in (see synonyms.py), against 1 for its own words.
SYN_WEIGHT = 0.3


def expand(vocab: Vocab, words: list[str]):
    """Query vector from the request words, plus their synonyms at a lower weight."""
    base = vocab.vector(words)
    own = set(words)
    extra = sorted({r for w in own for r in related(w)} - own)
    extra = [t for t in extra if t in vocab.idf]
    if not base or not extra:
        return base
    ext = vocab.vector(extra)
    q = dict(base)
    for t, x in ext.items():
        q[t] = q.get(t, 0.0) + SYN_WEIGHT * x
    return normalize(q)


def _branch_score(query, node) -> float:
    return cosine(query, node["centroid"])


def dive(nebula: dict, request: str, top: int = 8, kinds: set[str] | None = None,
         min_stars: int = 0, beam: int = 3) -> dict:
    items = {it["id"]: it for it in nebula["items"]}
    vocab = Vocab([])
    vocab.idf = nebula["idf"]
    vocab.default_idf = max(nebula["idf"].values(), default=1.0)
    words = tokens(request)
    query = expand(vocab, words)
    raw = {w.rstrip("s") for w in re.findall(r"[a-z]+", request.lower())}
    wants_lists = bool(LIST_WORDS & raw)
    if kinds is None:
        kinds = {"list"} if wants_lists else {"repo", "skill", "mcp"}
    if kinds == {"list"}:  # lists are few and spread over every branch: rank them all
        query = expand(vocab, [w for w in words if w not in LIST_WORDS]) or query
    if not query:
        return {"request": request, "paths": [], "picks": []}

    frontier = [] if kinds == {"list"} else [(nebula["tree"], [nebula["tree"]["label"]])]
    leaves = [(nebula["tree"], [nebula["tree"]["label"]])] if not frontier else []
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

    # The dive names the branches; every item is still scored, and those inside the chosen
    # branches get a small bonus, so a good tool filed in a neighbouring branch is not lost.
    in_dive = {iid for leaf, _ in leaves for iid in _ids_under(leaf)}
    paths = _leaf_paths(nebula["tree"])
    picks = []
    for iid, it in items.items():
        if kinds and it["kind"] not in kinds:
            continue
        if it.get("stars", 0) < min_stars:
            continue
        sim = cosine(query, it["vector"])
        if sim <= 0:
            continue
        score = 0.7 * sim + 0.3 * it["weight"] + (BRANCH_BONUS if iid in in_dive else 0.0)
        picks.append({
            "id": iid, "name": it["name"], "url": it["url"], "kind": it["kind"],
            "stars": it.get("stars", 0), "stars_per_week": it["signals"]["stars_per_week"],
            "score": round(score, 4), "similarity": round(sim, 3), "weight": it["weight"],
            "branch": paths.get(iid, ""),
            "why": _why(query, it, sim),
            "summary": (it.get("card") or {}).get("summary") or it.get("description", ""),
        })
    picks.sort(key=lambda p: (-p["score"], p["id"]))
    return {"request": request, "paths": [" > ".join(p) for _, p in leaves], "picks": picks[:top]}


def _leaf_paths(tree) -> dict[str, str]:
    out = {}

    def visit(node, path):
        path = path + [node["label"]]
        for iid in node.get("items", []):
            out[iid] = " > ".join(path)
        for c in node.get("children", []):
            visit(c, path)

    visit(tree, [])
    return out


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
