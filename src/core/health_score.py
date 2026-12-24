"""Marketwake: the LibreCrawl health score (0 to 100).

Agreed with Josh Cummings on 21 Dec 2026. The definition, the reasons
behind each choice and how to change it are in the claude.ai project doc
"AI DRAFT LibreCrawl health score definition v1 - 21 Dec 2026"; keep this
file and that doc in step.

How it works:

1. Every issue belongs to one of five score categories (CATEGORY_OF_ISSUE
   below, from the issue's category, with a few issues placed by name).
2. Each category has a scope: the pages it scores (SCOPE_OF_CATEGORY).
3. Each page in scope scores 1 if it has no error or warning in the
   category, 0.5 if its worst is a warning (WARNING_VALUE), 0 if it has an
   error. Info issues never count, nor do EXCLUDED_ISSUES.
4. Category score = average over the pages in scope x 100, minus
   SITE_ERROR_POINTS / SITE_WARNING_POINTS for each site-wide finding (the
   site check packs), never below 0.
5. Overall = weighted average of the category scores (CATEGORY_WEIGHTS).
   A category with no pages in scope is left out and its weight shared
   among the others, so a list crawl of one page still gets a score.

Changing a weight, a value or a category mapping changes what the score
means: bump FORMULA_VERSION so scores from different versions are never
compared as if they were the same, and update the project doc.
"""

FORMULA_VERSION = 1

# Share of the overall score per category (they add up to 100)
CATEGORY_WEIGHTS = {
    'Availability': 20,
    'Indexability': 20,
    'Content': 25,
    'Experience': 15,
    'AI Search': 20,
}

# What a page whose worst issue in a category is a warning scores (an error scores 0)
WARNING_VALUE = 0.5

# Points a site-wide finding takes off its category
SITE_ERROR_POINTS = 10
SITE_WARNING_POINTS = 3

# Bands for client reports: (lowest score in the band, label), highest first
BANDS = ((90, 'Good'), (70, 'Needs work'), (0, 'Poor'))

# Issues that never lower the score. Noindex is usually deliberate; its
# mistakes are caught by checks that do count (Non-Indexable URL in Sitemap,
# Canonical Points to Non-Indexable URL).
EXCLUDED_ISSUES = frozenset({'Noindex Tag Present'})

# LibreCrawl issue category (lower case) -> score category
CATEGORY_OF_ISSUE_CATEGORY = {
    'technical': 'Availability',
    'links': 'Availability',
    'redirects': 'Availability',
    'indexability': 'Indexability',
    'canonicals': 'Indexability',
    'sitemaps': 'Indexability',
    'international': 'Indexability',
    'urls': 'Indexability',
    'seo': 'Content',
    'content': 'Content',
    'duplication': 'Content',
    'performance': 'Experience',
    'mobile': 'Experience',
    'accessibility': 'Experience',
    'security': 'Experience',
    'structured data': 'AI Search',
    'ai crawler access': 'AI Search',
    'agent readiness': 'AI Search',
    'social': 'AI Search',
}

# Issues placed by name, because their LibreCrawl category ("Technical")
# would put them in the wrong score category
CATEGORY_OF_ISSUE_NAME = {
    'Missing Canonical URL': 'Indexability',
    'Canonical URL Different': 'Indexability',
    'Conflicting Canonicals': 'Indexability',
    'Multiple Canonical Tags': 'Indexability',
    'Blocked by robots.txt': 'Indexability',
}
# Issue names starting with these are placed the same way
CATEGORY_OF_ISSUE_PREFIX = (
    ('robots.txt returned', 'Indexability'),
)

# Which pages each category scores:
#   pages      internal HTML pages that returned 2xx
#   indexable  those of them that are indexable
#   all_pages  internal page URLs whatever their status (error and redirect
#              rows included), but not 2xx images, CSS and other files
SCOPE_OF_CATEGORY = {
    'Availability': 'all_pages',
    'Indexability': 'pages',
    'Content': 'indexable',
    'Experience': 'pages',
    'AI Search': 'pages',
}

SITE_PACK_PREFIX = 'site-'


def score_category(issue):
    """The score category an issue counts towards, or None if it is not scored."""
    name = issue.get('issue') or ''
    if name in CATEGORY_OF_ISSUE_NAME:
        return CATEGORY_OF_ISSUE_NAME[name]
    for prefix, category in CATEGORY_OF_ISSUE_PREFIX:
        if name.startswith(prefix):
            return category
    return CATEGORY_OF_ISSUE_CATEGORY.get((issue.get('category') or '').strip().lower())


def band(score):
    for lowest, label in BANDS:
        if score is not None and score >= lowest:
            return label
    return None


def _scopes(rows):
    all_pages, pages, indexable = set(), set(), set()
    for row in rows:
        if not row.get('is_internal') or row.get('link_check_only'):
            continue
        url = row.get('url')
        if not url:
            continue
        status = row.get('status_code') or 0
        if status == 429:
            continue  # Marketwake: rate limited, not checked, so not scored
        if row.get('error_type') == 'blocked_by_robots':
            continue  # Marketwake: not fetched (robots.txt), so not scored
        is_html = 'html' in (row.get('content_type') or '').lower()
        ok = 200 <= status < 300
        if is_html or not ok:
            all_pages.add(url)
        if is_html and ok:
            pages.add(url)
            if row.get('indexability') == 'Indexable':
                indexable.add(url)
    return {'all_pages': all_pages, 'pages': pages, 'indexable': indexable}


def compute_health_score(rows, issues):
    """The health score of one crawl from its rows and issues.

    Returns a JSON-safe dict: version, overall, band, and per category the
    score, weight, pages in scope, pages with errors and with warnings,
    site-wide findings and the issues costing the most pages.
    """
    scopes = _scopes(rows)
    worst = {}          # (category, url) -> 0 for an error, WARNING_VALUE for a warning
    counts = {}         # (category, issue) -> set of urls
    site = {c: {'error': 0, 'warning': 0} for c in CATEGORY_WEIGHTS}
    unscored = set()

    for issue in issues:
        kind = issue.get('type')
        if kind not in ('error', 'warning') or issue.get('issue') in EXCLUDED_ISSUES:
            continue
        category = score_category(issue)
        if category is None:
            unscored.add(issue.get('category') or '')
            continue
        if (issue.get('pack') or '').startswith(SITE_PACK_PREFIX):
            site[category][kind] += 1
            continue
        url = issue.get('url')
        if url not in scopes[SCOPE_OF_CATEGORY[category]]:
            continue
        value = 0 if kind == 'error' else WARNING_VALUE
        key = (category, url)
        worst[key] = min(worst.get(key, 1), value)
        counts.setdefault((category, issue.get('issue')), set()).add(url)

    categories = {}
    for category, weight in CATEGORY_WEIGHTS.items():
        scope = scopes[SCOPE_OF_CATEGORY[category]]
        if not scope:
            categories[category] = {'score': None, 'weight': weight, 'pages': 0}
            continue
        values = [worst.get((category, url), 1) for url in scope]
        score = 100 * sum(values) / len(scope)
        score -= SITE_ERROR_POINTS * site[category]['error']
        score -= SITE_WARNING_POINTS * site[category]['warning']
        score = max(0.0, score)
        top = sorted(((name, len(urls)) for (cat, name), urls in counts.items() if cat == category),
                     key=lambda item: (-item[1], item[0]))[:5]
        categories[category] = {
            'score': round(score),
            'weight': weight,
            'pages': len(scope),
            'pages_with_errors': sum(1 for v in values if v == 0),
            'pages_with_warnings': sum(1 for v in values if v == WARNING_VALUE),
            'site_errors': site[category]['error'],
            'site_warnings': site[category]['warning'],
            'top_issues': [{'issue': name, 'pages': n} for name, n in top],
        }

    scored = {c: v for c, v in categories.items() if v['score'] is not None}
    total_weight = sum(v['weight'] for v in scored.values())
    overall = None
    if total_weight:
        # Weighted from the unrounded inputs would differ by rounding only;
        # the rounded category scores keep the overall reproducible by hand
        overall = round(sum(v['score'] * v['weight'] for v in scored.values()) / total_weight)
    return {
        'version': FORMULA_VERSION,
        'overall': overall,
        'band': band(overall),
        'categories': categories,
        'unscored_issue_categories': sorted(c for c in unscored if c),
    }
