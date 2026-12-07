---
tags:
  - infra
  - agents
  - scraping
status: active
---

# Firecrawl: the web search and scrape lane

Firecrawl is the vendor's cloud API, mounted as the `firecrawl` MCP server (`firecrawl_*` tools) on every machine that
has `FIRECRAWL_API_KEY`. Nothing is self-hosted and there is no tunnel. A machine without the key mounts nothing
(`require_env` in `03-INFRA/agent-universal-layer/mcp/manifest.yaml`); `nexgen secret status` names the missing key.
The skill that tells an agent how to use it is `nexgen-firecrawl`, shipped turned off.

## Usage rule

- Read-only web work (search, scrape, map, structured extraction) starts with the `firecrawl_*` tools. The CLI's native
  search is the fallback when the server is not mounted or fails; say so when you use it.
- Interactive, logged-in or state-changing work is the person's visible browser (`docs/browser.md`), never Firecrawl.
- Put the current year in any recency-sensitive query: your training cutoff does not know today's date.

## Deep research

An open-ended request is not done after two snippets. Ask `firecrawl_search` for up to 20 results in the first query,
scrape several pages (primary sources first, at least 5 useful ones for a comparison), and search again only for a named
coverage gap, never in paraphrase loops. For a known site prefer `firecrawl_map` or a direct `firecrawl_scrape`. For a
narrow fact a smaller result set is enough. Do not use `includeDomains` as a filter: write a `site:` clause in the query
and check the returned URLs before scraping.

## Cost

Every call spends the person's Firecrawl credits. Ask before a large crawl or many fetches. The manifest hides the
rarely used tools (`tools_deny`) to save tokens on CLIs that load every tool up front.
