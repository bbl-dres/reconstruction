"""New names for families and types from ONE list, work/build/names.csv, while the kit writes a package. The package scripts keep their old names.

Columns: old family; old type; new family; new type; element code. Names with or without the two letters of the building.
  old type empty        the row counts for every type of the family that has no row of its own; its type names stay ("Standard" becomes "One size")
  old family = wall, floor, ceiling, roof, stair, railing, toposolid ...   a type of a native tool; it is then called "<new family>, <new type>", and the export takes that apart again
  element code          is written to every element of the type (XX_ElementCode) and decides its kind in all scripts
Two old names that become one new name are listed and the build stops: things are never merged by chance. py names.py <names.csv> tests the list alone."""
import csv
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import words  # noqa: E402

COLUMNS = ('old family', 'old type', 'new family', 'new type', 'element code')
TOOLS = ('wall', 'floor', 'ceiling', 'roof', 'stair', 'ramp', 'railing', 'toposolid', 'column', 'beam')      # native tools whose types have no family
PLACED = ('component', 'door', 'window')
LINE = re.compile(r'(?:@(\w+) = )?(\w+) (\{.*)', re.S)


class Names:
    def __init__(self, path=None, rows=None):
        if rows is None:
            t = Path(path).read_text(encoding='utf-8-sig') if path and Path(path).exists() else ''; rows = list(csv.DictReader(io.StringIO(t), delimiter=';'))
            assert not rows or not (lost := [c for c in COLUMNS if c not in rows[0]]), '%s: columns missing: %s' % (path, lost)
        self.rows = [{k: (r.get(k) or '').strip() for k in COLUMNS} for r in rows]; self.map = {}; self.bad = []; new, fams = defaultdict(set), defaultdict(set)
        for r in self.rows:
            tool = r['old family'].lower() in TOOLS; f = r['old family'].lower() if tool else words.bare(r['old family']); key = (f, words.bare(r['old type']) if tool else r['old type']); to = (words.bare(r['new family']), r['new type'].replace(' × ', ' x '), r['element code'])
            if not f or not to[0]: self.bad.append('a row without an old or a new family: %s' % '; '.join(r.values())); continue
            if tool and not key[1]: self.bad.append('%s: name the native type' % f); continue
            if self.map.get(key, to) != to: self.bad.append('%s has two new names: %s and %s' % (', '.join(k for k in key if k), self.map[key][:2], to[:2]))
            self.map[key] = to; new[f if tool else '', to[0], to[1] or key[1]].add(key)
            if not tool: fams[to[0]].add(f)
            if (why := words.wrong_family(to[0], to[2] or None) or words.wrong_type(to[1])): self.bad.append('%s, %s: %s' % (to[0], to[1], why))
        self.bad += ['two types become one, "%s, %s": %s' % (n[1], n[2], ' | '.join(sorted(', '.join(k) for k in v))) for n, v in new.items() if len(v) > 1]
        self.bad += ['two families become one, "%s": %s' % (n, ' | '.join(sorted(v))) for n, v in fams.items() if len(v) > 1]; self.family_map = {f: n for n, v in fams.items() for f in v}

    def one(self, family, type_):
        """(new family, new type, code) of a placed family, without the letters of the building; None if the list does not name it."""
        f = words.bare(family); r = self.map.get((f, type_)) or self.map.get((f, ''))
        if r: return r[0], r[1] or (words.ONE if type_ == 'Standard' else type_), r[2]
        return (self.family_map[f], words.ONE if type_ == 'Standard' else type_, '') if f in self.family_map else None      # another type of a family that gets a new name

    def tool(self, category, type_):
        r = self.map.get((category, words.bare(type_))); return r and (', '.join(k for k in r[:2] if k), r[2])

    def apply(self, lines, letters='XX', check=False):
        """The lines of a package with the new names. check: refuse every name of a family or native type that breaks the rules, also those the list does not name."""
        bad, out, code, origin = list(self.bad), [], {}, defaultdict(set)
        head = lambda old: old[:3] if re.match(r'[A-Z]{2}[_ ]', old) else ''
        for line in lines:
            m = LINE.fullmatch(line.strip()); c = m and m[2]
            if not m or c not in ('family', 'type', 'modify', *PLACED, *TOOLS): out.append(line); continue
            q = json.loads(m[3]); was = json.dumps(q, ensure_ascii=False)
            if c == 'family':
                old = q['name']; f = words.bare(old); T = {}
                if f in self.family_map: q['name'] = head(old) + self.family_map[f]
                for t, v in (q.get('types') or {}).items():
                    n = self.one(old, t); n = n[1] if n else t
                    if n in T: bad.append('%s: two types become "%s"' % (q['name'], n))
                    T[n] = v
                if q.get('types'): q['types'] = T
                origin[q['name']].add(old)
                if check and (why := words.wrong_family(q['name']) or next((w for t in T if (w := words.wrong_type(t))), None)): bad.append('%s: %s' % (q['name'], why))
            elif c in PLACED and q.get('family'):
                n = self.one(q['family'], q.get('type') or 'Standard')
                if n: q['family'] = head(q['family']) + n[0]; q.update({'type': n[1]} if 'type' in q else {}); code[m[1]] = n[2]
            elif c == 'type' and check and not self.tool(q.get('category'), q['name']):
                n = words.native(q['name']); why = 'does not begin with an element word' if q['category'] in TOOLS and not n else n and (words.wrong_family(n[0]) or words.wrong_type(n[1]))
                if why: bad.append('type of the tool %s, %s: %s' % (q['category'], q['name'], why))
            elif c == 'type' and (n := self.tool(q.get('category'), q['name'])): origin[q['category'], head(q['name']) + n[0]].add(q['name']); q['name'] = head(q['name']) + n[0]
            elif c in TOOLS and q.get('type') and (n := self.tool(c, q['type'])): q['type'] = head(q['type']) + n[0]; code[m[1]] = n[1]
            elif c == 'modify' and 'params' in q:
                r = re.match(r'@(\w+)', str(q.get('id') or q.get('ids') or '')); k = r and code.get(r[1])
                if k: q['params'] = {**q['params'], letters + '_ElementCode': k}
            out.append(line if json.dumps(q, ensure_ascii=False) == was else '%s%s %s' % ('@%s = ' % m[1] if m[1] else '', c, json.dumps(q, ensure_ascii=False)))
        bad += ['two names become one, "%s": %s' % (n if isinstance(n, str) else ', '.join(n), ' | '.join(sorted(v))) for n, v in origin.items() if len(v) > 1]
        if bad: sys.exit('names (%d to correct in work/build/names.csv or in the package):\n  %s' % (len(set(bad)), '\n  '.join(dict.fromkeys(bad))))
        return out

    def unused(self, texts):
        """Rows whose new name stands in none of the finished package scripts: nothing in the model had the old name."""
        F, T = set(), set()
        for t in texts:
            for line in t.splitlines():
                m = LINE.fullmatch(line)
                if m and m[2] == 'family': q = json.loads(m[3]); f = words.bare(q['name']); F.add(f); T |= {(f, k) for k in q.get('types') or {'Standard': {}}}
                elif m and m[2] == 'type': q = json.loads(m[3]); T.add((q['category'], words.bare(q['name'])))
        return ['%s, %s' % k for k, n in self.map.items() if ((k[0], ', '.join(v for v in n[:2] if v)) not in T if k[0] in TOOLS else (n[0], n[1] or k[1]) not in T if k[1] or n[1] else n[0] not in F)]


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); n = Names(sys.argv[1]); print('\n'.join(n.bad) or 'PASS', '\n%d rows, %d to correct' % (len(n.rows), len(n.bad))); sys.exit(bool(n.bad))
