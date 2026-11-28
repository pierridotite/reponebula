"""Command line: collect, build, dive, picks, enrich, mcp."""
from __future__ import annotations

import argparse
import json
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

import gzip
import urllib.request

from .build import build, update_history, write_json
from .layout import site_data
from .dive import dive
from .enrich import apply_cache
from .picks import format_markdown_table, picks_markdown


def _load(path: Path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="reponebula", description=__doc__)
    ap.add_argument("--config", default="nebula.toml", type=Path)
    ap.add_argument("--data", default="data", type=Path, help="folder for items, nebula and caches")
    sub = ap.add_subparsers(dest="cmd", required=True)

    co = sub.add_parser("collect", help="fetch repos, skills and MCP servers (no model)")
    co.add_argument("--max-calls", type=int, help="override [collect] max_calls (a quick, smaller run)")
    co.add_argument("--max-minutes", type=float, help="override [collect] max_minutes")
    sub.add_parser("build", help="weights, tree, links; writes data/nebula.json and site/nebula.json")
    d = sub.add_parser("dive", help="ask the map for tools")
    d.add_argument("request")
    d.add_argument("--top", type=int, default=8)
    d.add_argument("--kind", action="append", choices=["repo", "skill", "mcp", "list"])
    d.add_argument("--min-stars", type=int, default=0)
    d.add_argument("--json", action="store_true")
    d.add_argument("--markdown", action="store_true")
    pl = sub.add_parser("plan", help="candidates for a whole project, one dive per need")
    pl.add_argument("project")
    pl.add_argument("--need", action="append", help="a need to search for (repeat); generic needs when omitted")
    pl.add_argument("--per-need", type=int, default=5)
    pl.add_argument("--json", action="store_true")
    p = sub.add_parser("picks", help="write picks.md for each project profile")
    p.add_argument("profiles", nargs="*", type=Path)
    p.add_argument("--out", default="picks", type=Path)
    e = sub.add_parser("enrich", help="optional: AI cards and branch names (uses your Anthropic credential)")
    e.add_argument("--limit", type=int, help="describe at most N items this run")
    e.add_argument("--model", help="override [enrich] model from the config")
    e.add_argument("--estimate", action="store_true", help="print what the run would cost, call nothing")
    b = sub.add_parser("bench", help="score the dive on requests with known good answers")
    b.add_argument("--cases", default="bench/requests.toml", type=Path)
    b.add_argument("--json", action="store_true")
    sub.add_parser("mcp", help="serve the map to an AI assistant over MCP (stdio)")
    f = sub.add_parser("fetch", help="download the latest published map into the data folder")
    f.add_argument("--url", help="base URL of a published map (default: [site] url in the config)")
    a = ap.parse_args(argv)

    config = tomllib.loads(a.config.read_text()) if a.config.exists() else {}
    items_path, nebula_path = a.data / "items.json", a.data / "nebula.json"
    now = datetime.now(timezone.utc)

    if a.cmd == "collect":
        from .collect import collect
        c = config.setdefault("collect", {})
        if a.max_calls:
            c["max_calls"] = a.max_calls
        if a.max_minutes:
            c["max_minutes"] = a.max_minutes
        items = collect(config, _load(items_path, []))
        write_json(items_path, items)
        print(f"{len(items)} items written to {items_path}")
    elif a.cmd == "build":
        items = _load(items_path)
        if items is None:
            sys.exit(f"{items_path} not found: run `reponebula collect` first")
        history = _load(a.data / "history.json", {})
        cards = a.data / "cards.json"
        if cards.exists():  # cards feed the text, so attach them before building
            cache = json.loads(cards.read_text())
            for it in items:
                if it["id"] in cache.get("cards", {}):
                    it["card"] = {k: v for k, v in cache["cards"][it["id"]].items() if k != "pushed"}
        nebula = build(items, history, now, config.get("tree"))
        apply_cache(nebula, cards)
        write_json(nebula_path, nebula)
        site = Path(config.get("site", {}).get("dir", "site"))
        site.mkdir(parents=True, exist_ok=True)
        (site / "nebula-3d.json").write_text(json.dumps(site_data(nebula), separators=(",", ":"), ensure_ascii=False))
        with gzip.open(site / "nebula.json.gz", "wt", encoding="utf-8") as fh:
            json.dump(nebula, fh, separators=(",", ":"), ensure_ascii=False)
        write_json(a.data / "history.json", update_history(history, items, now))
        c = nebula["counts"]
        print(f"nebula: {c['repo']} repos, {c['skill']} skills, {c['mcp']} MCP servers, {c.get('list', 0)} lists, {len(nebula['links'])} links")
    elif a.cmd == "dive":
        nebula = _need_nebula(nebula_path)
        res = dive(nebula, a.request, a.top, set(a.kind) if a.kind else None, a.min_stars)
        if a.json:
            print(json.dumps(res, indent=1))
        elif a.markdown:
            print(format_markdown_table(res["picks"]))
        else:
            for path in res["paths"][:3]:
                print(f"branch: {path}")
            for i, x in enumerate(res["picks"], 1):
                print(f"{i}. {x['name']}  [{x['kind']}]  {x['url']}\n   {x['why']}\n   {x['summary'][:140]}")
    elif a.cmd == "plan":
        from .plan import plan, plan_markdown
        res = plan(_need_nebula(nebula_path), a.project, a.need, a.per_need)
        print(json.dumps(res, indent=1) if a.json else plan_markdown(res))
    elif a.cmd == "picks":
        nebula = _need_nebula(nebula_path)
        profiles = a.profiles or sorted(Path("profiles").glob("*.toml"))
        a.out.mkdir(parents=True, exist_ok=True)
        for pf in profiles:
            prof = tomllib.loads(pf.read_text())
            out = a.out / f"{pf.stem}.md"
            out.write_text(picks_markdown(nebula, prof))
            print(f"wrote {out}")
    elif a.cmd == "enrich":
        from .enrich import enrich, estimate
        nebula = _need_nebula(nebula_path)
        model = a.model or config.get("enrich", {}).get("model", "claude-haiku-5-5")
        if a.estimate:
            print(json.dumps(estimate(nebula, a.data / "cards.json", model, a.limit)))
            return 0
        usage = enrich(nebula, a.data / "cards.json", model, a.limit)
        print(json.dumps({"model": model, **usage}))
        print("run `reponebula build` to fold the cards into the map")
    elif a.cmd == "fetch":
        base = (a.url or config.get("site", {}).get("url") or DEFAULT_URL).rstrip("/") + "/"
        req = urllib.request.Request(base + "nebula.json.gz", headers={"User-Agent": "reponebula"})
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read()
        nebula = json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
        write_json(nebula_path, nebula)
        print(f"{len(nebula['items'])} items, built {nebula['built']}, saved to {nebula_path}")
    elif a.cmd == "bench":
        from .bench import report, run
        result = run(_need_nebula(nebula_path), tomllib.loads(a.cases.read_text())["case"])
        print(json.dumps(result, indent=1) if a.json else report(result))
    elif a.cmd == "mcp":
        from .mcp_server import serve
        serve(nebula_path)
    return 0


DEFAULT_URL = "https://pierridotite.github.io/reponebula/"


def _need_nebula(path: Path) -> dict:
    nebula = _load(path)
    if nebula is None:
        sys.exit(f"{path} not found: run `reponebula fetch` (published map) or `reponebula build` first")
    return nebula


if __name__ == "__main__":
    raise SystemExit(main())
