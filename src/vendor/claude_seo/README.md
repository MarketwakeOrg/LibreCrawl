# claude-seo scripts (vendored)

Copied unchanged from [AgriciDaniel/claude-seo](https://github.com/AgriciDaniel/claude-seo),
MIT licence (see `LICENSE` in this folder), at commit
`f599db7` (16 Dec 2026, release v3.0.0 plus one commit).

| File | What LibreCrawl uses it for |
| :-- | :-- |
| `agentic_check.py` | Site check pack `site-agent-access`: robots.txt groups for AI crawlers, llms.txt, Markdown delivery, agent discovery documents, 404 handling |
| `transport_check.py` | Site check pack `site-security`: TLS certificate, HTTPS and www redirects, security headers, cookie flags |
| `url_safety.py` | Used by both: refuses private and internal addresses (SSRF protection) and pins DNS for every request |
| `page_checks.py` | Page check pack `page-checks`: runs on the HTML LibreCrawl already fetched, no requests of its own. Only the checks approved on 21 Dec are reported (see the pack) |
| `parse_html.py` | Used by `page_checks.py` for image and link classification |

The files are byte-for-byte copies, so an update is a straight copy:

1. Copy the files from the new claude-seo commit over these.
2. Update the commit above, run `python tests/fixture_tests.py`, and bump the
   version of each pack in `src/checks/packs/` whose findings changed.
3. Open a pull request. Never commit straight to `main`.

LibreCrawl's code that reads these reports lives in `src/checks/packs/site_*.py`.
Do not edit the copies here; adapt in the packs instead.
