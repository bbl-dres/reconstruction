"""Ids of families and types from a list, work/build/type_ids.csv, so that a new name never changes an id (attribute A35).

The export makes its ids new in every run; settle() then gives each family and type the id it had before. A type is found again by its elements, whose ids never
change, and by its names and its body. So an id stays when a family or type gets another name: the new name is written beside the same id. A type that is really new
gets the next free number. Rows of types that are gone stay in the list, so that no id is ever used for a second thing. The list is private, like all of work/.

Columns: family id; type id; category; family; type; body (size and triangles, what tells types of the same name apart); elements (up to three); last release."""
import csv
import io
import re
from collections import Counter, OrderedDict, defaultdict

COLUMNS = ('family id', 'type id', 'category', 'family', 'type', 'body', 'elements', 'last release')
SAMPLES = 3


def read(path):
    if not path.exists(): return []
    R = list(csv.DictReader(io.StringIO(path.read_text(encoding='utf-8-sig')), delimiter=';')); lost = [c for c in COLUMNS if R and c not in R[0]]; assert not lost, '%s: columns missing: %s' % (path, lost)
    twice = [k for k, n in Counter(r['type id'] for r in R).items() if n > 1]; assert not twice, '%s: type ids that stand twice: %s' % (path, twice[:5])
    return R


def write(path, rows):
    f = io.StringIO(); w = csv.DictWriter(f, COLUMNS, delimiter=';', lineterminator='\n', extrasaction='ignore'); w.writeheader(); w.writerows(sorted(rows, key=lambda r: [int(k) if k.isdigit() else k for k in re.split(r'(\d+)', r['type id'])]))
    path.write_text(f.getvalue(), encoding='utf-8-sig', newline='')


def write_replaced(path, pairs, release):
    """Old and new ids go only into this private list, never into a release or its list of removed ids."""
    if not pairs: return
    old = path.read_text(encoding='utf-8-sig').splitlines()[1:] if path.exists() else []; new = ['%s;%s;%s' % (a, b, release) for a, b in pairs]
    path.write_text('\n'.join(['old id;new id;release', *old, *[n for n in new if n not in old]]) + '\n', encoding='utf-8-sig', newline='')


def from_release(reg):
    """Rows from the bim.json of an earlier release; its bodies are not known."""
    fam = {f['id']: f for f in reg.get('families', [])}; E = defaultdict(list); [E[e.get('typeId')].append(e['id']) for e in reg.get('elements', [])]
    return [{'family id': t['familyId'], 'type id': t['id'], 'category': fam[t['familyId']]['category'], 'family': fam[t['familyId']]['name'], 'type': t['name'], 'body': '', 'elements': ' '.join(E[t['id']][:SAMPLES]), 'last release': reg.get('modelId', '')} for t in reg.get('types', []) if t.get('familyId') in fam]


def settle(families, types, elements, bodies, rows, release='', taken=(), retired=()):
    """families {id: record}, types {id: record}, elements {type id: [element ids]}, bodies {type id: text}, as the export made them; rows of the list.
    Returns ({old family id: id}, {old type id: id}, new rows, what changed). taken: ids of earlier releases that must not be given to anything new.
    retired: patterns of ids that must not live on, because the id itself says too much; they get a new one from the name of today (what changed: "replaced", private)."""
    name = lambda t: (families[types[t]['familyId']]['category'], families[types[t]['familyId']]['name'], types[t]['name']); row = lambda r: (r['category'], r['family'], r['type'])
    own = {e: t for t, L in elements.items() for e in L}; there = {name(t) for t in types}; free = dict(enumerate(rows)); found = {}; pairs = defaultdict(Counter)
    for i, r in free.items():
        for e in r['elements'].split():
            if e in own: pairs[i][own[e]] += 1

    def take(i, t): found[t] = i; del free[i]

    def by_elements(ok):
        for n, i, t in sorted(((n, i, t) for i in free for t, n in pairs[i].items() if t not in found and ok(rows[i], t)), key=lambda q: (-q[0], q[1])):
            if i in free and t not in found: take(i, t)

    whole = {i: len(r['elements'].split()) for i, r in free.items()}

    by_elements(lambda r, t: row(r) == name(t) and r['body'] in ('', bodies.get(t)))
    by_elements(lambda r, t: row(r) == name(t))
    index = defaultdict(list); [index[row(rows[i]), rows[i]['body']].append(i) for i in free if rows[i]['body']]
    for t in types:                                                         # the elements have other ids, name and body are the same
        L = index[name(t), bodies.get(t)]
        if t not in found and L: take(L.pop(0), t)
    left = defaultdict(lambda: ([], [])); [left[name(t)][0].append(t) for t in types if t not in found]; [left[row(rows[i])][1].append(i) for i in free]
    for T, I in left.values():
        if len(T) == len(I) == 1: take(I[0], T[0])                          # the only one of its name, before and now
    by_elements(lambda r, t: r['category'] == name(t)[0] and r['body'] == bodies.get(t))      # the same body and elements under another name: renamed
    by_elements(lambda r, t: row(r) not in there and (r['category'] == name(t)[0] or row(r)[1:] == name(t)[1:]))      # the old name is gone: renamed with a new body, or put into another category

    for i, t in [(i, t) for i in sorted(free) for t, n in pairs[i].items() if n == whole[i]]:      # nothing else fits, and every element that the row names is in this type: new name and new category at once, or one of several types of the same name
        if i in free and t not in found: take(i, t)

    vote = Counter(); named = {}; fams = {t: types[t]['familyId'] for t in types}
    for t, i in found.items(): vote[fams[t], rows[i]['family id']] += 1
    for r in rows: named.setdefault((r['category'], r['family']), r['family id'])
    for f, q in families.items():
        if (k := named.get((q['category'], q['name']))): vote[f, k] += 10 ** 6      # a family that keeps its name keeps its id, whatever moves in or out
    F, gone = {}, set()
    for (f, k), _ in sorted(vote.items(), key=lambda q: -q[1]):
        if f not in F and k not in gone: F[f] = k; gone.add(k)
    used = {r['family id'] for r in rows} | {r['type id'] for r in rows} | set(taken)
    for f in families:
        if f not in F: k = next(k for n in range(1, 10 ** 6) if (k := f if n == 1 else '%s-%d' % (f, n)) not in used); F[f] = k; used.add(k)
    T, top = {t: rows[i]['type id'] for t, i in found.items()}, Counter()
    for k in used:
        if (m := re.fullmatch(r'(type:.*):(\d+)', k)): top[m[1]] = max(top[m[1]], int(m[2]))
    for t in types:
        if t not in T: b = 'type:' + F[fams[t]].removeprefix('family:'); top[b] += 1; T[t] = '%s:%d' % (b, top[b])

    bad = lambda k: any(re.search(p, k) for p in retired); replaced = []
    for f in [f for f in F if bad(F[f])]:
        if bad(f): raise SystemExit('the name "%s" gives the id %s again, which web_config.json retires ("retiredIds"): rename the family first' % (families[f]['name'], f))
        k = next(k for n in range(1, 10 ** 6) if (k := f if n == 1 else '%s-%d' % (f, n)) not in used); used.add(k); replaced.append((F[f], k)); F[f] = k
    for t in [t for t in T if bad(T[t])]: b = 'type:' + F[fams[t]].removeprefix('family:'); top[b] += 1; k = '%s:%d' % (b, top[b]); replaced.append((T[t], k)); T[t] = k

    notes = OrderedDict((('new', []), ('renamed', []), ('not used any more', []), ('replaced', replaced))); out = [rows[i] for i in free]
    for t, k in T.items():
        c, f, y = name(t); old = rows[found[t]] if t in found else None; out.append({'family id': F[fams[t]], 'type id': k, 'category': c, 'family': f, 'type': y, 'body': bodies.get(t, ''), 'elements': ' '.join(elements.get(t, [])[:SAMPLES]), 'last release': release})
        if old is None: notes['new'].append('%s: %s, %s' % (k, f, y))
        elif row(old) != (c, f, y): notes['renamed'].append('%s: %s -> %s' % (k, ', '.join(row(old)[1:]), ', '.join((f, y))))
    notes['not used any more'] = ['%s: %s, %s' % (rows[i]['type id'], *row(rows[i])[1:]) for i in free]
    assert len(set(T.values())) == len(T) and len(set(F.values())) == len(F), 'an id was given twice'
    return F, T, out, notes
