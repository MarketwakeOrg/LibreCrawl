"""Marketwake: run a vendored claude-seo script with the crawl's user agent.

claude-seo sends its own browser-like user agent. Audits should announce
the crawl's user agent (MarketwakeCrawler by default) so clients can allow
it. url_safety reads DEFAULT_REQUEST_HEADERS on every request, so it is set
for the length of one call, under a lock so two crawls never mix theirs.
"""
import threading
from urllib.parse import urlparse

from src.vendor.claude_seo import load

_LOCK = threading.Lock()


def site_root(url):
    parsed = urlparse(url if '://' in url else 'https://' + url)
    return f'{parsed.scheme}://{parsed.netloc}/'


def run_with_user_agent(user_agent, fn, *args, **kwargs):
    agentic, transport, url_safety = load()
    with _LOCK:
        headers = url_safety.DEFAULT_REQUEST_HEADERS
        saved = headers.get('User-Agent')
        if user_agent:
            headers['User-Agent'] = user_agent
        try:
            return fn(agentic, transport, *args, **kwargs)
        finally:
            headers['User-Agent'] = saved


def short(value, limit=300):
    text = ' '.join(str(value or '').split())
    return text if len(text) <= limit else text[:limit - 1] + '…'
