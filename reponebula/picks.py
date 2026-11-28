"""Per-project picks: a profile lists needs, each need dives into the nebula."""
from __future__ import annotations

from .dive import dive


def format_markdown_table(picks: list[dict]) -> str:
    if not picks:
        return "Nothing on the map fits yet."
    lines = ["| Pick | Kind | Stars | Why |", "| --- | --- | ---: | --- |"]
    for x in picks:
        lines.append(f"| [{x['name']}]({x['url']}) | {x['kind']} | {x['stars']:,} | {x['why']} |")
    return "\n".join(lines)


def picks_markdown(nebula: dict, profile: dict) -> str:
    p = profile["project"]
    lines = [f"# Picks for {p['name']}", "",
             f"Built {nebula['built'][:10]} from {len(nebula['items'])} items "
             f"({nebula['counts']['repo']} repos, {nebula['counts']['skill']} skills, "
             f"{nebula['counts']['mcp']} MCP servers).", ""]
    if p.get("about"):
        lines += [p["about"].strip(), ""]
    exclude = {x.lower() for x in p.get("exclude", [])}
    for need in profile["needs"]:
        kinds = set(need["kinds"]) if need.get("kinds") else None
        result = dive(nebula, need["ask"], top=need.get("top", 5) + len(exclude), kinds=kinds,
                      min_stars=need.get("min_stars", 0))
        chosen = [x for x in result["picks"] if x["id"] not in exclude][:need.get("top", 5)]
        lines += [f"## {need['name']}", "", f"Asked: \"{need['ask']}\"", ""]
        if result["paths"]:
            lines += ["Branches visited: " + "; ".join(f"`{x}`" for x in result["paths"][:3]), ""]
        lines += [format_markdown_table(chosen), ""]
    return "\n".join(lines)
