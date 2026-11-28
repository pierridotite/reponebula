"""Collect repos, agent skills and MCP servers from free public APIs.

GitHub: REST search (repositories and code). Set GITHUB_TOKEN, or REPONEBULA_GH=1 to go
through the `gh` command line. MCP: the official registry at registry.modelcontextprotocol.io.
No model is called here.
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
SEARCH_PAUSE = float(os.environ.get("REPONEBULA_PAUSE", "2.2"))  # search API allows 30 calls a minute
KIND_RANK = {"mcp": 3, "skill": 2, "repo": 1}


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def _get(url: str, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "reponebula", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def github(path: str, params: dict) -> dict:
    """GET a GitHub REST path with query params; retries once on rate limit."""
    for attempt in range(3):
        try:
            if os.environ.get("REPONEBULA_GH") == "1":
                args = ["gh", "api", "-X", "GET", path]
                for k, v in params.items():
                    args += ["-f", f"{k}={v}"]
                out = subprocess.run(args, capture_output=True, text=True, timeout=120)
                if out.returncode != 0:
                    raise RuntimeError(out.stderr.strip()[:300] or out.stdout[:300])
                return json.loads(out.stdout)
            headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
            token = os.environ.get("GITHUB_TOKEN")
            if token:
                headers["Authorization"] = f"Bearer {token}"
            return _get(GITHUB + path + "?" + urllib.parse.urlencode(params), headers)
        except Exception as e:  # noqa: BLE001 - network errors of every kind end up here
            if attempt == 2:
                raise
            log(f"  retry after error: {str(e)[:160]}")
            time.sleep(30 * (attempt + 1))
    return {}


def _repo_item(r: dict, kind: str, theme: str) -> dict:
    return {
        "id": r["full_name"].lower(),
        "name": r["full_name"],
        "url": r["html_url"],
        "kind": kind,
        "kinds": [kind],
        "description": (r.get("description") or "").strip()[:400],
        "topics": r.get("topics") or [],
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
            old[key] = merged
    if KIND_RANK[item["kind"]] > KIND_RANK[old["kind"]]:
        old["kind"] = item["kind"]
    for key, value in item.items():
        if old.get(key) in (None, "", 0, []) and value not in (None, "", 0, []):
            old[key] = value


def search_repos(query: str, theme: str, min_stars: int, since_days: int, fresh_days: int, per_query: int) -> list[dict]:
    now = datetime.now(timezone.utc)
    pushed = (now - timedelta(days=since_days)).date().isoformat()
    created = (now - timedelta(days=fresh_days)).date().isoformat()
    found = []
    for q in (f"{query} stars:>={min_stars} pushed:>={pushed} archived:false",
              f"{query} created:>={created} stars:>=3 archived:false"):
        data = github("search/repositories", {"q": q, "sort": "stars", "order": "desc", "per_page": per_query})
        found += [_repo_item(r, "repo", theme) for r in data.get("items", [])]
        time.sleep(SEARCH_PAUSE)
    return found


def search_skills(query: str, theme: str, per_query: int) -> dict[str, list[str]]:
    """Repos holding a SKILL.md that matches the query: {repo full name: [skill paths]}."""
    data = github("search/code", {"q": f"filename:SKILL.md {query}", "per_page": per_query})
    time.sleep(SEARCH_PAUSE)
    out: dict[str, list[str]] = {}
    for it in data.get("items", []):
        out.setdefault(it["repository"]["full_name"], []).append(it["path"])
    return out


def lookup_repos(names: list[str]) -> list[dict]:
    """Fetch repo details by name through the search API, a few names per call."""
    out = []
    batch: list[str] = []

    def flush():
        if not batch:
            return
        q = " ".join(f"repo:{n}" for n in batch)
        try:
            data = github("search/repositories", {"q": q, "per_page": 100})
            out.extend(data.get("items", []))
        except Exception as e:  # noqa: BLE001
            log(f"  lookup failed for {len(batch)} repos: {str(e)[:120]}")
        batch.clear()
        time.sleep(SEARCH_PAUSE)

    for n in names:
        if len(" ".join(f"repo:{x}" for x in batch + [n])) > 240:
            flush()
        batch.append(n)
    flush()
    return out


def search_mcp(query: str, limit: int = 60) -> list[dict]:
    url = MCP_REGISTRY + "?" + urllib.parse.urlencode({"search": query, "limit": limit})
    try:
        data = _get(url)
    except Exception as e:  # noqa: BLE001
        log(f"  MCP registry failed: {str(e)[:120]}")
        return []
    servers = []
    for s in data.get("servers", []):
        meta = s.get("_meta", {}).get("io.modelcontextprotocol.registry/official", {})
        srv = s.get("server", {})
        repo = (srv.get("repository") or {}).get("url", "")
        if meta.get("isLatest") is False or "github.com/" not in repo:
            continue
        servers.append({"mcp_name": srv.get("name"), "description": srv.get("description", ""),
                        "repo": repo.split("github.com/")[1].strip("/").removesuffix(".git")})
    return servers


def collect(config: dict) -> list[dict]:
    c = config.get("collect", {})
    min_stars = c.get("min_stars", 30)
    store: dict[str, dict] = {}
    for theme in config["themes"]:
        name = theme["name"]
        for q in theme["queries"]:
            log(f"[{name}] repos: {q}")
            for it in search_repos(q, name, min_stars, c.get("active_days", 365), c.get("fresh_days", 45),
                                   c.get("per_query", 30)):
                merge(store, it)
        skill_repos: dict[str, list[str]] = {}
        for q in theme.get("skill_queries", theme["queries"][:1]):
            log(f"[{name}] skills: {q}")
            try:
                for repo, paths in search_skills(q, name, c.get("per_query", 30)).items():
                    skill_repos.setdefault(repo, []).extend(paths)
            except Exception as e:  # noqa: BLE001 - code search needs a token
                log(f"  skill search skipped: {str(e)[:120]}")
        mcp_servers = []
        for q in theme.get("mcp_queries", []):
            log(f"[{name}] mcp: {q}")
            mcp_servers += search_mcp(q)
        wanted = sorted(set(skill_repos) | {m["repo"] for m in mcp_servers})
        details = {r["full_name"].lower(): r for r in lookup_repos(wanted)}
        for repo, paths in skill_repos.items():
            r = details.get(repo.lower())
            if r and r.get("stargazers_count", 0) >= c.get("min_stars_skill", 5):
                it = _repo_item(r, "skill", name)
                it["skills"] = sorted(set(paths))[:20]
                merge(store, it)
        for m in mcp_servers:
            r = details.get(m["repo"].lower())
            if r and r.get("stargazers_count", 0) >= c.get("min_stars_mcp", 10):
                it = _repo_item(r, "mcp", name)
                it["mcp_name"] = m["mcp_name"]
                if not it["description"]:
                    it["description"] = m["description"][:400]
                merge(store, it)
    items = [it for it in store.values() if not it.get("archived")]
    log(f"collected {len(items)} items")
    return sorted(items, key=lambda it: it["id"])
