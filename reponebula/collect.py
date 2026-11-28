"""Collect repos, agent skills and MCP servers from free public APIs, as many as the budget allows.

GitHub: REST search (repositories and code), paged, and sliced by star bands to get past the
1,000-results cap of one query. Set GITHUB_TOKEN, or REPONEBULA_GH=1 to go through `gh`.
MCP: the whole official registry at registry.modelcontextprotocol.io, kept only when the server
has a GitHub repo. Items found on earlier runs stay on the map until they go unseen for
`keep_days`, so the map grows from run to run. No model is called here.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

GITHUB = "https://api.github.com/"
MCP_REGISTRY = "https://registry.modelcontextprotocol.io/v0/servers"
KIND_RANK = {"mcp": 3, "skill": 2, "repo": 1}
# GitHub allows 30 repository searches and 10 code searches a minute.
PAUSE = {"search/repositories": float(os.environ.get("REPONEBULA_PAUSE", "2.1")),
         "search/code": float(os.environ.get("REPONEBULA_CODE_PAUSE", "6.3"))}


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


class OutOfBudget(Exception):
    pass


class GitHub:
    """Search client with a call budget and a time budget."""

    def __init__(self, max_calls: int, max_minutes: float):
        self.max_calls, self.calls = max_calls, 0
        self.deadline = time.monotonic() + max_minutes * 60

    def left(self) -> bool:
        return self.calls < self.max_calls and time.monotonic() < self.deadline

    def get(self, path: str, params: dict) -> dict:
        if not self.left():
            raise OutOfBudget
        self.calls += 1
        for attempt in range(4):
            try:
                data = self._fetch(path, params)
                time.sleep(PAUSE.get(path, 1.0))
                return data
            except Exception as e:  # noqa: BLE001 - network and rate-limit errors end up here
                msg = str(e)
                if "422" in msg or "Unprocessable" in msg or attempt == 3:
                    raise
                wait = 60 * (attempt + 1)
                log(f"  retry in {wait}s after: {msg[:140]}")
                time.sleep(wait)
        return {}

    @staticmethod
    def _fetch(path: str, params: dict) -> dict:
        if os.environ.get("REPONEBULA_GH") == "1":
            args = ["gh", "api", "-X", "GET", path]
            for k, v in params.items():
                args += ["-f", f"{k}={v}"]
            out = subprocess.run(args, capture_output=True, text=True, timeout=120)
            if out.returncode != 0:
                raise RuntimeError((out.stderr.strip() or out.stdout)[:300])
            return json.loads(out.stdout)
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "reponebula"}
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(GITHUB + path + "?" + urllib.parse.urlencode(params), headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)


def _repo_item(r: dict, kind: str, theme: str) -> dict:
    return {
        "id": r["full_name"].lower(),
        "name": r["full_name"],
        "url": r["html_url"],
        "kind": kind,
        "kinds": [kind],
        "description": (r.get("description") or "").strip()[:300],
        "topics": (r.get("topics") or [])[:15],
        "language": r.get("language"),
        "stars": r.get("stargazers_count", 0),
        "forks": r.get("forks_count", 0),
        "license": ((r.get("license") or {}).get("spdx_id") or "").lower() or None,
        "created": r.get("created_at"),
        "pushed": r.get("pushed_at"),
        "archived": bool(r.get("archived")),
        "themes": [theme],
    }


def merge(store: dict, item: dict) -> None:
    old = store.get(item["id"])
    if not old:
        store[item["id"]] = item
        return
    for key in ("kinds", "themes", "skills"):
        merged = sorted(set(old.get(key, [])) | set(item.get(key, [])))
        if merged:
            old[key] = merged[:20]
    if KIND_RANK[item["kind"]] > KIND_RANK[old["kind"]]:
        old["kind"] = item["kind"]
    for key in ("stars", "forks", "pushed", "description", "topics", "license", "archived", "last_seen"):
        if item.get(key) not in (None, "", []):
            old[key] = item[key]
    for key, value in item.items():
        if old.get(key) in (None, "", 0, []) and value not in (None, "", 0, []):
            old[key] = value


def star_bands(min_stars: int) -> list[str]:
    edges = [b for b in (20, 50, 150, 500, 2000, 10000) if b > min_stars]
    lows = [min_stars] + edges
    bands = [f"{lo}..{hi - 1}" for lo, hi in zip(lows, edges)]
    return bands + [f">={lows[-1]}"]


def search_repos(gh: GitHub, query: str, theme: str, c: dict, sink) -> None:
    now = datetime.now(timezone.utc)
    pushed = (now - timedelta(days=c.get("active_days", 365))).date().isoformat()
    created = (now - timedelta(days=c.get("fresh_days", 45))).date().isoformat()
    pages = c.get("pages_per_query", 10)
    queries = [f"{query} stars:{band} pushed:>={pushed} archived:false" for band in star_bands(c.get("min_stars", 20))]
    queries.append(f"{query} created:>={created} stars:>=3 archived:false")
    for q in queries:
        for page in range(1, pages + 1):
            data = gh.get("search/repositories", {"q": q, "sort": "stars", "order": "desc",
                                                  "per_page": 100, "page": page})
            batch = data.get("items", [])
            for r in batch:
                sink(_repo_item(r, "repo", theme))
            if len(batch) < 100 or page * 100 >= min(data.get("total_count", 0), 1000):
                break


def search_skills(gh: GitHub, query: str, pages: int) -> dict[str, list[str]]:
    """Repos holding a SKILL.md that matches the query: {repo full name: [skill paths]}."""
    out: dict[str, list[str]] = {}
    for page in range(1, pages + 1):
        data = gh.get("search/code", {"q": f"filename:SKILL.md {query}".strip(), "per_page": 100, "page": page})
        batch = data.get("items", [])
        for it in batch:
            out.setdefault(it["repository"]["full_name"], []).append(it["path"])
        if len(batch) < 100 or page * 100 >= min(data.get("total_count", 0), 1000):
            break
    return out


def lookup_repos(gh: GitHub, names: list[str]) -> list[dict]:
    """Fetch repo details by name through the search API, a few names per call.

    Stops quietly when the budget runs out and returns what it found.
    """
    out, batch = [], []

    def flush():
        if batch:
            try:
                out.extend(gh.get("search/repositories", {"q": " ".join(f"repo:{n}" for n in batch),
                                                          "per_page": 100}).get("items", []))
            except OutOfBudget:
                raise
            except Exception as e:  # noqa: BLE001 - one bad name fails the whole batch
                log(f"  lookup failed for {len(batch)} repos: {str(e)[:120]}")
            batch.clear()

    try:
        for n in names:
            if len(" ".join(f"repo:{x}" for x in batch + [n])) > 240:
                flush()
            batch.append(n)
        flush()
    except OutOfBudget:
        log(f"  budget reached: looked up {len(out)} of {len(names)} repos")
    return out


def mcp_registry(max_pages: int = 400) -> list[dict]:
    """Every latest server of the official registry that points at a GitHub repo."""
    servers, cursor = {}, None
    for _ in range(max_pages):
        params = {"limit": 100}
        if cursor:
            params["cursor"] = cursor
        try:
            req = urllib.request.Request(MCP_REGISTRY + "?" + urllib.parse.urlencode(params),
                                         headers={"User-Agent": "reponebula"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)
        except Exception as e:  # noqa: BLE001
            log(f"  MCP registry stopped: {str(e)[:120]}")
            break
        for s in data.get("servers", []):
            meta = s.get("_meta", {}).get("io.modelcontextprotocol.registry/official", {})
            srv = s.get("server", {})
            repo = (srv.get("repository") or {}).get("url", "")
            if meta.get("isLatest") is False or "github.com/" not in repo:
                continue
            name = repo.split("github.com/")[1].strip("/").removesuffix(".git")
            if name.count("/") != 1:
                name = "/".join(name.split("/")[:2])
            servers[name.lower()] = {"mcp_name": srv.get("name"), "description": srv.get("description", ""),
                                     "repo": name}
        cursor = data.get("metadata", {}).get("nextCursor")
        if not cursor:
            break
    return list(servers.values())


def carry_over(store: dict, previous: list[dict], keep_days: int, now: datetime | None = None) -> None:
    """Keep what earlier runs found, until it has gone unseen for keep_days."""
    limit = (now or datetime.now(timezone.utc)) - timedelta(days=keep_days)
    for old in previous:
        if old["id"] in store:
            continue
        if not old.get("last_seen"):  # from a version that did not record it
            old["last_seen"] = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
        if datetime.fromisoformat(old["last_seen"]) >= limit:
            store[old["id"]] = old


def collect(config: dict, previous: list[dict] | None = None) -> list[dict]:
    c = config.get("collect", {})
    max_calls = c.get("max_calls", 1500)
    gh = GitHub(max_calls, c.get("max_minutes", 150))
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    previous = previous or []
    known = {it["id"]: it for it in previous}
    store: dict[str, dict] = {}
    skill_repos: dict[str, tuple[list[str], str]] = {}

    def sink(it):
        it["last_seen"] = now
        merge(store, it)

    # 1. Searches by theme, keeping a share of the budget for the lookups that follow.
    gh.max_calls = int(max_calls * (1 - c.get("lookup_share", 0.3)))
    try:
        for theme in config.get("themes", []):
            name = theme["name"]
            for q in theme.get("skill_queries", []):
                log(f"[{name}] skills: {q or '(all)'}  calls {gh.calls}")
                try:
                    for repo, paths in search_skills(gh, q, c.get("pages_per_query", 10)).items():
                        skill_repos.setdefault(repo, ([], name))[0].extend(paths)
                except OutOfBudget:
                    raise
                except Exception as e:  # noqa: BLE001 - code search needs a user token
                    log(f"  skill search skipped: {str(e)[:120]}")
            for q in theme.get("queries", []):
                log(f"[{name}] repos: {q}  calls {gh.calls}  items {len(store)}")
                search_repos(gh, q, name, c, sink)
    except OutOfBudget:
        log(f"search budget reached after {gh.calls} calls")
    gh.max_calls = max_calls

    # 2. Skill repos found by code search: refresh known ones for free, look up the new ones.
    for repo in skill_repos:
        rid = repo.lower()
        if rid not in store and rid in known:
            store[rid] = dict(known[rid], last_seen=now)
    unknown = [r for r in skill_repos if r.lower() not in store]
    log(f"skills: {len(skill_repos)} repos with a SKILL.md, {len(unknown)} to look up")
    for r in lookup_repos(gh, unknown):
        if r.get("stargazers_count", 0) >= c.get("min_stars_skill", 5):
            sink(_repo_item(r, "skill", skill_repos.get(r["full_name"], ([], "agent skills"))[1]))
    for repo, (paths, theme) in skill_repos.items():
        it = store.get(repo.lower())
        if it:
            merge(store, {"id": it["id"], "kind": "skill", "kinds": ["skill"], "themes": [theme],
                          "skills": sorted(set(paths))})

    # 3. MCP registry: free to read; known repos are refreshed without a call, new ones looked up.
    if c.get("mcp_registry", True):
        servers = mcp_registry()
        fresh = []
        for srv in servers:
            rid = srv["repo"].lower()
            base = store.get(rid) or known.get(rid)
            if base:
                it = dict(base, last_seen=now)
                store[rid] = it
                merge(store, {"id": rid, "kind": "mcp", "kinds": ["mcp"], "themes": ["mcp servers"],
                              "mcp_name": srv["mcp_name"]})
            else:
                fresh.append(srv)
        log(f"MCP registry: {len(servers)} servers with a GitHub repo, {len(fresh)} new to look up")
        details = {r["full_name"].lower(): r for r in lookup_repos(gh, [s["repo"] for s in fresh])}
        for srv in fresh:
            r = details.get(srv["repo"].lower())
            if r and r.get("stargazers_count", 0) >= c.get("min_stars_mcp", 10):
                it = _repo_item(r, "mcp", "mcp servers")
                it["mcp_name"] = srv["mcp_name"]
                it["description"] = it["description"] or srv["description"][:300]
                sink(it)

    carry_over(store, previous, c.get("keep_days", 30))

    items = [it for it in store.values() if not it.get("archived")]
    cap = c.get("max_items", 30000)
    if len(items) > cap:
        items = sorted(items, key=lambda it: -it.get("stars", 0))[:cap]
    log(f"collected {len(items)} items with {gh.calls} GitHub calls")
    return sorted(items, key=lambda it: it["id"])
