"""Marketwake: HTTPS, TLS and security headers, checked once per site.

Runs claude-seo's transport_check.py (github.com/AgriciDaniel/claude-seo, MIT,
vendored in src/vendor/claude_seo) against the site root: the TLS
certificate, http to https and www / non-www redirects, the security and
transport headers on the home page response, and cookie flags.
"""
from ..registry import CheckSpec, Pack
from ._claude_seo import run_with_user_agent, short, site_root

CATEGORY = 'Security'

# claude-seo finding id -> (LibreCrawl check id, issue name)
FINDINGS = {
    'tls-handshake-failed': ('SEC-001', 'TLS handshake failed'),
    'tls-cert-expired': ('SEC-002', 'TLS certificate expired'),
    'tls-cert-not-yet-valid': ('SEC-003', 'TLS certificate not yet valid'),
    'tls-cert-hostname-mismatch': ('SEC-004', 'TLS certificate does not cover the host'),
    'tls-cert-not-trusted': ('SEC-005', 'TLS certificate not trusted'),
    'tls-cert-expiring-soon': ('SEC-006', 'TLS certificate expires soon'),
    'tls-old-protocol': ('SEC-007', 'Old TLS version'),
    'tls-sibling-not-covered': ('SEC-008', 'www or non-www host fails HTTPS'),
    'http-no-https-redirect': ('SEC-009', 'HTTP does not redirect to HTTPS'),
    'http-https-redirect-chain': ('SEC-010', 'HTTP to HTTPS takes more than one redirect'),
    'http-https-redirect-temporary': ('SEC-011', 'HTTP to HTTPS redirect is temporary'),
    'www-not-consolidated': ('SEC-012', 'www and non-www not consolidated'),
    'www-sibling-unreachable': ('SEC-013', 'www or non-www host does not answer'),
    'hsts-missing': ('SEC-014', 'HSTS header missing'),
    'hsts-disabled': ('SEC-015', 'HSTS header has no effect'),
    'hsts-weak': ('SEC-016', 'HSTS header weak'),
    'csp-missing': ('SEC-017', 'Content-Security-Policy missing'),
    'csp-report-only': ('SEC-018', 'Content-Security-Policy is report-only'),
    'csp-weak': ('SEC-019', 'Content-Security-Policy weak'),
    'nosniff-missing': ('SEC-020', 'X-Content-Type-Options nosniff missing'),
    'clickjacking-protection-missing': ('SEC-021', 'Clickjacking protection missing'),
    'referrer-policy-missing': ('SEC-022', 'Referrer-Policy missing'),
    'referrer-policy-unsafe': ('SEC-023', 'Referrer-Policy unsafe'),
    'permissions-policy-missing': ('SEC-024', 'Permissions-Policy missing'),
    'cookie-missing-secure': ('SEC-025', 'Cookie without Secure flag'),
    'cookie-missing-httponly': ('SEC-026', 'Cookie without HttpOnly flag'),
    'cookie-missing-samesite': ('SEC-027', 'Cookie without SameSite'),
    'headers-not-checked': ('SEC-028', 'Security headers not checked'),
}
OTHER = ('SEC-029', 'Other security finding')

# Low-severity header gaps (no CSP, no nosniff, ...) are on most sites and
# rarely an SEO problem, so they are info; Medium and above are worth fixing.
SEVERITY = {'Critical': 'error', 'High': 'error', 'Medium': 'warning',
            'Low': 'info', 'Info': 'info'}


class SiteSecurityPack(Pack):
    id = 'site-security'
    version = '1.0.1'
    scope = 'site'
    checks = tuple(CheckSpec(cid, title, CATEGORY, 'warning')
                   for cid, title in list(FINDINGS.values()) + [OTHER])

    def run(self, context):
        root = site_root(context.root_url)
        report = run_with_user_agent(
            context.user_agent,
            lambda _a, transport: transport.run(root, timeout=context.timeout))
        if report.get('error'):
            return [self.finding('SEC-028', root, short(report['error']),
                                 {'claude_seo_finding': 'error'}, severity='info')]
        findings = []
        for item in report.get('findings') or []:
            check_id, _title = FINDINGS.get(item.get('id'), OTHER)
            raw = item.get('evidence') or {}
            evidence = {k: v for k, v in raw.items()
                        if isinstance(v, (str, int, float, bool)) or v is None}
            evidence.update(claude_seo_finding=item.get('id'),
                            claude_seo_severity=item.get('severity'))
            details = item.get('message') or ''
            # claude-seo keeps the reasons in lists ("max-age is under one
            # year", the cookie names); carry the first few into the details
            reasons = [str(r) for r in (raw.get('issues') or []) if r][:3]
            if reasons:
                evidence['reasons'] = reasons
                details += ' Why: ' + ' '.join(reasons)
            cookies = [str(c) for c in (raw.get('cookies') or []) if c][:5]
            if cookies:
                evidence['cookies'] = cookies
                details += ' Cookies: ' + ', '.join(cookies) + '.'
            findings.append(self.finding(check_id, root, short(details, 500), evidence,
                                         severity=SEVERITY.get(item.get('severity'), 'warning')))
        return findings
