"""Ids of elements from a list, work/build/element_ids.csv, so that a published id stays whatever happens to its room or its name (attribute A29).

The export makes the id of an element from its native id: small letters, "-" for "_"; the parts of a closed room get <storey>-fitting-<hash>. That rule looks at the room. When a
room is opened, closed or gets a public source, or when a word is added to "closedIds", the rule would give another id. So every id that was once published stands in this list, and
the list wins. Only two things give a published id up: a pattern in "retiredIds" of web_config.json, and a word of "closedIds" in the plain id of a part of a closed room. The old
and the new id then stand in work/build/private_ids.csv and nowhere else.

A building without a list gets it from its last release (the stage, else public/): the native ids are matched with the published ones by the rules that older exports used.
Columns: native id; id; last release. The list is private, like all of work/."""
import csv
import hashlib
import io
import re

COLUMNS = ('native id', 'id', 'last release')


def short(text, n): return hashlib.sha1(text.encode()).hexdigest()[:n]


def plain(native, words=()):
    """The usual id: small letters, "-" for "_", then the replacements of the building ("idWords")."""
    k = native.lower().replace('_', '-')
    for a, b in words: k = re.sub(a, b, k)
    return k


def neutral(prefix, storey, native):
    """Id of a part of a closed room: it says nothing about its use."""
    return '%s%s-fitting-%s' % (prefix, storey, short(native, 10))


def read(path):
    """{native id: published id}"""
    if not path.exists(): return {}
    R = list(csv.DictReader(io.StringIO(path.read_text(encoding='utf-8-sig')), delimiter=';')); lost = [c for c in COLUMNS if R and c not in R[0]]; assert not lost, '%s: columns missing: %s' % (path, lost)
    out = {r['native id']: r['id'] for r in R}; assert len(out) == len(R) == len(set(out.values())), '%s: an id stands twice' % path
    return out


def write(path, ids, releases):
    """ids {native id: id}; releases {native id: release that showed it last}. Rows of elements that are gone stay, so that no id is given to a second thing."""
    f = io.StringIO(); w = csv.writer(f, delimiter=';', lineterminator='\n'); w.writerow(COLUMNS); w.writerows([n, ids[n], releases.get(n, '')] for n in sorted(ids)); path.write_text(f.getvalue(), encoding='utf-8-sig', newline='')


def releases(path):
    """{native id: last release}"""
    return {r['native id']: r['last release'] for r in csv.DictReader(io.StringIO(path.read_text(encoding='utf-8-sig')), delimiter=';')} if path.exists() else {}


def from_release(published, natives, prefix, storeys, words=()):
    """({native id: published id}, published ids that no native id explains). Every way in which an export has made ids: as it is, small letters, with a hash behind it where two differ only in capitals, neutral."""
    P, out = set(published), {}; sure = lambda n: [k for k in (n, plain(n), plain(n, words)) if k in P]
    ways = [lambda n: [k for s in storeys if (k := neutral(prefix, s, n)) in P], lambda n: [k for b in (n.lower().replace('_', '-'), plain(n, words)) if (k := '%s-%s' % (b, short(n, 6))) in P], sure]
    for way in ways:                                                        # the ways with a hash first: they fit one native id only
        for n in natives:
            if n in out: continue
            free = [k for k in way(n) if k in P]
            if free: out[n] = free[0]; P.discard(free[0])
    return out, sorted(P)
