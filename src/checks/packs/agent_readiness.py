"""Marketwake: WebMCP tools a page offers to AI agents (moved from IssueDetector).

Reads the agent_tools data that seo_extractor.extract_agent_tools saves on each
page. Pages without tools get no finding: most of the web has none, and a
sitewide flood would bury real issues. Detects and reports only; nothing here
calls a tool or submits a form.
"""
from ..registry import CheckSpec, Pack

CATEGORY = 'Agent Readiness'


class AgentReadinessPack(Pack):
    id = 'agent-readiness'
    version = '1.0.0'
    scope = 'page'
    checks = (
        CheckSpec('AR-001', 'Agent tool autosubmits a risky form', CATEGORY, 'error',
                  why_it_matters='An agent can complete a risky action (checkout, payment, '
                                 'deletion) without the user confirming.',
                  how_to_fix='Remove toolautosubmit from this form, or stop exposing it as a tool.'),
        CheckSpec('AR-002', 'Unsafe agent tool', CATEGORY, 'error',
                  why_it_matters='The page exposes a risky action to AI agents.',
                  how_to_fix='Stop exposing the action as a tool, or require user confirmation.'),
        CheckSpec('AR-003', 'Agent tool missing description', CATEGORY, 'warning',
                  why_it_matters='Agents choose tools by their description; without one the '
                                 'tool is likely to be skipped or misused.',
                  how_to_fix='Add a tooldescription attribute that says what the tool does.'),
        CheckSpec('AR-004', 'Tool parameters missing descriptions', CATEGORY, 'warning',
                  why_it_matters='Agents fill parameters from their descriptions.',
                  how_to_fix='Add toolparamdescription to each form field the tool uses.'),
        CheckSpec('AR-005', 'Agent tools found', CATEGORY, 'info',
                  why_it_matters='Lists the tools the page offers, for the Agent readiness report.'),
    )

    def run(self, context):
        url = context.url
        agent = context.result.get('agent_tools')
        if not isinstance(agent, dict):
            return []
        tools = [t for t in (agent.get('tools') or []) if isinstance(t, dict)]
        if not tools and not agent.get('script_registration'):
            return []

        findings = []
        for tool in tools:
            name = tool.get('name', '')
            if tool.get('risk') == 'high':
                why = ', '.join(tool.get('risk_reasons') or []) or 'risky action'
                evidence = {'tool': name, 'source': tool.get('source'),
                            'risk_reasons': list(tool.get('risk_reasons') or [])}
                if tool.get('source') == 'form' and tool.get('autosubmit'):
                    findings.append(self.finding(
                        'AR-001', url,
                        f'"{name}" lets an agent submit without the user confirming ({why})',
                        evidence))
                else:
                    findings.append(self.finding(
                        'AR-002', url, f'"{name}" exposes a risky action to agents ({why})',
                        evidence))
            if tool.get('source') != 'form':
                continue
            if not (tool.get('description') or '').strip():
                findings.append(self.finding(
                    'AR-003', url,
                    f'"{name}" has no tooldescription; agents pick tools by their description',
                    {'tool': name}))
            missing = [p.get('name', '') for p in (tool.get('params') or [])
                       if isinstance(p, dict) and not p.get('has_description')]
            if missing:
                findings.append(self.finding(
                    'AR-004', url, f'"{name}": {", ".join(missing)}',
                    {'tool': name, 'params': missing}))

        if tools:
            names = [t.get('name', '') for t in tools]
            details = f'{len(tools)} tool{"s" if len(tools) != 1 else ""}: {", ".join(names)}'
        else:
            names = []
            details = 'A script registers tools, but their names could not be read'
        findings.append(self.finding('AR-005', url, details,
                                     {'tool_count': len(tools), 'tools': names}))
        return findings
