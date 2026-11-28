"""Score the dive on requests with known good answers: hit@5 and mean reciprocal rank."""
from __future__ import annotations

from .dive import dive


def run(nebula: dict, cases: list[dict], top: int = 5) -> dict:
    known = {it["id"].lower() for it in nebula["items"]}
    rows, hits, rr = [], 0, 0.0
    for case in cases:
        expect = [e.lower() for e in case["expect"] if e.lower() in known]
        if not expect:
            rows.append({"ask": case["ask"], "status": "skipped", "rank": None, "got": []})
            continue
        got = [p["id"] for p in dive(nebula, case["ask"], top=top, kinds=set(case["kinds"]) if case.get("kinds") else None)["picks"]]
        rank = next((i + 1 for i, g in enumerate(got) if g.lower() in expect), None)
        hits += rank is not None
        rr += 1 / rank if rank else 0.0
        rows.append({"ask": case["ask"], "status": "hit" if rank else "miss", "rank": rank, "got": got[:3]})
    scored = sum(1 for r in rows if r["status"] != "skipped")
    return {"cases": len(cases), "scored": scored, "hit_at_5": round(hits / scored, 3) if scored else 0.0,
            "mrr": round(rr / scored, 3) if scored else 0.0, "rows": rows}


def report(result: dict) -> str:
    lines = [f"{result['scored']} of {result['cases']} cases scored (others have no expected item on the map)",
             f"hit@5 {result['hit_at_5']:.0%}   MRR {result['mrr']:.2f}", ""]
    for r in result["rows"]:
        mark = {"hit": f"#{r['rank']}", "miss": "miss", "skipped": "skip"}[r["status"]]
        tail = "" if r["status"] != "miss" else "   got: " + ", ".join(r["got"])
        lines.append(f"{mark:>5}  {r['ask']}{tail}")
    return "\n".join(lines)
