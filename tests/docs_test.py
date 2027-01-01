"""Documents: links and sections resolve, old names are gone, named scripts exist, published viewer and building files fit their schemas."""
import glob, json, re, unittest
from pathlib import Path
from urllib.parse import unquote
ROOT = Path(__file__).resolve().parents[1]
FILES = [ROOT / f for f in ('README.md', 'CONTRIBUTING.md', 'AGENTS.md', 'THIRD_PARTY.md') if (ROOT / f).exists()]
for g in ('docs/*.md', 'docs/lookup/*.md', 'viewer/*.md', 'tools/*/README.md', 'reconstructions/_template/README.md', 'reconstructions/*/README.md'):
    FILES += [Path(p) for p in glob.glob(str(ROOT / g))]
OLD = re.compile(r'(?<![\w-])(handbook|viewer-guide|model-contract|model-handoff)\.md|docs/(viewer|sources|candidates|evidence-sources|building-candidates)\.md')
text = lambda p: re.sub(r'```.*?```', '', p.read_text(encoding='utf-8'), flags=re.S)

def slugs(p):
    out = set()
    for h in re.findall(r'^#{1,6}\s+(.+?)\s*$', text(p), re.M):
        s = re.sub(r'[^\w\- ]', '', re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', h.replace('`', '')).lower()).replace(' ', '-')
        n, k = s, 0
        while n in out: k += 1; n = f'{s}-{k}'
        out.add(n)
    return out

class Docs(unittest.TestCase):
    def test_links(self):
        bad = []
        for f in FILES:
            for link in re.findall(r'\]\((?!https?:|mailto:)<?([^)\s>]+)>?\)', text(f)):
                path, _, anchor = unquote(link).partition('#'); to = (f.parent / path).resolve() if path else f
                if not to.exists(): bad.append(f'{f.relative_to(ROOT)}: {link}')
                elif anchor and to.suffix == '.md' and anchor not in slugs(to): bad.append(f'{f.relative_to(ROOT)}: no section {link}')
        self.assertEqual(bad, [])

    def test_old_names(self):
        self.assertEqual([f'{f.relative_to(ROOT)}: {m[0]}' for f in FILES if f != ROOT / 'docs/README.md' for m in OLD.finditer(f.read_text(encoding='utf-8'))], [])

    def test_named_scripts_exist(self):
        named = {(f.name, m) for f in FILES for m in re.findall(r'\b((?:tools|tests)/[\w./-]+\.(?:py|mjs|ps1))\b', f.read_text(encoding='utf-8'))}
        self.assertEqual(sorted(f'{a}: {b}' for a, b in named if not (ROOT / b).exists()), [])

    def test_every_guide_is_listed(self):
        index = (ROOT / 'docs/README.md').read_text(encoding='utf-8')
        self.assertEqual([p for p in map(Path, glob.glob(str(ROOT / 'docs/*.md')) + glob.glob(str(ROOT / 'docs/lookup/*.md'))) if p.name != 'README.md' and p.name not in index], [])

    def test_published_files_fit_their_schemas(self):
        try: import jsonschema
        except ImportError: self.skipTest('jsonschema is not installed')
        bad = []
        for schema, pattern in (('viewer-metadata', 'reconstructions/*/public/models/*/viewer.json'), ('building', 'reconstructions/*/public/building.json'), ('bim-registry', 'reconstructions/*/public/models/*/bim-*.json')):
            check = jsonschema.Draft202012Validator(json.loads((ROOT / f'docs/{schema}.schema.json').read_text(encoding='utf-8')))
            for p in glob.glob(str(ROOT / pattern)):
                if '.' in Path(p).stem: continue  # reports and validation results
                e = next(check.iter_errors(json.loads(Path(p).read_text(encoding='utf-8'))), None)
                if e: bad.append(f'{Path(p).relative_to(ROOT)}: {e.message[:120]}')
        self.assertEqual(bad, [])

if __name__ == '__main__': unittest.main()
