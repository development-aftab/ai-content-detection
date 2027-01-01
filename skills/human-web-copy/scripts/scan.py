#!/usr/bin/env python3
"""Scan website copy for common AI writing patterns. Standard library only.

  scan.py PATH_OR_URL [...] [--json] [--max N]
  scan.py --compare OLD NEW

Counts patterns. It does NOT estimate the probability that text is AI-written.
"""
import argparse, json, os, re, sys, urllib.request
from collections import Counter
from html.parser import HTMLParser

EXTS = {'.html', '.htm', '.php', '.md', '.mdx', '.txt', '.jsx', '.tsx', '.vue',
        '.svelte', '.astro', '.liquid', '.twig', '.njk', '.hbs'}
SKIP_DIRS = {'node_modules', '.git', 'vendor', 'dist', 'build', '.next', '.nuxt',
             'wp-admin', 'wp-includes', '__pycache__', '.venv'}
BLOCK = set('p div section article header footer main aside nav ul ol li dl dt dd h1 h2 h3 h4 h5 h6 '
            'table tr td th blockquote figure figcaption form button label option title br hr '
            'summary details a'.split()) - {'a'}
SKIP = {'script', 'style', 'noscript', 'svg', 'template', 'code', 'pre', 'textarea'}

I = re.I
LEFTOVER = [
    ('chatbot reply text', re.compile(r"\b(?:I hope this helps|as an AI (?:language )?model|you're absolutely right|would you like me to|let me know if you(?:'d| would) like (?:me|any)|here(?:'s| is) (?:a|the|your) (?:revised|rewritten|polished|updated|improved|draft)|knowledge cutoff)\b|^(?:Certainly|Of course|Sure)!", I)),
    ('placeholder', re.compile(r"\[(?:Your|Company|Client|Insert|Add|Business|City|Phone|Email|Name|Year|Date|Founder|Number|Product|Service)\b[^\]\n]{0,40}\](?!\()|\b20\d\d-XX-XX\b|\bINSERT_[A-Z_]+|\blorem ipsum\b", I)),
    ('unfinished page notice', re.compile(r"\b(?:awaiting (?:approved |final )?(?:copy|content)|(?:policy|content|copy) pending|(?:no|without) approved [\w ]{0,20}(?:copy|design)|replace (?:this|the) (?:content|text|copy)|(?:copy|content|text) goes here|legal sign-off)\b", I)),
    ('AI citation debris', re.compile(r"oaicite|contentReference|turn\d+(?:search|image|view)\d+|oai_citation|attributableIndex", I)),
]
LINK_LEFT = re.compile(r"utm_source=(?:chatgpt|openai|copilot|perplexity)|referrer=grok|//(?:www\.)?example\.com", I)
COMMENT_LEFT = re.compile(r"\b(?:before publish|before publication|add if available|verify (?:this|before)|once confirmed|as an AI|chatgpt|replace (?:this|with) (?:your|actual|real))", I)
RAW_MD = re.compile(r"\*\*[^*\n]{2,60}\*\*|^#{2,4} \w")

VOCAB = re.compile(r"\b(?:align(?:s|ed|ing)? with|bolster(?:s|ed|ing)?|crucial|deep dive|delv(?:e|es|ing)|emphasi[sz]ing|enduring|enhanc(?:e|es|ed|ing)|foster(?:s|ed|ing)?|garner(?:s|ed|ing)?|highlight(?:s|ing)|interplay|intrica(?:te|cies)|landscape|meticulous(?:ly)?|pivotal|robust|showcas(?:e|es|ed|ing)|tapestry|testament|underscor(?:e|es|ed|ing)|valuable|vibrant|seamless(?:ly)?|elevat(?:e|es|ing)|unlock(?:s|ing)?|unleash(?:es|ing)?|empower(?:s|ed|ing)?|leverag(?:e|es|ing)|cutting-edge|game-chang(?:er|ing)|supercharg(?:e|es|ing)|harness(?:es|ing)?|holistic|state-of-the-art|ever-evolving)\b|^Additionally\b", I)
PATTERNS = [
    ('negative parallelism', 2, re.compile(r"\bnot (?:just|only|merely|simply)\b[^.?!]{2,90}?(?:\bbut\b|[,;:\u2014\u2013-]\s*(?:it|we|they|you)(?:['\u2019]\w+)?\b)|\b(?:don['\u2019]t|doesn['\u2019]t|isn['\u2019]t|aren['\u2019]t) (?:just|only|merely|simply)\b|\b(?:it|this)(?:['\u2019]s| is) not [^.?!]{2,60}[,;.\u2014]\s*(?:it|this)(?:['\u2019]s| is)\b|\bno [\w -]{2,25}, no [\w -]{2,25}[,.]? just\b", I)),
    ('"rather than" framing', 1, re.compile(r"\brather than\b", I)),
    ('tacked-on -ing clause', 2, re.compile(r",\s*(?:\w+ly )?(?:ensuring|highlighting|underscoring|emphasi[sz]ing|reflecting|symboli[sz]ing|contributing to|fostering|cultivating|enhancing|showcasing|empowering|enabling|allowing|making it|driving|delivering)\b[^.?!]{3,}", I)),
    ('inflated significance', 2, re.compile(r"\b(?:testament to|(?:crucial|pivotal|vital|significant|key) (?:role|moment)|(?:evolving|digital|competitive) landscape|indelible mark|setting the stage|turning point|deeply rooted|lasting impact)\b", I)),
    ('promotional filler', 2, re.compile(r"\b(?:boasts?|nestled|in the heart of|renowned|look no further|next level|fast-paced (?:digital )?(?:world|environment)|in today['\u2019]s [\w -]{0,25}(?:world|landscape|age|era)|tailored solutions?|commitment to (?:excellence|quality|innovation)|your trusted partner|one-stop|transform your|(?:start|begin) your journey|digital experiences?|strong (?:digital|online) presence)\b", I)),
    ('generic claim', 2, re.compile(r"\b(?:what matters most|(?:we are|we['\u2019]re) committed to|our focus is on|innovative (?:approach|solutions?)|key stakeholders|informed decisions|(?:vital|valuable|actionable) insights|better results|sets us apart|maximum (?:protection|efficiency|asset protection)|every phase of|(?:advanced|tailored|comprehensive|customi[sz]ed) (?:[\w-]+ ){0,2}(?:solutions?|systems?|services)|technical innovation|legacy of \w+|(?:tactical|operational) excellence|drive (?:growth|success|results))\b", I)),
    ('unprovable absolute', 2, re.compile(r"\b(?:unbreachable|flawless(?:ly)?|uncompromis(?:ed|ing)|zero downtime|absolute(?:ly)? (?:compliance|privacy|security|values|protection)|unmatched|unparalleled|unrivall?ed|100% (?:secure|safe|satisfaction)|world-class|best-in-class)\b", I)),
    ('avoids is/has', 1, re.compile(r"\b(?:serves?|stands?|functions?|operates?) as\b|\bholds the distinction\b", I)),
    ('vague authority', 2, re.compile(r"\b(?:experts (?:agree|argue|say|believe)|industry (?:reports|experts|leaders)|studies (?:show|suggest)|research shows|observers have|widely (?:regarded|recogni[sz]ed)|leading (?:media|publications))\b", I)),
    ('vague connection', 1, re.compile(r"\b(?:associated|connected) with\b|\bin connection with\b", I)),
    ('hedging disclaimer', 1, re.compile(r"\b(?:should be (?:treated|viewed|seen) as|it(?:['\u2019]s| is) (?:important|worth) (?:to )?not(?:e|ing)|based on available information|does not (?:by itself )?establish)\b", I)),
    ('challenges formula', 2, re.compile(r"\bdespite (?:its|these|the)\b[^.]{0,80}\bchallenges?\b|\bfuture (?:outlook|prospects)\b", I)),
    ('possible rule of three', 1, re.compile(r"\b[a-z-]{4,}, [a-z-]{4,},? (?:and|&) [a-z-]{4,}\b", I)),
]
EMOJI = re.compile('^[\u2600-\u27bf\U0001f300-\U0001faff]')
SMALL = set('a an the and or but nor of in on at to for by with from as is vs via your our'.split())


class Extract(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.comments, self.links = [], [], []
        self.buf, self.line, self.tag, self.skip = [], 1, 'p', 0
        self.bold_start = False

    def flush(self):
        raw = ''.join(self.buf)
        t = re.sub(r'\s+', ' ', raw).strip()
        if t:
            self.blocks.append((self.line, self.tag, t, self.bold_start))
        self.buf, self.bold_start = [], False

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        for k, v in attrs:
            if k in ('href', 'src') and v:
                self.links.append((self.getpos()[0], v))
            if k in ('alt', 'placeholder') and v and len(v.split()) > 3:
                self.blocks.append((self.getpos()[0], k, v, False))
            if tag == 'meta' and k == 'content' and v and len(v.split()) > 4:
                name = dict(attrs).get('name') or dict(attrs).get('property') or ''
                if 'description' in name or 'title' in name:
                    self.blocks.append((self.getpos()[0], 'meta', v, False))
        if tag in BLOCK:
            self.flush()
            self.tag = tag
        elif tag in ('strong', 'b') and not ''.join(self.buf).strip():
            self.bold_start = True

    def handle_startendtag(self, tag, attrs):
        if tag not in SKIP:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK and not self.skip:
            self.flush()
            self.tag = 'p'

    def handle_data(self, d):
        if self.skip:
            return
        if not ''.join(self.buf).strip() and d.strip():
            lead = d[:len(d) - len(d.lstrip())]
            self.line = self.getpos()[0] + lead.count('\n')
        self.buf.append(d)

    def handle_comment(self, d):
        self.comments.append((self.getpos()[0], d.strip()))


def blank(m):
    return re.sub(r'[^\n]', ' ', m.group(0))


def load(src):
    if re.match(r'https?://', src, I):
        req = urllib.request.Request(src, headers={'User-Agent': 'Mozilla/5.0 (copy-audit)'})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode(r.headers.get_content_charset() or 'utf-8', 'replace'), '.html'
    with open(src, encoding='utf-8', errors='replace') as f:
        return f.read(), os.path.splitext(src)[1].lower()


def parse(src):
    text, ext = load(src)
    if ext in ('.md', '.mdx', '.txt', ''):
        blocks, fence = [], False
        for n, l in enumerate(text.split('\n'), 1):
            if l.strip().startswith('```'):
                fence = not fence
                continue
            s = l.strip()
            if fence or not s:
                continue
            tag = 'p'
            h = re.match(r'(#{1,6}) +(.*)', s)
            b = re.match(r'(?:[-*+]|\d+\.) +(.*)', s)
            if h and ext != '.txt':
                tag, s = 'h%d' % len(h.group(1)), h.group(2)
            elif b:
                tag, s = 'li', b.group(1)
            bold = bool(re.match(r'\*\*|__', s))
            if ext != '.txt':
                s = re.sub(r'\*\*|__', '', s)
            blocks.append((n, tag, s, bold))
        links = [(text[:m.start()].count('\n') + 1, m.group(0)) for m in re.finditer(r'https?://[^\s)>\]"]+', text)]
        comments = [(text[:m.start()].count('\n') + 1, m.group(1)) for m in re.finditer(r'<!--(.*?)-->', text, re.S)]
        return blocks, links, comments
    text = re.sub(r'<\?.*?(?:\?>|\Z)', blank, text, flags=re.S)
    text = re.sub(r'\{%.*?%\}|\{\{.*?\}\}', blank, text, flags=re.S)
    if ext in ('.jsx', '.tsx', '.astro', '.mdx'):
        blocks = []
        for m in re.finditer(r'>([^<>{}]{3,})<|(["\'`])((?:(?!\2)[^\\\n]){20,})\2', text):
            s = re.sub(r'\s+', ' ', m.group(1) or m.group(3)).strip()
            # quoted strings are only copy if they look like prose, not class lists
            prose = len(s.split()) >= 4 and re.match(r'[A-Z]', s)
            if (m.group(1) and re.search(r'[A-Za-z]{2}', s) and not re.search(r'=>|;|&&', s)) or (m.group(3) and prose):
                start = m.start(1) if m.group(1) else m.start(3)
                start += len(text[start:]) - len(text[start:].lstrip())
                before = text[:m.start() + 1]
                t = re.search(r'<(h[1-6]|li|p)\b[^<>]*>$', before)
                blocks.append((text[:start].count('\n') + 1, t.group(1) if t else 'p', s, False))
        links = [(text[:m.start()].count('\n') + 1, m.group(1)) for m in re.finditer(r'(?:href|src)=["\']([^"\']+)', text)]
        comments = [(text[:m.start()].count('\n') + 1, m.group(1)) for m in re.finditer(r'\{/\*(.*?)\*/\}', text, re.S)]
        return blocks, links, comments
    p = Extract()
    p.feed(text)
    p.close()
    p.flush()
    return p.blocks, p.links, p.comments


def clip(t, a=0, b=0, n=110):
    s = max(0, a - 35)
    e = min(len(t), max(b + 35, s + n))
    return ('...' if s else '') + t[s:e] + ('...' if e < len(t) else '')


def scan(src):
    blocks, links, comments = parse(src)
    hits = []

    def add(sev, kind, line, text):
        hits.append({'severity': sev, 'type': kind, 'line': line, 'text': text})

    words = sum(len(re.findall(r"[A-Za-z][\w'\u2019-]*", t)) for _, _, t, _ in blocks)
    vocab, dashes, bold_li, tc = [], 0, [], []
    sent_lens = []
    for line, tag, t, bold in blocks:
        for kind, rx in LEFTOVER:
            for m in rx.finditer(t):
                add(3, kind, line, clip(t, *m.span()))
        m = RAW_MD.search(t)
        if m:
            add(3, 'raw Markdown showing', line, clip(t, *m.span()))
        for kind, sev, rx in PATTERNS:
            for m in rx.finditer(t):
                add(sev, kind, line, clip(t, *m.span()))
        for m in VOCAB.finditer(t):
            vocab.append((line, m.group(0).lower(), clip(t, *m.span())))
        dashes += len(re.findall(r'\u2014| -- ', t))
        if tag == 'li' and bold and re.match(r'[^:.]{2,45}:', t):
            bold_li.append((line, t))
        is_h = re.match(r'h[1-6]$', tag)
        if (is_h or tag == 'li') and EMOJI.match(t):
            add(1, 'emoji at start', line, clip(t))
        if is_h:
            ws = [w for w in re.findall(r"[A-Za-z][\w'-]*", t)[1:] if w.lower() not in SMALL]
            if len(ws) >= 3 and all(w[0].isupper() for w in ws) and not t.isupper():
                tc.append((line, t))
        if tag not in ('meta', 'alt', 'placeholder') and not is_h:
            for s in re.split(r'(?<=[.!?])\s+', t):
                n = len(s.split())
                if n >= 4 and re.search(r'[.!?]$', s):
                    sent_lens.append(n)
    for line, u in links:
        if LINK_LEFT.search(u):
            add(3, 'AI or placeholder link', line, u[:140])
    for line, c in comments:
        if COMMENT_LEFT.search(c):
            add(3, 'drafting note in comment', line, clip(re.sub(r'\s+', ' ', c)))

    frag = [(l, t) for l, g, t, _ in blocks if g in ('p', 'li', 'div') and len(t.split()) >= 6
            and re.match(r'(?!(?:During|Nothing|Something|Anything|Everything|Bring|King|Morning|Evening|Spring|String)\b)[A-Z][a-z]+ing\b', t)]
    if len(frag) >= 3:
        add(1, 'blurbs opening with -ing', frag[0][0], '%d blurbs like: %s' % (len(frag), clip(frag[0][1])))
    first = {}
    rep = Counter()
    for l, g, t, _ in blocks:
        if len(t.split()) >= 8:
            first.setdefault(t, l)
            rep[t] += 1
    for t, n in rep.items():
        if n >= 3:
            add(3, 'same text repeated', first[t], '%d times: %s' % (n, clip(t)))

    distinct = {v for _, v, _ in vocab}
    per_k = 1000 * len(vocab) / words if words else 0
    cluster = len(distinct) >= 3 and per_k >= 5
    for line, v, t in vocab:
        add(2 if cluster else 1, 'AI vocabulary' + (' (cluster)' if cluster else ' (isolated)'), line, '"%s": %s' % (v, t))
    if dashes >= 3 and words and 1000 * dashes / words > 5:
        add(1, 'many em dashes', 0, '%d in %d words' % (dashes, words))
    if len(bold_li) >= 3:
        add(1, 'bold-label bullets', bold_li[0][0], '%d bullets like: %s' % (len(bold_li), clip(bold_li[0][1])))
    if len(tc) >= 3:
        add(1, 'Title Case headings', tc[0][0], '%d headings like: %s' % (len(tc), tc[0][1]))
    if len(sent_lens) >= 12:
        mean = sum(sent_lens) / len(sent_lens)
        sd = (sum((x - mean) ** 2 for x in sent_lens) / len(sent_lens)) ** .5
        if sd / mean < .3:
            add(1, 'uniform sentence length', 0, 'average %.0f words, spread %.1f' % (mean, sd))
    hits.sort(key=lambda h: (-h['severity'], h['line']))
    return {'source': src, 'words': words, 'hits': hits}


def expand(paths):
    for p in paths:
        if os.path.isdir(p):
            for d, dirs, files in os.walk(p):
                dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
                for f in sorted(files):
                    if os.path.splitext(f)[1].lower() in EXTS:
                        yield os.path.join(d, f)
        else:
            yield p


def facts(src):
    blocks, links, _ = parse(src)
    t = '\n'.join(b[2] for b in blocks)
    return {
        'numbers': Counter(re.findall(r'[$\u00a3\u20ac]?\d[\d,.:/]*\d%?|[$\u00a3\u20ac]?\d%?', t)),
        'emails': Counter(re.findall(r'[\w.+-]+@[\w-]+\.[\w.-]*\w', t)),
        'links': Counter(u for _, u in links),
    }


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, 'reconfigure'):
            s.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('paths', nargs='*')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--max', type=int, default=40, help='hits shown per page (default 40)')
    ap.add_argument('--compare', nargs=2, metavar=('OLD', 'NEW'))
    a = ap.parse_args()
    if a.compare:
        o, n = facts(a.compare[0]), facts(a.compare[1])
        for k in o:
            print('%s  lost: %s  |  added: %s' % (k, ', '.join((o[k] - n[k]).elements()) or 'none',
                                                  ', '.join((n[k] - o[k]).elements()) or 'none'))
        return 0
    if not a.paths:
        ap.error('give at least one path or URL')
    res, failed = [], 0
    for p in expand(a.paths):
        try:
            res.append(scan(p))
        except Exception as e:
            failed += 1
            print('Could not read %s: %s' % (p, e), file=sys.stderr)
    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 1 if failed else 0
    label = {3: 'MUST FIX', 2: 'REWRITE', 1: 'MINOR'}
    for r in res:
        c = Counter(h['severity'] for h in r['hits'])
        print('\n== %s\n   %d words | must fix %d | rewrite %d | minor %d' % (r['source'], r['words'], c[3], c[2], c[1]))
        if r['words'] < 50:
            print('   Very little text found. The page may be rendered by JavaScript; read it in a browser instead.')
        for h in r['hits'][:a.max]:
            print('   [%s] line %s  %s: %s' % (label[h['severity']], h['line'] or '-', h['type'], h['text']))
        if len(r['hits']) > a.max:
            print('   ... %d more (use --max)' % (len(r['hits']) - a.max))
    print('\n%d page(s). Pattern counts only, not an AI probability or a detector score.' % len(res))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
