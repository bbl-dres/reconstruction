"""Shared reader of the information requirements. Every script that needs them loads requirements.json through this file.

    from requirements_data import load
    req = load()                      attributes, codes, values, elements, rules
    req.by_code['E15.1']              everything about one element code, already resolved
    req.need(row, ['Operations'])     strictest letter of Base and the given uses
    req.items(bim, row)               the objects of a bim.json a row applies to
    req.problem(row, value)           None, or (kind, text); kind is "type", "list" or "ref"

Needs only the Python standard library. requirements.json is written by build.py; never edit it by hand.
"""
import json, pathlib, re

HERE = pathlib.Path(__file__).resolve().parent
USES = ['Base', 'Cost', 'Life cycle', 'Operations', 'Conservation']
RANK = {'': 0, 'E': 1, 'M': 2}
WORDS = {'project', 'site', 'point', 'building', 'storey', 'room', 'opening', 'type', 'family', 'element', 'file', 'all'}
YEAR = r'\d{4}'
PERIOD = re.compile(rf'^({YEAR}(-\d\d(-\d\d)?)?|{YEAR}[–-]{YEAR}|ca\. {YEAR}([–-]{YEAR})?|(before|after) {YEAR})$')
DATE = re.compile(r'^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$')


# ---------------------------------------------------------------- the two small languages of the sheet Attributes
def parse_applies(text):
    """'type E02 E03 if buildUp' -> dict(word='type', codes=[...], without=[...], when=[(key, op, value)])"""
    head, _, cond = text.partition(' if '); head, _, no = head.partition(' not '); t = head.split()
    word = t[0] if t and t[0] in WORDS else 'element'; codes = [x for x in t if x not in WORDS]
    when = [list(re.match(r'([\w.]+)(!=|=)?(.*)$', c).groups()) for c in cond.split()]
    return dict(word=word, codes=codes, without=no.split(), when=[[k, op or 'filled', v] for k, op, v in when])


def parse_allowed(text):
    num = r'-?\d+(?:\.\d+)?'
    if not text: return dict(kind='any')
    if text == 'may be empty': return dict(kind='any', empty=True)
    for kind in ('from', 'list', 'codes', 'pattern'):
        if text.startswith(kind + ' '): return dict(kind=kind, of=text[len(kind) + 1:])
    if text.startswith('ref '): a, *more = [x.strip() for x in text[4:].split(',')]; return dict(kind='ref', of=a, also=more)
    if text.startswith('fields '): return dict(kind='fields', of=[x.strip() for x in text[7:].split(',')])
    m = re.fullmatch(r'(\d)(?: to (\d))? numbers', text)
    if m: return dict(kind='count', least=int(m[1]), most=int(m[2] or m[1]))
    m = re.fullmatch(rf'(>=|>)? ?({num})(?: to ({num}))?', text)
    if m and (m[1] or m[3]): return dict(kind='range', least=float(m[2]), open=m[1] == '>', most=float(m[3]) if m[3] else None)
    raise ValueError('Allowed not understood: ' + text)


def implied(text): return dict(x.split('=', 1) for x in text.split('; ')) if text else {}


# ---------------------------------------------------------------- values
def path(obj, key):
    for k in key.split('.'): obj = obj.get(k) if isinstance(obj, dict) else None
    return obj


def filled(v): return v is not None and v != '' and v != [] and v != {}


def number(v): return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float('inf')


def several(v):
    """A list, or a text with commas. Lists inside pattern texts keep their form."""
    return [str(x).strip() for x in v] if isinstance(v, (list, tuple)) else [x.strip() for x in str(v).split(',')]


def years(v):
    """Earliest and latest year of a period, None where open. Returns None when the text is no period."""
    v = str(v).strip()
    if not PERIOD.match(v): return None
    y = [int(x) for x in re.findall(r'(?<!\d)\d{4}(?!\d)', v)]
    if v.startswith('before'): return None, y[0]
    if v.startswith('after'): return y[0], None
    return (y[0] - 10, y[-1] + 10) if v.startswith('ca.') else (y[0], y[-1])


class Requirements:
    def __init__(self, data):
        self.data = data; self.version = data['version']; self.attributes = data['attributes']; self.row = {a['id']: a for a in self.attributes}
        self.elements, self.codes, self.values, self.rules, self.by_code = (data[k] for k in ('elements', 'codes', 'values', 'rules', 'byCode'))

    def uses(self, names):
        """Accepts names of the list Use, column names and lower case; Base is always part of it."""
        known = {}
        for name, v in self.values['Use'].items(): c = implied(v['implies'])['column']; known[name.lower()] = known[c.lower()] = known[c.lower().replace(' ', '')] = c
        out = ['Base']
        for n in names or ():
            c = known.get(str(n).strip().lower())
            if c is None: raise ValueError('Unknown use: %s. Known: %s' % (n, ', '.join(self.values['Use'])))
            if c not in out: out.append(c)
        return out

    def need(self, row, uses=('Base',)): return max((row['need'][u] for u in ('Base', *uses)), key=RANK.get)

    @staticmethod
    def covers(codes, code): return any(code == c or str(code).startswith(c + '.') for c in codes)

    def applies(self, row, obj, bim, codes_of_type=None):
        a = row['applies']
        code = path(obj, 'properties.elementCode') if a['word'] == 'element' else None
        mine = [code] if a['word'] == 'element' else (codes_of_type or {}).get(obj.get('id'), ()) if a['word'] == 'type' else ()
        if a['word'] == 'element' and obj.get('category') == 'reference-point': return False      # a marker is no building part
        if a['codes'] and not any(self.covers(a['codes'], c) for c in mine): return False
        if a['without'] and any(self.covers(a['without'], c) for c in mine): return False
        for key, op, v in a['when']:
            x = path(bim, key) if key.startswith('project.') else obj.get(key) if key in obj else path(obj, 'properties.' + key)
            if op == 'filled' and (not filled(x) or x == 'unknown') or op == '=' and str(x) != v or op == '!=' and str(x) == v: return False
        return True

    ROOT = dict(building='buildings', storey='storeys', room='rooms', opening='openings', type='types', family='families', element='elements', point='referencePoints')

    def split_key(self, row):
        """'rooms[].polygon' -> ('rooms', 'polygon'); keys of the project have no root"""
        m = re.match(r'(\w+)\[\]\.(.+)', row['key']); return m.groups() if m else (None, row['key'])

    def type_codes(self, bim):
        out = {}
        for e in pool(bim, 'elements'): out.setdefault(e.get('typeId'), set()).add(path(e, 'properties.elementCode'))
        return out

    def items(self, bim, row, type_codes=None):
        """(label, object) for everything the row applies to. The object of a project row is the file itself."""
        root, _ = self.split_key(row)
        if root is None: return [('project', bim)] if self.applies(row, bim, bim) else []
        if row['applies']['word'] == 'type' and type_codes is None: type_codes = self.type_codes(bim)
        return [(str(o.get('id')), o) for o in pool(bim, root) if self.applies(row, o, bim, type_codes)]

    def value(self, row, obj):
        """Value of a row in one object. A key ending in * collects the values per map direction."""
        _, key = self.split_key(row)
        if key.endswith('*'):
            base, _, stem = key.rpartition('.'); got = path(obj, base) or {}
            return {d: got[stem[:-1] + d] for d in self.values['Map direction'] if got.get(stem[:-1] + d) is not None} or None
        return path(obj, key)

    def listed_unknown(self, row, obj):
        """Is the attribute openly listed as not known in this object?"""
        v = path(obj, 'properties.unknownValues') if row['applies']['word'] == 'element' else obj.get('unknownValues')
        return filled(v) and row['id'] in [x.split(' ')[0] for x in several(v)]

    def state(self, row, obj):
        """'value', 'unknown' (allowed and openly said), 'missing' or 'refused' (unknown is not allowed here)"""
        v = self.value(row, obj); u = row['ifUnknown']; listed = self.listed_unknown(row, obj)
        if v in ('unknown', 'n/a') and row['allowed'].get('kind') == 'list' and v in self.values[row['allowed']['of']]: return 'unknown'
        if v in ('unknown', 'n/a'):
            if u in ('unknown', 'omit and list') or u == 'n/a': return 'unknown'
            if self.problem(row, v) is None and row['allowed']['kind'] != 'any': return 'value'       # the format itself allows n/a
            return 'refused'
        if filled(v) or v == [] and row['allowed'].get('empty'): return 'value'
        return 'unknown' if listed and u in ('omit and list', 'unknown') else 'missing'

    def problem(self, row, v, refs=None):
        """Checks type, unit, range, list, format and reference of one value that is there."""
        t, a = row['type'], row['allowed']; k = a['kind']
        if k == 'from': return None
        def one(ok, kind, text): return None if ok else (kind, text)
        if t == 'Quantity':
            many = v.values() if row['key'].endswith('*') and isinstance(v, dict) else [v]
            for q in many:
                x = q.get('value') if isinstance(q, dict) else None
                if not number(x): return 'type', 'no number in "value"'
                if q.get('unit') != UNITS[row['unit']]: return 'type', f"unit {q.get('unit')}, not {UNITS[row['unit']]}"
                if not in_range(a, x): return 'type', f'{x} is not {row["allowedText"]}'
            return None
        if t in ('Number', 'Integer'):
            if not number(v): return 'type', f'{v!r} is not a number'
            if t == 'Integer' and v != int(v): return 'type', f'{v} is not a whole number'
            return one(k != 'range' or in_range(a, v), 'type', f'{v} is not {row["allowedText"]}')
        if t == 'Numbers':
            if not isinstance(v, (list, tuple)) or not all(map(number, v)): return 'type', f'{v!r} is not a list of numbers'
            return one(a['least'] <= len(v) <= a['most'], 'type', f'{len(v)} numbers, not {row["allowedText"]}')
        if t == 'Points':
            ok = isinstance(v, (list, tuple)) and len(v) >= 3 and all(isinstance(p, (list, tuple)) and len(p) == 2 and all(map(number, p)) for p in v)
            return one(ok, 'type', 'not a list of at least three points x, y')
        if t == 'Records':
            if not isinstance(v, (list, tuple)) or not all(isinstance(r, dict) for r in v): return 'type', 'not a list of entries'
            for r in v:
                if set(r) - set(a['of']): return 'list', 'unknown fields: ' + ', '.join(sorted(set(r) - set(a['of'])))
                if not filled(r.get(a['of'][0])): return 'type', f'entry without "{a["of"][0]}"'
            return None
        if t == 'Yes / no': return one(isinstance(v, bool), 'type', f'{v!r} is not true or false')
        if t == 'Date': return one(isinstance(v, str) and DATE.match(v), 'type', f'{v!r} is not YYYY-MM-DD')
        if t == 'Period':
            y = years(v) if isinstance(v, str) else None
            return one(y and (None in y or y[0] <= y[1]), 'type', f'{v!r} is not a period such as 1903, 1903–1905, ca. 1900')
        if t == 'Several':
            if not isinstance(v, (str, list, tuple)): return 'type', f'{v!r} is not a list'
            parts = several(v)
        else:
            if not isinstance(v, str): return 'type', f'{v!r} is not a text'
            parts = [v]
        for x in parts:
            if k == 'list' and x not in self.values[a['of']]: return 'list', f'{x!r} is not in the list {a["of"]}'
            if k == 'pattern' and not re.match(a['of'], x): return 'list', f'{x!r} does not have the right format'
            if k == 'codes' and x not in self.code_values(a['of']): return 'list', f'{x!r} is not in the sheet Codes, {a["of"]}'
            if k == 'ref' and a['of'] == 'attributes' and x.split(' ')[0] not in self.row: return 'ref', f'{x!r} is not an attribute number'
            if k == 'ref' and refs is not None and a['of'] in refs and x not in refs[a['of']] and x not in a['also']: return 'ref', f'{x!r} is not in {a["of"]}'
        return None

    def code_values(self, column):
        if not hasattr(self, '_codes'): self._codes = {}
        if column not in self._codes:
            key = {'Id': None, 'Category': 'category', 'IFC class': 'ifcClass', 'Predefined type': 'predefinedType', 'Object type': 'objectType'}[column]
            vals = set(self.codes) if key is None else {x for c in self.codes.values() for x in (c[key] if isinstance(c[key], list) else [c[key]])}
            if key == 'objectType' and any(c['objectTypeByKind'] for c in self.codes.values()): vals = Anything(vals)
            self._codes[column] = vals
        return self._codes[column]


class Anything(set):
    """Object types "by kind": every word in capitals is allowed; R06 compares it with the code of the element."""
    def __contains__(self, x): return set.__contains__(self, x) or bool(re.fullmatch(r'[A-Z][A-Z0-9_]*', str(x)))


UNITS = {'m': 'm', 'm²': 'm2', 'm³': 'm3', 'kg': 'kg', 'count': 'count', 'ratio': 'ratio'}


def in_range(a, x):
    if a['kind'] != 'range': return True
    return (x > a['least'] if a['open'] else x >= a['least']) and (a['most'] is None or x <= a['most'])


def pool(bim, root):
    v = bim.get(root); v = list(v.values()) if isinstance(v, dict) else v
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def load(file=None): return Requirements(json.loads(pathlib.Path(file or HERE / 'requirements.json').read_text(encoding='utf-8')))
