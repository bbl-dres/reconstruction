"""What the release shows of a room (attributes A164 Contents shown, A165 Public source of the room; modelling guide, Storeys and rooms).

A room open to visitors is shown as in the source. A room that is not open is a real room with floor and door, but blank and called "Not public", unless a source that anyone can
see names it. The values stand in the building: work/build/rooms_en.csv (columns: room id; ...; contents; public source) or "rooms" in web_config.json {room id: {"contents": ..,
"publicSource": ..}}; the second wins. No value: open = as in the source, not open = blank."""
import csv
import hashlib
import io
import json
import re

FULL, BLANK, ESTIMATED = CONTENTS = ('as in the source', 'blank', 'estimated')
SOURCE = re.compile(r'[A-Z]{2,4}-S\d{3}(, ?[A-Z]{2,4}-S\d{3})*')
HANGS = r'lamp|light|lantern|chandelier|sconce|pendant|ceiling|\bfan\b|projector|track|curtain|baldachin|canopy'      # furniture that may sit in or above the ceiling line of its room
RAILS = r'balust|railing|handrail|newel'      # a rail that begins above the ceiling belongs to the stair or landing over the room
VOID = ('id', 'storeyId', 'buildingId', 'number', 'name', 'originalName', 'kind', 'public', 'contents', 'publicSource', 'polygon', 'holes')      # what a void says: where the floor is open, nothing else
NAMES = {'contents': 'contents', 'contents shown': 'contents', 'public source': 'publicSource'}


def reaches(bottom, ceiling):
    """Whether a thing with this lower edge can stand in a room with this ceiling; above it, it stands on a landing or in the next storey."""
    return bottom <= ceiling - .1


def read(path, config=None):
    """{room id: {contents, publicSource}}"""
    out = {}
    if path.exists():
        for r in csv.DictReader(io.StringIO(path.read_text(encoding='utf-8-sig')), delimiter=';'):
            r = {(k or '').strip().lower(): (v or '').strip() for k, v in r.items() if isinstance(v, str)}; out[r.get('room id', '')] = {NAMES[k]: v for k, v in r.items() if k in NAMES and v and v != 'n/a'}
    for k, v in (config or {}).items():
        if not k.startswith('_'): out.setdefault(k, {}).update(v)
    return {k: v for k, v in out.items() if v}


def public_numbers(manifest):
    """Numbers of the sources that anyone can see: every record of the number says availability.status = public."""
    said = {}
    for x in (json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}).get('assets') or ():
        for i in x.get('aliases') or (): said.setdefault(i, set()).add((x.get('availability') or {}).get('status'))
    return {k for k, v in said.items() if v == {'public'}}


def decide(public, given, open_sources):
    """(contents, public source or None, what is wrong or None) of one room."""
    contents, source = given.get('contents') or (FULL if public else BLANK), given.get('publicSource')
    if contents not in CONTENTS: return BLANK, None, 'contents "%s" is not in the list: %s' % (contents, ', '.join(CONTENTS))
    if source and not SOURCE.fullmatch(source): return BLANK, None, 'public source "%s" is not a source number' % source
    hidden = [k for k in re.split(', ?', source) if k not in open_sources] if source else []
    if hidden: return BLANK, None, 'source %s is not marked as public in the source list (availability.status)' % ', '.join(hidden)
    if contents == FULL and not (public or source): return BLANK, None, 'shows contents, but the room is not open and names no public source'
    return contents, source, None


def free_number(own, key, plan, used):
    """Number in the id of a room that is not shown by name: its own running number, never the number on the plan and never a word. 900 more if an open room has it."""
    n = re.findall(r'\d+', own); n = int(n[-1]) if n and not plan else int(hashlib.sha1(key.encode()).hexdigest(), 16) % 899 + 1
    return next(t for t in ('%03d' % k for k in (n, n % 100 + 900, *range(800, 900), *range(1000, 10000))) if t not in used)


def small_rooms(floors, walls, least=2.):
    """Rooms of a small building without a plan of its rooms: every drawn floor as far as its walls leave it free, and what walls and doors enclose without such a floor. Plan areas in metres (shapely).
    floors: (key, area, top, drawn outline or not); walls: (key, area, lowest, highest), doors included -> [key, area, height of the floor, clear height up to the top of the walls or None]"""
    import shapely
    parts = lambda g: [p for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon']; W = [w for w in walls if w[3] - w[2] > 1.2] or walls      # a lintel over an open bay encloses nothing
    block = shapely.union_all([w[1] for w in W]).buffer(.06, join_style='mitre').buffer(-.06, join_style='mitre') if W else shapely.Polygon(); own = [f[1] for f in floors if f[3]]; drawn = shapely.union_all(own)
    free = lambda g: [p for p in parts(g.buffer(-.1, join_style='mitre').buffer(.1, join_style='mitre')) if p.area >= least]
    G = [p for g in own for p in free(g.difference(block))] + [r for p in parts(block) for r in map(shapely.Polygon, p.interiors) if r.intersection(drawn).area < r.area / 10]
    out = []
    for g in G:
        g = g.simplify(.02)
        if g.area < least: continue
        under = sorted((f for f in floors if f[1].intersection(g).area > g.area / 2), key=lambda f: (f[2], f[0])); near = [w for w in W if w[1].distance(g) < .15]
        if not under and not near: continue
        z = under[-1][2] if under else min(w[2] for w in near); tops = sorted(w[3] - z for w in near if w[3] - z > 1.8)
        out.append([under[-1][0] if under else min(w[0] for w in near), g, z, tops[len(tops) // 2] if tops else None])
    return sorted(out, key=lambda r: (r[0], r[1].centroid.x, r[1].centroid.y))


def reasons(given, rooms):
    """Why nobody can enter a room ("unreachable" in web_config.json) -> ({room id: reason}, keys without a room). rooms: (key, room id); the key is the native number, in a small building the room id."""
    return {rid: given[k] for k, rid in rooms if k in given}, sorted(k for k in set(given) - {k for k, _ in rooms} if not k.startswith('_'))


def over(x, z, triangles, low, high):
    """Does a face of these triangles (n, 3, 3; metres, y up) lie over or under the point of the plan, between the two heights?"""
    import numpy as np
    T = triangles.astype('f8') - (x, 0, z); a, b, c = (T[:, i] for i in range(3)); s = lambda p, q: p[:, 0] * q[:, 2] - p[:, 2] * q[:, 0]; w = np.stack([s(b, c), s(c, a), s(a, b)], 1); d = w.sum(1); k = (abs(d) > 1e-9) & ((w >= 0).all(1) | (w <= 0).all(1)); h = (w[k] * T[k][:, :, 1]).sum(1) / d[k]; return bool(((h > low) & (h < high)).any())


def solid(x, y, z, triangles):
    """Does the closed body of these triangles (n, 3, 3; metres, y up) fill the point? Counted on the way straight up."""
    a, b, c = (triangles[:, i] for i in range(3)); s = lambda p, q: (q[:, 0] - p[:, 0]) * (z - p[:, 2]) - (q[:, 2] - p[:, 2]) * (x - p[:, 0])
    u, v, w = s(b, c), s(c, a), s(a, b); d = u + v + w; hit = ((u > 0) & (v > 0) & (w > 0)) | ((u < 0) & (v < 0) & (w < 0)); u, v, w, d = (k[hit] for k in (u, v, w, d))
    return bool(int(((u * a[hit, 1] + v * b[hit, 1] + w * c[hit, 1]) / d > y).sum()) % 2)
