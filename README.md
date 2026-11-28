# reponebula

[![tests](https://github.com/pierridotite/reponebula/actions/workflows/tests.yml/badge.svg)](https://github.com/pierridotite/reponebula/actions/workflows/tests.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

A weighted map of useful repos, agent skills and MCP servers, rebuilt every week, that you can browse by hand or let an AI dive into for your project.

**[Open the map](https://pierridotite.github.io/reponebula/)**

New tools appear every day. GitHub Trending shows what is loud, skill directories list everything, and neither tells you what fits the project in front of you. reponebula keeps a map instead of a list:

1. **Collect.** Every Monday a GitHub Action searches the themes you choose: solid repos (enough stars, still active), new repos that are rising, repos that ship a `SKILL.md`, and servers from the official MCP registry. Only free APIs, no model.
2. **Weigh.** Each item gets a weight from its stars, stars gained per week, recent activity, forks and license. Archived repos and registry entries without a real repo are dropped.
3. **Arrange.** Items are grouped into a tree of branches by what they are about ("testing" > "android" > "replay"), with links between close neighbours that say why they are close.
4. **Dive.** A request starts at the top of the tree, picks the best branch level by level, and returns the best weighted items at the bottom, each with the reason it was picked.

The map is plain JSON in this repo. The page, the command line and the MCP server all read the same file.

## Use it

```bash
pip install git+https://github.com/pierridotite/reponebula
git clone https://github.com/pierridotite/reponebula && cd reponebula   # for the weekly map in data/

reponebula dive "record and replay GUI tests from traces"
reponebula dive "android device control" --kind mcp --min-stars 100
reponebula picks profiles/ecr.toml        # writes picks/ecr.md
```

Example output:

```
branch: All > record / replay > gui / testing
1. owner/name  [repo]  https://github.com/owner/name
   matches replay, trace, gui; 1,234 stars; +12 stars/week
   Record and replay GUI tests from user traces.
```

### From your AI assistant

The MCP server has three tools: `dive` (ask for a need), `branches` (browse the tree by hand) and `item` (everything about one repo, with its neighbours).

```bash
claude mcp add reponebula -- python -m reponebula --data /path/to/reponebula/data mcp
```

Then ask Claude things like "use reponebula to find a skill for writing LaTeX papers".

### Picks for a project

A profile is a short TOML file listing what a project needs. `reponebula picks` dives once per need and writes a ranked table. See [profiles/ecr.toml](profiles/ecr.toml) and [picks/](picks/) for the first two projects mapped: [explore-compile-replay](https://github.com/pierridotite/explore-compile-replay) and [mobile-agent-testers](https://github.com/pierridotite/mobile-agent-testers).

```toml
[project]
name = "my-app"
exclude = ["me/my-app"]

[[needs]]
name = "Phone control"
ask = "android automation adb emulator"
kinds = ["repo", "mcp"]
top = 5
```

## Make your own map

Fork the repo, edit the themes in [nebula.toml](nebula.toml), enable GitHub Pages (Settings > Pages > Source: GitHub Actions) and run the `nebula` workflow once. Searching for `SKILL.md` files uses GitHub code search, which needs a token tied to a user: add a fine-grained token with public read access as the `SEARCH_TOKEN` secret, or the map is built without skills.

Locally:

```bash
GITHUB_TOKEN=... reponebula collect     # or REPONEBULA_GH=1 to go through the gh command line
reponebula build                        # data/nebula.json and site/nebula.json
python -m http.server -d site           # open http://localhost:8000
```

## AI, only where it helps

Collection, weights, tree and dive work without any model, for free. One optional step uses Claude:

```bash
pip install "reponebula[enrich]"
reponebula enrich --limit 50   # a short card per item ("what it does, what it is useful for") and clear branch names
reponebula build               # folds the cards into the map
```

Cards are cached in `data/cards.json` and only rewritten when a repo changes, so each item is described once. The model is set in `nebula.toml` (`claude-opus-5-5` by default, `claude-haiku-5-5` costs much less). In the workflow this step only runs when you start it by hand with "enrich" ticked and an `ANTHROPIC_API_KEY` secret set. The published page never calls a model.

## How the weight is computed

| Signal | Share | Scale |
| --- | ---: | --- |
| Stars | 40% | log scale, 100k stars = full |
| Stars gained per week | 25% | from last week's snapshot, lifetime average for new items |
| Recent activity | 20% | pushed today = full, halves about every 3 months |
| License | 10% | an OSI license or not |
| Forks | 5% | log scale |

The shares live in [reponebula/weight.py](reponebula/weight.py). The tree is a recursive k-means on TF-IDF vectors of names, descriptions, topics and cards, with a fixed seed, so the same input always gives the same map.

## Tests

```bash
python -m unittest discover -s tests -v
```

No dependency outside the Python standard library (3.11 or newer). The page uses D3 from a CDN.

## License

Apache 2.0. See [LICENSE](LICENSE).
