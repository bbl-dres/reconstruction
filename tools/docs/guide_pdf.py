"""Turn a guide of docs/ into an A4 PDF for reading on paper and on screen.

python tools/docs/guide_pdf.py                         docs/modeling-guide.md -> docs/modeling-guide.pdf
python tools/docs/guide_pdf.py docs/project-guide.md   another guide of docs/
python tools/docs/guide_pdf.py --check                 is the PDF up to date? Exit code 1 if not

Markdown -> HTML (style: guide.css) -> headless Edge or Chrome with a temporary profile -> PDF. Works offline.
It prints twice: the first run finds the page of each section, the second writes the page numbers and running headers.
Every build is tested: complete text, links, fonts, page size, headings at the foot of a page, nearly empty pages.
Needs markdown-it-py, PyMuPDF and Edge or Chrome. The wording comes only from the Markdown; the contents list is made new.
"""
import argparse, base64, datetime, hashlib, html, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
GITHUB = 'https://github.com/bbl-dres/reconstruction/blob/main/'
A4 = (595.3, 841.9); MAX_MB = 3
# Part to show (viewBox) and factor for the lettering, for pictures not made by guide_pictures.py
PICTURES = {}
# Title picture of a guide: parts of one picture, without lettering
COVERS = {'modeling-guide.md': ('views-of-the-web-viewer.svg', ['10 46 296 234', '334 46 296 234'])}
# Column widths in per cent, by header row; all other tables get their widths from the content
WIDTHS = {('Element', 'Do', 'Avoid'): (18, 54, 28), ('Level', 'Meaning', 'For example'): (9, 42, 49), ('Number', 'What it is', 'Example'): (19, 51, 30), ('Prepare', 'Content'): (24, 76), ('Mistake', 'Check'): (56, 44),
          ('Limit', 'What to do'): (50, 50), ('Element', 'Base level', 'From', 'To'): (28, 27, 18, 27), ('Element', 'Show', 'Take it from', 'Avoid'): (15, 38, 27, 20), ('What', 'Pattern', 'Example', 'Not like this'): (16, 32, 29, 23),
          ('Storey', 'Name in the model', 'Level number', 'Storey code', 'On German, French, Italian plans'): (21, 23, 14, 12, 30), ('What', 'In the model'): (62, 38), ('What we have', 'Outline, floor, ceiling, doors', 'Contents', 'Name'): (20, 41, 18, 21), ('Public', 'Not public'): (45, 55)}
NARROW = 19   # letters: a first column cell up to this length stays on one line
# Tables to tick off, by their first header; lists to tick off are written with [ ]
TICK = {'Prepare'}


# ---------------------------------------------------------------- Markdown -> HTML
def parser():
    try: from markdown_it import MarkdownIt
    except ImportError: raise SystemExit('markdown-it-py is missing: py -m pip install markdown-it-py')
    return MarkdownIt('commonmark', {'typographer': True}).enable(['table', 'smartquotes'])


def blocks(tokens):
    """Top-level blocks: heading, paragraph, list, table"""
    out, depth = [], 0
    for t in tokens:
        if depth == 0: out.append([])
        out[-1].append(t); depth += t.nesting
    return out


def plain(inline):
    return ''.join(c.content if c.type in ('text', 'code_inline') else ' ' if c.type == 'softbreak' else '' for c in inline.children or [])


def slug(text, seen):
    """Section id as on GitHub"""
    s = n = re.sub(r'[^\w\- ]', '', text.lower()).replace(' ', '-'); k = 0
    while n in seen: k += 1; n = f'{s}-{k}'
    seen.add(n); return n


def picture(path, box=None, factor=None, lettering=True):
    svg = path.read_text(encoding='utf-8'); own = PICTURES.get(path.name, (None, 1)); box = box or own[0]; factor = factor or own[1]
    if box: svg = re.sub(r'viewBox="[^"]+"', f'viewBox="{box}"', svg, count=1)
    if not lettering: svg = re.sub(r'<text.*?</text>', '', svg, flags=re.S)
    svg = re.sub(r'font-size="([\d.]+)"', lambda m: f'font-size="{max(float(m[1]) * factor, 15.8 if factor > 1 else 0):.1f}"', svg)
    svg = svg.replace('font-family="Arial,', 'letter-spacing="-.2" font-family="Segoe UI, Arial,').replace('font-weight="bold"', 'font-weight="600"')
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode()).decode()


class Guide:
    def __init__(self, path):
        self.path = path; self.md = parser(); self.ids = set(); self.sections = []; self.problems = []; self.shown = set()
        found = blocks(self.md.parse(path.read_text(encoding='utf-8')))
        kind = lambda b: b[0].type; first = lambda b: b[1].content if len(b) > 1 else ''
        head = next(b for b in found if kind(b) == 'heading_open'); self.title = plain(head[1]); found.remove(head)
        found = [b for b in found if not first(b).startswith('[←')]                        # way back to the list of documents, for the screen only
        k = next((i for i, b in enumerate(found) if kind(b) == 'heading_open' and first(b) == 'Contents'), None)
        if k is not None: del found[k:k + 2]                                               # replaced by a list with page numbers
        status = next((b for b in found if first(b).startswith('Status:')), None); self.status = plain(status[1]) if status else ''
        if status: found.remove(status)
        k = next((i for i, b in enumerate(found) if kind(b) == 'heading_open'), len(found))
        self.front, self.body = found[:k], found[k:]
        self.kept = [t for b in [head, *found, *([status] if status else [])] for t in b if t.type == 'inline']   # what must be in the PDF
        for i, b in enumerate(self.body): self.prepare(b, self.body[i - 1] if i else None)
        for b in self.front: self.prepare(b, None)

    def prepare(self, b, before):
        t = b[0]
        # A paragraph that is only one bold phrase is a small heading
        if t.type == 'paragraph_open' and re.fullmatch(r'\*\*[^*]+\*\*', b[1].content):
            t.type, b[-1].type, t.tag, b[-1].tag = 'heading_open', 'heading_close', 'h3', 'h3'; t.attrSet('class', 'minor'); b[1].children = [c for c in b[1].children if c.type != 'strong_open' and c.type != 'strong_close']
        if t.type == 'heading_open':
            text = plain(b[1]); sid = slug(text, self.ids); t.attrSet('id', sid); self.sections.append((int(t.tag[1]), text, sid))
        if t.type == 'table_open':
            header = tuple(plain(x) for i, x in enumerate(b) if x.type == 'inline' and b[i - 1].tag == 'th'); names = [n for n, on in (('tick', header[0] in TICK), ('do-avoid', 'Avoid' in header), ('short', sum(x.type == 'tr_open' for x in b) <= 5)) if on]
            if names: t.attrSet('class', ' '.join(names))
            t.meta['widths'] = WIDTHS.get(header, ()); col = 0
            for i, x in enumerate(b):
                if x.type == 'tr_open': col = 0
                if x.type in ('th_open', 'td_open'):
                    if header[col] in ('Do', 'Avoid'): x.attrSet('class', header[col].lower())
                    if x.type == 'td_open' and col == 0: x.tag = 'th'; x.attrSet('scope', 'row')
                    if x.type == 'td_open' and col == 0 and len(plain(b[i + 1])) <= NARROW: x.attrSet('class', 'whole')
                    if x.type == 'th_open': x.attrSet('scope', 'col')
                if x.type == 'td_close' and col == 0: x.tag = 'th'
                if x.type in ('th_close', 'td_close'): col += 1
        if t.type == 'bullet_list_open' and any(y.type == 'inline' and y.content.startswith('[ ] ') for y in b):      # a list to tick off
            t.attrSet('class', 'tick')
            for y in b:
                if y.type == 'inline' and y.content.startswith('[ ] '): y.content = y.content[4:]; y.children[0].content = y.children[0].content[4:]

    def link(self, href):
        """Address in the PDF and the note for readers on paper: page, or file and section"""
        if re.match(r'[a-z]+:', href): return href, ''
        file, _, anchor = unquote(href).partition('#')
        if not file:
            if anchor not in self.ids: self.problems.append(f'no section #{anchor}')
            return '#' + anchor, f'p. {self.pages.get(anchor, 0)}'
        to = (self.path.parent / file).resolve()
        if not to.exists() or ROOT not in to.parents: self.problems.append(f'no file {href}'); return None, file
        name = to.relative_to(ROOT).as_posix(); number = re.match(r'(\d+)-', anchor)
        return GITHUB + name + ('#' + anchor if anchor else ''), (name.removeprefix('docs/') + (f', section {number[1]}' if number else ''))

    def render(self, group):
        out = []
        for t in group:
            if t.type != 'inline':
                out.append(self.md.renderer.render([t], self.md.options, {}))
                if t.type == 'table_open' and t.meta['widths']: out.append('<colgroup>' + ''.join(f'<col style="width:{w}%">' for w in t.meta['widths']) + '</colgroup>')
                if t.type == 'heading_open' and t.tag == 'h2': self.shown = set()
                continue
            note, text = '', ''
            for c in t.children:
                if c.type == 'link_open':
                    to, note = self.link(c.attrs['href']); text = ''; out.append(f'<a href="{html.escape(to)}">' if to else '<a>')
                elif c.type == 'link_close':
                    out.append('</a>')
                    if note and note not in text and note not in self.shown: out.append(f' <span class="note">{html.escape(note)}</span>')
                    if not note.startswith('p. '): self.shown.add(note)
                elif c.type == 'image':
                    out.append(f'<img src="{picture(self.path.parent / c.attrs["src"])}" alt="{html.escape(c.content)}">')
                elif c.type == 'code_inline': text += c.content; out.append(f'<code{" class=long" if len(c.content) > 34 else ""}>{html.escape(c.content)}</code>')
                elif c.type == 'text':
                    text += c.content; s = html.escape(c.content, quote=False)
                    out.append(re.sub(r'(\d) (?=(mm|cm|m|m²|MB|MiB|%|million|pixels)\b|%)|(?<=\bsection) (?=\d)', lambda m: (m[1] or '') + '\u00a0', re.sub(r'\b\w{1,12}(-\w{1,12})+\b', r'<span class="whole">\g<0></span>', s)))
                else: out.append(self.md.renderer.render([c], self.md.options, {}))
        return re.sub(r'<p>\s*(<img [^>]+>)\s*(?:<em>(.*?)</em>\s*)?</p>', lambda m: f'<figure>{m[1]}{f"<figcaption>{m[2]}</figcaption>" if m[2] else ""}</figure>', re.sub(r'(<h2[^>]*>)\s*(\d+\.) ', r'\1<span class="number">\2</span> ', ''.join(out)))

    def page(self, pages, running, today):
        self.pages = pages; self.shown = set(); esc = html.escape; q = lambda s: '"' + s.replace('\\', '').replace('"', '\\"') + '"'
        chapters = [s for s in self.sections if s[0] == 2]; art = COVERS.get(self.path.name); source = self.path.relative_to(ROOT).as_posix()
        toc = ''.join(f'<li><a href="#{i}"><span class="n">{esc(m[1] or "")}</span><span class="t">{esc(m[2])}</span><span class="p">{pages.get(i, 0)}</span></a></li>' for _, t, i in chapters for m in [re.match(r'(?:(\d+)\. )?(.*)', t)])
        cover = '<div class="art">' + ''.join(f'<img alt="" src="{picture(self.path.parent / "images" / art[0], b, lettering=False)}">' for b in art[1]) + '</div>' if art else ''
        lead = [b for b in self.front if b[0].type == 'paragraph_open']; rest = [b for b in self.front if b not in lead]
        css = (Path(__file__).with_name('guide.css').read_text(encoding='utf-8') + f'@counter-style running {{ system: fixed; symbols: {" ".join(map(q, running or ["-"]))}; suffix: ""; }}\n'
               f'@page {{ @top-left {{ content: {q(self.title)}; }} @top-right {{ content: counter(page, running); }} @bottom-left {{ content: {q(self.status.rstrip("."))}; }} }}\n@page :first {{ @top-left {{ content: none; }} @top-right {{ content: none; }} @bottom-left {{ content: none; }} @bottom-right {{ content: none; }} }}')
        return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{esc(self.title)}</title><style>{css}</style></head><body>'
                f'<header{"" if art else " class=plain"}><h1>{esc(self.title)}</h1><div class="lead">{"".join(map(self.render, lead))}</div>{cover}<div class="front"><div class="side">{"".join(map(self.render, rest))}'
                f'<p class="imprint">{esc(self.status)}{"<br>" if self.status else ""}PDF made on {today}<br>Source: <a href="{GITHUB}{source}">{source}</a><br>Source state {digest(self.path)[:8]}</p></div>'
                f'<nav{" class=long" if len(chapters) > 14 else ""} aria-label="Contents"><p class="contents">Contents</p><ol>{toc}</ol></nav></div></header><main>{"".join(map(self.render, self.body))}</main></body></html>')


# ---------------------------------------------------------------- HTML -> PDF
def browser():
    places = [Path(os.environ.get(v, 'C:/') or 'C:/') / p for p in ('Microsoft/Edge/Application/msedge.exe', 'Google/Chrome/Application/chrome.exe') for v in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA')]
    found = next((str(p) for p in places if p.exists()), None) or next(filter(None, map(shutil.which, ('msedge', 'microsoft-edge', 'google-chrome', 'chromium', 'chrome'))), None)
    if not found: raise SystemExit('Edge or Chrome not found')
    return found


def print_pdf(page, folder, n):
    source, out = folder / f'{n}.html', folder / f'{n}.pdf'; source.write_text(page, encoding='utf-8')
    run = subprocess.Popen([browser(), '--headless=new', '--disable-gpu', '--no-first-run', '--disable-extensions', '--disable-background-networking', '--disable-sync', '--no-pdf-header-footer', '--generate-pdf-document-outline', '--export-tagged-pdf',
                            f'--user-data-dir={folder / "profile"}', f'--print-to-pdf={out}', source.as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try: run.wait(90)
    except subprocess.TimeoutExpired: run.kill(); raise SystemExit('The browser did not finish within 90 seconds')
    if not out.exists(): raise SystemExit('The browser wrote no PDF')
    return out


def places(doc):
    """Section id -> page number and distance from the top"""
    return {k: (v['page'] + 1, A4[1] - v['to'][1]) for k, v in doc.resolve_names().items() if v.get('page', -1) >= 0}


def running_heads(guide, at, count):
    """Per page the chapter that its first line belongs to"""
    chapters = [(at[i], t) for level, t, i in guide.sections if level == 2 and i in at]
    return [next((t for (p, y), t in reversed(chapters) if p < n or p == n and y < 110), '') for n in range(1, count + 1)]


def digest(path):
    """Of the text, not of the line ends, which git may change"""
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def stamp(path):
    images = sorted(set(re.findall(r'\]\((images/[^)]+)\)', path.read_text(encoding='utf-8'))))
    return f'source={path.relative_to(ROOT).as_posix()}; source-sha256={digest(path)}; pictures-sha256={hashlib.sha256("".join(digest(path.parent / i) for i in images).encode()).hexdigest()}'


def build(path, out):
    import pymupdf
    guide = Guide(path); now = datetime.date.today(); today = f'{now.day} {now:%B %Y}'; pages, running = {}, []
    with tempfile.TemporaryDirectory(prefix='guide-pdf-', ignore_cleanup_errors=True) as folder:
        for n in range(5):
            guide.problems = []; doc = pymupdf.open(stream=print_pdf(guide.page(pages, running, today), Path(folder), n).read_bytes(), filetype='pdf')
            at = places(doc); new = {k: v[0] for k, v in at.items()}; heads = running_heads(guide, at, len(doc))
            if (new, heads) == (pages, running): break
            pages, running = new, heads
        else: guide.problems.append('page numbers did not settle')
    doc.set_metadata({'title': guide.title, 'subject': guide.status.rstrip('.'), 'keywords': stamp(path), 'creator': 'tools/docs/guide_pdf.py', 'producer': doc.metadata['producer'], 'creationDate': pymupdf.get_pdf_now(), 'modDate': pymupdf.get_pdf_now()})
    root = doc.pdf_catalog(); doc.xref_set_key(root, 'ViewerPreferences', '<</DisplayDocTitle true>>'); doc.xref_set_key(root, 'PageMode', '/UseOutlines')
    if doc.xref_get_key(root, 'Lang')[0] == 'null': doc.xref_set_key(root, 'Lang', '(en)')
    marks = doc.get_toc(simple=False)           # the browser sometimes writes a heading twice into its bookmark
    if len(marks) == len(guide.sections) + 1: doc.set_toc([[m[0], t, m[2], {'kind': pymupdf.LINK_GOTO, 'to': pymupdf.Point(0, max(0, m[3]['to'].y - 20))}] for m, t in zip(marks, [guide.title, *(s[1] for s in guide.sections)])])
    data = doc.tobytes(garbage=3, deflate=True)
    try: out.write_bytes(data)
    except PermissionError: raise SystemExit(f'{out} is open in another program. Close it and run again')
    return guide


# ---------------------------------------------------------------- tests
def test(guide, out):
    import pymupdf
    bad = list(guide.problems); doc = pymupdf.open(out); squeeze = lambda s: re.sub(r'[\s\u00a0\u200b\u00ad]+', '', s); body = pymupdf.Rect(0, 60, 596, 797); whole = squeeze(''.join(p.get_text(clip=body) for p in doc)); names = doc.resolve_names()
    for t in guide.kept:                       # text between links, because a note for paper readers may follow a link
        part = ['']
        for c in t.children:
            if c.type in ('link_open', 'link_close'): part.append('')
            elif c.type in ('text', 'code_inline'): part[-1] += c.content
        bad += [f'text missing: {p.strip()}' for p in part if squeeze(p) not in whole]
    for level, text, sid in guide.sections:
        if sid not in names and level == 2: bad.append(f'no link target: {text}')
    if [t for _, t, _ in doc.get_toc()][-len(guide.sections):] != [t for _, t, _ in guide.sections]: bad.append('bookmarks differ from the headings')
    if doc.xref_get_key(doc.pdf_catalog(), 'StructTreeRoot')[0] == 'null': bad.append('PDF is not tagged')
    sizes = {t: 0 for _, t, _ in guide.sections}
    for n, p in enumerate(doc, 1):
        if max(abs(p.rect.width - A4[0]), abs(p.rect.height - A4[1])) > 1: bad.append(f'page {n}: not A4')
        for f in p.get_fonts():
            if f[1] == 'n/a' and f[2] != 'Type3': bad.append(f'page {n}: font {f[3]} not embedded')
        for l in p.get_links():
            if l['kind'] == pymupdf.LINK_URI and not l['uri'].startswith('https://'): bad.append(f'page {n}: link {l["uri"]}')
            if l['kind'] == pymupdf.LINK_NAMED and l.get('page', -1) < 0 or l['kind'] in (pymupdf.LINK_LAUNCH, pymupdf.LINK_GOTOR): bad.append(f'page {n}: dead link {l}')
        lines = sorted(((l['bbox'][3], ''.join(s['text'] for s in l['spans']).strip(), max(s['size'] for s in l['spans'])) for b in p.get_text('dict', clip=body)['blocks'] if b['type'] == 0 for l in b['lines'] if any(s['text'].strip() for s in l['spans'])))
        if not lines or lines[-1][0] < 300 and n < len(doc): bad.append(f'page {n}: nearly empty')
        elif lines[-1][1] in sizes: bad.append(f'page {n}: heading alone at the foot: {lines[-1][1]}')
        small = {t for _, t, s in lines if s < 6.5}
        if small: bad.append(f'page {n}: type below 6.5 pt: {sorted(small)[:3]}')
    mb = out.stat().st_size / 1e6
    if mb > MAX_MB: bad.append(f'{mb:.1f} MB, more than {MAX_MB}')
    print(f'{out.relative_to(ROOT) if ROOT in out.parents else out}: {len(doc)} pages, {mb:.2f} MB, {len(guide.sections)} headings, {sum(len(p.get_links()) for p in doc)} links')
    return bad


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0]); p.add_argument('guide', nargs='?', type=Path, default=ROOT / 'docs/modeling-guide.md'); p.add_argument('--out', type=Path, help='other place for the PDF'); p.add_argument('--check', action='store_true', help='only say whether the PDF is up to date'); a = p.parse_args()
    try: import pymupdf
    except ImportError: raise SystemExit('PyMuPDF is missing: py -m pip install pymupdf')
    path = a.guide.resolve(); out = (a.out or path.with_suffix('.pdf')).resolve()
    if not path.exists() or ROOT / 'docs' not in path.parents: raise SystemExit(f'{a.guide} is not a guide in docs/')
    if a.check:
        same = out.exists() and pymupdf.open(out).metadata['keywords'] == stamp(path)
        print(f'{out.name}: ' + ('up to date' if same else f'{"out of date" if out.exists() else "missing"}. Run: py tools/docs/guide_pdf.py {path.relative_to(ROOT).as_posix()}')); return not same
    bad = test(build(path, out), out); print('\n'.join(bad) or 'All tests passed'); return bool(bad)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); sys.exit(main())
