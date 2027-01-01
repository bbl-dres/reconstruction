"""Names of families and types: the element words of the sheet "Codes" (docs/information-requirements.xlsx), read from tools/requirements/requirements.json.
Used by the starter kit (bimcraft_ws/) and by the export (web_bimcraft/), so that a name, a category and an element code say the same everywhere."""
import json
import re
from pathlib import Path

CODES = json.loads((Path(__file__).resolve().parents[1] / 'requirements/requirements.json').read_text(encoding='utf-8'))['codes']
OPENING = 'Opening'                                                         # a family that only cuts a hole; it has no element code of its own in a release
OF_WORD = {}
for _k, _c in CODES.items():
    for _w in _c['elementWord']: OF_WORD.setdefault(_w.lower(), []).append(_k)
EMPTY = r'\b(standard|component|default|(?:type|variant) ?\d+)\b'           # say nothing
PLACE = r'\b(north|south|east|west|north-?east|north-?west|south-?east|south-?west)(ern)?\b'
SIGNS = r'[:/|;_"]'
ONE = 'One size'                                                            # type of a family in which nothing differs


def bare(name):
    """Name without the two letters of the building."""
    return re.sub(r'^[A-Z]{2}[_ ]', '', name or '')


def word(name):
    """Element word a name begins with, in small letters: exactly the text before the first comma, if the table has it; else None."""
    w = bare(name).split(',')[0].strip().lower(); return w if w in OF_WORD or w == OPENING.lower() else None


def codes(name='', code=None):
    """Element codes that fit: the given code, else those of the element word."""
    return [code] if code in CODES else OF_WORD.get(word(name), [])


def one(field, name='', code=None):
    """Value of a field ("ifcClass", "category") for a code or a name, if all codes that fit agree on one; else None."""
    V = {json.dumps(CODES[c][field]) for c in codes(name, code)}; v = json.loads(V.pop()) if len(V) == 1 else None
    return (v[0] if len(v) == 1 else None) if isinstance(v, list) else v


def native(name):
    """(family, type) of a type of a native tool, "Exterior wall, 400 thick, sandstone": the type begins at the first number or capital after a comma. None for a name of another kind."""
    n = bare(name); m = re.match(r'(.+?), (?=[A-Z\d])(.+)', n); f, t = m.groups() if m else (n, ONE); return (f, t) if word(f) else None


def wrong_family(name, code=None):
    """Why a family name is refused (attribute A36), or None."""
    n = bare(name); w = word(n)
    if re.search(EMPTY, n, re.I): return 'says nothing (Standard, Component, Default, Type 1 ...)'
    if w is None: return 'does not begin with an element word of the sheet Codes, followed by a comma or nothing'
    if re.search(r'\d', n): return 'holds a number: sizes belong in the name of the type'
    if re.search(SIGNS, n): return 'holds one of the signs : / | ; _ "'
    if re.search(PLACE, n, re.I): return 'names a place'
    if not n[0].isupper(): return 'does not begin with a capital'
    if code and w != OPENING.lower() and code not in OF_WORD[w]: return 'does not fit the element code %s (%s)' % (code, ', '.join(CODES[code]['elementWord']) if code in CODES else 'not in the sheet Codes')


def wrong_type(name):
    """Why a type name is refused (attribute A37), or None."""
    if re.search(EMPTY, name, re.I): return 'says nothing; without a difference it is "%s"' % ONE
    if re.search(SIGNS, name): return 'holds one of the signs : / | ; _ "'
