import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reponebula.build import build, update_history  # noqa: E402
from reponebula.collect import carry_over, star_bands  # noqa: E402
from reponebula.layout import site_data  # noqa: E402
from reponebula.collect import merge  # noqa: E402
from reponebula.dive import dive  # noqa: E402
from reponebula.mcp_server import handle  # noqa: E402
from reponebula.picks import picks_markdown  # noqa: E402
from reponebula.text import tokens  # noqa: E402
from reponebula.tree import walk  # noqa: E402
from reponebula.weight import signals, weight  # noqa: E402

NOW = datetime(2026, 11, 28, tzinfo=timezone.utc)
ITEMS = json.loads((ROOT / "tests/fixtures/items.json").read_text())


class TestText(unittest.TestCase):
    def test_tokens_fold_plurals_and_drop_stop_words(self):
        self.assertEqual(tokens("The Android agents for testing"), ["android", "agent", "testing"])


class TestWeight(unittest.TestCase):
    def test_more_stars_weigh_more(self):
        base = {"stars": 50, "forks": 5, "license": "mit", "created": "2025-01-01T00:00:00Z",
                "pushed": "2026-11-20T00:00:00Z"}
        big = dict(base, stars=50000, forks=3000)
        self.assertGreater(weight(signals(big, now=NOW)), weight(signals(base, now=NOW)))

    def test_momentum_uses_last_snapshot(self):
        it = {"stars": 1100, "created": "2020-01-01T00:00:00Z"}
        prev = {"stars": 1000, "seen": "2026-11-21T00:00:00+00:00"}
        self.assertEqual(signals(it, prev, NOW)["stars_per_week"], 100.0)

    def test_idle_repo_loses_activity(self):
        fresh = signals({"pushed": "2026-11-27T00:00:00Z"}, now=NOW)["activity"]
        idle = signals({"pushed": "2025-11-27T00:00:00Z"}, now=NOW)["activity"]
        self.assertGreater(fresh, 0.95)
        self.assertLess(idle, 0.1)


class TestCollect(unittest.TestCase):
    def test_star_bands_cover_everything_from_the_floor(self):
        self.assertEqual(star_bands(20), ["20..49", "50..149", "150..499", "500..1999", "2000..9999", ">=10000"])
        self.assertEqual(star_bands(30000), [">=30000"])

    def test_carry_over_keeps_recent_items_only(self):
        store = {"a/new": {"id": "a/new"}}
        prev = [{"id": "a/new", "last_seen": "2026-11-01T00:00:00+00:00", "old": True},
                {"id": "a/recent", "last_seen": "2026-11-20T00:00:00+00:00"},
                {"id": "a/stale", "last_seen": "2026-10-01T00:00:00+00:00"},
                {"id": "a/unknown"}]
        carry_over(store, prev, 30, NOW)
        self.assertEqual(sorted(store), ["a/new", "a/recent", "a/unknown"])  # unknown age: kept, stamped now
        self.assertTrue(store["a/unknown"]["last_seen"].startswith("2026-11-28"))
        self.assertNotIn("old", store["a/new"])


class TestMerge(unittest.TestCase):
    def test_merge_keeps_strongest_kind_and_all_themes(self):
        store = {}
        merge(store, {"id": "a/b", "kind": "repo", "kinds": ["repo"], "themes": ["x"], "stars": 10})
        merge(store, {"id": "a/b", "kind": "skill", "kinds": ["skill"], "themes": ["y"], "skills": ["S/SKILL.md"]})
        self.assertEqual(store["a/b"]["kind"], "skill")
        self.assertEqual(store["a/b"]["themes"], ["x", "y"])
        self.assertEqual(store["a/b"]["kinds"], ["repo", "skill"])


class TestNebula(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.n = build(ITEMS, now=NOW, tree_opts={"leaf_max": 4})

    def test_every_item_is_in_exactly_one_leaf(self):
        seen = [i for node in walk(self.n["tree"]) for i in node.get("items", [])]
        self.assertEqual(sorted(seen), sorted(it["id"] for it in ITEMS))

    def test_tree_is_deterministic(self):
        again = build(ITEMS, now=NOW, tree_opts={"leaf_max": 4})
        self.assertEqual(json.dumps(again["tree"]), json.dumps(self.n["tree"]))

    def test_tree_splits_and_labels(self):
        self.assertTrue(self.n["tree"].get("children"))
        for node in walk(self.n["tree"]):
            self.assertTrue(node["label"])

    def test_dive_finds_android_tools_for_android_request(self):
        res = dive(self.n, "android ui automation with adb", top=3)
        self.assertTrue(res["picks"])
        self.assertIn("android", res["picks"][0]["why"] + res["picks"][0]["name"].lower())

    def test_dive_filters_by_kind(self):
        res = dive(self.n, "testing", top=10, kinds={"skill"})
        self.assertTrue(all(p["kind"] == "skill" for p in res["picks"]))

    def test_dive_on_unknown_words_returns_nothing(self):
        self.assertEqual(dive(self.n, "zzqx", top=3)["picks"], [])

    def test_links_explain_themselves(self):
        self.assertTrue(self.n["links"])
        self.assertTrue(all(l["because"] for l in self.n["links"]))

    def test_site_data_places_every_item_inside_its_branch(self):
        d = site_data(self.n, "2026-11-28T00:00:00+00:00")
        self.assertEqual(len(d["items"]), len(ITEMS))
        self.assertEqual(len(d["fields"]), len(d["items"][0]))
        for row in d["items"]:
            b = d["branches"][row[4]]
            dist = sum((row[5 + k] - b["c"][k]) ** 2 for k in range(3)) ** 0.5
            self.assertLessEqual(dist, b["r"] + 1e-6)
        self.assertEqual(d["branches"][0]["parent"], -1)
        positions = {tuple(r[5:8]) for r in d["items"]}
        self.assertEqual(len(positions), len(ITEMS))

    def test_history_keeps_weekly_snapshot(self):
        h = update_history({}, ITEMS, NOW)
        self.assertEqual(len(h), len(ITEMS))
        later = update_history(h, [dict(ITEMS[0], stars=99999)], NOW)
        self.assertEqual(later[ITEMS[0]["id"]]["stars"], ITEMS[0]["stars"])

    def test_picks_markdown(self):
        profile = {"project": {"name": "demo", "exclude": []},
                   "needs": [{"name": "Phones", "ask": "android automation", "top": 2}]}
        md = picks_markdown(self.n, profile)
        self.assertIn("## Phones", md)
        self.assertIn("| [", md)

    def test_mcp_server_lists_and_calls_tools(self):
        init = handle(self.n, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "reponebula")
        tools = handle(self.n, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual({t["name"] for t in tools["result"]["tools"]}, {"plan", "dive", "branches", "item"})
        out = handle(self.n, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                              "params": {"name": "dive", "arguments": {"request": "browser automation"}}})
        self.assertIn("picks", json.loads(out["result"]["content"][0]["text"]))
        bad = handle(self.n, {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                              "params": {"name": "item", "arguments": {"id": "no/such"}}})
        self.assertTrue(bad["result"]["isError"])
        self.assertIsNone(handle(self.n, {"jsonrpc": "2.0", "method": "notifications/initialized"}))


class TestLists(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        extra = {"id": "x/awesome-android", "name": "x/awesome-android", "url": "https://github.com/x/awesome-android",
                 "kind": "repo", "stars": 90000, "forks": 9000, "license": "mit", "topics": ["android", "automation"],
                 "description": "A curated list of android automation tools", "created": "2020-01-01T00:00:00Z",
                 "pushed": "2026-11-27T00:00:00Z"}
        cls.n = build(ITEMS + [extra], now=NOW, tree_opts={"leaf_max": 4})

    def test_awesome_repo_becomes_a_list(self):
        kinds = {it["id"]: it["kind"] for it in self.n["items"]}
        self.assertEqual(kinds["x/awesome-android"], "list")
        self.assertEqual(self.n["counts"]["list"], sum(1 for it in self.n["items"] if it["kind"] == "list"))

    def test_lists_stay_out_of_tool_picks(self):
        res = dive(self.n, "android ui automation", top=10)
        self.assertNotIn("x/awesome-android", [p["id"] for p in res["picks"]])

    def test_lists_come_back_when_asked(self):
        res = dive(self.n, "awesome lists for android", top=3)
        self.assertEqual([p["id"] for p in res["picks"]], ["x/awesome-android"])


class TestBench(unittest.TestCase):
    def test_bench_scores_hits_and_skips_unknown(self):
        from reponebula.bench import report, run
        n = build(ITEMS, now=NOW, tree_opts={"leaf_max": 4})
        target = dive(n, "android automation", top=1)["picks"][0]["id"]
        res = run(n, [{"ask": "android automation", "expect": [target]},
                      {"ask": "android automation", "expect": ["no/such"]}])
        self.assertEqual((res["scored"], res["hit_at_5"], res["mrr"]), (1, 1.0, 1.0))
        self.assertIn("skip", report(res))

    def test_bench_cases_file_parses(self):
        import tomllib
        cases = tomllib.loads((ROOT / "bench/requests.toml").read_text())["case"]
        self.assertGreaterEqual(len(cases), 20)
        self.assertTrue(all(c["ask"] and c["expect"] for c in cases))


class TestEnrich(unittest.TestCase):
    def test_enrich_writes_cards_in_parallel_with_a_fake_client(self):
        from types import SimpleNamespace
        from unittest import mock
        import reponebula.enrich as E
        n = build(ITEMS, now=NOW, tree_opts={"leaf_max": 4})

        class Fake:
            def __init__(self):
                self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))
                self.kwargs = []

            def create(self, **kw):
                self.kwargs.append(kw)
                prompt = kw["messages"][0]["content"]
                ids = [json.loads(l)["id"] for l in prompt.splitlines() if l.startswith('{"id"')]
                if prompt.startswith("Name each group"):
                    body = {i: "Name" for i in ids}
                else:
                    body = {i: {"summary": "s", "useful_for": ["x"], "category": "c"} for i in ids}
                return SimpleNamespace(usage=SimpleNamespace(input_tokens=10, output_tokens=5), stop_reason="end_turn",
                                       content=[SimpleNamespace(type="text", text=json.dumps(body))])

        fake = Fake()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(E, "_client", lambda: fake):
            usage = E.enrich(n, Path(tmp) / "cards.json", "claude-haiku-5-5", batch=5, workers=3)
            self.assertEqual(usage["cards_written"], len(ITEMS))
            self.assertNotIn("fallbacks", fake.kwargs[0])
            est = E.estimate(n, Path(tmp) / "cards.json", "claude-haiku-5-5")
            self.assertEqual(est["cards_to_write"], 0)


class TestPlan(unittest.TestCase):
    def test_plan_groups_needs_and_lists_each_tool_once(self):
        from reponebula.plan import plan, plan_markdown
        n = build(ITEMS, now=NOW, tree_opts={"leaf_max": 4})
        res = plan(n, "an app tested on android phones", [{"name": "Phones", "ask": "android automation"},
                                                           {"name": "Tests", "ask": "llm testing agent"}], per_need=3)
        self.assertEqual([g["need"] for g in res["needs"]], ["Phones", "Tests"])
        ids = [c["id"] for g in res["needs"] for c in g["candidates"]]
        self.assertTrue(ids)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("## Phones", plan_markdown(res))
        self.assertGreater(len(plan(n, "android testing")["needs"]), 5)  # generic needs when none given

    def test_mcp_plan_tool_and_prompt(self):
        n = build(ITEMS, now=NOW, tree_opts={"leaf_max": 4})
        out = handle(n, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                         "params": {"name": "plan", "arguments": {"project": "browser automation app"}}})
        self.assertIn("needs", json.loads(out["result"]["content"][0]["text"]))
        prompts = handle(n, {"jsonrpc": "2.0", "id": 2, "method": "prompts/list"})
        self.assertEqual(prompts["result"]["prompts"][0]["name"], "plan_project")
        got = handle(n, {"jsonrpc": "2.0", "id": 3, "method": "prompts/get",
                         "params": {"name": "plan_project", "arguments": {"project": "my game"}}})
        self.assertIn("my game", got["result"]["messages"][0]["content"]["text"])


class TestCli(unittest.TestCase):
    def test_build_dive_picks_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "data").mkdir()
            (tmp / "data/items.json").write_text(json.dumps(ITEMS))
            (tmp / "nebula.toml").write_text('[tree]\nleaf_max = 4\n[site]\ndir = "site"\n')
            (tmp / "profiles").mkdir()
            (tmp / "profiles/demo.toml").write_text(
                '[project]\nname = "demo"\n[[needs]]\nname = "Tests"\nask = "llm testing agent"\n')
            run = lambda *a: subprocess.run([sys.executable, "-m", "reponebula", *a], cwd=tmp,  # noqa: E731
                                            capture_output=True, text=True, env={"PYTHONPATH": str(ROOT)})
            r = run("build")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue((tmp / "site/nebula-3d.json").exists())
            self.assertTrue((tmp / "site/nebula.json.gz").exists())
            r = run("dive", "android automation", "--top", "2")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("1. ", r.stdout)
            r = run("dive", "android automation", "--top", "2", "--markdown")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("| Pick | Kind | Stars | Why |", r.stdout)
            self.assertIn("| [", r.stdout)
            r = run("picks")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("# Picks for demo", (tmp / "picks/demo.md").read_text())


if __name__ == "__main__":
    unittest.main()


def test_synonyms_pull_in_related_words():
    from reponebula.dive import expand
    from reponebula.synonyms import related
    from reponebula.text import Vocab
    assert "kubernetes" in related("k8s") and "k8s" in related("kubernetes")
    v = Vocab([["kubernetes", "cluster"], ["k8s"], ["video"]])
    q = expand(v, ["k8s"])
    assert q["k8s"] > q["kubernetes"] > 0
    assert expand(v, ["video"]) == v.vector(["video"])  # no synonym in the corpus: unchanged


def test_mcp_servers_outside_the_registry():
    from reponebula.build import is_mcp
    base = {"kind": "repo", "topics": [], "description": ""}
    assert is_mcp(dict(base, name="a/github-mcp"))
    assert is_mcp(dict(base, name="a/tool", topics=["mcp-server"]))
    assert is_mcp(dict(base, name="a/tool", description="An MCP server for Jira"))
    assert not is_mcp(dict(base, name="a/mcpclient-ui", description="A desktop MCP client"))
    assert not is_mcp(dict(base, name="a/tool", kind="skill", topics=["mcp-server"]))
