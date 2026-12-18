"""Marketwake: pluggable check packs for LibreCrawl.

Every new set of checks (agent readiness today; site checks, page checks and
data packs later) is a pack registered here, so adding one touches no crawler
code. See registry.py for the pack interface and urlkey.py for how findings
are keyed for joining with outside data (Search Console, Semrush, Scrunch).
"""
from .registry import CheckSpec, Pack, PageContext, Registry, default_registry  # noqa: F401
from .urlkey import url_key  # noqa: F401
