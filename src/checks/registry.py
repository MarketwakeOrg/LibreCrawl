"""Marketwake: the check registry.

A pack is a named, versioned set of checks with one scope:

    page        runs on every crawled HTML page, from IssueDetector.detect_issues
    site        runs once per site at the end of a crawl, from WebCrawler
    post_crawl  runs after the crawl over all pages (later PRs)
    rendered    runs on a sample of JavaScript-rendered pages (later PRs)

Each check declares its id, title, category and default severity once, in a
CheckSpec. A pack's run() returns findings built with Pack.finding(), which
are ordinary issue dicts (url, type, category, issue, details, as the UI and
exports already expect) plus check_id, pack, pack_version and evidence.

The check-spec and context shape follows Scrawly's registry
(github.com/IliasSami/scrawly-seo-crawler, MIT licence).
"""
from dataclasses import dataclass, field

SCOPES = ('page', 'site', 'post_crawl', 'rendered')
SEVERITIES = ('error', 'warning', 'info')


@dataclass(frozen=True)
class CheckSpec:
    check_id: str
    title: str             # the issue name shown in the UI, e.g. "Unsafe agent tool"
    category: str          # an existing issue category, e.g. "Agent Readiness"
    default_severity: str  # error | warning | info (the issue "type")
    why_it_matters: str = ''
    how_to_fix: str = ''

    def __post_init__(self):
        if self.default_severity not in SEVERITIES:
            raise ValueError(f'{self.check_id}: unknown severity {self.default_severity!r}')


@dataclass
class PageContext:
    """What a page pack can read: the crawl result row for one HTML page."""
    result: dict
    _cache: dict = field(default_factory=dict, repr=False)

    @property
    def url(self):
        return self.result.get('url', '')


@dataclass
class SiteContext:
    """What a site pack can read: the site's root URL and the crawl's user agent."""
    root_url: str
    user_agent: str = ''
    timeout: float = 10.0


class Pack:
    """Base class for a check pack. Subclasses set the class attributes and run()."""
    id = ''
    version = ''
    scope = 'page'
    checks = ()  # CheckSpec instances

    def __init__(self):
        if not self.id or not self.version:
            raise ValueError(f'{type(self).__name__} needs an id and a version')
        if self.scope not in SCOPES:
            raise ValueError(f'{self.id}: unknown scope {self.scope!r}')
        self._specs = {spec.check_id: spec for spec in self.checks}
        if len(self._specs) != len(self.checks):
            raise ValueError(f'{self.id}: duplicate check ids')

    def run(self, context):
        raise NotImplementedError

    def finding(self, check_id, url, details, evidence=None, severity=None):
        spec = self._specs[check_id]
        return {
            'url': url,
            'type': severity or spec.default_severity,
            'category': spec.category,
            'issue': spec.title,
            'details': details,
            'check_id': check_id,
            'pack': self.id,
            'pack_version': self.version,
            'evidence': evidence or {},
        }

    def describe(self):
        return {'pack': self.id, 'version': self.version, 'scope': self.scope,
                'checks': [spec.check_id for spec in self.checks]}


class Registry:
    def __init__(self):
        self._packs = {}

    def register(self, pack):
        if pack.id in self._packs:
            raise ValueError(f'pack {pack.id!r} is already registered')
        self._packs[pack.id] = pack
        return pack

    def packs(self, scope=None, disabled=()):
        disabled = set(disabled or ())
        return [p for p in self._packs.values()
                if p.id not in disabled and (scope is None or p.scope == scope)]

    def run_page_packs(self, result, disabled=()):
        """Findings from every enabled page pack for one crawl result row.

        A pack that raises is skipped for that page and reported, so one
        broken check never loses the rest of a page's issues.
        """
        context = PageContext(result)
        findings = []
        for pack in self.packs('page', disabled):
            try:
                findings.extend(pack.run(context) or [])
            except Exception as e:
                print(f'Check pack {pack.id} failed on {context.url}: {e}')
        return findings

    def run_site_packs(self, roots, disabled=(), user_agent='', timeout=10.0):
        """Findings from every enabled site pack, for each site root URL.

        Site packs make their own requests, so a pack that raises (or a site
        that cannot be reached) is reported and skipped, never fatal.
        """
        findings = []
        for root in roots:
            context = SiteContext(root, user_agent, timeout)
            for pack in self.packs('site', disabled):
                try:
                    findings.extend(pack.run(context) or [])
                except Exception as e:
                    print(f'Check pack {pack.id} failed on {root}: {e}')
        return findings

    def site_issue_names(self):
        """Issue names site packs can produce (a resumed crawl recomputes them)."""
        return {spec.title for p in self.packs('site') for spec in p.checks}

    def snapshot(self, disabled=()):
        """Which packs and versions a crawl runs, saved with the crawl."""
        return [p.describe() for p in self.packs(disabled=disabled)]


def _build_default_registry():
    from .packs.agent_readiness import AgentReadinessPack
    from .packs.page_checks import PageChecksPack
    from .packs.site_agent_access import SiteAgentAccessPack
    from .packs.site_security import SiteSecurityPack
    registry = Registry()
    registry.register(AgentReadinessPack())
    registry.register(PageChecksPack())
    registry.register(SiteAgentAccessPack())
    registry.register(SiteSecurityPack())
    return registry


default_registry = _build_default_registry()
