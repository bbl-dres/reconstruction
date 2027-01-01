"""Creates the folder of a new building from the template and the starter kit.

    py tools/bimcraft/new_building.py my-house "My House" MH
    py tools/bimcraft/new_building.py my-house "My House" MH --to C:/trial      a trial: nothing is written to this repository

id: small letters, digits and hyphens. Name: as people write it. Code: exactly two capital letters, the prefix of all native names (MH_Window ...).
--to: an empty or new folder outside the repository. It gets a small copy of tools, viewer, docs and the template, and the building inside it; all commands then run there.
Stops if the folder exists. Prints the places that still have to be filled in by hand. See docs/start-a-building.md."""
import json
import re
import shutil
import sys
import uuid
from datetime import date
from pathlib import Path

KIT = Path(__file__).resolve().parent
REPO = KIT.parents[1]
TEXT = ('.md', '.json', '.html', '.py', '.sh', '.mjs')
KEEP = {'references/manifest.schema.json', 'references/research/decisions.schema.json'}      # never changed


def check(argv):
    argv = list(argv); to = None
    if '--to' in argv:
        i = argv.index('--to')
        if i + 1 >= len(argv): sys.exit('--to: name a folder')
        to = Path(argv[i + 1]).resolve(); del argv[i:i + 2]
        if to == REPO or REPO in to.parents: sys.exit('--to %s: choose a folder outside the repository' % to)
        if to.exists() and (not to.is_dir() or any(to.iterdir())): sys.exit('--to %s: the folder is not empty; nothing was changed' % to)
    if len(argv) != 3: sys.exit(__doc__)
    ident, name, code = argv[0], argv[1].strip(), argv[2]
    if not re.fullmatch(r'[a-z][a-z0-9]*(-[a-z0-9]+)*', ident): sys.exit('id %r: use small letters, digits and hyphens, for example my-house' % ident)
    if ident == 'example-house': sys.exit('id: example-house is the name of the example, choose another one')
    if not name or re.search(r'["\\<>&\r\n]', name): sys.exit('name %r: must not be empty or hold " \\ < > &' % name)
    if not re.fullmatch(r'[A-Z]{2}', code) or code == 'XX': sys.exit('code %r: use exactly two capital letters, not XX' % code)
    new = (to or REPO) / 'reconstructions' / ident
    if new.exists(): sys.exit('%s exists already; nothing was changed' % new)
    if to: trial(to)
    return new, ident, name, code


def trial(to):
    """What the kit, the export and the checks need, without the private parts of docs/."""
    skip = shutil.ignore_patterns('__pycache__', 'node_modules', '.git', 'archive')
    for d in ('tools', 'viewer', 'reconstructions/_template', 'tests/helpers', 'reconstructions/bundeshaus/public/policy'): shutil.copytree(REPO / d, to / d, ignore=skip)
    shutil.copytree(REPO / 'docs', to / 'docs', ignore=lambda d, names: [n for n in names if Path(d) == REPO / 'docs' and n in ('research', 'reviews')])


def create(new, ident, name, code):
    shutil.copytree(REPO / 'reconstructions/_template', new, ignore=shutil.ignore_patterns('archive', 'method', 'starter-kit-trial', '__pycache__'))
    for d, kit in (('bimcraft_ws', 'bimcraft_ws'), ('web_bimcraft', 'web_bimcraft/example')):      # the export itself stays in tools/bimcraft/web_bimcraft, a building only has its data
        to = new / 'work/build' / d; shutil.rmtree(to, ignore_errors=True)
        shutil.copytree(KIT / kit, to, ignore=shutil.ignore_patterns('out', '__pycache__', 'web_build', '.gitkeep'))
    for f in ('material_map.csv', 'rooms_en.csv'): (new / 'work/build/web_bimcraft' / f).replace(new / 'work/build' / f)      # materials of the building and their ids in tools/materials; rooms that are not open
    words = [('REPLACE-BUILDING-ID', ident), ('replace-building-id', ident), ('REPLACE-BUILDING-NAME', name), ('REPLACE-DATE', date.today().isoformat()),
             ('00000000-0000-0000-0000-000000000000', str(uuid.uuid4())), ('example-house', ident), ('Example House', name)]
    left = []
    for f in sorted(new.rglob('*')):
        path = f.relative_to(new).as_posix()
        if not f.is_file() or f.suffix not in TEXT or path.removeprefix('work/') in KEEP: continue
        old = text = f.read_bytes().decode('utf-8')
        if f.suffix == '.sh': text = text.replace('\r\n', '\n')                 # a shell script with Windows line ends does not run
        for a, b in words: text = text.replace(a, b)
        if path.startswith('work/'): text = re.sub(r'((?<![A-Za-z0-9])|(?<=\\b))XX(?![A-Za-z0-9])', code, text)      # XX_Window, XX Render, XX-S001, also after \b in a pattern
        if path == 'README.md': text = re.sub(r'> \[!NOTE\]\r?\n(> .*\r?\n)+\r?\n', '', text, count=1)      # the note about the template
        if f.suffix == '.json': json.loads(text)
        if text != old: f.write_bytes(text.encode('utf-8'))
        left += ['  %s:%d  %s' % (path, i, line.strip()[:110]) for i, line in enumerate(text.splitlines(), 1) if re.search(r'\bREPLACE\b', line) and 'every `REPLACE`' not in line]
    return left


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr): stream.reconfigure(encoding='utf-8', errors='replace')
    job = check(sys.argv[1:]); places = create(*job)
    print('created %s\n\nStill to fill in by hand (search for REPLACE):' % job[0], *places, sep='\n')
    if REPO not in job[0].parents: print('\nThis is a trial. Run every command from %s' % job[0].parents[1])
    print('\nAlso write your own building into: work/AGENTS.md, public/about.html, work/build/bimcraft_ws/house.py and SPEC.md, work/build/web_bimcraft/web_config.json, work/build/rooms_en.csv\nWork along work/CHECKLIST.md. First run steps 4 to 6 of docs/start-a-building.md with the example house: they must pass.')
