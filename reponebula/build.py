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

KINDS = ("repo", "skill", "mcp", "list")


LIST_TOPICS = {"awesome", "awesome-list", "awesome-lists", "curated-list"}
LIST_PHRASES = ("curated list", "awesome list", "list of awesome", "collection of awesome", "curated resources")


def is_list(it: dict) -> bool:
    """Curated lists and link collections: useful to browse, but not tools to install."""
    name = it["name"].split("/")[-1].lower()
    desc = (it.get("description") or "").lower()
    topics = set(it.get("topics", []))
    if name.startswith("awesome") or name.endswith("awesome") or "-awesome-" in name:
        return True
    if it["kind"] != "repo":
        return False
    return bool(topics & LIST_TOPICS) or any(p in desc for p in LIST_PHRASES)


MCP_TOPICS = {"mcp-server", "mcp-servers", "model-context-protocol-server", "mcp-tools"}
MCP_PHRASES = ("mcp server", "model context protocol server", "mcp-server")


def is_mcp(it: dict) -> bool:
    """Repos that are MCP servers, even when they are not in the official registry."""
    if it["kind"] != "repo":
        return False
    name = it["name"].split("/")[-1].lower()
    desc = (it.get("description") or "").lower()
    if "client" in desc.split(".")[0] and "server" not in desc:
        return False
    parts = name.replace("_", "-").split("-")
    return (bool(set(it.get("topics", [])) & MCP_TOPICS) or "mcp" in parts
            or any(p in desc for p in MCP_PHRASES))


def item_text(it: dict) -> str:
    owner, name = it["name"].split("/")[0], it["name"].split("/")[-1]
    card = it.get("card") or {}
    parts = [owner, name, name, it.get("description", ""), " ".join(it.get("topics", [])) * 2,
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
        if it["kind"] != "mcp" and is_list(it):
            it["kind"] = "list"
        elif is_mcp(it):
            it["kind"] = "mcp"
        it["signals"] = signals(it, history.get(it["id"]), now)
        it["weight"] = weight(it["signals"])
    docs = [tokens(item_text(it)) for it in items]
    vocab = Vocab(docs)
    vectors = [vocab.vector(d) for d in docs]
    for it, v in zip(items, vectors):
        it["vector"] = {t: round(x, 4) for t, x in sorted(v.items(), key=lambda p: -p[1])[:20]}
    tree = build_tree(items, vectors, **(tree_opts or {}))
    links = neighbours(items, vectors)
    return {
        "version": __version__,
        "built": now.isoformat(timespec="seconds"),
        "counts": {k: sum(1 for it in items if it["kind"] == k) for k in KINDS},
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


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=False, ensure_ascii=False) + "\n")
