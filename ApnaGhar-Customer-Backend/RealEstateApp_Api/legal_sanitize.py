"""Allow-list HTML sanitiser for legal documents and FAQ answers.

The output is REBUILT from parsed events: only known tags and attributes are ever written and every text / attribute value is
escaped again, so nothing from the input can reach the page verbatim."""
import re
from html import escape
from html.parser import HTMLParser

ALLOWED = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'br', 'hr', 'strong', 'b', 'em', 'i', 'u', 's', 'sub', 'sup', 'ul', 'ol', 'li',
           'blockquote', 'a', 'table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td', 'img', 'code', 'pre', 'mark'}
VOID = {'br', 'hr', 'img'}
# dropped together with everything inside them
DROP_WITH_CONTENT = {'script', 'style', 'iframe', 'object', 'svg', 'math', 'noscript', 'template', 'textarea', 'select', 'title', 'xml', 'noembed', 'noframes', 'applet', 'frameset'}
ALIGNABLE = {'p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'td', 'th'}
MAX_LENGTH = 400000


def safe_href(value):
    v = re.sub(r'[\x00-\x20\x7f-\x9f]+', '', str(value or ''))
    low = v.lower()
    if low.startswith(('http://', 'https://', 'mailto:', 'tel:', '#')):
        return str(value).strip()
    if v.startswith('/') and not v.startswith(('//', '/\\')):
        return str(value).strip()
    return ''


def safe_src(value):
    v = str(value or '').strip()
    if re.search(r'[\s<>"\'\\]', v):
        return ''
    return v if v.lower().startswith('https://') or (v.startswith('/media/') and '..' not in v) else ''


class _Clean(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack, self.dropping = [], [], []

    def _attrs(self, tag, attrs):
        a = {k.lower(): (v or '') for k, v in attrs}
        keep = []
        if tag == 'a':
            href = safe_href(a.get('href'))
            if href:
                keep.append(('href', href))
                if href.lower().startswith(('http://', 'https://')):
                    keep += [('target', '_blank'), ('rel', 'noopener noreferrer nofollow')]
            if a.get('title'):
                keep.append(('title', a['title'][:200]))
        elif tag == 'img':
            src = safe_src(a.get('src'))
            if not src:
                return None
            keep += [('src', src), ('alt', a.get('alt', '')[:200]), ('loading', 'lazy')]
            keep += [(k, a[k]) for k in ('width', 'height') if re.fullmatch(r'\d{1,4}', a.get(k, ''))]
        elif tag in ('td', 'th'):
            keep += [(k, a[k]) for k in ('colspan', 'rowspan') if re.fullmatch(r'[1-9]\d?', a.get(k, '')) and a[k] != '1']
        elif tag == 'ol' and re.fullmatch(r'\d{1,4}', a.get('start', '')):
            keep.append(('start', a['start']))
        if tag in ALIGNABLE:
            m = re.search(r'(?:^|;)\s*text-align\s*:\s*(left|center|right|justify)\s*(?:;|$)', a.get('style', ''), re.I)
            if m:
                keep.append(('style', 'text-align: ' + m.group(1).lower()))
        return keep

    def handle_starttag(self, tag, attrs):
        if tag in DROP_WITH_CONTENT:
            self.dropping.append(tag)
            return
        if self.dropping or tag not in ALLOWED:
            return
        keep = self._attrs(tag, attrs)
        if keep is None:
            return
        self.out.append('<' + tag + ''.join(f' {k}="{escape(str(v), quote=True)}"' for k, v in keep) + '>')
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        if tag in DROP_WITH_CONTENT:
            return
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.dropping:
            if tag in self.dropping:
                while self.dropping and self.dropping.pop() != tag:
                    pass
            return
        if tag not in self.stack:
            return
        while self.stack:
            t = self.stack.pop()
            self.out.append(f'</{t}>')
            if t == tag:
                break

    def handle_data(self, data):
        if not self.dropping:
            self.out.append(escape(data, quote=False))


def sanitize(html):
    p = _Clean()
    p.feed(str(html or '')[:MAX_LENGTH])
    p.close()
    while p.stack:
        p.out.append(f'</{p.stack.pop()}>')
    return ''.join(p.out).strip()


def plain_text(html):
    from html import unescape
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', ' ', str(html or '')))).strip()
