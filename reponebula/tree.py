"""Arrange items into a tree of branches, with cross links between close neighbours.

Recursive spherical k-means on TF-IDF vectors. Deterministic: same input, same tree.
"""
from __future__ import annotations

import math
import random

from .text import Vector, cosine, mean, shared_terms, top_terms


def _kmeans(vectors: list[Vector], k: int, seed: int, rounds: int = 15) -> list[int]:
    rng = random.Random(seed)
    n = len(vectors)
    # k-means++ start
    centers = [vectors[rng.randrange(n)]]
    while len(centers) < k:
        d = [1.0 - max(cosine(v, c) for c in centers) for v in vectors]
        total = sum(d)
        if total <= 1e-12:
            break
        r, acc = rng.random() * total, 0.0
        for i, x in enumerate(d):
            acc += x
            if acc >= r:
                centers.append(vectors[i])
                break
    assign = [0] * n
    for _ in range(rounds):
        new = [max(range(len(centers)), key=lambda j: (cosine(v, centers[j]), -j)) for v in vectors]
        if new == assign and _ > 0:
            break
        assign = new
        for j in range(len(centers)):
            members = [vectors[i] for i in range(n) if assign[i] == j]
            if members:
                centers[j] = mean(members)
    return assign


def build(items: list[dict], vectors: list[Vector], leaf_max: int = 10, max_children: int = 6,
          max_depth: int = 4, seed: int = 7) -> dict:
    """Return the root node. Leaves list item ids; every node has a label and a centroid."""
    weights = [0.2 + it["weight"] for it in items]

    def node(idx: list[int], depth: int, path: str, parent_terms: set[str]) -> dict:
        centroid = mean([vectors[i] for i in idx], [weights[i] for i in idx])
        terms = top_terms(centroid, 3, parent_terms)
        n = {
            "id": path,
            "label": "All" if path == "0" else (" / ".join(terms[:2]) or "misc"),
            "terms": terms,
            "size": len(idx),
            "mass": round(sum(items[i]["weight"] for i in idx), 3),
            "centroid": {t: round(x, 4) for t, x in sorted(centroid.items(), key=lambda p: -p[1])[:40]},
        }
        if len(idx) <= leaf_max or depth >= max_depth:
            n["items"] = [items[i]["id"] for i in sorted(idx, key=lambda i: (-items[i]["weight"], items[i]["id"]))]
            return n
        k = min(max_children, max(2, math.ceil(len(idx) / leaf_max)))
        assign = _kmeans([vectors[i] for i in idx], k, seed + depth)
        groups: dict[int, list[int]] = {}
        for pos, g in enumerate(assign):
            groups.setdefault(g, []).append(idx[pos])
        if len(groups) < 2:  # could not split: keep as a leaf
            n["items"] = [items[i]["id"] for i in idx]
            return n
        ordered = sorted(groups.values(), key=lambda g: -sum(items[i]["weight"] for i in g))
        n["children"] = [node(g, depth + 1, f"{path}.{c}", parent_terms | set(terms[:1]))
                         for c, g in enumerate(ordered)]
        return n

    return node(list(range(len(items))), 0, "0", set())


def neighbours(items: list[dict], vectors: list[Vector], k: int = 4, floor: float = 0.18,
               probe_terms: int = 6, max_postings: int = 3000) -> list[dict]:
    """Cross links: each item to its k closest items above a similarity floor.

    Candidates come from an inverted index on each item's strongest terms, so the cost grows
    with the number of items sharing a term, not with the square of the map.
    """
    strongest = [[t for t, _ in sorted(v.items(), key=lambda p: (-p[1], p[0]))[:probe_terms]] for v in vectors]
    postings: dict[str, list[int]] = {}
    for i, terms in enumerate(strongest):
        for t in terms:
            postings.setdefault(t, []).append(i)
    for plist in postings.values():
        plist.sort(key=lambda j: -items[j].get("weight", 0))
    links = {}
    for i, a in enumerate(vectors):
        cand: set[int] = set()
        for t in strongest[i]:
            plist = postings.get(t, [])
            # very common terms: keep only the heaviest items that carry them
            cand.update(plist if len(plist) <= max_postings else plist[:max_postings])
        cand.discard(i)
        scored = sorted(((cosine(a, vectors[j]), j) for j in cand), reverse=True)[:k]
        for s, j in scored:
            if s < floor:
                continue
            key = tuple(sorted((items[i]["id"], items[j]["id"])))
            if key not in links:
                links[key] = {"source": key[0], "target": key[1], "similarity": round(s, 3),
                              "because": shared_terms(a, vectors[j], 3)}
    return sorted(links.values(), key=lambda l: (-l["similarity"], l["source"], l["target"]))


def walk(node: dict):
    yield node
    for c in node.get("children", []):
        yield from walk(c)
