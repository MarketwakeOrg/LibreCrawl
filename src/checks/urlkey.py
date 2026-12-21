"""Marketwake: one standard key per URL, for joining findings with outside data.

Only the parts of a URL that never change which page is meant are normalised:
the scheme and host are lowercased, default ports and the #fragment dropped,
and an empty path becomes "/" (the same page by definition). Otherwise the
path and query are kept exactly, trailing slash included, because Search
Console and Semrush treat /page and /page/ as different URLs.
"""
from urllib.parse import urlsplit, urlunsplit

_DEFAULT_PORTS = {'http': 80, 'https': 443}


def url_key(url):
    """The join key for a URL, or '' for an empty value.

    A value that does not parse as an absolute URL is returned stripped but
    otherwise unchanged, so a malformed URL still gets a stable key.
    """
    if not url:
        return ''
    url = str(url).strip()
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        host = (parts.hostname or '').lower()
        if not scheme or not host:
            return url
        port = parts.port
    except ValueError:
        return url
    netloc = host
    if ':' in host:  # IPv6 literal
        netloc = f'[{host}]'
    if port and port != _DEFAULT_PORTS.get(scheme):
        netloc = f'{netloc}:{port}'
    if parts.username or parts.password:
        userinfo = parts.username or ''
        if parts.password:
            userinfo += ':' + parts.password
        netloc = f'{userinfo}@{netloc}'
    return urlunsplit((scheme, netloc, parts.path or '/', parts.query, ''))
