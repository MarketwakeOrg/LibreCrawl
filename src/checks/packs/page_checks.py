"""Marketwake: claude-seo's page checks, the ones approved on 21 Dec 2026.

claude-seo's page_checks.py (github.com/AgriciDaniel/claude-seo, MIT, vendored
in src/vendor/claude_seo) runs 49 checks on a page's HTML. The crawler runs
it on the HTML it already fetched (WebCrawler._run_page_checks) and keeps the
findings below on the row as _page_checks; this pack turns them into issues.

Which checks are reported, and why the rest are not, is in the project doc
"AI DRAFT LibreCrawl page checks mapping - 21 Dec 2026". To report a skipped
check, add it to REPORTED with a new check id and bump the pack version.
"""
from ..registry import CheckSpec, Pack

# claude-seo check id -> (check id, issue name, category, severity)
REPORTED = {
    'mixed-content': ('PG-001', 'Mixed Content', 'Security', 'error'),
    'placeholder-text': ('PG-002', 'Placeholder Text (lorem ipsum)', 'Content', 'error'),
    'invalid-jsonld': ('PG-003', 'Invalid JSON-LD', 'Structured Data', 'error'),
    'html-over-2mb': ('PG-004', 'HTML Over 2 MB', 'Performance', 'error'),
    'ai-directive-text': ('PG-005', 'Hidden Instructions to AI Assistants', 'AI Crawler Access', 'warning'),
    'meta-refresh-redirect': ('PG-006', 'Meta Refresh Redirect', 'Redirects', 'warning'),
    'hreflang-missing-self': ('PG-007', 'Hreflang Missing Self-Reference', 'International', 'warning'),
    'images-missing-alt': ('PG-008', 'Images Without Alt Text', 'Accessibility', 'warning'),
    'control-images-missing-alt': ('PG-009', 'Link or Button Images Without a Label', 'Accessibility', 'warning'),
    'first-image-lazy-loaded': ('PG-010', 'First Image Lazy Loaded', 'Performance', 'warning'),
    'links-without-text': ('PG-011', 'Links Without Text', 'Accessibility', 'warning'),
    'missing-og-image': ('PG-012', 'Missing og:image', 'Social', 'info'),
    'generic-anchor-text': ('PG-013', 'Generic Link Text', 'Links', 'info'),
    'url-uppercase': ('PG-014', 'Uppercase in URL', 'URLs', 'info'),
    'url-double-slash': ('PG-015', 'Double Slash in URL', 'URLs', 'info'),
}

# LibreCrawl checks these replace while this pack is on (IssueDetector)
REPLACED_ISSUES = ('Images Without Alt Text', 'Large Page Size')

PACK_ID = 'page-checks'


def compact_findings(report):
    """The reported findings from a run_checks() report, small enough to keep on a row."""
    out = []
    for item in (report or {}).get('findings') or []:
        if item.get('id') in REPORTED:
            entry = {'id': item['id'], 'message': str(item.get('message') or ''),
                     'evidence': str(item.get('evidence') or '')[:200]}
            if item.get('count') is not None:
                entry['count'] = item['count']
            out.append(entry)
    return out


class PageChecksPack(Pack):
    id = PACK_ID
    version = '1.0.0'
    scope = 'page'
    checks = tuple(CheckSpec(cid, title, category, severity)
                   for cid, title, category, severity in REPORTED.values())

    def run(self, context):
        found = context.result.get('_page_checks') or []
        findings = []
        for item in found:
            check_id, _title, _category, _severity = REPORTED[item['id']]
            details = item['message']
            if item.get('evidence'):
                details += f" Seen: {item['evidence']}"
            evidence = {'claude_seo_check': item['id']}
            if item.get('count') is not None:
                evidence['count'] = item['count']
            findings.append(self.finding(check_id, context.url, details[:500], evidence))
        return findings
