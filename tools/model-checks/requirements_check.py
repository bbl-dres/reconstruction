"""Check a bim.json against the information requirements (tools/requirements/requirements.json).

python requirements_check.py bim.json [--walk BUILDING_FOLDER] [--use Base Cost Operations ...] [--previous OLD.json] [--internal] [--approved A77 ...] [--json out.json]

Without --use the uses written in the file count, otherwise Base. The file is taken as public; --internal is for a delivery to the
owner only, --approved lists the attributes marked "owner decides" that the owner has released in writing.
--walk also runs walk_check.py (R99 floors, R100 reach) on the folder with building.json and models/; it takes about a minute.
Every function named in the sheet Rules returns its findings as short lines.
Exit code: 0 passed, 1 a rule of severity "error" is broken, 2 older model (made before the requirements; only an overview is shown).
"""
import argparse, collections, functools, json, math, pathlib, re, sys, unicodedata

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'tools' / 'requirements' / 'requirements_data.py').exists())
sys.path.append(str(ROOT / 'tools' / 'requirements'))
from requirements_data import filled, implied, load, number, path, pool, several, years

OLDER = {  # keys used by models made before the requirements existed
    'elements[].evidence.confidence': 'properties.confidence', 'elements[].properties.toleranceHorizontalM': 'properties.toleranceM', 'elements[].properties.toleranceVerticalM': 'properties.toleranceM', 'elements[].properties.buildingPart': 'properties.building',
    'rooms[].number': 'roomNumber', 'rooms[].name': 'roomName', 'rooms[].netFloorArea': 'roomAreaM2', 'rooms[].clearHeight': 'clearHeightM', 'elements[].properties.evidenceDate': 'properties.stateDate'}
BLOCKS = ('elements', 'rooms', 'storeys', 'types', 'families', 'buildings', 'openings', 'referencePoints')
SLABS, CEILINGS = ('E01.1', 'E06.1', 'E06.2'), ('E06.3', 'E18')      # a slab carries the floor of its storey, a vault or ceiling covers it
RULE_ACCEPTED = 'R83'
THROUGH = ('E07', 'E08', 'E13', 'E20', 'E21', 'E22', 'E23')          # these pass through storeys by nature


class NotTested(Exception):
    """A rule that needs an input which is not there."""


class Model:
    def __init__(self, bim, uses=None, previous=None, internal=False, approved=(), req=None, sources=None):
        self.sources = sources; self.req = req or load(); self.bim = bim; self.previous, self.internal, self.approved = previous, internal, set(approved)
        said = path(bim, 'project.uses'); self.uses = self.req.uses(uses or (several(said) if filled(said) else ['Base'])); self.older = not isinstance(bim.get('project'), dict)
        for b in BLOCKS: setattr(self, b, pool(bim, b))
        self.ids = {b: {x.get('id') for x in getattr(self, b)} for b in BLOCKS}; self.type_codes = self.req.type_codes(bim)
        self.storey = {s.get('id'): s for s in self.storeys}; self.element = {e.get('id'): e for e in self.elements}; self.local = path(bim, 'project.crs') == 'local'

    def items(self, row): return self.req.items(self.bim, row, self.type_codes)

    def parts(self, *codes): return [e for e in self.elements if self.req.covers(codes, code_of(e)) and e.get('category') != 'reference-point']

    @functools.cached_property
    def problems(self):
        """(row, label, kind, text) of every value that is there but wrong"""
        out = []; refs = {k: self.ids[k] for k in ('storeys', 'rooms', 'buildings', 'types', 'elements')}
        for row in self.req.attributes:
            if not row['key']: continue
            for label, o in self.items(row):
                st = self.req.state(row, o)
                if st == 'refused': out.append((row, label, 'list', f'"{self.req.value(row, o)}" is not allowed here'))
                if st != 'value': continue
                p = self.req.problem(row, self.req.value(row, o), refs)
                if p: out.append((row, label, *p))
        return out

    def of_kind(self, kind):
        """One line per attribute"""
        rows = collections.defaultdict(list)
        for r, label, k, text in self.problems:
            if k == kind: rows[r['id'], r['name']].append(f'{label}: {text}')
        return [f'{i} {n}: {v[0]}' + (f' … and {len(v) - 1} more' if len(v) > 1 else '') for (i, n), v in rows.items()]

    @property
    def first(self): return self.buildings[0].get('id') if self.buildings else None

    def floors(self, building):
        """Storeys of a building with a level number, from below"""
        rows = [s for s in self.storeys if s.get('id') != 'site' and s.get('buildingId', self.first) == building and number(s.get('elevation')) and re.fullmatch(r'-?\d+', str(s.get('levelNumber', '')))]
        return sorted(rows, key=lambda s: int(s['levelNumber']))

    def above(self, storey):
        up = [s for s in self.floors(storey.get('buildingId', self.first)) if s['elevation'] > storey.get('elevation', 0) + .5]
        return min(up, key=lambda s: s['elevation']) if up else None


def code_of(e): return path(e, 'properties.elementCode') or ''


def known(v): return filled(v) and v not in ('unknown', 'n/a', 'NOTKNOWN', 'none')


def text_of(v): return '' if v is None else str(v).strip()


# ---------------------------------------------------------------- data
def must_values(m):
    out = [f'the block "{b}" is missing' for b in ('buildings', 'rooms', 'referencePoints') if not m.bim.get(b) and not (b == 'referencePoints' and m.local)]
    for row in m.req.attributes:
        if not row['key'] or m.req.need(row, m.uses) != 'M': continue
        items = m.items(row); alt = OLDER.get(row['key']); bad = [(l, o) for l, o in items if m.req.state(row, o) in ('missing', 'refused')]
        older = sum(filled(path(o, alt)) for _, o in bad) if alt else 0
        if bad: out.append(f'{row["id"]} {row["name"]}: {len(bad)} of {len(items)} missing, e.g. {bad[0][0]}' + (f'; {older} under the older key' if older else ''))
    return out


def types_and_ranges(m): return m.of_kind('type')


NAMES = ('A36', 'A37')      # names of families and types: a warning of their own (R98) until all models are renamed


def lists_and_formats(m):
    free = {k for k, v in m.req.values['Method'].items() if implied(v['implies']).get('source') == 'may be none'}; bad = [e for e in m.elements if path(e, 'evidence.source') == 'none' and path(e, 'properties.method') not in free and e.get('category') != 'reference-point']
    return [x for x in m.of_kind('list') if x.split(' ')[0] not in NAMES] + ([f'source "none" is only for the methods {" and ".join(sorted(free))}: {bad[0].get("id")} has "{path(bad[0], "properties.method")}"' + (f' … and {len(bad) - 1} more' if len(bad) > 1 else '')] if bad else [])


def references(m):
    out = m.of_kind('ref')
    for e in m.elements:
        out += [f'{e.get("id")}: storey {s!r} does not exist' for s in e.get('storeyRefs') or () if s not in m.storey]
        if filled(e.get('openingId')) and e['openingId'] not in m.ids['openings']: out.append(f'{e.get("id")}: opening {e["openingId"]!r} does not exist')
    return out + [f'{o.get("id")}: door or window {o["fillingId"]!r} does not exist' for o in m.openings if filled(o.get('fillingId')) and o['fillingId'] not in m.element]


def unique_ids(m): return [f'{b}: {i!r} used {n} times' for b in BLOCKS for i, n in collections.Counter(x.get('id') for x in getattr(m, b)).items() if n > 1 or not i]


def codes_fit(m):
    out = []
    for e in m.elements:
        if e.get('category') == 'reference-point': continue
        code = code_of(e); c = m.req.codes.get(code); i = e.get('id')
        if e.get('category') == 'unclassified': out.append(f'{i}: category is "unclassified"')
        if c is None: out.append(f'{i}: element code {code!r} does not exist'); continue
        p, o = e.get('predefinedType'), path(e, 'properties.objectType')
        if e.get('category') not in c['category']: out.append(f'{i}: category {e.get("category")!r} does not fit {code}')
        if e.get('ifcClass') != c['ifcClass']: out.append(f'{i}: class {e.get("ifcClass")} does not fit {code}')
        if filled(p) and p not in c['predefinedType'] and p != 'NOTDEFINED': out.append(f'{i}: predefined type {p} does not fit {code}')
        if p == 'USERDEFINED' and filled(o) and o not in c['objectType'] and not c['objectTypeByKind']: out.append(f'{i}: object type {o} does not fit {code}')
    return out


def removed_ids(m):
    if m.previous is None: raise NotTested('needs --previous')
    old = {e['id'] for e in pool(m.previous, 'elements')}; gone = m.bim.get('removedIds'); gone = set(several(gone)) if filled(gone) else set()
    return [f'{i}: was in the last version, is neither here nor in removedIds' for i in sorted(old - m.ids['elements'] - gone)] + [f'{i}: listed as removed but still here' for i in sorted(gone & m.ids['elements'])]


def version_recorded(m):
    out = []; v = path(m.bim, 'project.requirementsVersion')
    if not filled(v): out.append(f'version is not recorded; checked against {m.req.version}')
    elif v != m.req.version: out.append(f'made for version {v}, checked against {m.req.version}; see the sheet Changes')
    if not filled(path(m.bim, 'project.uses')): out.append('uses are not recorded')
    return out


def empty_storeys(m):
    used = {i for e in m.elements for i in (e.get('primaryStorey'), *(e.get('storeyRefs') or ()))} | {r.get('storeyId') for r in m.rooms}; parts = {path(e, 'properties.buildingPart') for e in m.elements}
    return [f'storey {s["id"]} is empty' for s in m.storeys if s.get('id') not in used and s.get('id') != 'site'] + [f'building {b["id"]} is empty' for b in m.buildings if b.get('id') not in parts]


def unused_types(m):
    used = {e.get('typeId') for e in m.elements}; families = {t.get('familyId') for t in m.types if t.get('id') in used}
    return [f'type {t["id"]}' for t in m.types if t.get('id') not in used] + [f'family {f["id"]}' for f in m.families if f.get('id') not in families]


# ---------------------------------------------------------------- evidence and history
def evidence_fits(m):
    out = []; order = ['low', 'medium', 'high']; limit = {k: float(x) for k, v in m.req.values['Confidence'].items() if (x := implied(v['implies']).get('tolerance'))}
    for e in m.elements:
        if e.get('category') == 'reference-point': continue
        i, conf, basis = e.get('id'), path(e, 'evidence.confidence'), path(e, 'evidence.basis'); says = m.req.values['Method'].get(path(e, 'properties.method'))
        if says:
            says = implied(says['implies'])
            if basis != says['basis']: out.append(f'{i}: basis {basis}, but the method gives {says["basis"]}')
            if conf in order and order.index(conf) > order.index(says['max']): out.append(f'{i}: confidence {conf}, but the method gives {says["max"]} at most')
        tol = [path(e, 'properties.' + k) for k in ('toleranceHorizontalM', 'toleranceVerticalM')]; tol = tol if any(map(filled, tol)) else [path(e, 'properties.toleranceM')]
        if conf in limit:
            if not all(map(number, tol)): out.append(f'{i}: confidence {conf} with an unknown tolerance')
            elif max(tol) > limit[conf]: out.append(f'{i}: confidence {conf} with a tolerance of {max(tol)} m')
    return out


def copied_evidence(m):
    by = collections.defaultdict(list); high = {k for k, v in m.req.values['Method'].items() if implied(v['implies'])['max'] == 'high'}
    for e in m.elements: by[e.get('typeId')].append((path(e, 'properties.method'), path(e, 'evidence.source')))
    return [f'type {t}: {len(v)} places, all "{v[0][0]}" from {v[0][1]}' for t, v in by.items() if len(v) >= 5 and len(set(v)) == 1 and v[0][0] in high]


def state_year(m, last=True):
    y = years(text_of(path(m.bim, 'project.stateShown')))
    if not y or None in y: raise NotTested('the state shown has no year')
    return y[1] if last else y[0]


def period_before_state(m):
    now = state_year(m); out = []
    for e in m.elements:
        y = years(text_of(path(e, 'properties.constructionPeriod')))
        if y and y[0] and y[0] > now: out.append(f'{e.get("id")}: built {path(e, "properties.constructionPeriod")}, state shown {path(m.bim, "project.stateShown")}')
    return out


def evidence_date(m):
    first, last = state_year(m, False), state_year(m); out = []
    for e in m.elements:
        y = years(text_of(path(e, 'properties.evidenceDate')))
        if not y or None in y or filled(path(e, 'properties.decisionIds')) or 'existence' in several(path(e, 'properties.assumed') or ''): continue
        if y[1] < first - 10 or y[0] > last: out.append(f'{e.get("id")}: source of {path(e, "properties.evidenceDate")}, state shown {path(m.bim, "project.stateShown")}')
    return out


def heritage_source(m): return [f'{e.get("id")}: {", ".join(k)} without a heritage source' for e in m.elements if (k := [n for n in ('constructionPeriod', 'fabric', 'significance', 'condition') if known(path(e, 'properties.' + n))]) and not known(path(e, 'properties.heritageSource'))]


def protection(m):
    entries = path(m.bim, 'project.heritageEntries'); entries = [x for x in entries if isinstance(x, dict)] if isinstance(entries, list) else []; out = []
    for b in m.buildings:
        mine = [x for x in entries if re.search(rf'\b({re.escape(str(b.get("id")))}|site)\b', text_of(x.get('covers')) or 'site')]
        if b.get('isLandmarked') is True and not mine: out.append(f'{b.get("id")}: listed, but without an entry' + ('; there is a text under the older key heritageListing' if filled(b.get('heritageListing')) else ''))
        if b.get('legalProtection') == 'formal' and not any(known(x.get('authority')) and known(x.get('date')) for x in mine): out.append(f'{b.get("id")}: formal protection without an entry with authority and date')
    return out


def condition_complete(m):
    out = []
    for e in m.elements:
        if not known(c := path(e, 'properties.condition')): continue
        if not filled(path(e, 'properties.conditionDate')): out.append(f'{e.get("id")}: condition without a date')
        if 'scale' not in str(c).lower(): out.append(f'{e.get("id")}: condition does not name its scale')
    return out


def assumed_fits(m):
    out = []
    for e in m.elements:
        a = path(e, 'properties.assumed')
        if not filled(a): continue      # reported as missing by R01
        if path(e, 'properties.method') == 'Placeholder' and 'shape' not in several(a): out.append(f'{e.get("id")}: placeholder without "shape" in Assumed aspects')
        if 'none' in several(a) and len(several(a)) > 1: out.append(f'{e.get("id")}: "none" beside other aspects')
    return out


# ---------------------------------------------------------------- publication and types
def closed_rooms(m):
    """Rooms that are not open to visitors and name no public source"""
    return {r.get('id') for r in m.rooms if r.get('public') is not True and not known(r.get('publicSource'))}


def private_rooms(m):
    out = []; closed = closed_rooms(m); blank = {r.get('id') for r in m.rooms if r.get('contents') in ('blank', 'estimated')} | closed
    group = lambda c: m.req.elements[c.split('.')[0]]['group']; inside = {c.split('.')[0] for c in m.req.codes if group(c) in ('Furnishing', 'Heritage')}
    for r in m.rooms:
        if r.get('id') not in closed: continue
        name = r.get('name'); say = lambda text: out.append(f'{r.get("id")}: {text}')
        if name != 'Not public': say('name is not "Not public", and no public source is named')
        if r.get('contents') == 'as in the source': say('shows contents, but no public source is named')
        if filled(r.get('number')) and r['number'] != 'n/a': say('has a number')
        for k in ('originalName', 'otherNames', 'significance', 'areaType'):
            if known(r.get(k)): say(f'"{k}" says more than allowed')
    out += [f'{e.get("id")}: stands in the room {", ".join(sorted(blank & set(e["roomIds"])))}, which is blank' for e in m.parts(*inside) if blank & set(e.get('roomIds') or ())]
    return out + [f'{e.get("id")}: ornament or equipment in the room {", ".join(sorted(e["roomIds"]))}, which is blank' for e in m.parts('E18.2', 'E38') if e.get('roomIds') and set(e['roomIds']) <= blank]


def estimated_rooms(m):
    rooms = {r.get('id') for r in m.rooms if r.get('contents') == 'estimated'}
    return [f'{e.get("id")}: {path(e, "properties.method")}, {path(e, "evidence.confidence")}' for e in m.parts('E17', 'E18.1') if e.get('roomIds') and set(e['roomIds']) <= rooms and not (path(e, 'properties.method') == 'Inferred' and path(e, 'evidence.confidence') == 'low')]


def public_sources(m):
    """Needs the private source list (manifest.json); its records say availability.status: public, not public or unknown"""
    if not any(known(r.get('publicSource')) for r in m.rooms): return []
    if m.sources is None: raise NotTested('needs --sources')
    status = collections.defaultdict(set)
    for x in m.sources.get('assets') or ():
        for i in x.get('aliases') or (): status[i].add(path(x, 'availability.status') or 'not marked')
    return [f'{r.get("id")}: {i} is ' + (' and '.join(sorted(status[i])) if status[i] else 'not in the source list') for r in m.rooms if known(r.get('publicSource')) for i in several(r['publicSource']) if status[i] != {'public'}]


# Security words, per subject. Texts are searched in small letters without accents, words of ids and IFC names apart; "ue" for "ü" counts too.
SECURITY = {
    'camera': r'cctv|(?:security |surveillance |video |dome )?cameras?|video ?(?:surveillance|uberwachung|sorveglianza)|(?:uberwachungs|video)?kameras?|telecamer[ae]|sorveglianza',
    'sensor or alarm': r'sensors?|sensoren|detectors?|(?:bewegungs|glasbruch|rauch|brand)?melder|detecteurs?|capteurs?|sensor[ei]|rilevator[ei]|alarms?|alarm(?:anlage|zentrale|system)|alarmes?|allarm[ei]|antifurto|glass ?break|glasbruch',
    'gate or access': r'security (?:gates?|doors?|locks?|airlocks?)|sicherheits(?:schleuse|tur|tor)|personenschleuse|schleuse|sas de securite|turnstiles?|drehkreuz|drehsperre|tourniquets?|tornell[oi]|(?:card|badge) ?readers?|(?:karten|badge)leser|lecteurs? de (?:badges?|cartes?)|lettor[ei] (?:di )?badge|access (?:control|rights?|codes?)|zutritt\w*|zugangskontrolle|controle d ?acces|controllo (?:degli )?access[io]|schlie(?:ss|ß)(?:anlage|plan)|lock(?:ing)? (?:system|plan|cylinder)s?|(?:metal|body|baggage) (?:detector|scanner)s?',
    'control, guard or server room': r'control rooms?|kontrollraum|leitstelle|salle de controle|sala (?:di )?controllo|guards?|guard ?(?:rooms?|posts?|house)|patrols?|wach(?:e|raum|lokal|posten|dienst|personal|mann)|patrouille|poste de garde|gardiens?|corpo di guardia|posto di guardia|guardie|guardian[eoi]|ronda|server ?(?:rooms?|raum)|salle des serveurs|sala server|(?:holding|prison|police) cells?|(?:haft|arrest)zellen?|(?:generator|transformer|switch ?gear|telecom\w*|communications?|building control) rooms?|(?:trafo|generator)(?:raum|station)|gebaudeleit\w*|fuel (?:stores?|storage|tanks?)|security|sicherheit\w*|securite|sicurezza',
    'vault or storage': r'strong ?rooms?|(?:bank|safe) ?vaults?|vault (?:room|door)s?|safes?|tresor\w*|panzer(?:schrank|tur|raum)|coffres? ?forts?|chambres? fortes?|casseforti|cassaforte|caveau|(?:art|collections?|museum) (?:storage|stores?|depot)|(?:kunst|sammlungs|kulturguter)?depots?|reserves? (?:des|de) (?:collections?|oeuvres?)|deposit[oi] (?:delle|di) (?:opere|collezion[ei])',
    'shelter or protection': r'(?:air ?raid|bomb|cultural property) shelters?|(?:kulturguter|luft|zivil)?schutzr(?:aum|aume)|luftschutz\w*|abris? (?:antiaeriens?|pbc|anti ?atomiques?)|rifugi?o? antiaere[oi]|bullet ?(?:proof|resistant)|blast ?(?:proof|resistant)|burglar\w*|intruders?|break ?in|einbruch\w*|(?:be)?schuss?hemmend|durchschusshemmend|panzerglas|sicherheitsglas|effraction|pare ?balles?|porte blindee|vitrage blinde|blindage|anti ?effrazione|scasso|antiproiettil[ei]|blindat[aeio]',
    'route or weak point': r'escape routes?|fluchtweg\w*|fluchtroute\w*|voies? d ?evacuation|vi[ae] di fuga|hidden (?:rooms?|shafts?|passages?|doors?)|secret (?:rooms?|passages?|doors?)|geheim(?:gang|tur|raum|zimmer)|passages? secrets?|passaggi?o? segret[oi]|weak points?|schwachstellen?|structural weakness\w*'}
HARMLESS = re.compile(r"""fire ?guards?|snow ?guards?|guard ?rails?|mud ?guards?|safe ?guards?|garde ?corps|gardekorps|laser ?scan\w*|structural safety|chien de garde
    |(?:(?:la|una|le|della|alla|nella|sulla|prima|seconda|terza|grande|piccola|antica|ex) camera|camera (?:da|dei|del|della|dello|delle|degli|di|matrimoniale|ardente|oscura|grande|piccola|verde|rossa|gialla|blu|azzurra|nuziale|principale)\b|musica da camera|chamber music)""".replace('\n    ', ''))
WORDS = re.compile('|'.join(f'(?P<g{n}>\\b(?:{w})\\b)' for n, w in enumerate(SECURITY.values())))


def plain(text):
    """Small letters without accents; words of ids, IFC names and compounds with capitals apart"""
    t = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', text).lower().replace('œ', 'oe'); t = ''.join(c for c in unicodedata.normalize('NFKD', t) if not unicodedata.combining(c)); return re.sub(r"[-_:/.'’·]+", ' ', re.sub(r'ue(?=ber)|(?<=t)ue(?=r)|(?<=g)ue(?=ter)', 'u', t))


REFERENCES = {'projectNamespace', 'sourceSha256', 'typeId', 'familyId', 'prototypeElementId', 'components', 'hostId', 'fillingId', 'openingId', 'roomIds', 'primaryStorey', 'storeyRefs', 'storeyId', 'buildingId'}      # the id itself is searched where it is given


def texts(x, at=''):
    """(place without ids, text) of everything written in the file"""
    if isinstance(x, str): yield at, x
    elif isinstance(x, dict):
        for k, v in x.items():
            if k not in REFERENCES: yield from texts(v, f'{at}.{k}' if at else k)
    elif isinstance(x, list) and x and not isinstance(x[0], (int, float)):
        for v in x: yield from texts(v, at + '[]')


def security_hits(bim):
    """{(subject, place): [text]}: where the words stand; only for the screen, never for a file"""
    where = collections.defaultdict(collections.Counter); out = collections.defaultdict(list)
    for at, text in texts(bim): where[text][at] += 1
    for text, places in where.items():
        for g in {h.lastgroup for h in WORDS.finditer(HARMLESS.sub(' ', plain(text)))}:
            for at, n in places.items(): out[list(SECURITY)[int(g[1:])], at] += [text] * n
    return out


def security_words(m): return [f'words for "{subject}" in {at}: {len(v)} time{"s" * (len(v) > 1)} (to read: --words)' for (subject, at), v in sorted(security_hits(m.bim).items())]


def public_only(m):
    if m.internal: raise NotTested('internal file')
    out = []
    for row in m.req.attributes:
        if row['publish'] == 'yes' or not row['key'] or row['publish'] == 'owner decides' and row['id'] in m.approved: continue
        hit = [l for l, o in m.items(row) if known(m.req.value(row, o))]
        if hit: out.append(f'{row["id"]} {row["name"]}: {len(hit)} values, ' + ('never public' if row['publish'] == 'no' else 'needs the approval of the owner') + f', e.g. {hit[0]}')
    return out


def single_types(m):
    rule = next(r for r in m.req.rules if r['check'] == 'requirements_check.single_types'); parts = m.parts(*rule['applies']['codes']); n = collections.Counter(e.get('typeId') for e in parts); once = [t for t, k in n.items() if k == 1]
    if len(n) < 10: raise NotTested('fewer than 10 types')
    if len(once) / len(n) < .40: return []
    by = collections.Counter(code_of(e).split('.')[0] for e in parts if n[e.get('typeId')] == 1)
    return [f'{len(once)} of {len(n)} types ({len(once) / len(n):.0%}) are used once: ' + ', '.join(f'{m.req.elements[k]["element"]} {v}' for k, v in by.most_common())]


# ---------------------------------------------------------------- position
def enough_points(m):
    if m.local: raise NotTested('the system is "local"')
    p = m.referencePoints; origin = [x for x in p if x.get('role') == 'origin']; seen = [x for x in p if x.get('role') != 'origin' and isinstance(x.get('measured'), list) and len(x['measured']) >= 2 and isinstance(x.get('model'), list) and len(x['model']) == 3]; out = []
    if len(origin) != 1: out.append(f'{len(origin)} points with the role "origin", not one')
    elif not isinstance(origin[0].get('model'), list) or any(origin[0]['model']): out.append('the origin is not at 0, 0, 0')
    if len(seen) < 3: return out + [f'{len(seen)} measured points beside the origin, at least 3 are needed']
    role = collections.Counter(x.get('role') for x in seen)
    if role['frame'] < 2: out.append('fewer than two points set the frame')
    if role['check'] < 1: out.append('no point only tests')
    a, *rest = [x['model'] for x in seen]
    if all(abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) < .5 * max(math.dist(a[:2], b[:2]), .01) for b in rest for c in rest): out.append('the measured points lie on one line')
    return out


def local_position(m): return [f'project.{k} is given although the system is "local"' for k in ('originE', 'originN', 'rotationDeg') if path(m.bim, 'project.' + k) is not None] if m.local else []


# ---------------------------------------------------------------- storeys and rooms
def storey_order(m):
    out = []
    for b in m.buildings:
        rows = m.floors(b.get('id'))
        for a, c in zip(rows, rows[1:]):
            d = c['elevation'] - a['elevation']; step = int(c['levelNumber']) - int(a['levelNumber'])
            if step and d <= 0: out.append(f'{c["id"]} is not above {a["id"]}')
            elif step == 1 and not 2 <= d <= 8: out.append(f'{a["id"]} to {c["id"]}: {d:.2f} m')
    return out


def element_storey(m):
    out = []; floor = {r.get('id'): r['floorZ'] for r in m.rooms if number(r.get('floorZ'))}
    for e in m.elements:
        s, b = m.storey.get(e.get('primaryStorey')), e.get('bounds'); is_a = lambda codes: m.req.covers(codes, code_of(e))
        if not s or s['id'] == 'site' or not b or not number(s.get('elevation')): continue
        named = [s] + [m.storey[i] for i in e.get('storeyRefs') or () if i in m.storey]; low, high = min(x['elevation'] for x in named), max(named, key=lambda x: x['elevation']); up = m.above(high); up = up['elevation'] if up else math.inf; bottom, top = b[0][1], b[1][1]
        own = [floor[i] - s['elevation'] for i in e.get('roomIds') or () if i in floor]      # the floor of its room may lie lower or higher than its storey, as in a wing
        if own and len(own) == len(e['roomIds']): low, up = low + min(0, *own), up + max(0, *own)
        if is_a(SLABS): ok = bottom <= s['elevation'] + .3 and low - .5 <= top <= up      # carries this floor, however thick it is
        elif is_a(CEILINGS): ok = low - .1 <= bottom <= up      # covers a room of this storey, however far it rises
        elif is_a(THROUGH): ok = bottom <= up
        else: ok = low - .5 <= bottom <= up and top <= up + .5
        if not ok: out.append(f'{e.get("id")}: {bottom:.2f} to {top:.2f} m, storey {s["id"]} from {s["elevation"]:.2f} m')
    return out



def split_by_storey(m):
    out = []
    for e in m.elements:
        s, b = m.storey.get(e.get('primaryStorey')), e.get('bounds')
        if not m.req.covers(('E02', 'E03', 'E04', 'E19.1'), code_of(e)) or not s or s['id'] == 'site' or not b or not number(s.get('elevation')): continue
        up = m.above(s)
        if up and b[1][1] > up['elevation'] + .5: out.append(f'{e.get("id")}: stands on {s["id"]}, ends at {b[1][1]:.2f} m, {b[1][1] - up["elevation"]:.2f} m above the floor of {up["id"]}')
    return out


def area(ring): return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


def outline(r): return r['polygon'] if isinstance(r.get('polygon'), list) and len(r['polygon']) > 2 else None


def outline_area(m):
    out = []
    for r in m.rooms:
        if r.get('kind') != 'room' or not outline(r) or not number(r.get('netFloorArea')): continue
        a = area(r['polygon']) - sum(map(area, r.get('holes') or ()))
        if abs(a - r['netFloorArea']) > .01 * r['netFloorArea'] + .005: out.append(f'{r.get("id")}: outline {a:.2f} m², area {r["netFloorArea"]:.2f} m²')
    return out


def source_area(m): return [f'{r.get("id")}: {r["netFloorArea"]:.2f} m², source {r["sourceArea"]:.2f} m²' for r in m.rooms if r.get('kind') == 'room' and number(r.get('netFloorArea')) and number(r.get('sourceArea')) and abs(r['netFloorArea'] - r['sourceArea']) > max(.03 * r['sourceArea'], .5)]


def storey_source_area(m):
    out = []
    for s in m.storeys:
        rows = [r for r in m.rooms if r.get('storeyId') == s['id'] and r.get('kind') == 'room' and number(r.get('netFloorArea')) and number(r.get('sourceArea'))]; a, b = (sum(r[k] for r in rows) for k in ('netFloorArea', 'sourceArea'))
        if b and abs(a - b) > .03 * b: out.append(f'{s["id"]}: {a:.1f} m² in {len(rows)} rooms, source {b:.1f} m²')
    return out


ENVIRONMENT = {code: word for word, codes in {
    'boundary': 'E01.1 E02 E07.1 E07.2 E09 E10.1 E11.1',
    'interior': 'E03 E04.2 E04.4 E10.2 E15 E18.2 E19 E20.1 E21.1 E22.1 E24 E27 E38.1',
    'exterior': 'E01.2 E04.1 E04.3 E06.2 E07.3 E08 E12.2 E13 E14 E20.2 E21.2 E22.2 E29 E30 E31 E32 E33 E34 E35 E36 E37'}.items() for code in codes.split()}
EITHER = 'E05 E06.1 E06.3 E11.2 E12.1 E17 E18.1 E20.3 E23 E25 E26 E28 E38.2 E38.3'.split()      # inside, outside or between, so not tested: beam and slab over a passage, gate of an open passage, inner shutter, floor and ceiling of a loggia, landing, lift, loose things and works of art, grille, screen


def environment_fits(m):
    out = []
    for e in m.elements:
        code = code_of(e); want, have = ENVIRONMENT.get(code) or ENVIRONMENT.get(code.split('.')[0]), e.get('environment')
        if want and have not in (want, 'unknown', None): out.append(f'{e.get("id")}: {have}, expected {want}')
    return out


def clear_height(m):
    out = []
    for r in m.rooms:
        s = m.storey.get(r.get('storeyId')); up = s and m.above(s); deep = max(0, s['elevation'] - r['floorZ']) if s and number(r.get('floorZ')) else 0; h = max([x for k in ('clearHeight', 'clearHeightHighest') if number(x := r.get(k))], default=None)
        if r.get('kind') == 'room' and up and h and h >= up['elevation'] - s['elevation'] + deep: out.append(f'{r.get("id")}: {h:.2f} m, storey {up["elevation"] - s["elevation"] + deep:.2f} m above the floor of the room')
    return out


def room_outline(m):
    def cross(a, b, c, d):
        o = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return o(a, b, c) * o(a, b, d) < -1e-12 and o(c, d, a) * o(c, d, b) < -1e-12
    out = []
    for r in m.rooms:
        q = outline(r)
        if r.get('kind') != 'room' or not q: continue
        n = len(q)
        if q[0] == q[-1]: out.append(f'{r.get("id")}: the last point repeats the first')
        if any(cross(q[i], q[(i + 1) % n], q[j], q[(j + 1) % n]) for i in range(n) for j in range(i + 1, n)): out.append(f'{r.get("id")}: outline crosses itself')
        if filled(r.get('sides')) and len(several(r['sides'])) != n: out.append(f'{r.get("id")}: {len(several(r["sides"]))} words for {n} sides')
    return out


def room_overlap(m):
    rooms = [r for r in m.rooms if outline(r) and r.get('kind') != 'void']
    if len(rooms) < 2: return []
    try: from shapely.geometry import Polygon
    except ImportError: raise NotTested('needs shapely')
    body = [(r, Polygon(r['polygon']).buffer(0), r.get('floorZ', path(m.storey.get(r.get('storeyId')), 'elevation') or 0)) for r in rooms]; out = []
    for i, (r, p, z) in enumerate(body):
        for s, q, w in body[i + 1:]:
            if r.get('storeyId') == s.get('storeyId') and abs(z - w) < 1.5 and p.intersects(q) and (a := p.intersection(q).area) > .05: out.append(f'{r.get("id")} and {s.get("id")}: {a:.2f} m²')
    return out


# ---------------------------------------------------------------- geometry
def stair_rise(m):
    out = []
    for e in m.parts('E20.1', 'E20.2', 'E32.1'):
        n, h, b = path(e, 'properties.numberOfRisers'), path(e, 'properties.riserHeight'), e.get('bounds')
        if not number(n) or not number(h): continue
        levels = [m.storey[i]['elevation'] for i in [e.get('primaryStorey'), *(e.get('storeyRefs') or ())] if i in m.storey]
        if len(levels) > 1: want = [max(levels) - min(levels)]
        elif b: want = [b[1][1] - b[0][1], b[1][1] - b[0][1] + h]      # the top step may be the floor itself
        else: continue
        if min(abs(n * h - w) for w in want) > .02: out.append(f'{e.get("id")}: {n:g} × {h:g} = {n * h:.3f} m, height {want[0]:.3f} m')
    return out


def opening_walls(m):
    has = {o.get('fillingId') for o in m.openings if filled(o.get('hostId'))}; own = {o.get('id') for o in m.openings if filled(o.get('hostId'))}
    return [f'{e.get("id")}: no opening with a wall' for e in m.parts('E09', 'E10', 'E11', 'E15') if e.get('id') not in has and e.get('openingId') not in own]


def opening_in_wall(m):
    """The outline of the opening against the box of its wall. The box of a turned wall is larger, so there only gross errors are found."""
    out = []
    for o in m.openings:
        w, t, q = m.element.get(o.get('hostId')), o.get('rootMatrix'), o.get('profile')
        if not w or not w.get('bounds') or not t or not q: continue
        lo, hi = w['bounds']; far = max(max(lo[k] - v, v - hi[k], 0) for x, y in q for k, v in enumerate(t[k] * x + t[4 + k] * y + t[12 + k] for k in range(3)))
        if far > .0011: out.append(f'{o.get("id")}: {far:.3f} m outside {w["id"]}')
    return out


# ---------------------------------------------------------------- quantities
def quantity_record(m):
    out = collections.Counter(); first = {}
    for b in ('elements', 'openings', 'types', 'rooms', 'storeys', 'buildings'):
        for x in getattr(m, b):
            for k, q in (x.get('quantities') or {}).items():
                for f in ('unit', 'method', 'source', 'confidence', 'ruleVersion', 'tolerancePercent'):
                    if q is not None and (not isinstance(q, dict) or not filled(q.get(f))): out[b, k, f] += 1; first.setdefault((b, k, f), x.get('id'))
    return [f'{b} {k}: {n} without "{f}", e.g. {first[b, k, f]}' for (b, k, f), n in out.items()]


def quantity_logic(m):
    q = lambda x, k: path(x, f'quantities.{k}.value'); out = []
    for e in m.elements:
        g, n, p, a, pitch = q(e, 'grossSideArea'), q(e, 'netSideArea'), q(e, 'projectedArea'), q(e, 'netArea'), path(e, 'properties.pitchAngle')
        if number(g) and number(n) and n > g + .05: out.append(f'{e["id"]}: net side area {n} above gross {g}')
        if m.req.covers(['E07'], code_of(e)) and all(map(number, (p, a, pitch))) and pitch < 80 and a * math.cos(math.radians(pitch)) > 1.02 * p + .1: out.append(f'{e["id"]}: true area × cos(pitch) = {a * math.cos(math.radians(pitch)):.1f}, projected {p}')
    for s in m.storeys:
        g, n = q(s, 'grossFloorArea'), q(s, 'netFloorArea')
        if g and number(n) and not .60 <= n / g <= .90: out.append(f'{s["id"]}: net floor area is {n / g:.0%} of the floor area')
    for b in m.buildings:
        rows = [q(s, 'grossFloorArea') for s in m.storeys if s.get('buildingId', m.first) == b['id'] and s['id'] != 'site']; g, v = q(b, 'grossFloorArea'), q(b, 'grossVolume')
        if number(g) and rows and all(map(number, rows)) and abs(sum(rows) - g) > max(1, .005 * g): out.append(f'{b["id"]}: floor area {g}, sum of the storeys {sum(rows)}')
        if g and number(v) and not 2.5 <= v / g <= 5: out.append(f'{b["id"]}: volume ÷ floor area = {v / g:.1f} m')
    return out


# ---------------------------------------------------------------- names
EMPTY = re.compile(r'(?i)(^|, )(standard|component|default|type ?\d*|variant ?\d*)(,|$)'); PLACE = re.compile(r'(?i)\b(north|south|east|west)\b|\broom \S*\d')


def element_word(m):
    family = {f['id']: f.get('name') or '' for f in m.families}; of = {t['id']: family.get(t.get('familyId'), '') for t in m.types}; odd = {}
    for e in m.elements:
        n, c = of.get(e.get('typeId'), ''), code_of(e); words = m.req.codes.get(c, {}).get('elementWord', [])
        if words and n.split(',')[0] not in words: odd[n, c] = words
    return [f'family "{n}": {c} begins with {" or ".join(w)}' for (n, c), w in sorted(odd.items())]


def openings_with_leaf(m):
    """(element, type name, size in the name as metres or None) of windows, doors, shutters and gates"""
    name = {t['id']: t.get('name') or '' for t in m.types}
    for e in m.parts('E09', 'E10', 'E11', 'E12', 'E15', 'E33.2'):
        n = name.get(e.get('typeId'), ''); q = re.match(r'(\d+) × (\d+)( × \d+)?(, |$)', n); yield e, n, q and (int(q[1]) / 1000, int(q[2]) / 1000)


def type_size(m): return [f'type "{n}": does not begin with width × height' for n in sorted({n for _, n, q in openings_with_leaf(m) if not q})]


def size_in_metres(m):
    out = []
    for e, n, q in openings_with_leaf(m):
        w = [path(e, 'properties.overallWidth'), path(e, 'properties.overallHeight')]
        if q and all(number(x) for x in w) and max(abs(a - b) for a, b in zip(q, w)) > .05: out.append(f'{e["id"]}: name {q[0]:.2f} × {q[1]:.2f} m, fields {w[0]:.2f} × {w[1]:.2f} m')
    return out


def empty_names(m):
    named = [*m.families, *m.types, *m.elements]
    return [f'{x["id"]}: "{x.get("name")}" says nothing' for x in named if EMPTY.search(x.get('name') or '')] + [f'{f["id"]}: "{f["name"]}" names a place' for f in m.families if PLACE.search(f.get('name') or '')]


def name_format(m): return [f'{row["name"].lower()} "{m.req.value(row, x)}": not as {row["id"]} says' for row in m.req.attributes if row['id'] in NAMES for x in (m.families if row['id'] == 'A36' else m.types) if filled(m.req.value(row, x)) and m.req.problem(row, m.req.value(row, x))]


def storey_names(m):
    known_ = list(m.req.values['Storey name'])
    return [f'{s["id"]}: "{s.get("name")}" is not in the list Storey name' for s in m.storeys if not any((s.get('name') or '') == k or (s.get('name') or '').startswith(k + ', ') for k in known_)]


# ---------------------------------------------------------------- accepted deviations
def deviations(bim): v = path(bim, 'project.acceptedDeviations'); return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def may_accept(rule): return rule['severity'] == 'warning' or 'A157' in rule['limit']


def whole(x): return all(filled(x.get(k)) for k in ('rule', 'ids', 'reason', 'source'))


def subject(finding):
    """The id a finding begins with, without a word such as "type" before it"""
    return re.sub(r'^(type|family|storey|building) (?=\S)', '', re.split(r': |:$| is empty$', finding)[0])


def accepted_deviations(m):
    out = []; rules = {r['id']: r for r in m.req.rules}; form = [next(a for a in m.req.attributes if a['key'] == k)['allowed']['of'] for k in ('elements[].evidence.source', 'elements[].properties.decisionIds')]
    for n, x in enumerate(deviations(m.bim), 1):
        r = rules.get(x.get('rule')); name = f'{x.get("rule") or "entry " + str(n)}'
        if not whole(x): out.append(f'{name}: needs rule, ids, reason and source')
        elif r is None: out.append(f'{name}: no such rule')
        elif not may_accept(r): out.append(f'{name}: cannot be accepted, only rules of severity warning or with A157 in the limit can')
        elif x['source'] == 'none' or not all(any(re.match(f, s) for f in form) for s in several(x['source'])): out.append(f'{name}: source {x["source"]!r} is not a number of a source or a decision')
    return out


def accept(rows, bim):
    """Findings with a written reason move from "findings" to "accepted". Entries that match nothing any more are findings of R83."""
    stale = []; by = {r['id']: (r, list(r['findings'])) for r in rows}
    for x in filter(whole, deviations(bim)):
        row, all_ = by.get(x['rule'], (None, ()))
        if row is None or not may_accept(row) or row['notTested']: continue      # another script or a person tests this rule
        ids = several(x['ids']); every = ids == ['all']; hit = [f for f in all_ if every or subject(f) in ids]
        row['accepted'] += [dict(finding=f, reason=x['reason'], source=x['source']) for f in hit if f in row['findings']]; row['findings'] = [f for f in row['findings'] if f not in hit]
        stale += [f'{x["rule"]}: {i}: nothing to accept any more, remove the entry' for i in (['all'] if every else ids) if not hit or not every and i not in map(subject, hit)]
    return stale


# ---------------------------------------------------------------- run
def run(rules, module, functions, *args):
    """Results of all rules of one check file: [{id, rule, limit, severity, findings, accepted, notTested}]"""
    out = []
    for r in rules:
        file, _, name = r['check'].partition('.')
        if file != module: continue
        row = dict(id=r['id'], rule=r['rule'], limit=r['limit'], severity=r['severity'], findings=[], accepted=[], notTested='')
        try: row['findings'] = functions[name](*args)
        except NotTested as x: row['notTested'] = str(x)
        out.append(row)
    stale = accept(out, args[0].bim)
    if stale:
        r = next((r for r in out if r['id'] == RULE_ACCEPTED), None)
        if r is None: r = next(r for r in rules if r['id'] == RULE_ACCEPTED); r = dict(id=r['id'], rule=r['rule'], limit=r['limit'], severity=r['severity'], findings=[], accepted=[], notTested=''); out.append(r)
        r['findings'] += stale
    return out


def check(bim, uses=None, previous=None, internal=False, approved=(), req=None, sources=None):
    m = Model(bim, uses, previous, internal, approved, req, sources); return run(m.req.rules, 'requirements_check', globals(), m), m


def show(rows, lines=5):
    """Print results in one form for all checks; returns the number of broken rules of severity error"""
    for r in rows:
        n = len(r['findings']); print(f"{'--  ' if r['notTested'] else 'acc ' if not n and r['accepted'] else 'ok  ' if not n else 'NO  ' if r['severity'] == 'error' else 'warn'} {r['id']} {r['rule']}" + (f' (not tested: {r["notTested"]})' if r['notTested'] else f' [{r["limit"]}]: {n} finding{"s" * (n > 1)}' if n else ''))
        for x in r['findings'][:lines]: print('       ' + x)
        if n > lines: print(f'       … and {n - lines} more')
        by = collections.defaultdict(list)
        for x in r['accepted']: by[x['reason'], x['source']].append(x['finding'])
        for (why, source), k in by.items(): print(f'  accepted, with reason: {len(k)} finding{"s" * (len(k) > 1)}, e.g. {k[0]}\n       Reason: {why} ({source})')
    return sum(bool(r['findings']) and r['severity'] == 'error' for r in rows)


def read(file): return json.loads(pathlib.Path(file).read_text(encoding='utf-8-sig'))


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0]); p.add_argument('bim'); p.add_argument('--use', nargs='+'); p.add_argument('--previous'); p.add_argument('--internal', action='store_true'); p.add_argument('--approved', nargs='+', default=()); p.add_argument('--json'); p.add_argument('--lines', type=int, default=5)
    p.add_argument('--sources', help='manifest.json of the private source list, for the public sources of rooms'); p.add_argument('--walk', metavar='BUILDING_FOLDER', help='also test floors and ways on foot, with walk_check.py'); p.add_argument('--words', action='store_true', help='show the texts behind the word list for security; on the screen only, never written to a file')
    a = p.parse_args()
    try: load().uses(a.use)
    except ValueError as e: p.error(str(e))
    rows, m = check(read(a.bim), a.use, read(a.previous) if a.previous else None, a.internal, a.approved, sources=read(a.sources) if a.sources else None)
    if a.walk: import walk_check; rows += walk_check.rules(m, a.walk)
    bad = [r for r in rows if r['findings'] and r['severity'] == 'error']; warn = sum(bool(r['findings']) and r['severity'] != 'error' for r in rows)
    if a.json: pathlib.Path(a.json).write_text(json.dumps(dict(version=m.req.version, uses=m.uses, olderModel=m.older, rules=rows), ensure_ascii=False, indent=1), encoding='utf-8')
    if m.older:
        print(f'Older model: {m.bim.get("modelId")} was made before the information requirements (no block "project"). It is not judged against version {m.req.version}.')
        print(f'{len(m.elements)} elements. A new version would have to work on: ' + (', '.join(r['id'] for r in rows if r['findings']) or 'nothing')); return 2
    print(f'Requirements {m.req.version}, uses: {", ".join(m.uses)}'); show(rows, a.lines); other = sum(not r['check'].startswith(('requirements_check.', 'walk_check.') if a.walk else 'requirements_check.') for r in m.req.rules)
    print(f'{len(bad)} rules broken, {warn} with warnings, {sum(len(r["accepted"]) for r in rows)} findings accepted with a reason. {other} further rules need another script or a person.')
    for (subject, at), v in sorted(security_hits(m.bim).items()) if a.words else (): print(f'{subject}, {at}: ' + ' | '.join(f'{x[:120]} ({n})' for x, n in collections.Counter(v).most_common()))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); sys.exit(main())
