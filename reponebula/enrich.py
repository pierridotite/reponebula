"""Optional AI step: a short card per item and a clear name per branch.

Off by default. Runs only with `reponebula enrich`, an ANTHROPIC_API_KEY (or another
credential the Anthropic SDK finds), and `pip install anthropic`. Cards are cached in
data/cards.json, keyed by item id and last push, so an item is described once until it changes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .tree import walk

CARD_PROMPT = """You describe open-source projects for a developer map.
For each project below, give: "summary" (one plain sentence, what it does, max 25 words),
"useful_for" (up to 3 short phrases: concrete jobs it helps with), "category" (2-4 words).
Answer with JSON only: {"<id>": {"summary": ..., "useful_for": [...], "category": ...}, ...}

Projects:
"""

BRANCH_PROMPT = """Name each group of open-source projects with a short, plain label (2-4 words)
that a developer would recognise, like "Mobile test agents" or "Trace replay".
Answer with JSON only: {"<group id>": "<label>", ...}

Groups:
"""


def _client():
    try:
        import anthropic
    except ImportError:
        sys.exit("The enrich step needs the Anthropic SDK: pip install anthropic")
    return anthropic.Anthropic()


def _ask(client, model: str, prompt: str, usage: dict) -> dict:
    resp = client.beta.messages.create(
        model=model,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": prompt}],
    )
    usage["input_tokens"] += resp.usage.input_tokens
    usage["output_tokens"] += resp.usage.output_tokens
    if resp.stop_reason == "refusal":
        return {}
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        return {}
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return {}


def enrich(nebula: dict, cache_path: Path, model: str, limit: int | None = None, batch: int = 20) -> dict:
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {"cards": {}, "branches": {}}
    client = _client()
    usage = {"input_tokens": 0, "output_tokens": 0, "calls": 0}

    todo = [it for it in sorted(nebula["items"], key=lambda it: -it["weight"])
            if cache["cards"].get(it["id"], {}).get("pushed") != it.get("pushed")]
    if limit is not None:
        todo = todo[:limit]
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        lines = [json.dumps({"id": it["id"], "description": it["description"], "topics": it["topics"][:8],
                             "language": it.get("language"), "kind": it["kind"]}) for it in chunk]
        answer = _ask(client, model, CARD_PROMPT + "\n".join(lines), usage)
        usage["calls"] += 1
        for it in chunk:
            card = answer.get(it["id"])
            if isinstance(card, dict) and card.get("summary"):
                cache["cards"][it["id"]] = {**card, "pushed": it.get("pushed")}

    groups = [n for n in walk(nebula["tree"]) if n["id"] != "0"]
    key = lambda n: n["id"] + ":" + ",".join(sorted(n.get("items", []))[:5] or n["terms"])  # noqa: E731
    pending = [n for n in groups if key(n) not in cache["branches"]]
    for i in range(0, len(pending), 40):
        chunk = pending[i:i + 40]
        lines = [json.dumps({"id": n["id"], "keywords": n["terms"],
                             "examples": [x.split("/")[-1] for x in list(_first_items(n))[:6]]}) for n in chunk]
        answer = _ask(client, model, BRANCH_PROMPT + "\n".join(lines), usage)
        usage["calls"] += 1
        for n in chunk:
            if isinstance(answer.get(n["id"]), str):
                cache["branches"][key(n)] = answer[n["id"]][:40]

    cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True) + "\n")
    usage["cards_written"] = len(todo)
    return usage


def apply_cache(nebula: dict, cache_path: Path) -> None:
    """Attach cached cards and branch names to a built nebula (no model call)."""
    if not cache_path.exists():
        return
    cache = json.loads(cache_path.read_text())
    for it in nebula["items"]:
        card = cache.get("cards", {}).get(it["id"])
        if card:
            it["card"] = {k: v for k, v in card.items() if k != "pushed"}
    for n in walk(nebula["tree"]):
        k = n["id"] + ":" + ",".join(sorted(n.get("items", []))[:5] or n["terms"])
        if k in cache.get("branches", {}):
            n["label"] = cache["branches"][k]


def _first_items(node):
    if "items" in node:
        yield from node["items"]
    for c in node.get("children", []):
        yield from _first_items(c)
