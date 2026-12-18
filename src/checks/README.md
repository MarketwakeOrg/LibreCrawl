# Check packs (Marketwake)

Every set of checks LibreCrawl runs on top of the original ones is a **pack** in this folder. Adding a pack touches no crawler code: write the pack, register it, add a test.

## What a pack is

A pack is a Python class with:

- `id`: a short name, for example `agent-readiness`
- `version`: bump it whenever a check's logic or wording changes, so trends compare like with like
- `scope`: `page` (runs on every HTML page). `site`, `post_crawl` and `rendered` are reserved for later packs.
- `checks`: one `CheckSpec` per check, each with an id (`AR-001`), the issue name shown in the UI, an existing category, a severity (`error`, `warning` or `info`), and why it matters and how to fix it
- `run(context)`: returns a list of findings, each built with `self.finding(check_id, url, details, evidence)`

`packs/agent_readiness.py` is the working example.

## Adding a pack

1. Create `packs/<name>.py` with your `Pack` subclass.
2. Register it in `_build_default_registry()` in `registry.py`.
3. Add a test to `tests/fixture_tests.py` that crawls a tiny fixture site and checks the findings.
4. Run `python tests/fixture_tests.py` and open a pull request. Never commit straight to `main`.

## What gets saved

Each finding is saved to `crawl_issues` with the usual `type`, `category`, `issue` and `details` (so the UI and exports work unchanged), plus:

- `check_id`, `pack`, `pack_version`
- `evidence`: a small JSON object (keep it small: it is stored for every finding)
- `url_key`: from `urlkey.py`, for joining with Search Console, Semrush or Scrunch data later. Every saved issue gets one, pack or not.
- `status`: `open` for now, ready for dismiss-with-reason later

Each crawl also saves `checks_snapshot`: the packs and versions it ran. A crawl can switch a pack off with the `disabled_check_packs` config list.

## Borrowing checks from other projects

claude-seo and Scrawly are MIT licensed. When a check is ported from either, say so in the pack's docstring, with the repository link. Never copy code from AGPL projects (for example ShoutingToad): their licence would apply to our code too.
