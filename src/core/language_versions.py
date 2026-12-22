"""Marketwake: tell language versions of a page apart from duplicates.

A site in several languages often keeps the same title, description, H1 and
layout on each translation (example.com/, /de and /zh all titled in English).
Those pages are linked by hreflang and are not duplicates: search engines
pick one per language. Lumar leaves them out of its duplicate reports; this
module lets LibreCrawl do the same.

Two pages count as language versions of each other when either
- they are in the same hreflang group: one lists the other (or both list a
  third page) in <link rel="alternate" hreflang="..."> tags, or
- both declare an <html lang>, and the primary languages differ (en vs de).

Pure functions over crawl rows or results; no network.
"""
import json
from urllib.parse import urljoin, urlparse


def _key(url):
    """A URL key for matching hreflang targets to crawled URLs: no fragment,
    lower-case host, and no trailing slash except on the root path."""
    try:
        p = urlparse(str(url).strip())
    except ValueError:
        return str(url)
    path = p.path or '/'
    if len(path) > 1 and path.endswith('/'):
        path = path.rstrip('/') or '/'
    key = f"{p.scheme.lower()}://{p.netloc.lower()}{path}"
    if p.query:
        key += f"?{p.query}"
    return key


def _primary_lang(value):
    """'en-US' -> 'en'; '' or anything unreadable -> ''."""
    value = (value or '').strip().lower().replace('_', '-')
    return value.split('-')[0] if value else ''


def _hreflang_list(row):
    value = row.get('hreflang') or []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    return value if isinstance(value, list) else []


class LanguageVersions:
    """Built once per crawl from its rows; answers same_page_in_other_language()."""

    def __init__(self, rows):
        self._parent = {}
        self._lang = {}
        self._info = {}
        self._linked = False
        for row in rows:
            url = row.get('url')
            if not url:
                continue
            me = _key(url)
            self._find(me)
            lang = _primary_lang(row.get('lang'))
            if lang:
                self._lang[me] = lang
            for alt in _hreflang_list(row):
                href = (alt or {}).get('url') if isinstance(alt, dict) else None
                if not href:
                    continue
                self._union(me, _key(urljoin(url, href)))
        # A one-language site without hreflang has no translations to leave out
        self.active = self._linked or len(set(self._lang.values())) > 1

    def _find(self, key):
        parent = self._parent.setdefault(key, key)
        if parent != key:
            parent = self._parent[key] = self._find(parent)
        return parent

    def _union(self, a, b):
        ra, rb = self._find(a), self._find(b)
        if ra != rb:
            self._parent[rb] = ra
            self._linked = True

    def _about(self, url):
        """(key, hreflang group, primary language) for a URL, cached."""
        info = self._info.get(url)
        if info is None:
            key = _key(url)
            info = self._info[url] = (key, self._find(key), self._lang.get(key, ''))
        return info

    def same_page_in_other_language(self, url_a, url_b):
        """True when url_a and url_b are translations of one page, not duplicates."""
        if not self.active:
            return False
        a, root_a, lang_a = self._about(url_a)
        b, root_b, lang_b = self._about(url_b)
        if a == b:
            return False
        if root_a == root_b:
            return True
        return bool(lang_a and lang_b and lang_a != lang_b)

    def real_duplicates(self, url, others):
        """The urls in others that are duplicates of url, not its language versions."""
        return [o for o in others if o != url and not self.same_page_in_other_language(url, o)]

    def group(self, urls, examples=3, scan_limit=200):
        """For each url of a duplicate group: (how many members are real
        duplicates of it, up to `examples` of them).

        Counts come from per-group tallies, so a group of 20,000 identical
        descriptions stays linear. Examples are looked for among the first
        `scan_limit` members only.
        """
        n = len(urls)
        if not self.active:
            return {url: (n - 1, [o for o in urls[:examples + 1] if o != url][:examples])
                    for url in urls}
        about = [self._about(u) for u in urls]
        roots = [a[1] for a in about]
        langs = [a[2] for a in about]
        in_root, in_lang, known, root_known, root_lang = {}, {}, 0, {}, {}
        for r, lang in zip(roots, langs):
            in_root[r] = in_root.get(r, 0) + 1
            if lang:
                known += 1
                in_lang[lang] = in_lang.get(lang, 0) + 1
                root_known[r] = root_known.get(r, 0) + 1
                root_lang[(r, lang)] = root_lang.get((r, lang), 0) + 1
        out = {}
        for i, url in enumerate(urls):
            r, lang = roots[i], langs[i]
            versions = in_root[r] - 1
            if lang:
                other_lang = known - in_lang[lang]
                other_lang_same_root = root_known.get(r, 0) - root_lang.get((r, lang), 0)
                versions += other_lang - other_lang_same_root
            count = n - 1 - versions
            shown = []
            if count > 0:
                for j in range(min(n, scan_limit)):
                    if j == i or roots[j] == r or (lang and langs[j] and langs[j] != lang):
                        continue
                    shown.append(urls[j])
                    if len(shown) >= examples:
                        break
            out[url] = (count, shown)
        return out
