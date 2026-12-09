# Changelog

## Unreleased

- A new theme, security tools (LLM and agent security, prompt injection, red teaming, guardrails, sandboxes, scanners), so those repos are collected on the next run.
- MCP servers outside the official registry: a repo is filed as an MCP server when its name has "mcp" as a word, it has an `mcp-server` topic, or its description says "MCP server". The full map goes from 96 to 3,335 MCP servers.
- The owner's name is part of an item's text, so "from anthropic" finds `anthropics/skills`.
- Synonyms: a request pulls in related words from a small hand-made table (`reponebula/synonyms.py`) at weight 0.3, so a tool described in other words still matches. Four bench cases worded unlike their answers; bench on the sample: hit@5 96%, MRR 0.67 (was 0.60).

## 0.1.0 (2026-11-28)

First public version.

- Collection every 3 days with free APIs only: GitHub search over 12 themes, paged and sliced by stars, every repo holding a `SKILL.md`, and the whole official MCP registry. Items stay 30 days after they were last seen.
- Weight from stars, stars per week, recent activity, license and forks.
- A tree of branches built from what items are about, with links between close neighbours that say why.
- `dive`: a request picks branches level by level, then every item is scored on match and weight. Awesome lists are set apart and only come back when asked for.
- A 3D map page on GitHub Pages: one cloud per branch, one orb per item sized by weight, filters, cards, shareable links.
- Command line (`fetch`, `dive`, `picks`, `bench`, `build`, `collect`) and an MCP server with `dive`, `branches` and `item`.
- Picks per project from a short TOML profile, refreshed at every run for explore-compile-replay and mobile-agent-testers.
- A bench of 22 requests with expected answers, scored at every run.
- Optional AI cards with Claude Haiku 5.5 (`reponebula enrich --estimate` prints the cost first). The page never calls a model.
