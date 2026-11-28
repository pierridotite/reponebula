# Contributing

reponebula is plain Python with no dependency outside the standard library, one HTML page and two GitHub Actions workflows. Everything can be tested offline, with no token and no model.

## Get going

```bash
git clone https://github.com/pierridotite/reponebula && cd reponebula
python -m unittest discover -s tests -v      # about a second
mkdir -p data && cp tests/fixtures/items.json data/items.json
python -m reponebula build                   # a tiny map from the test items
python -m reponebula dive "android automation"
python -m http.server -d site                # open http://localhost:8000
```

For a real map, run `reponebula fetch` instead of copying the fixture: it downloads the latest published map into `data/`.

## Where things are

| You want to change | Look at |
| --- | --- |
| What gets collected | `nebula.toml` (themes, budget), `reponebula/collect.py` |
| How an item is weighed | `reponebula/weight.py` |
| The tree and the links | `reponebula/tree.py`, `reponebula/build.py` |
| How a request is answered | `reponebula/dive.py`, then `reponebula bench` |
| The 3D page | `site/index.html`, `reponebula/layout.py` (positions) |
| The MCP server | `reponebula/mcp_server.py` |
| The optional AI cards | `reponebula/enrich.py` |

## Rules of thumb

- Keep the standard library only. An optional extra (like `[enrich]`) is fine when it stays optional.
- Same input, same map: no randomness without a fixed seed.
- A change to the dive, the weights or the tree comes with the `reponebula bench` score before and after (on a fetched map).
- Add a test in `tests/test_core.py` for new behaviour.
- One topic per pull request. Say "I'll take it" on an issue before starting, so two people don't build the same thing.
