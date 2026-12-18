"""SEO data extraction from HTML content"""
import re
import json
from urllib.parse import urljoin, urlparse

from .ngram_analyzer import visible_text, heading_texts


# Content inside these belongs to an embedded document or graphic, not to
# the page: an <svg> or <object> carries its own <title>. (html.parser keeps
# <iframe> content as raw text already, and <embed> is void, but both are
# listed so a parser change cannot start counting them.)
EMBEDDED_CONTAINERS = frozenset({'svg', 'iframe', 'embed', 'object'})

# Most canonical declarations kept per page (HTML tags plus Link headers)
MAX_CANONICALS = 10


def is_embedded(tag):
    """True when the tag sits inside an embedded document or graphic."""
    return any(parent.name in EMBEDDED_CONTAINERS for parent in tag.parents)


def rel_tokens(tag):
    """A link's rel attribute as lower-cased tokens (rel is multi-valued:
    rel="alternate canonical", and HTML is case-insensitive)."""
    rel = tag.get('rel') or []
    if isinstance(rel, str):
        rel = rel.split()
    return {token.lower() for token in rel}


_WORD_RE = re.compile(r'\b\w+\b')


# Marketwake: WebMCP agent readiness. LibreCrawl only detects and reports the
# tools a page offers to AI agents; it never calls a tool or submits a form.
MAX_AGENT_TOOL_NAMES = 50
# Words in a tool name or action URL path that mark a checkout, payment or
# irreversible action. Matched as whole words split on anything that is not
# a letter or digit, so "/display" does not match "pay".
AGENT_RISK_WORDS = frozenset({
    'checkout', 'pay', 'payment', 'order', 'purchase', 'cart',
    'delete', 'cancel', 'unsubscribe',
})
# Field name, id or autocomplete values that suggest payment details
_PAYMENT_FIELD_RE = re.compile(r'(?<![a-z0-9])(cc-number|cc-csc|cc-exp|card|cvv|iban)')
# Inputs an agent never fills
_NON_PARAM_INPUT_TYPES = frozenset({'hidden', 'submit', 'button', 'reset', 'image'})
_MODEL_CONTEXT_CALL_RE = re.compile(r'modelContext\s*\.\s*(?:registerTool|provideContext)\s*\(')
_TOOL_NAME_RE = re.compile(r'''\bname["']?\s*:\s*(["'])([^"'\\\r\n]{1,200})\1''')
_RISK_WORD_SPLIT_RE = re.compile(r'[^a-z0-9]+')
# Longest registration call scanned for tool names
_MAX_REGISTRATION_CHARS = 20000


def empty_agent_tools():
    """The agent_tools value for a page that offers no tools (Marketwake)."""
    return {
        'tools': [],
        'script_registration': False,
        'script_tool_names': [],
        'schema_actions': [],
        'forms_total': 0,
        'forms_without_tools': 0,
    }


def _risk_words(text):
    """Risk words found in text, matched as whole words."""
    words = set(_RISK_WORD_SPLIT_RE.split((text or '').lower()))
    return sorted(words & AGENT_RISK_WORDS)


def _name_risk_reasons(name):
    return [f'{word} in tool name' for word in _risk_words(name)]


def _registration_call_text(script_text, start):
    """The text of a registerTool(...) or provideContext(...) call, from
    just after its opening bracket to the matching closing one. Quoted
    strings are skipped so a bracket inside one does not end the call.
    Stops at _MAX_REGISTRATION_CHARS when the brackets never balance."""
    depth = 1
    quote = None
    i = start
    end = min(len(script_text), start + _MAX_REGISTRATION_CHARS)
    while i < end:
        ch = script_text[i]
        if quote:
            if ch == '\\':
                i += 1
            elif ch == quote:
                quote = None
        elif ch in '"\'`':
            quote = ch
        elif ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 0:
                break
        i += 1
    return script_text[start:i]


def _collect_schema_actions(nodes, found):
    """Add the name of every potentialAction item under nodes (JSON-LD,
    @graph arrays included) to found, in order, without repeats."""
    stack = [nodes]
    while stack and len(found) < MAX_AGENT_TOOL_NAMES:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(reversed(node))
        elif isinstance(node, dict):
            actions = node.get('potentialAction')
            for action in (actions if isinstance(actions, list) else [actions]):
                if isinstance(action, dict):
                    name = action.get('name')
                    if isinstance(name, str) and name.strip() and name.strip() not in found:
                        found.append(name.strip())
            stack.extend(reversed(list(node.values())))


class SEOExtractor:
    """Extracts SEO-related data from HTML content"""

    @staticmethod
    def extract_basic_seo_data(soup, result):
        """Extract basic SEO data (title, headings, meta description, etc.)"""
        # Extract title
        # Every <title> in the document counts (a second <head>, or one
        # stray in the body, is still a title search engines see) except
        # those of embedded graphics/documents (SVG icons, <object>)
        titles = [t for t in soup.find_all('title') if not is_embedded(t)]
        result['title'] = titles[0].get_text().strip() if titles else ''
        result['title_count'] = len(titles)

        # Extract meta description
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        result['meta_description'] = meta_desc.get('content', '').strip() if meta_desc else ''

        # Extract headings (find_all walks the tree once, same as find)
        h1_tags = soup.find_all('h1')
        result['h1'] = h1_tags[0].get_text().strip() if h1_tags else ''
        result['h1_count'] = len(h1_tags)

        h2_tags = soup.find_all('h2')
        result['h2'] = [h2.get_text().strip() for h2 in h2_tags[:10]]

        h3_tags = soup.find_all('h3')
        result['h3'] = [h3.get_text().strip() for h3 in h3_tags[:10]]

        # Page content without scripts, styles or repeated navigation, for
        # word count and n-gram analysis
        result['body_text'] = visible_text(soup)
        result['heading_texts'] = heading_texts(soup)
        result['word_count'] = len(_WORD_RE.findall(result['body_text']))

        # Extract language
        html_tag = soup.find('html')
        result['lang'] = html_tag.get('lang', '') if html_tag else ''

        # Extract charset
        charset_meta = soup.find('meta', attrs={'charset': True})
        if charset_meta:
            result['charset'] = charset_meta.get('charset', '')
        else:
            content_type_meta = soup.find('meta', attrs={'http-equiv': 'Content-Type'})
            if content_type_meta:
                content = content_type_meta.get('content', '')
                charset_match = re.search(r'charset=([^;]+)', content)
                result['charset'] = charset_match.group(1) if charset_match else ''

    @staticmethod
    def extract_meta_tags(soup, result):
        """Extract all meta tags"""
        meta_tags = soup.find_all('meta')
        description_count = 0

        for meta in meta_tags:
            name = meta.get('name', '').lower()
            content = meta.get('content', '')

            if name:
                result['meta_tags'][name] = content

                # Extract specific important meta tags
                if name == 'description':
                    description_count += 1
                elif name == 'viewport':
                    result['viewport'] = content
                elif name == 'robots':
                    result['robots'] = content
                elif name == 'author':
                    result['author'] = content
                elif name == 'keywords':
                    result['keywords'] = content
                elif name == 'generator':
                    result['generator'] = content
                elif name == 'theme-color':
                    result['theme_color'] = content

        result['meta_description_count'] = description_count

        # Canonical declarations: all of them, so several (conflicting or
        # not) can be reported. The first is the page's canonical.
        hrefs = [(link.get('href') or '').strip() for link in soup.find_all('link')
                 if 'canonical' in rel_tokens(link) and not is_embedded(link)]
        result['canonical_url'] = hrefs[0] if hrefs else ''
        result['canonicals'] = hrefs[:MAX_CANONICALS]
        result['canonical_count'] = len(hrefs)

    @staticmethod
    def extract_opengraph_tags(soup, result):
        """Extract OpenGraph meta tags"""
        og_metas = soup.find_all('meta', attrs={'property': re.compile(r'^og:')})

        for meta in og_metas:
            property_name = meta.get('property', '')
            content = meta.get('content', '')
            if property_name:
                key = property_name.replace('og:', '')
                result['og_tags'][key] = content

    @staticmethod
    def extract_twitter_tags(soup, result):
        """Extract Twitter Card meta tags"""
        twitter_metas = soup.find_all('meta', attrs={'name': re.compile(r'^twitter:')})

        for meta in twitter_metas:
            name = meta.get('name', '')
            content = meta.get('content', '')
            if name:
                key = name.replace('twitter:', '')
                result['twitter_tags'][key] = content

    @staticmethod
    def extract_json_ld(soup, result):
        """Extract JSON-LD structured data"""
        json_ld_scripts = soup.find_all('script', attrs={'type': 'application/ld+json'})

        for script in json_ld_scripts:
            try:
                json_data = json.loads(script.string)
                result['json_ld'].append(json_data)
            except (json.JSONDecodeError, AttributeError, TypeError):
                continue

    @staticmethod
    def extract_agent_tools(soup, html_content, result, base_url=None):
        """Marketwake: detect WebMCP tools the page offers to AI agents.

        Reads three sources: forms with toolname attributes, inline scripts
        that call modelContext.registerTool or provideContext, and
        potentialAction names in the page's structured data (so call this
        after extract_json_ld and extract_schema_org). Detection only: no
        tool is ever called and no form submitted.

        Tools registered only from external scripts (<script src>) are
        missed: those files are not fetched. A JavaScript-rendered crawl
        scans the rendered HTML, but tools that exist only at runtime are
        still a known gap.
        """
        agent = empty_agent_tools()
        result['agent_tools'] = agent
        page_url = base_url or result.get('url', '')

        # Declarative tools: forms. html.parser lower-cases attribute names.
        for form in soup.find_all('form'):
            try:
                if is_embedded(form):
                    continue
                agent['forms_total'] += 1
                name = (form.get('toolname') or '').strip()
                if not name:
                    agent['forms_without_tools'] += 1
                    continue

                action = (form.get('action') or '').strip()
                try:
                    form_action = urljoin(page_url, action) if action else page_url
                except ValueError:
                    form_action = action

                params = []
                reasons = []
                for field in form.find_all(['input', 'select', 'textarea']):
                    field_type = (field.get('type') or '').strip().lower() if field.name == 'input' else ''
                    if field_type == 'password' and 'password field' not in reasons:
                        reasons.append('password field')
                    for attr in ('name', 'id', 'autocomplete'):
                        match = _PAYMENT_FIELD_RE.search((field.get(attr) or '').lower())
                        if match:
                            reason = f'payment field ({match.group(1)})'
                            if reason not in reasons:
                                reasons.append(reason)
                    field_name = (field.get('name') or '').strip()
                    if not field_name or field_type in _NON_PARAM_INPUT_TYPES:
                        continue
                    description = (field.get('toolparamdescription') or '').strip()
                    params.append({
                        'name': field_name,
                        'description': description,
                        'has_description': bool(description),
                    })

                reasons += [f'{word} in action URL'
                            for word in _risk_words(urlparse(form_action).path)]
                reasons += _name_risk_reasons(name)
                agent['tools'].append({
                    'name': name,
                    'source': 'form',
                    'description': (form.get('tooldescription') or '').strip(),
                    'params': params,
                    'autosubmit': form.has_attr('toolautosubmit'),
                    'form_action': form_action,
                    'risk': 'high' if reasons else 'low',
                    'risk_reasons': reasons,
                })
            except Exception:
                continue  # one bad form never fails the page

        # Imperative tools: inline scripts (external ones are not fetched)
        for script in soup.find_all('script'):
            try:
                if script.get('src'):
                    continue
                if (script.get('type') or '').strip().lower() == 'application/ld+json':
                    continue
                text = script.string or script.get_text() or ''
                for call in _MODEL_CONTEXT_CALL_RE.finditer(text):
                    agent['script_registration'] = True
                    call_text = _registration_call_text(text, call.end())
                    for match in _TOOL_NAME_RE.finditer(call_text):
                        tool_name = match.group(2).strip()
                        if (tool_name and tool_name not in agent['script_tool_names']
                                and len(agent['script_tool_names']) < MAX_AGENT_TOOL_NAMES):
                            agent['script_tool_names'].append(tool_name)
            except Exception:
                continue  # one bad script never fails the page
        for tool_name in agent['script_tool_names']:
            reasons = _name_risk_reasons(tool_name)
            agent['tools'].append({
                'name': tool_name,
                'source': 'script',
                'description': '',
                'params': [],
                'autosubmit': False,
                'form_action': '',
                'risk': 'high' if reasons else 'low',
                'risk_reasons': reasons,
            })

        # Structured data that describes the tools (read only)
        try:
            _collect_schema_actions(result.get('json_ld') or [], agent['schema_actions'])
            for item in result.get('schema_org') or []:
                # Microdata items arrive flattened; an Action item's own name
                # is the action's name
                if not isinstance(item, dict):
                    continue
                item_type = str(item.get('type') or '').rstrip('/').rsplit('/', 1)[-1]
                name = (item.get('properties') or {}).get('name')
                if (item_type.endswith('Action') and isinstance(name, str) and name.strip()
                        and name.strip() not in agent['schema_actions']
                        and len(agent['schema_actions']) < MAX_AGENT_TOOL_NAMES):
                    agent['schema_actions'].append(name.strip())
        except Exception:
            pass

    @staticmethod
    def extract_analytics_tracking(soup, html_content, result):
        """Detect analytics and tracking scripts"""
        # Google Analytics patterns
        ga_patterns = [
            r'gtag\(',
            r'ga\(',
            r'GoogleAnalyticsObject',
            r'google-analytics\.com',
            r'googletagmanager\.com'
        ]

        # GA4 ID pattern
        ga4_match = re.search(r'G-[A-Z0-9]{10}', html_content)
        if ga4_match:
            result['analytics']['ga4_id'] = ga4_match.group()
            result['analytics']['gtag'] = True

        # GTM ID pattern
        gtm_match = re.search(r'GTM-[A-Z0-9]+', html_content)
        if gtm_match:
            result['analytics']['gtm_id'] = gtm_match.group()

        # Check for various analytics
        for pattern in ga_patterns:
            if re.search(pattern, html_content, re.IGNORECASE):
                result['analytics']['google_analytics'] = True
                break

        # Facebook Pixel
        if re.search(r'fbq\(|facebook\.com/tr', html_content, re.IGNORECASE):
            result['analytics']['facebook_pixel'] = True

        # Hotjar
        if re.search(r'hotjar\.com|hj\(', html_content, re.IGNORECASE):
            result['analytics']['hotjar'] = True

        # Mixpanel
        if re.search(r'mixpanel\.com|mixpanel\.track', html_content, re.IGNORECASE):
            result['analytics']['mixpanel'] = True

    @staticmethod
    def extract_images(soup, base_url, result):
        """Extract image information"""
        images = soup.find_all('img')

        for img in images:
            src = img.get('src', '')
            # alt="" is correct markup for a decorative image, and is not the
            # same as having no alt attribute. Keep the two apart (issue #95).
            raw_alt = img.get('alt')
            alt = raw_alt if raw_alt is not None else ''

            if src:
                # Convert relative URLs to absolute
                try:
                    if src.startswith('//'):
                        src = 'https:' + src
                    elif src.startswith('/'):
                        parsed_base = urlparse(base_url)
                        src = f"{parsed_base.scheme}://{parsed_base.netloc}{src}"
                    elif not src.startswith(('http://', 'https://')):
                        src = urljoin(base_url, src)
                except ValueError:
                    pass  # malformed src: keep it as written

                result['images'].append({
                    'src': src,
                    'alt': alt,
                    'has_alt': raw_alt is not None,
                    'width': img.get('width', ''),
                    'height': img.get('height', '')
                })

    @staticmethod
    def extract_link_counts(soup, result, base_domain):
        """Count internal vs external links"""
        links = soup.find_all('a', href=True)

        for link in links:
            href = link.get('href', '')
            if href and not href.startswith(('#', 'mailto:', 'tel:', 'javascript:')):
                try:
                    parsed_url = urlparse(urljoin(result['url'], href))
                except ValueError:
                    continue  # malformed href, e.g. "http://[bad/"

                # Handle www vs non-www domains
                url_domain_clean = parsed_url.netloc.replace('www.', '', 1)
                base_domain_clean = base_domain.replace('www.', '', 1)

                if url_domain_clean == base_domain_clean:
                    result['internal_links'] += 1
                else:
                    result['external_links'] += 1

    @staticmethod
    def extract_hreflang(soup, result):
        """Extract hreflang links"""
        hreflang_links = soup.find_all('link', attrs={'rel': 'alternate', 'hreflang': True})

        for link in hreflang_links:
            hreflang = link.get('hreflang', '')
            href = link.get('href', '')
            if hreflang and href:
                result['hreflang'].append({
                    'lang': hreflang,
                    'url': href
                })

    @staticmethod
    def extract_schema_org(soup, result):
        """Extract Schema.org microdata"""
        schema_items = soup.find_all(attrs={'itemtype': True})

        for item in schema_items:
            itemtype = item.get('itemtype', '')
            if itemtype:
                result['schema_org'].append({
                    'type': itemtype,
                    'properties': SEOExtractor._extract_microdata_properties(item)
                })

    @staticmethod
    def _extract_microdata_properties(element):
        """Extract microdata properties from an element"""
        properties = {}

        # Find all elements with itemprop
        prop_elements = element.find_all(attrs={'itemprop': True})

        for prop_elem in prop_elements:
            prop_name = prop_elem.get('itemprop', '')

            # Get content based on element type
            if prop_elem.name in ['meta']:
                content = prop_elem.get('content', '')
            elif prop_elem.name in ['img']:
                content = prop_elem.get('src', '')
            elif prop_elem.name in ['a']:
                content = prop_elem.get('href', '')
            else:
                content = prop_elem.get_text().strip()

            if prop_name and content:
                properties[prop_name] = content

        return properties

    @staticmethod
    def create_empty_result(url, depth, status_code=0, error=None, error_type=None):
        """Create an empty result structure.

        error_type: optional classification when status_code is 0 (no HTTP
        response). Values: 'dns_not_found', 'connection_refused', 'timeout',
        'ssl_error', 'connection_error', 'file_too_large', or None.
        """
        return {
            'url': url,
            'status_code': status_code,
            'error_type': error_type,
            'content_type': '',
            'size': 0,
            'is_internal': False,
            'depth': depth,
            'title': '',
            'meta_description': '',
            'h1': '',
            'h2': [],
            'h3': [],
            'word_count': 0,
            'body_text': '',
            'heading_texts': [],
            'meta_tags': {},
            'og_tags': {},
            'twitter_tags': {},
            'canonical_url': '',
            'lang': '',
            'charset': '',
            'viewport': '',
            'robots': '',
            'author': '',
            'keywords': '',
            'generator': '',
            'theme_color': '',
            'json_ld': [],
            'analytics': {
                'google_analytics': False,
                'gtag': False,
                'ga4_id': '',
                'gtm_id': '',
                'facebook_pixel': False,
                'hotjar': False,
                'mixpanel': False
            },
            'images': [],
            'external_links': 0,
            'internal_links': 0,
            'response_time': 0,
            'redirects': [],
            'hreflang': [],
            'schema_org': [],
            # Marketwake: WebMCP agent readiness
            'agent_tools': empty_agent_tools(),
            'linked_from': [],
            'error': error
        }
