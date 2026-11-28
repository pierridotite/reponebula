"""Candidates for a whole project: one dive per need, grouped, each item listed once.

The map does the search; the AI that calls it does the thinking. `plan` returns the
candidates and their signals, and PLAN_PROMPT tells the caller how to split a project into
needs (direct and indirect) and how to write the summary.
"""
from __future__ import annotations

from .dive import dive

# Needs most projects have even when the description does not say so.
FACETS = ["testing", "deployment and ci", "documentation", "monitoring and logs",
          "ui and design", "data storage", "agent skills", "mcp server"]

PLAN_PROMPT = """You are choosing open-source tools for this project:

{project}

1. Split the project into 5 to 10 needs. Include the obvious ones and the indirect ones: what it
   takes to build, test, ship, document, observe and maintain it, and anything a tool from another
   field could do better (a game engine for a simulation, a scraper for a data app...).
2. Call the reponebula `plan` tool once with the project and those needs (a short `ask` per need,
   in plain words). Call `dive` again for a need that came back empty or weak, with other words.
3. Write the answer as a short summary: for each need, the 1 to 3 tools you would pick, why each
   fits this project (not just what it does), and the signal that backs it (stars, stars per week,
   last push, license). Say which candidates you left out and why, and which needs found nothing.
"""


def plan(nebula: dict, project: str, needs: list | None = None, per_need: int = 5,
         min_stars: int = 0) -> dict:
    if not needs:
        needs = [{"name": "core", "ask": project}] + [
            {"name": f, "ask": f"{f} {f} {project}"} for f in FACETS]  # the facet leads
    groups, best = [], {}
    for need in needs:
        if isinstance(need, str):
            need = {"name": need, "ask": need}
        kinds = set(need["kinds"]) if need.get("kinds") else None
        res = dive(nebula, need.get("ask") or need["name"], top=per_need * 3, kinds=kinds, min_stars=min_stars)
        groups.append({"need": need["name"], "ask": need.get("ask") or need["name"], "candidates": res["picks"]})
        for p in res["picks"]:
            if p["id"] not in best or p["score"] > best[p["id"]][1]:
                best[p["id"]] = (need["name"], p["score"])
    seen_in = {}
    for g in groups:
        for p in g["candidates"]:
            seen_in.setdefault(p["id"], []).append(g["need"])
    out = []
    for g in groups:
        keep = []
        for p in g["candidates"]:
            if best[p["id"]][0] != g["need"] or len(keep) >= per_need:
                continue
            also = [n for n in seen_in[p["id"]] if n != g["need"]][:3]
            keep.append({k: p[k] for k in ("id", "url", "kind", "stars", "stars_per_week", "why", "summary")}
                        | ({"also_helps": also} if also else {}))
        out.append({"need": g["need"], "ask": g["ask"], "candidates": keep})
    return {"project": project, "needs": out,
            "how_to_answer": "For each need pick 1 to 3 tools and say why each fits this project, "
                             "with the signal behind it; name what you left out and the needs with no good match."}


def plan_markdown(result: dict) -> str:
    lines = [f"# Candidates for: {result['project']}", ""]
    for g in result["needs"]:
        lines.append(f"## {g['need']}")
        if not g["candidates"]:
            lines += ["", "Nothing on the map.", ""]
            continue
        lines += ["", "| Tool | Kind | Stars | Why |", "| --- | --- | ---: | --- |"]
        for c in g["candidates"]:
            why = c["why"] + (f"; also helps: {', '.join(c['also_helps'])}" if c.get("also_helps") else "")
            lines.append(f"| [{c['id']}]({c['url']}) | {c['kind']} | {c['stars']:,} | {why} |")
        lines.append("")
    return "\n".join(lines)
