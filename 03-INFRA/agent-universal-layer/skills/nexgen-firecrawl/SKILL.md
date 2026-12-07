---
name: nexgen-firecrawl
description: Use only when the firecrawl MCP server is configured, before a web search, a scrape, a crawl or a structured extraction of public pages.
---

# Firecrawl search and scrape

When the `firecrawl_*` tools are mounted they are the first lane for read-only web work: `firecrawl_search` for
searches (up to 20 results in the first query), `firecrawl_scrape` for a known page, `firecrawl_map` for a known site.
The CLI's native search is the fallback only after a quick health check fails, and you say so.

Never use it for anything interactive, logged-in or state-changing: that is the person's visible browser
(`nexgen-browser-and-web`). Put the current year in recency-sensitive queries.

Health check, tunnel and constraints: `03-INFRA/firecrawl.md`. This skill ships turned off; turn it on where the
server is mounted: `nexgen skill target nexgen-firecrawl <cli> on`.
