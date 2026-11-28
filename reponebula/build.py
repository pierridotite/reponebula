"""Turn collected items into the nebula: weights, vectors, tree, cross links."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .text import Vocab, tokens
from .tree import build as build_tree
from .tree import neighbours
from .weight import signals, weight


def item_text(it: dict) -> str:
    name = it["name"].split("/")[-1]
    card = it.get("card") or {}
    parts = [name, name, it.get("description", ""), " ".join(it.get("topics", [])) * 2,
             it.get("language") or "", " ".join(it.get("themes", [])), it.get("mcp_name") or "",
             card.get("summary", ""), " ".join(card.get("useful_for", [])), card.get("category", "")]
    if it.get("skills"):
        parts.append(" ".join(p.replace("/SKILL.md", "").split("/")[-1] for p in it["skills"]))
    return " ".join(parts)


def build(items: list[dict], history: dict | None = None, now: datetime | None = None,
          tree_opts: dict | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    history = history or {}
    items = [dict(it) for it in items]
    for it in items:
        it["signals"] = signals(it, history.get(it["id"]), now)
        it["weight"] = weight(it["signals"])
    docs = [tokens(item_text(it)) for it in items]
    vocab = Vocab(docs)
    vectors = [vocab.vector(d) for d in docs]
    for it, v in zip(items, vectors):
        it["vector"] = {t: round(x, 4) for t, x in sorted(v.items(), key=lambda p: -p[1])[:30]}
    tree = build_tree(items, vectors, **(tree_opts or {}))
    links = neighbours(items, vectors)
    return {
        "version": __version__,
        "built": now.isoformat(timespec="seconds"),
        "counts": {k: sum(1 for it in items if it["kind"] == k) for k in ("repo", "skill", "mcp")},
        "items": sorted(items, key=lambda it: -it["weight"]),
        "tree": tree,
        "links": links,
        "idf": {t: round(x, 4) for t, x in sorted(vocab.idf.items())},
    }


def update_history(history: dict, items: list[dict], now: datetime) -> dict:
    """Keep last week's star count so momentum is measured, not guessed."""
    out = dict(history)
    for it in items:
        prev = history.get(it["id"])
        if not prev or (now - datetime.fromisoformat(prev["seen"])).days >= 6:
            out[it["id"]] = {"stars": it.get("stars", 0), "seen": now.isoformat(timespec="seconds")}
    return out


def site_view(nebula: dict) -> dict:
    """Lighter copy for the web page: no vectors, no idf, shorter centroids."""
    def strip(node):
        n = {k: v for k, v in node.items() if k not in ("centroid", "children")}
        if "children" in node:
            n["children"] = [strip(c) for c in node["children"]]
        return n
    keep = ("id", "name", "url", "kind", "description", "topics", "language", "stars", "forks",
            "license", "created", "pushed", "weight", "signals", "themes", "skills", "mcp_name", "card")
    return {"version": nebula["version"], "built": nebula["built"], "counts": nebula["counts"],
            "items": [{k: it[k] for k in keep if k in it} for it in nebula["items"]],
            "tree": strip(nebula["tree"]), "links": nebula["links"]}


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=False, ensure_ascii=False) + "\n")
