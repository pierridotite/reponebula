"""A tiny MCP server over stdio, no dependency. Tools: plan, dive, branches, item; prompt: plan_project.

Add it to Claude Code with:
    claude mcp add reponebula -- python -m reponebula --data /path/to/data mcp
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import __version__
from .dive import dive
from .plan import PLAN_PROMPT, plan

TOOLS = [
    {
        "name": "plan",
        "description": "Candidate tools for a whole project. Give the project and the needs you split it into "
                       "(direct ones and indirect ones like testing, deployment, docs, monitoring); returns, per "
                       "need, the best weighted repos, agent skills and MCP servers with the reason for each, each "
                       "tool listed once. Then pick and explain the ones that fit the project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "What the project is, in a few sentences"},
                "needs": {"type": "array", "description": "Needs to search for; generic ones are used when omitted",
                          "items": {"type": "object", "properties": {
                              "name": {"type": "string"}, "ask": {"type": "string"},
                              "kinds": {"type": "array", "items": {"enum": ["repo", "skill", "mcp", "list"]}}},
                              "required": ["name"]}},
                "per_need": {"type": "integer", "minimum": 1, "maximum": 10},
                "min_stars": {"type": "integer", "minimum": 0},
            },
            "required": ["project"],
        },
    },
    {
        "name": "dive",
        "description": "Find repos, agent skills or MCP servers for a need. Dives the map branch by branch "
                       "and returns the best weighted picks with the reason for each.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request": {"type": "string", "description": "What you need, in plain words"},
                "kinds": {"type": "array", "items": {"enum": ["repo", "skill", "mcp", "list"]}},
                "top": {"type": "integer", "minimum": 1, "maximum": 30},
                "min_stars": {"type": "integer", "minimum": 0},
            },
            "required": ["request"],
        },
    },
    {
        "name": "branches",
        "description": "List the branches under a node of the map (root when node is omitted), "
                       "to browse by hand.",
        "inputSchema": {"type": "object", "properties": {"node": {"type": "string"}}},
    },
    {
        "name": "item",
        "description": "Everything the map knows about one repo (owner/name): weight, signals, neighbours.",
        "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
    },
]


def _find(node, nid):
    if node["id"] == nid:
        return node
    for c in node.get("children", []):
        hit = _find(c, nid)
        if hit:
            return hit
    return None


PROMPTS = [{"name": "plan_project", "description": "Choose open-source tools for a project and explain why",
            "arguments": [{"name": "project", "description": "What the project is", "required": True}]}]


def call(nebula: dict, name: str, args: dict):
    if name == "plan":
        return plan(nebula, args["project"], args.get("needs"), args.get("per_need", 5), args.get("min_stars", 0))
    if name == "dive":
        kinds = set(args["kinds"]) if args.get("kinds") else None
        return dive(nebula, args["request"], args.get("top", 8), kinds, args.get("min_stars", 0))
    if name == "branches":
        node = _find(nebula["tree"], args.get("node") or "0")
        if not node:
            raise ValueError("unknown node")
        return {"node": node["id"], "label": node["label"], "children": [
            {"id": c["id"], "label": c["label"], "size": c["size"], "mass": c["mass"]}
            for c in node.get("children", [])], "items": node.get("items", [])}
    if name == "item":
        iid = args["id"].lower()
        it = next((x for x in nebula["items"] if x["id"] == iid), None)
        if not it:
            raise ValueError("not on the map")
        near = [l for l in nebula["links"] if iid in (l["source"], l["target"])][:8]
        return {k: v for k, v in it.items() if k != "vector"} | {"neighbours": near}
    raise ValueError(f"unknown tool {name}")


def handle(nebula: dict, msg: dict):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        result = {"protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-06-18"),
                  "capabilities": {"tools": {}, "prompts": {}},
                  "serverInfo": {"name": "reponebula", "version": __version__}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "prompts/list":
        result = {"prompts": PROMPTS}
    elif method == "prompts/get":
        p = msg.get("params", {})
        if p.get("name") != "plan_project":
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown prompt"}}
        text = PLAN_PROMPT.format(project=(p.get("arguments") or {}).get("project", "(describe the project)"))
        result = {"description": PROMPTS[0]["description"],
                  "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}
    elif method == "tools/call":
        p = msg.get("params", {})
        try:
            data = call(nebula, p.get("name"), p.get("arguments") or {})
            result = {"content": [{"type": "text", "text": json.dumps(data, indent=1)}]}
        except (ValueError, KeyError) as e:
            result = {"content": [{"type": "text", "text": str(e)}], "isError": True}
    elif method == "ping":
        result = {}
    elif mid is None:
        return None  # notification
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve(nebula_path: Path) -> None:
    nebula = json.loads(nebula_path.read_text())
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            reply = handle(nebula, json.loads(line))
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
