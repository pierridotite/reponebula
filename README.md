<div align="center">

<img src="assets/logo.svg" alt="" width="96" height="96">

# reponebula

**A 3D map of useful repos, agent skills and MCP servers, rebuilt every 3 days, that you can browse by hand or let an AI dive into for your project.**

[![Tests](https://github.com/pierridotite/reponebula/actions/workflows/tests.yml/badge.svg)](https://github.com/pierridotite/reponebula/actions/workflows/tests.yml)
[![Map](https://github.com/pierridotite/reponebula/actions/workflows/nebula.yml/badge.svg)](https://github.com/pierridotite/reponebula/actions/workflows/nebula.yml)
[![Stars](https://img.shields.io/github/stars/pierridotite/reponebula?style=flat&label=stars&color=1f883d)](https://github.com/pierridotite/reponebula/stargazers)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-1f883d)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/pierridotite/reponebula?color=1f883d)](https://github.com/pierridotite/reponebula/commits/main)

**[Open the map](https://pierridotite.github.io/reponebula/)** · **[How it works](#how-it-works)** · **[Use it](#use-it)** · **[From your AI assistant](#from-your-ai-assistant)** · **[Make your own map](#make-your-own-map)**

<a href="https://www.linkedin.com/in/pierre-raffalli/"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/linkedin-follow-dark.svg"><img src="assets/linkedin-follow-light.svg" alt="Follow Pierre Raffalli on LinkedIn" width="264" height="40"></picture></a>

</div>

<p align="center"><a href="https://pierridotite.github.io/reponebula/"><img src="assets/preview.jpg" alt="The map: colored clouds of orbs, one per branch (AI coding, Claude skills, LLM tooling, MCP servers, Android and remote control, testing and computer use, API gateways, Claude plugins). Each orb is a repo, a skill or an MCP server, bigger when it weighs more. The side panel lists the branches and the heaviest items." width="100%"></a></p>

New tools appear every day. GitHub Trending shows what is loud, skill directories list everything, and neither tells you what fits the project in front of you. reponebula keeps a map instead of a list: every few days it gathers as many repos, agent skills and MCP servers as GitHub's free API allows, weighs them, and arranges them into branches you can fly through. A request dives down those branches and comes back with the best weighted tools and the reason each was picked.

## How it works

1. **Collect.** Every 3 days a GitHub Action searches a broad set of themes (agent skills, MCP servers, AI agents, coding agents, testing, Android and mobile, record and replay, computer use, LLM tooling, research writing, developer tools, video and design, security tools). Each query is paged and sliced by star bands to get past GitHub's 1,000 results per query, every repo holding a `SKILL.md` is looked up, and the whole official MCP registry is read. Only free APIs, no model. Items found earlier stay on the map until they go unseen for 30 days, so the map grows from run to run.
2. **Weigh.** Each item gets a weight from its stars, stars gained per week, recent activity, forks and license. Archived repos and registry entries without a real repo are dropped. Awesome lists and other link collections are set apart as lists: they stay on the map, but they no longer push tools out of the answers.
3. **Arrange.** Items are grouped into a tree of branches by what they are about, with links between close neighbours that say why they are close. The page places every branch as a cloud in 3D, and every item as an orb whose size follows its weight.
4. **Dive.** A request first pulls in the synonyms of its words from a small hand-made table ([synonyms.py](reponebula/synonyms.py): k8s and kubernetes, pptx and powerpoint, playwright and browser...) at a lower weight, so a tool described in other words still matches. It then starts at the top of the tree and picks the best branches level by level. Every item is then scored on how well it matches and how much it weighs, with a small bonus inside the chosen branches, so a good tool filed one branch over is not lost. Lists only come back when the request asks for them ("awesome lists of claude skills").

The page, the command line and the MCP server all read the same map.

## Use it

```bash
pip install git+https://github.com/pierridotite/reponebula
reponebula fetch                     # download the latest published map

reponebula dive "record and replay GUI tests from traces"
reponebula dive "android device control" --kind mcp --min-stars 100
reponebula dive "android device control" --markdown
reponebula dive "awesome lists for mobile testing"   # lists only come back when asked
reponebula plan "a mobile app tested by AI agents" --need "android control" --need "test reports"
reponebula picks profiles/ecr.toml   # in a clone of this repo: writes picks/ecr.md
```

Example output:

```
branch: All > android / automation > test / testing > replay / record
1. owner/name  [repo]  https://github.com/owner/name
   matches replay, trace, gui; 1,234 stars; +12 stars/week
   Record and replay GUI tests from user traces.
```

### From your AI assistant

The MCP server has four tools: `plan` (candidates for a whole project, one search per need, each tool listed once), `dive` (one need), `branches` (browse the tree by hand) and `item` (everything about one repo, with its neighbours). It also ships a `plan_project` prompt that tells your assistant how to split a project into needs, including indirect ones like testing, deployment or docs, and how to write the summary: which tools, why each fits your project, and what was left out. Your assistant does the thinking, so the map itself stays free.

```bash
reponebula --data ~/.reponebula fetch
claude mcp add reponebula -- python -m reponebula --data ~/.reponebula mcp
```

Then ask Claude things like "use reponebula to find a skill for writing LaTeX papers", or "use reponebula to plan the tools for my project" in a project folder.

### Picks for a project

A profile is a short TOML file listing what a project needs. `reponebula picks` dives once per need and writes a ranked table. The map refreshes [picks/](picks/) at every run for the first two projects mapped, [explore-compile-replay](https://github.com/pierridotite/explore-compile-replay) and [mobile-agent-testers](https://github.com/pierridotite/mobile-agent-testers).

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

## The page

Drag to turn, scroll to zoom. Click a faint bubble or a branch name to dive into it, click an orb to open its card (what it does, its weight signal by signal, its skills, its close neighbours), double click an orb to dive into its branch. Lists are hidden until you tick "lists". Search, kind, stars, freshness and license filters work at every level, and the address keeps where you are, so a view can be shared as a link.

## Make your own map

Fork the repo, edit the themes in [nebula.toml](nebula.toml), enable GitHub Pages (Settings > Pages > Source: GitHub Actions) and run the `nebula` workflow once. Searching for `SKILL.md` files uses GitHub code search; if the run logs "skill search skipped", add a fine-grained token with public read access as the `SEARCH_TOKEN` secret.

The big files (collected items, star history, AI cards) live on the `data` branch, replaced at every run, so `main` stays light.

Locally:

```bash
GITHUB_TOKEN=... reponebula collect     # or REPONEBULA_GH=1 to go through the gh command line
reponebula build                        # data/nebula.json, site/nebula-3d.json, site/nebula.json.gz
python -m http.server -d site           # open http://localhost:8000
```

`nebula.toml` sets the budget: GitHub search calls per run, minutes, and how long an unseen item stays.

## AI, only where it helps

Collection, weights, tree and dive work without any model, for free. One optional step uses Claude:

```bash
pip install "reponebula[enrich]"
reponebula enrich --estimate    # what it would cost, calls nothing
reponebula enrich               # a short card per item and clear branch names
reponebula build                # folds the cards into the map
```

Cards are cached and only rewritten when a repo changes, so each item is described once. The model is set in `nebula.toml`: `claude-haiku-5-5` by default, about 7 US cents per thousand items, so a whole map of 30,000 items costs around 2 dollars the first time and much less after. In the workflow this step only runs when you start it by hand with "enrich" ticked and an `ANTHROPIC_API_KEY` secret set. The published page never calls a model.

## How the weight is computed

| Signal | Share | Scale |
| --- | ---: | --- |
| Stars | 40% | log scale, 100k stars = full |
| Stars gained per week | 25% | from the last snapshot, lifetime average for new items |
| Recent activity | 20% | pushed today = full, halves about every 3 months |
| License | 10% | an OSI license or not |
| Forks | 5% | log scale |

The shares live in [reponebula/weight.py](reponebula/weight.py). The tree is a recursive k-means on TF-IDF vectors of names, descriptions, topics and cards, with a fixed seed, so the same input always gives the same map. A build of 25,000 items takes about a minute and a half.

## How good are the picks

[bench/requests.toml](bench/requests.toml) holds about twenty requests with the answers a person would expect ("control an android phone over adb", "search arxiv papers from claude", ...). `reponebula bench` runs them and prints the share of requests with an expected answer in the top 5 (hit@5) and the mean reciprocal rank. The map workflow runs it after every build and shows the score in the run summary, so a change to the weights or the tree is measured, not guessed. Add a case when the map gives you a bad answer.

## Tests

```bash
python -m unittest discover -s tests -v
```

No dependency outside the Python standard library (3.11 or newer). The page uses three.js from a CDN.

## Contributing

Issues marked [good first issue](https://github.com/pierridotite/reponebula/labels/good%20first%20issue) are small and testable offline. [CONTRIBUTING.md](CONTRIBUTING.md) says where each part lives.

## License

Apache 2.0. See [LICENSE](LICENSE).
