"""Marketwake: how a site treats AI crawlers and agents, checked once per site.

Runs claude-seo's agentic_check.py (github.com/AgriciDaniel/claude-seo, MIT,
vendored in src/vendor/claude_seo) against the site root: robots.txt groups
for 13 AI user agents, Content-Signal, llms.txt, Markdown delivery, agent
discovery documents and 404 handling. WebMCP findings are left to the page
pack agent-readiness, which checks every crawled page.

Checks built on proposals rather than standards (llms.txt, Markdown delivery,
Agentic Resource Discovery, /.well-known agent documents, Content-Signal) are
reported as info at most: Google says it does not use them, so they are
opportunities, not faults.
"""
from ..registry import CheckSpec, Pack
from ._claude_seo import run_with_user_agent, short, site_root

CATEGORY = 'AI Crawler Access'
PROPOSALS = {'content-signal', 'llms-txt', 'markdown-delivery', 'ard-catalog', 'well-known'}
SKIPPED = {'webmcp-tools', 'webmcp-entry-point', 'webmcp-form-annotations', 'waf-ua-matrix'}


class SiteAgentAccessPack(Pack):
    id = 'site-agent-access'
    version = '1.0.1'
    scope = 'site'
    checks = (
        CheckSpec('SAA-001', 'AI crawler access summary', CATEGORY, 'info',
                  why_it_matters='Which AI crawlers and agents robots.txt lets in, by vendor '
                                 'and purpose (training, search, user fetches).'),
        CheckSpec('SAA-002', 'AI search crawler blocked in robots.txt', CATEGORY, 'warning',
                  why_it_matters='A blocked AI search crawler cannot cite the site in that '
                                 "engine's answers.",
                  how_to_fix='Allow the crawler in robots.txt unless blocking it is intended.'),
        CheckSpec('SAA-003', 'No robots.txt groups for AI crawlers', CATEGORY, 'info',
                  why_it_matters='Every AI crawler falls through to the * group, so training, '
                                 'search and user fetches get one policy.',
                  how_to_fix='Add named groups if the policy should differ by purpose.'),
        CheckSpec('SAA-004', 'User-triggered AI agents blocked in robots.txt', CATEGORY, 'info',
                  why_it_matters='Several of these agents do not treat robots.txt as binding.',
                  how_to_fix='Protect private paths with authentication, not robots.txt.'),
        CheckSpec('SAA-005', 'robots.txt missing or unreachable', CATEGORY, 'warning',
                  how_to_fix='Serve /robots.txt with status 200.'),
        CheckSpec('SAA-006', 'Content-Signal missing or incomplete', CATEGORY, 'info',
                  why_it_matters='States search, AI input and AI training preferences. A '
                                 'proposal; Google says it does not act on it.'),
        CheckSpec('SAA-007', 'llms.txt missing or invalid', CATEGORY, 'info',
                  why_it_matters='A proposal some AI tools read; Google says it does not use it.'),
        CheckSpec('SAA-008', 'No Markdown version for AI agents', CATEGORY, 'info',
                  why_it_matters='Some agents ask for Markdown; a proposal, not a ranking factor.'),
        CheckSpec('SAA-009', 'Agent discovery documents missing or invalid', CATEGORY, 'info',
                  why_it_matters='ARD manifests and /.well-known agent documents are proposals '
                                 'that help agents find a site\'s APIs and tools.'),
        CheckSpec('SAA-010', 'Content needs JavaScript to render', CATEGORY, 'warning',
                  why_it_matters='Most AI crawlers do not run JavaScript, so they see an empty page.',
                  how_to_fix='Render the main content on the server.'),
        CheckSpec('SAA-011', 'Missing pages do not return 404', CATEGORY, 'warning',
                  why_it_matters='Soft 404s waste crawl budget and can be indexed as real pages.',
                  how_to_fix='Return status 404 (or 410) for URLs that do not exist.'),
        CheckSpec('SAA-012', 'Site not reachable for a plain HTTP client', CATEGORY, 'error',
                  why_it_matters='Crawlers that do not run a browser cannot read the site.'),
        CheckSpec('SAA-013', 'Other agent readiness finding', CATEGORY, 'info'),
    )

    CHECK_MAP = {
        'robots-reachable': 'SAA-005', 'robots-user-agents': 'SAA-004',
        'content-signal': 'SAA-006', 'llms-txt': 'SAA-007', 'markdown-delivery': 'SAA-008',
        'ard-catalog': 'SAA-009', 'well-known': 'SAA-009', 'server-rendered': 'SAA-010',
        'http-404': 'SAA-011', 'page-reachable': 'SAA-012',
    }

    def run(self, context):
        root = site_root(context.root_url)
        report = run_with_user_agent(context.user_agent,
                                     lambda agentic, _t: agentic.audit(root))
        findings = []
        # An unreachable site fails every other check for the same reason,
        # so it gets one finding rather than a page of knock-on ones
        for check in report.get('checks') or []:
            if check.get('id') == 'page-reachable' and check.get('status') == 'fail':
                evidence = check.get('evidence') or {}
                reason = evidence.get('error') or evidence.get('status') or ''
                return [self.finding('SAA-012', root,
                                     short(f'{check.get("fix") or ""} {reason}'.strip()),
                                     {'claude_seo_check': 'page-reachable',
                                      'error': short(reason, 160)})]
        robots = (report.get('data') or {}).get('robots') or {}
        agents = [a for a in (robots.get('agents') or []) if isinstance(a, dict)]
        if agents:
            blocked = [a['token'] for a in agents if not a.get('root_allowed')]
            allowed = [a['token'] for a in agents if a.get('root_allowed')]
            findings.append(self.finding(
                'SAA-001', root,
                f'Blocked at /: {", ".join(blocked) or "none"}. '
                f'Allowed: {", ".join(allowed) or "none"}.',
                {'agents': [{'token': a.get('token'), 'vendor': a.get('vendor'),
                             'role': a.get('role'), 'allowed': bool(a.get('root_allowed')),
                             'group': a.get('group')} for a in agents]}))

        for check in report.get('checks') or []:
            status = check.get('status')
            if status in ('pass', 'na', None):
                continue
            cid = str(check.get('id') or '')
            base = cid.split(':', 1)[0]
            if base in SKIPPED:
                continue
            evidence = check.get('evidence') or {}
            if base == 'robots-ai-groups':
                blocked = evidence.get('search_crawlers_blocked_at_root') or []
                check_id = 'SAA-002' if blocked else 'SAA-003'
                details = (f'Blocked AI search crawlers: {", ".join(blocked)}. '
                           if blocked else '') + short(check.get('fix'))
            else:
                check_id = self.CHECK_MAP.get(base, 'SAA-013')
                details = short(check.get('fix') or check.get('title'))
            severity = self._severity(base, status, check.get('priority'))
            findings.append(self.finding(check_id, root, details,
                                         {'claude_seo_check': cid, 'status': status,
                                          'priority': check.get('priority'),
                                          'standard': short(check.get('standard'), 160)},
                                         severity=severity))
        return findings

    @staticmethod
    def _severity(base, status, priority):
        if base in PROPOSALS or status == 'info':
            return 'info'
        if status == 'fail' and priority in ('P0', 'P1'):
            return 'error'
        return 'warning'
