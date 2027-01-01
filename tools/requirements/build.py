"""Check the information requirements and write the workbook and the JSON file from them.

python tools/requirements/build.py            check data/*.csv, then write requirements.json and the workbook
python tools/requirements/build.py --check    only check, also that both written files are up to date
python tools/requirements/build.py --force    overwrite a workbook that holds edits which are not in the CSV files

The master is tools/requirements/data/*.csv (UTF-8 with BOM, semicolon). Edits made in Excel come back with from_xlsx.py;
the build stops when it finds edits that were not taken over. Needs openpyxl and ifcopenshell.
"""
import argparse, ast, csv, functools, hashlib, json, pathlib, re, sys
from requirements_data import RANK, USES, WORDS, Requirements, implied, parse_allowed, parse_applies

HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parents[1]; DATA = HERE / 'data'; JSON = HERE / 'requirements.json'
NEXT = HERE / 'next'      # exists only until the scripts of this version have replaced the older ones
BOOK = (NEXT if NEXT.exists() else ROOT / 'docs') / 'information-requirements.xlsx'
SCHEMA = next(p for p in (NEXT / 'bim-registry.schema.json', ROOT / 'docs' / 'bim-registry.schema.json') if p.exists())
SCRIPTS = [NEXT, HERE, ROOT / 'tools' / 'model-checks', ROOT / 'tools' / 'model-pipeline']
COLUMNS = {
    'Elements': ['Id', 'Group', 'Element', 'German', 'Scope', 'Model it', 'Level', 'Model this', 'Leave out', 'One type per', 'Evidence', 'Tolerance'],
    'Attributes': ['Id', 'Group', 'Applies to', 'Attribute', 'German', 'Rule', 'Type', 'Unit', 'Allowed', 'If unknown', 'Example', 'Publish', *USES, 'Key', 'Applies check', 'Format check', 'IFC entity', 'IFC set', 'IFC name', 'IFC type', 'IFC note'],
    'Rules': ['Id', 'Group', 'Rule', 'Applies to', 'Limit', 'Severity', 'Checked by', 'Check name'],
    'Values': ['List', 'Value', 'German', 'Meaning', 'Implies'],
    'Codes': ['Id', 'Use it for', 'Element word', 'Category', 'IFC class', 'Predefined type', 'Object type', 'eBKP-H', 'eBKP-H title', 'DIN 276', 'DIN 276 title', 'OmniClass', 'OmniClass title', 'Uniclass', 'Uniclass title', 'Note'],
    'Changes': ['Version', 'Date', 'Id', 'Action', 'What', 'Why', 'Old models affected']}
CHOICES = {('Elements', 'Scope'): ['building', 'site', 'surroundings'], ('Elements', 'Level'): ['100', '200', '300', '350'],
           ('Attributes', 'Type'): ['Text', 'List', 'Several', 'Number', 'Integer', 'Numbers', 'Points', 'Yes / no', 'Date', 'Period', 'Records', 'Quantity'], ('Attributes', 'If unknown'): ['not allowed', 'unknown', 'n/a', 'omit and list'],
           ('Attributes', 'Publish'): ['yes', 'owner decides', 'no'], **{('Attributes', u): ['M', 'E'] for u in USES}, ('Rules', 'Severity'): ['error', 'warning'], ('Changes', 'Action'): ['added', 'changed', 'withdrawn']}
OWN_BLOCK = {'E16': 'openings', 'E39': 'rooms'}      # elements that are stored in a block of their own and have no element code
SCHEMA_TYPES = {'Text': {'string'}, 'List': {'string'}, 'Several': {'string', 'array'}, 'Number': {'number'}, 'Integer': {'integer', 'number'}, 'Numbers': {'array'}, 'Points': {'array'}, 'Yes / no': {'boolean'}, 'Date': {'string'}, 'Period': {'string'}, 'Records': {'array'}, 'Quantity': {'object'}}
ID = {'Elements': r'E\d\d', 'Attributes': r'[AQ]\d\d\d?', 'Rules': r'R\d\d\d?', 'Codes': r'E\d\d\.\d'}


# ---------------------------------------------------------------- the CSV files
def read_csv(folder=DATA):
    out = {}
    for name, head in COLUMNS.items():
        with open(pathlib.Path(folder) / (name.lower() + '.csv'), encoding='utf-8-sig', newline='') as f:
            rows = list(csv.reader(f, delimiter=';'))
        if rows[0] != head: raise SystemExit(f'{name.lower()}.csv: columns are {rows[0]}, not {head}')
        bad = [i for i, r in enumerate(rows, 1) if len(r) != len(head)]
        if bad: raise SystemExit(f'{name.lower()}.csv: wrong number of cells in line {bad[:5]}')
        out[name] = [dict(zip(head, (x.strip() for x in r))) for r in rows[1:]]
    return out


def write_csv(tables, folder=DATA):
    for name, head in COLUMNS.items():
        with open(pathlib.Path(folder) / (name.lower() + '.csv'), 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, head, delimiter=';', lineterminator='\n'); w.writeheader(); w.writerows(tables[name])


def scope(row): return row.get('Applies check') or row['Applies to']      # the machine form, where people read another wording


def fmt(row): return row['Format check'] or row['Allowed']


def content_hash(tables): return hashlib.sha256(json.dumps([[r[c] for c in head] for name, head in COLUMNS.items() for r in tables[name]], ensure_ascii=False).encode()).hexdigest()


# ---------------------------------------------------------------- IFC4
@functools.lru_cache(1)
def ifc4():
    import ifcopenshell, ifcopenshell.util.pset as P
    return ifcopenshell.schema_by_name('IFC4'), P.get_template('IFC4')


def entity(name):
    try: return ifc4()[0].declaration_by_name(name)
    except RuntimeError: return None


def is_a(name, parent):
    d = entity(name)
    while d is not None and hasattr(d, 'supertype'):
        if d.name() == parent: return True
        d = d.supertype()
    return False


@functools.lru_cache(None)
def standard_set(cls, prop, quantity):
    """The standard set of a class that holds a property: 'common' in the sheet Attributes."""
    for t in ifc4()[1].get_applicable(cls):
        if (t.Name.startswith('Qto_') if quantity else t.Name.endswith('Common')) and prop in [p.Name for p in t.HasPropertyTemplates or ()]: return t.Name


def template(name, prop):
    t = ifc4()[1].get_by_name(name); p = t and next((x for x in t.HasPropertyTemplates if x.Name == prop), None)
    return t, p


def classes_of(row, codes):
    """IFC classes of the element codes a row applies to."""
    a = parse_applies(scope(row))
    if a['word'] not in ('element', 'type'): return []
    hit = lambda cs, c: any(c == x or c.startswith(x + '.') for x in cs)
    return sorted({c['IFC class'] for c in codes if c['Category'] != 'reference-point' and (not a['codes'] or hit(a['codes'], c['Id'])) and not hit(a['without'], c['Id'])})


def resolve(row, codes):
    """Real set name per class for 'common' and 'common or X'; {} when the row names its set itself."""
    if not row['IFC set'].startswith('common'): return {}
    own = row['IFC set'].partition(' or ')[2]
    return {c: s for c in classes_of(row, codes) if (s := standard_set(c, row['IFC name'], row['Type'] == 'Quantity' and not row['IFC type'].endswith('RatioMeasure')) or own)}


# ---------------------------------------------------------------- JSON
def to_json(T):
    use = {u: u for u in USES}; att = []
    for a in T['Attributes']:
        att.append(dict(id=a['Id'], group=a['Group'], name=a['Attribute'], german=a['German'], rule=a['Rule'], appliesText=a['Applies to'], applies=parse_applies(scope(a)), key=a['Key'], type=a['Type'], unit=a['Unit'], allowedText=a['Allowed'], allowed=parse_allowed(fmt(a)),
                        ifUnknown=a['If unknown'], example=a['Example'], publish=a['Publish'], need={u: a[u] for u in use}, ifc=dict(entities=a['IFC entity'].split(), set=a['IFC set'], name=a['IFC name'], type=a['IFC type'], note=a['IFC note'], sets=resolve(a, T['Codes']))))
    values = {}
    for v in T['Values']: values.setdefault(v['List'], {})[v['Value']] = dict(german=v['German'], meaning=v['Meaning'], implies=v['Implies'])
    element = {e['Id']: e for e in T['Elements']}; systems = {k: implied(v['implies']) for k, v in values['Classification system'].items()}; codes, by = {}, {}
    rules = [dict(id=r['Id'], group=r['Group'], rule=r['Rule'], applies=parse_applies(r['Applies to']), limit=r['Limit'], severity=r['Severity'], checkedBy=r['Checked by'], check=r['Check name']) for r in T['Rules']]
    hit = lambda cs, c: any(c == x or c.startswith(x + '.') for x in cs)
    for c in T['Codes']:
        i, e = c['Id'], element[c['Id'].split('.')[0]]; ob = c['Object type']
        codes[i] = dict(useItFor=c['Use it for'], elementWord=c['Element word'].split(' / '), category=c['Category'].split(' / '), ifcClass=c['IFC class'], predefinedType=c['Predefined type'].split(' / '), objectType=[] if not ob or ob.startswith('by kind') else ob.split(' / '), objectTypeByKind=ob.startswith('by kind'),
                        classification={s: dict(code=c[m['code']], title=c[m['title']]) for s, m in systems.items() if 'code' in m and c[m['code']] != 'n/a'}, note=c['Note'])
        def mine(a):
            p = a['applies']
            return c['Category'] != 'reference-point' and p['word'] in ('element', 'type', 'family') and (not p['codes'] or hit(p['codes'], i)) and not hit(p['without'], i)
        def place(a):
            f = a['ifc']; s = f['sets'].get(c['IFC class']) if f['set'].startswith('common') else f['set']
            if s is None: return ''
            ent = c['IFC class'] + ('Type' if f['entities'] == ['IfcElementType'] else '') if f['entities'] and f['entities'][0] in ('IfcElement', 'IfcElementType') else c['IFC class'] if c['IFC class'] in f['entities'] else ' '.join(f['entities'])
            return ent + '.' + ('' if s == 'attribute' else s + '.') + f['name']
        by[i] = dict(element=e['Element'], useItFor=c['Use it for'], scope=e['Scope'], modelIt=e['Model it'], level=e['Level'], modelThis=e['Model this'], leaveOut=e['Leave out'], oneTypePer=e['One type per'], evidence=e['Evidence'], toleranceM=float(e['Tolerance']),
                     **{k: codes[i][k] for k in ('category', 'ifcClass', 'predefinedType', 'objectType', 'classification', 'note')},
                     attributes={a['id']: dict(name=a['name'], key=a['key'], allowed=a['allowedText'], need={u: n for u, n in a['need'].items() if n}, when=a['appliesText'] if a['applies']['when'] else '', ifc=place(a)) for a in att if mine(a)},
                     rules=[r['id'] for r in rules if r['applies']['word'] == 'all' or c['Category'] != 'reference-point' and r['applies']['word'] == 'element' and (not r['applies']['codes'] or hit(r['applies']['codes'], i))])
    v = T['Changes'][-1]
    return dict(about='Written by tools/requirements/build.py. Do not edit; the master is tools/requirements/data.', version=v['Version'], date=v['Date'], contentHash=content_hash(T), elements={k: {c[0].lower() + c[1:]: x for c, x in e.items() if c != 'Id'} for k, e in element.items()}, attributes=att, values=values, codes=codes, rules=rules, byCode=by)


def dump(d):
    """One line per row, so that a difference in git shows the row that changed."""
    line = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':')); out = []
    for k, v in d.items():
        if isinstance(v, dict): body = '{\n' + ',\n'.join(f' {line(a)}:{line(b)}' for a, b in v.items()) + '\n}'
        elif isinstance(v, list): body = '[\n' + ',\n'.join(' ' + line(x) for x in v) + '\n]'
        else: body = line(v)
        out.append(f'{line(k)}:{body}')
    return '{\n' + ',\n'.join(out) + '\n}\n'


# ---------------------------------------------------------------- self-check
def functions():
    out = {}
    for folder in SCRIPTS:
        for f in sorted(folder.glob('*.py')) if folder.exists() else ():
            if f.stem not in out: out[f.stem] = {n.name for n in ast.walk(ast.parse(f.read_text(encoding='utf-8-sig'))) if isinstance(n, ast.FunctionDef)}
    return out


def schema_node(schema, key):
    """Schema of a key such as rooms[].polygon; None when it does not exist."""
    n = schema
    for k in key.replace('[]', '[').split('.'):
        many = k.endswith('['); k = k.rstrip('[')
        n = next((x for x in n.get('anyOf', ()) if x.get('type') in ('object', 'array')), n)
        if k in n.get('properties', {}): n = n['properties'][k]
        elif any(re.match(p, k) for p in n.get('patternProperties', ())): n = next(v for p, v in n['patternProperties'].items() if re.match(p, k))
        elif isinstance(n.get('additionalProperties'), dict): n = n['additionalProperties']
        else: return None
        if '$ref' in n: n = schema['$defs'][n['$ref'].split('/')[-1]]
        if many: n = n['items']
        if '$ref' in n: n = schema['$defs'][n['$ref'].split('/')[-1]]
    return n


def schema_types(n, schema):
    if '$ref' in n: return schema_types(schema['$defs'][n['$ref'].split('/')[-1]], schema)
    if 'anyOf' in n: return set().union(*(schema_types(x, schema) for x in n['anyOf']))
    if 'enum' in n: return {'boolean' if isinstance(x, bool) else 'string' if isinstance(x, str) else 'number' for x in n['enum']}
    if 'const' in n: return {'string' if isinstance(n['const'], str) else 'number'}
    t = n.get('type', []); return set(t if isinstance(t, list) else [t])


def example_value(row):
    """The example of the sheet as the value a bim.json would hold."""
    x, t = row['Example'], row['Type']
    if t in ('Number',): return float(x)
    if t == 'Integer': return int(x)
    if t == 'Numbers': return [float(v) for v in x.split(',')]
    if t == 'Points': return json.loads(x)
    if t == 'Yes / no': return {'true': True, 'false': False}[x]
    if t == 'Records': return [dict(p.split('=', 1) for p in x.split('; '))]
    if t == 'Quantity':
        q = dict(value=float(x), unit={'m²': 'm2', 'm³': 'm3'}.get(row['Unit'], row['Unit'])); return {'N': q} if row['Key'].endswith('*') else q
    return x


def self_check(T):
    err = []; say = err.append; E, A, R, V, C, H = (T[n] for n in COLUMNS)
    # 1. ids and fixed words
    gone = {i for h in H if h['Action'] == 'withdrawn' for i in h['Id'].split()}
    for name, pattern in ID.items():
        seen = set()
        for r in T[name]:
            if not re.fullmatch(pattern, r['Id']): say(f'{name} {r["Id"]}: id has the wrong form')
            if r['Id'] in seen: say(f'{name} {r["Id"]}: id used twice')
            if r['Id'] in gone: say(f'{name} {r["Id"]}: id was withdrawn and may not be used again')
            seen.add(r['Id'])
    for (name, col), words in CHOICES.items():
        for r in T[name]:
            if r[col] not in words and not (r[col] == '' and name == 'Attributes' and col in (*USES, 'If unknown')): say(f'{name} {r["Id"]}: "{r[col]}" is not allowed in {col}')
    for name in COLUMNS:
        for r in T[name]:
            for c, x in r.items():
                if x.startswith('='): say(f'{name} {r.get("Id", r.get("Value"))}, {c}: a text may not begin with "="')
    pairs = [(v['List'], v['Value']) for v in V]
    for p in {p for p in pairs if pairs.count(p) > 1}: say(f'Values {p}: listed twice')
    if not H or any(not re.fullmatch(r'\d+\.\d+\.\d+', h['Version']) or not re.fullmatch(r'\d{4}-\d\d-\d\d', h['Date']) or not h['What'] or not h['Why'] for h in H): say('Changes: every line needs version, date, what and why')
    # 2. references
    lists = {v['List'] for v in V}; el = {e['Id'] for e in E}; codes = {c['Id'] for c in C}; att = {a['Id'] for a in A}; fun = functions()
    for name, rows in (('Attributes', A), ('Rules', R)):
        for r in rows:
            p = parse_applies(scope(r)); known = p['word'] in WORDS
            for i in p['codes'] + p['without']:
                if i not in el and i not in codes: say(f'{name} {r["Id"]}: {i} in "Applies to" does not exist'); known = False
            if not r['Applies to']: say(f'{name} {r["Id"]}: "Applies to" is empty')
            if name == 'Attributes' and p['when'] and not r['Key'] and not fmt(r).startswith('from'): say(f'{r["Id"]}: condition without a key')
    parsed = {}
    for a in A:
        try: p = parsed[a['Id']] = parse_allowed(fmt(a))
        except ValueError as x: say(f'{a["Id"]}: {x}'); continue
        if p['kind'] == 'list' and p['of'] not in lists: say(f'{a["Id"]}: list "{p["of"]}" is not in Values')
        if p['kind'] == 'from' and p['of'] not in att: say(f'{a["Id"]}: "from {p["of"]}" does not exist')
        if p['kind'] == 'codes' and p['of'] not in COLUMNS['Codes']: say(f'{a["Id"]}: column "{p["of"]}" is not in Codes')
        if p['kind'] == 'ref' and p['of'] not in ('storeys', 'rooms', 'buildings', 'types', 'elements', 'attributes'): say(f'{a["Id"]}: cannot refer to "{p["of"]}"')
        if (p['kind'] == 'pattern') != bool(a['Format check']) or a['Format check'] and not a['Allowed']: say(f'{a["Id"]}: a pattern stands in "Format check", with a short wording in "Allowed"')
        if a['Applies check'] == a['Applies to']: say(f'{a["Id"]}: "Applies check" is only for a second, machine form')
        if p['kind'] == 'pattern':
            try: re.compile(p['of'])
            except re.error as x: say(f'{a["Id"]}: pattern: {x}')
        if (p['kind'] == 'from') != (not a['Key']): say(f'{a["Id"]}: a row has a key, or it follows from another row')
        if p['kind'] != 'from' and not a['If unknown']: say(f'{a["Id"]}: "If unknown" is empty')
    late = []       # does not stop the checks below
    for r in R:
        if (r['Checked by'] == 'script') != bool(r['Check name']): say(f'{r["Id"]}: "script" needs the name of a check, and only then')
        if r['Check name']:
            m, _, f = r['Check name'].partition('.')
            if f not in fun.get(m, ()): late.append(f'{r["Id"]}: {r["Check name"]} does not exist')
    have = {c['Id'].split('.')[0] for c in C}
    for i in el - have - set(OWN_BLOCK): say(f'Elements {i}: no row in Codes')
    for i in have - el: say(f'Codes {i}: no row in Elements')
    for a in A:
        if (a['Group'] == 'Derived') != fmt(a).startswith('from '): say(f'{a["Id"]}: rows with "from" belong to the group Derived, and only they')
    if [a['Group'] == 'Derived' for a in A] != sorted(a['Group'] == 'Derived' for a in A): say('Attributes: the group Derived must stand at the end')
    # 6. extra uses are stricter than Base
    for a in A:
        for u in USES[1:]:
            if a[u] and RANK[a[u]] <= RANK[a['Base']]: say(f'{a["Id"]}: {u} is not stricter than Base')
    if err: return err + late          # the rest needs readable rows
    # 3. examples
    req = Requirements(to_json(T))
    for a in req.attributes:
        row = next(x for x in A if x['Id'] == a['id'])
        if a['allowed']['kind'] == 'from': continue
        if not row['Example']: say(f'{a["id"]}: no example'); continue
        try: v = example_value(row)
        except (ValueError, KeyError) as x: say(f'{a["id"]}: example {row["Example"]!r} does not fit the type {row["Type"]}'); continue
        p = None if v == 'unknown' and a['ifUnknown'] == 'unknown' else req.problem(a, v)
        if p: say(f'{a["id"]}: example: {p[1]}')
    # 4. keys and types against the schema
    schema = json.loads(SCHEMA.read_text(encoding='utf-8'))
    for a in A:
        if not a['Key']: continue
        n = schema_node(schema, a['Key'].replace('*', 'N'))
        if n is None: say(f'{a["Id"]}: key {a["Key"]} is not in {SCHEMA.name}'); continue
        if not SCHEMA_TYPES[a['Type']] & schema_types(n, schema): say(f'{a["Id"]}: type {a["Type"]} does not fit {sorted(schema_types(n, schema))} in {SCHEMA.name}')
        if n.get('format') == 'uuid': say(f'{a["Id"]}: key {a["Key"]} is a UUID in {SCHEMA.name}')
        p = parsed[a['Id']]
        if p['kind'] == 'list' and 'enum' in n and {str(x) for x in n['enum']} != {v for l, v in pairs if l == p['of']}: say(f'{a["Id"]}: list {p["of"]} differs from {SCHEMA.name}')
    # 5. IFC4 names
    QT = {'IfcQuantityLength': 'Q_LENGTH', 'IfcQuantityArea': 'Q_AREA', 'IfcQuantityVolume': 'Q_VOLUME'}; places = {}
    for a in A:
        s, nm, ty, at = a['IFC set'], a['IFC name'], a['IFC type'], f'{a["Id"]} {a["IFC entity"]}.{a["IFC set"]}.{a["IFC name"]}'
        if s == 'none': continue
        for ent in a['IFC entity'].split() or ['?']:
            d = entity(ent)
            if d is None: say(f'{at}: {ent} is not in IFC4'); continue
            for c in classes_of(a, C) or [ent]:
                if ent.startswith('IfcElement') or c == ent:
                    k = (ent, c, s, nm); 
                    if k in places and places[k] != a['Id'] and s not in ('class', 'relation'): say(f'{at}: same place as {places[k]}')
                    places[k] = a['Id']
            if s == 'attribute':
                attrs = {x.name(): str(x.type_of_attribute()) for x in d.all_attributes()}
                if nm == 'PredefinedType' and ent == 'IfcElement': continue
                if nm == 'ObjectType' and ent == 'IfcElement' or nm in attrs and ty in attrs[nm]: continue
                say(f'{at}: ' + (f'type is {attrs[nm]}' if nm in attrs else 'attribute is not in IFC4'))
            elif s in ('relation', 'material'):
                for x in (nm, ty):
                    if x != 'Name' and entity(x) is None: say(f'{at}: {x} is not in IFC4')
            elif s.startswith('common'):
                if not resolve(a, C): say(f'{at}: no class has it in a standard set')
                for c, real in resolve(a, C).items():
                    p = template(real, nm)[1]
                    if p is not None and ty not in (p.PrimaryMeasureType, next((k for k, v in QT.items() if v == p.TemplateType), None)): say(f'{at}: {real} has {p.PrimaryMeasureType or p.TemplateType}')
            elif s.startswith(('Pset_', 'Qto_')):
                t, p = template(s, nm)
                if p is None: say(f'{at}: not in the standard set'); continue
                base = {'IfcElementType': None}.get(ent, ent)
                if base and not any(is_a(ent, x.split('/')[0]) or ent == 'IfcElement' for x in t.ApplicableEntity.split(',')): say(f'{at}: set is not meant for {ent}')
                if s.startswith('Qto_') and QT.get(ty) != p.TemplateType: say(f'{at}: format is {p.TemplateType}')
                if s.startswith('Pset_') and p.PrimaryMeasureType != ty: say(f'{at}: format is {p.PrimaryMeasureType}')
            elif s.startswith('Reconstruction'):
                if entity(ty) is None: say(f'{at}: {ty} is not in IFC4')
            elif s not in ('class', 'classification'): say(f'{at}: "{s}" is not a known kind of set')
    for c in C:
        d = entity(c['IFC class'])
        if d is None: say(f'{c["Id"]}: {c["IFC class"]} is not in IFC4'); continue
        ok = {x.name(): x for x in d.all_attributes()}['PredefinedType'].type_of_attribute().declared_type().enumeration_items(); pre = c['Predefined type'].split(' / ')
        for p in pre:
            if p not in ok: say(f'{c["Id"]}: {p} is not a predefined type of {c["IFC class"]}')
        if ('USERDEFINED' in pre) != bool(c['Object type']): say(f'{c["Id"]}: USERDEFINED needs an object type, and only then')
    return err + late


# ---------------------------------------------------------------- workbook
WIDTH = {'Elements': [6, 13, 27, 27, 12, 17, 7, 48, 38, 22, 34, 10], 'Attributes': [6, 11, 22, 23, 24, 54, 10, 7, 25, 12, 30, 9, 7, 7, 7, 11, 13, 34, 30, 30, 21, 27, 25, 26, 40],
         'Rules': [6, 13, 74, 24, 34, 10, 20, 38], 'Values': [22, 36, 40, 62, 44], 'Codes': [7, 34, 40, 22, 23, 28, 24, 9, 28, 9, 30, 15, 27, 15, 30, 42], 'Changes': [9, 11, 34, 11, 64, 52, 30]}
FROZEN = {'Elements': 3, 'Attributes': 4, 'Rules': 1, 'Values': 2, 'Codes': 2, 'Changes': 0}
CENTRE = {'Id', 'Level', 'Tolerance', 'Unit', 'Publish', *USES, 'Severity', 'Version', 'Date', 'Action'}
NUMERIC = {('Elements', 'Level'), ('Elements', 'Tolerance')}
READ_ME = {'Elements': 'What to model, how far, and what to leave out', 'Attributes': 'Which information is needed, in which form, and where it goes in the BIM data and the IFC (right block, can be folded)', 'Rules': 'When a model is accepted, and which script tests it',
           'Values': 'Allowed words and codes', 'Codes': 'One element code gives the IFC class and the codes of the classification systems', 'Changes': 'What is new, and whether older models are affected'}


NOTE = 'Folded above: rows the script derives'


def cell(name, col, x): return float(x) if (name, col) in NUMERIC and x and col == 'Tolerance' else int(x) if (name, col) in NUMERIC and x else x or None


def write_book(T, file):
    from openpyxl import Workbook
    from openpyxl.formatting.rule import CellIsRule, FormulaRule
    from openpyxl.packaging.custom import StringProperty
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as L
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.worksheet.pagebreak import Break, ColBreak
    from openpyxl.worksheet.table import Table, TableStyleInfo
    NAVY, GRID = '1F3A5F', 'D5DBE3'; ft = lambda **k: Font(name='Arial', size=k.pop('size', 9), **k); fill = lambda c: PatternFill('solid', fgColor=c); soft = lambda c: PatternFill('solid', bgColor=c)
    thin = Side(style='thin', color=GRID); box = Border(left=thin, right=thin, top=thin, bottom=thin); wb = Workbook(); wb.remove(wb.active)
    def paper(ws, size): ws.sheet_view.showGridLines = False; p = ws.page_setup; p.orientation, p.paperSize = 'landscape', size; m = ws.page_margins; m.left = m.right = .4; m.top = .5; m.bottom = .75; m.footer = .3; ws.oddFooter.left.text = 'Information requirements ' + version; ws.oddFooter.center.text = '&A'; ws.oddFooter.right.text = '&P / &N'
    version, date = T['Changes'][-1]['Version'], T['Changes'][-1]['Date']
    # Start: text only, written from here
    ws = wb.create_sheet('Start'); paper(ws, 9); ws.sheet_properties.tabColor = NAVY
    for c, w in zip('ABC', (25, 48, 82)): ws.column_dimensions[c].width = w
    r = 0
    def line(*texts, **k):
        nonlocal r; r += 1
        for c, x in enumerate(texts, 1):
            y = ws.cell(r, c, x); y.font = ft(**k); y.alignment = Alignment(vertical='top', wrap_text=c == 3 or c == 2 and len(texts) > 2)
    def head(x):
        nonlocal r
        r += 1; ws.row_dimensions[r].height = 7; line(x, size=11, bold=True, color=NAVY)
    line('Information requirements for 3D building models', size=15, bold=True, color=NAVY)
    line(f'Version {version}, {date}. For models of existing and heritage buildings, rebuilt from drawings, photographs and open data. Not a survey, not as-built.')
    line('Level of information need after EN ISO 7817-1:2024. IFC: IFC4 ADD2 TC1. How to model, count and name: modelling guide.', color='555555')
    head('Uses: which columns apply')
    for v in (v for v in T['Values'] if v['List'] == 'Use'): line(v['Value'], 'Always' if v['Value'] == 'Base' else 'Only when the owner orders it', v['Meaning'])
    line('The strictest letter of all agreed uses counts. The extra columns show only what is stricter than Base.', color='555555')
    line('Quantities', 'Indicative quantities from the model for first estimates and comparison.', 'No prices; not for tender, contract or billing. Calculated by script, never typed in.')
    head('Sheets')
    for name, x in READ_ME.items():
        line(name, f'{len(T[name])} rows', x); y = ws.cell(r, 1); y.hyperlink = f"#'{name}'!A1"; y.font = ft(color='0563C1', underline='single')
    head('How to read')
    line('M, E, empty', 'must; if there is evidence; not asked for', 'All about one element: Elements E15, Codes E15.1, then Attributes where "Applies to" has "element" or E15.')
    line('Applies to', 'project, building, storey, room, type, element, or element codes', 'E15 stands for all codes E15.1, E15.2 and so on. "Type E10" = the types these elements use.')
    line('Allowed', 'list = a list in Values; ref = an id that exists; codes = sheet Codes', '"> 0" and "0.08 to 0.25" are limits. The example shows the form.')
    line('Derived', 'Rows at the end of Attributes, folded', 'The script writes them from the row named under Allowed ("from A06"). Nothing to enter.')
    line('Applies check, Format check', 'For the script only, folded', 'The same as Applies to and Allowed, in a form a script can read. Change both together.')
    line('IFC set', 'attribute, relation, or the name of a property set', '"common" = the standard set of the class, for example Pset_WallCommon. Sets named Reconstruction… are our own.')
    line('Past state', 'If the state shown is in the past, use sources of that time.', 'Today\'s survey only for parts that still stand unchanged; otherwise fill in Assumed aspects.')
    head('Missing values')
    line('unknown', 'There is a value, but no evidence for it.', 'Never 0, 1900, 9999 or "-" as a stand-in, and never a guess.')
    line('n/a', 'The question does not apply.', 'For example no number on the door.')
    line('omit and list', 'Leave the value out and write the number of the attribute in "Values not known".', 'For numbers and yes / no, which cannot hold a word. The IFC file carries the same list.')
    line('Change something: edit tools/requirements/data, or edit here and run from_xlsx.py. Ids never change and are never used twice.', color='555555')
    ws.page_setup.fitToWidth = ws.page_setup.fitToHeight = 1; ws.sheet_properties.pageSetUpPr.fitToPage = True
    groups = {}
    for name, columns in COLUMNS.items():
        rows = T[name]; ws = wb.create_sheet(name); paper(ws, 8); ws.sheet_properties.tabColor = '2E7D32' if name in ('Elements', 'Attributes', 'Rules') else '8A94A3'
        for c, h in enumerate(columns, 1):
            x = ws.cell(1, c, h); x.font = ft(bold=True, color='FFFFFF'); x.fill = fill(NAVY); x.border = box; x.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center' if h in CENTRE else None); ws.column_dimensions[L(c)].width = WIDTH[name][c - 1]
        ws.row_dimensions[1].height = 30
        for i, row in enumerate(rows, 2):
            derived = name == 'Attributes' and row['Group'] == 'Derived'
            for c, h in enumerate(columns, 1):
                x = ws.cell(i, c, cell(name, h, row[h])); x.font = ft(color='7A7A7A' if derived else None, bold=h == 'Id' or None); x.border = box; x.alignment = Alignment(wrap_text=True, vertical='top', horizontal='center' if h in CENTRE else None)
                x.number_format = '0.00' if h == 'Tolerance' else '0' if h == 'Level' else '@'
        last = len(rows) + 1
        if name == 'Attributes':
            folded = [i for i, r in enumerate(rows, 2) if r['Group'] == 'Derived']
            for i in folded: ws.row_dimensions[i].outlineLevel, ws.row_dimensions[i].hidden = 1, True
            if folded: ws.row_dimensions[last + 1].collapsed = True; x = ws.cell(last + 1, 4, f'{NOTE} ({len(folded)} rows, nothing to enter)'); x.font = ft(italic=True, color='555555')
        t = Table(displayName='tbl' + name, ref=f'A1:{L(len(columns))}{last}'); t.tableStyleInfo = TableStyleInfo(name=None, showRowStripes=False); ws.add_table(t)
        ws.freeze_panes = ws.cell(2, FROZEN[name] + 1); ws.print_title_rows = '1:1'
        # drop-downs; they also cover 200 empty rows below
        for c, h in enumerate(columns, 1):
            words = CHOICES.get((name, h)) or ({'Group': sorted({r['Group'] for r in rows})}.get(h) if 'Group' in columns else None)
            if h == 'IFC entity' or not words or len(','.join(words)) > 250: continue
            dv = DataValidation(type='list', formula1='"%s"' % ','.join(words), allow_blank=True); dv.error = 'Please choose from the list'; dv.showErrorMessage = True; ws.add_data_validation(dv); dv.add(f'{L(c)}2:{L(c)}{last + 200}')
        if name == 'Attributes':
            f, l = L(columns.index('Base') + 1), L(columns.index('Conservation') + 1); area = f'{f}2:{l}{last}'
            ws.conditional_formatting.add(area, CellIsRule(operator='equal', formula=['"M"'], fill=soft('BFE3C5'), font=Font(bold=True))); ws.conditional_formatting.add(area, CellIsRule(operator='equal', formula=['"E"'], fill=soft('FFF2CC')))
            p = L(columns.index('Publish') + 1); ws.conditional_formatting.add(f'{p}2:{p}{last}', FormulaRule(formula=[f'AND({p}2<>"yes",{p}2<>"")'], fill=soft('F8D7DA')))
            first = columns.index('Key') + 1; ws.column_dimensions.group(L(first), L(len(columns)), outline_level=1, hidden=False); ws.sheet_properties.outlinePr.summaryRight = False
            for c in range(first, len(columns) + 1): ws.column_dimensions[L(c)].width = WIDTH[name][c - 1]
            ws.print_title_cols = 'A:D'; ws.page_setup.scale = 62; ws.col_breaks = ColBreak(brk=[Break(id=first - 1)])
        else: ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0; ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.custom_doc_props.append(StringProperty(name='requirementsContent', value=content_hash(T))); wb.properties.title = 'Information requirements ' + version; wb.properties.creator = 'tools/requirements/build.py'
    file.parent.mkdir(parents=True, exist_ok=True); wb.save(file)


def read_book(file):
    """Content of a workbook in the form of the CSV files, and the hash the build wrote into it."""
    from openpyxl import load_workbook
    w = load_workbook(file); out = {}; mark = next((p.value for p in w.custom_doc_props.props if p.name == 'requirementsContent'), None)
    show = lambda v: '' if v is None else '%g' % v if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v).replace('_x000D_', '').replace('\r', '').strip()
    for name, head in COLUMNS.items():
        if name not in w.sheetnames: raise SystemExit(f'{file}: sheet {name} is missing')
        rows = list(w[name].iter_rows(values_only=True)); found = [show(x) for x in rows[0]]
        if [x for x in found if x] != head: raise SystemExit(f'{file}, sheet {name}: column titles were changed: {found}')
        out[name] = [dict(zip(head, map(show, r))) for r in rows[1:] if any(show(x) for x in r[:len(head)]) and not any(show(x).startswith(NOTE) for x in r)]
    return out, mark


def difference(old, new):
    """Lines 'sheet id column: old -> new'"""
    out = []
    for name, head in COLUMNS.items():
        key = (lambda r: r['Id']) if name in ID else (lambda r: r['List'] + ': ' + r['Value']) if name == 'Values' else (lambda r: r['Version'] + ' ' + r['Id'] + ' ' + r['Action'] + ' ' + r['What'][:30])
        a, b = {key(r): r for r in old[name]}, {key(r): r for r in new[name]}
        out += [f'{name} {k}: removed' for k in a if k not in b] + [f'{name} {k}: added' for k in b if k not in a]
        out += [f'{name} {k}, {c}: "{a[k][c]}" -> "{b[k][c]}"' for k in b if k in a for c in head if a[k][c] != b[k][c]]
        if [k for k in a if k in b] != [k for k in b if k in a]: out.append(f'{name}: order of the rows changed')
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0]); p.add_argument('--check', action='store_true'); p.add_argument('--force', action='store_true'); p.add_argument('--data', type=pathlib.Path, default=DATA); p.add_argument('--book', type=pathlib.Path, default=BOOK); p.add_argument('--json', type=pathlib.Path, default=JSON); a = p.parse_args()
    T = read_csv(a.data); err = self_check(T)
    if err: print('\n'.join(err)); print(f'{len(err)} errors, nothing written'); return 1
    text = dump(to_json(T)); print('Self-check passed: ' + ', '.join(f'{len(T[n])} {n.lower()}' for n in COLUMNS))
    if a.check:
        old = [str(f) for f, same in ((a.json, a.json.exists() and a.json.read_text(encoding='utf-8') == text), (a.book, a.book.exists() and content_hash(read_book(a.book)[0]) == content_hash(T))) if not same]
        for f in old: print('Not up to date: ' + f)
        return bool(old)
    if a.book.exists() and not a.force:
        try: found, mark = read_book(a.book)
        except SystemExit as x: found, mark = None, None; print(x)
        if found is None or content_hash(found) != mark and content_hash(found) != content_hash(T):
            print(f'{a.book} holds edits that are not in the CSV files. Run from_xlsx.py first, or --force to drop them.')
            if found: print('\n'.join(difference(T, found)[:40]))
            return 1
    a.json.write_text(text, encoding='utf-8', newline='\n'); write_book(T, a.book); print(f'Written: {a.json}\nWritten: {a.book}'); return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); sys.exit(main())
