"""Check an IFC file against the information requirements: is every must value in the right place, and in the right form?

python ifc_mapping_check.py MODEL.ifc [--use Base Cost ...] [--json out.json] [--lines 5]

The requirements themselves are checked by tools/requirements/build.py. A value that is openly listed as not known
(ReconstructionEvidence.UnknownValues) counts as there. Needs ifcopenshell.
Exit code: 0 passed, 1 a must value is missing or wrong, 2 older model (made before the requirements; not judged).
"""
import argparse, json, pathlib, re, sys
from collections import defaultdict

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'tools' / 'requirements' / 'requirements_data.py').exists())
sys.path.append(str(ROOT / 'tools' / 'requirements'))
import ifcopenshell, ifcopenshell.util.element as UE
from requirements_data import implied, in_range, load, years

NUMBER = re.compile(r'Measure$|^IfcQuantity|^IfcReal$|^IfcInteger$')


class File:
    """An IFC file in the words of the requirements"""
    def __init__(self, f, req):
        self.f, self.req = f, req; self.cache = {}; project = f.by_type('IfcProject')[0]; self.project = self.sets(project).get('ReconstructionProject', {})
        self.older = 'StateShown' not in self.project and not any('BuildingID' in self.sets(b).get('Pset_BuildingCommon', {}) for b in f.by_type('IfcBuilding')) and not f.by_type('IfcSpace')
        self.local = not f.by_type('IfcMapConversion'); self.code = {}
        for r in f.by_type('IfcRelAssociatesClassification'):
            c = r.RelatingClassification
            if c.is_a('IfcClassificationReference') and c.ReferencedSource and c.ReferencedSource.Name == 'Own element code':
                for o in r.RelatedObjects: self.code[o.id()] = c.Identification
        self.elements = [e for e in f.by_type('IfcElement') if not e.is_a('IfcFeatureElement') and e.ObjectType not in ('ORIGIN', 'REFERENCEPOINT')]
        self.points = [e for e in f.by_type('IfcBuildingElementProxy') if e.ObjectType in ('ORIGIN', 'REFERENCEPOINT')]
        self.type_code = defaultdict(set)
        for e in self.elements:
            t = UE.get_type(e)
            if t: self.type_code[t.id()].add(self.code.get(e.id(), ''))

    def sets(self, o):
        if o.id() not in self.cache: self.cache[o.id()] = UE.get_psets(o, should_inherit=False) if o.is_a('IfcObjectDefinition') else {}
        return self.cache[o.id()]

    def listed(self, o, no): return no in re.findall(r'\b[AQ]\d{2,3}\b', str(self.sets(o).get('ReconstructionEvidence', {}).get('UnknownValues', '')))

    @staticmethod
    def in_grounds(e):
        """The storey "site" has no IfcBuildingStorey: its elements stand in IfcSite, parts of an element with their whole"""
        while getattr(e, 'Decomposes', None): e = e.Decomposes[0].RelatingObject
        r = getattr(e, 'ContainedInStructure', None); return bool(r) and r[0].RelatingStructure.is_a('IfcSite')

    def objects(self, a):
        """IFC objects a row applies to: [(object, object that may list the value as unknown)]"""
        f, word, ent = self.f, a['applies']['word'], a['ifc']['entities']; codes, no = a['applies']['codes'], a['applies']['without']; hit = lambda c: (not codes or self.req.covers(codes, c)) and not self.req.covers(no, c)
        if word == 'element':
            out = [e for e in self.elements if hit(self.code.get(e.id(), '')) and ('IfcElement' in ent or any(e.is_a(x) for x in ent))]
            for key, op, v in a['applies']['when']:
                if key == 'predefinedType': out = [e for e in out if e.PredefinedType == v]
                elif key == 'primaryStorey' and v == 'site': out = [e for e in out if self.in_grounds(e) == (op == '=')]
                elif key == 'condition': out = [e for e in out if self.sets(e).get('Pset_Condition', {}).get('AssessmentCondition')]
                elif key == 'constructionPeriod': out = [e for e in out if self.sets(e).get('ReconstructionHeritage', {}).get('ConstructionPeriod') not in (None, 'unknown')]
        elif word == 'type': out = [t for t in f.by_type('IfcTypeObject') if any(map(hit, self.type_code.get(t.id(), ())))]
        elif word == 'family': out = [t for t in f.by_type('IfcTypeObject') if self.type_code.get(t.id())]
        elif word == 'point': out = [p for p in self.points if not a['applies']['when'] or not (p.ObjectType == 'ORIGIN' and any(k == 'role' for k, _, _ in a['applies']['when']))]
        elif word == 'room':
            out = f.by_type('IfcSpace')
            for key, op, v in a['applies']['when']:
                if key == 'kind': out = [s for s in out if s.PredefinedType == implied(self.req.values['Room kind'][v]['implies'])['ifc']]
                if key == 'ceilingShape': out = [s for s in out if (self.sets(s).get('ReconstructionSpace', {}).get('CeilingShape', 'unknown') == v) == (op == '=')]
        elif word == 'opening': out = f.by_type('IfcOpeningElement')
        elif ent == ['IfcPostalAddress']: return [(b.BuildingAddress, b) for b in f.by_type('IfcBuilding')]
        elif ent == ['IfcSite', 'IfcBuilding']: out = [f.by_type('IfcProject')[0]]
        else: out = [o for x in ent for o in f.by_type(x)] or ([None] if word in ('site', 'project') else [])
        return [(o, o) for o in out]

    def get(self, a, o):
        """The value of a row in one object, None when it is not there"""
        i = a['ifc']; place, n = i['set'], i['name']
        if o is None: return None
        if place == 'attribute': v = getattr(o, n, None); return None if v in ('', ()) else v
        if place == 'class': return o.is_a()
        if place == 'material':
            m = UE.get_material(o, should_inherit=False)
            return m.Name if m and m.is_a('IfcMaterial') and n == 'Name' else m
        if place == 'classification':
            want = 'Own element code' if o.is_a('IfcElement') else 'BBL area kinds'
            return next((r.RelatingClassification.Identification for r in o.HasAssociations if r.is_a('IfcRelAssociatesClassification') and getattr(r.RelatingClassification.ReferencedSource, 'Name', '') == want), None)
        if place == 'relation':
            if n == 'IfcRelReferencedInSpatialStructure': return [r.RelatingStructure for r in o.ReferencedInStructures if r.RelatingStructure.is_a('IfcSpace')] or None
            if n == 'IfcRelVoidsElement': return o.VoidsElements or None
            if o.is_a('IfcElement'): return UE.get_container(o)
            return o.Decomposes or None
        if place.startswith('common'): place = i['sets'].get(o.is_a()[:-4] if o.is_a('IfcTypeObject') else o.is_a())
        s = self.sets(o).get(place, {})
        if n.endswith('*'): return {k[len(n) - 1:]: v for k, v in s.items() if k.startswith(n[:-1])} or None
        v = s.get(n); return v[0] if isinstance(v, list) and len(v) == 1 else v

    def wrong(self, a, v):
        """Text when a value has the wrong form, else None"""
        k, kind, n = a['allowed'], a['ifc']['type'], a['ifc']['name']
        if a['ifc']['set'] in ('relation', 'class', 'material') or k['kind'] == 'from' and not NUMBER.search(kind): return None
        for x in v.values() if isinstance(v, dict) else [v]:
            if x in ('unknown', 'UNKNOWN', 'NOTKNOWN'): continue
            if NUMBER.search(kind):
                if hasattr(x, 'is_a') or isinstance(x, tuple): continue
                if isinstance(x, bool) or not isinstance(x, (int, float)): return f'{x!r} is not a number'
                if kind != 'IfcPlaneAngleMeasure' and a['key'] != 'project.rotationDeg' and not in_range(k, x): return f'{x} is not {a["allowedText"]}'
            elif k['kind'] == 'pattern' and a['type'] != 'Several' and isinstance(x, str):
                for y in ([z.strip() for z in x.split(',')] if n == 'LandID' else [x]):
                    if not re.match(k['of'], y) and n != 'UnitsInContext' and a['id'] not in NAMES: return f'{y!r} does not have the right format'
            elif k['kind'] == 'list' and n not in ('PredefinedType', 'FloorCovering', 'IsLandmarked'):
                for y in ([z.strip() for z in str(x).split(',')] if a['type'] == 'Several' and str(x) not in self.req.values[k['of']] else [str(x)]):
                    if y not in self.req.values[k['of']]: return f'{y!r} is not in the list {k["of"]}'
            elif a['type'] == 'Period' and x != 'n/a' and not years(x): return f'{x!r} is not a period'
        return None


NAMES = ('A36', 'A37')      # names of families and types: rule R98 in requirements_check.py


def file_report(m, uses=('Base',)):
    """R15: one line per row that is not complete. m is a File."""
    out = []
    for a in m.req.attributes:
        i = a['ifc']; must = m.req.need(a, uses) == 'M'
        if i['set'] == 'none': continue
        if m.local and (a['applies']['when'] and a['applies']['when'][0][0] == 'project.crs' or i['entities'] in (['IfcProjectedCRS'], ['IfcMapConversion'], ['IfcGeometricRepresentationContext'])): continue      # said once, in main and in R40
        if must and a['id'] and i['name'] in ('IsPermanentID', 'ObjectType', 'Representation', 'RoomIds', 'IsExternal', 'ElevationOfRefHeight') and a['allowed']['kind'] == 'from': must = False      # follows from another row, which is tested
        rows = m.objects(a); missing, wrong = [], []
        if i['entities'] == ['IfcSite'] and a['applies']['word'] == 'building': rows = [(s, m.f.by_type('IfcBuilding')[0]) for s in m.f.by_type('IfcSite')]
        for o, who in rows:
            v = m.get(a, o); name = lambda: getattr(who, 'Tag', None) or getattr(who, 'Name', None) or '–'
            if i['set'].startswith('common') and not i['sets'].get(o.is_a()[:-4] if o is not None and o.is_a('IfcTypeObject') else o.is_a() if o is not None else ''): continue
            if v is None: missing.append(name()) if must and not (who is not None and m.listed(who, a['id'])) else None
            elif w := m.wrong(a, v): wrong.append(f'{name()}: {w}')
        place = f'{" ".join(i["entities"])}.{i["set"] + "." if i["set"] != "attribute" else ""}{i["name"]}'
        if missing: out.append(f'{a["id"]} {a["name"]} ({place}): {len(missing)} of {len(rows)} missing, e.g. {missing[0]}')
        if wrong: out.append(f'{a["id"]} {a["name"]} ({place}): {len(wrong)} of {len(rows)} wrong, e.g. {wrong[0]}')
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0]); p.add_argument('ifc'); p.add_argument('--use', nargs='+'); p.add_argument('--json'); a = p.parse_args(); req = load()
    try: req.uses(a.use)
    except ValueError as e: p.error(str(e))
    m = File(ifcopenshell.open(a.ifc), req)
    if m.older: print(f'Older model: the file was made before the information requirements. It is not judged against version {req.version}.'); return 2
    uses = req.uses(a.use or ([x.strip() for x in m.project['Uses'].split(',')] if m.project.get('Uses') else None)); print(f'Requirements {req.version}, uses: {", ".join(uses)}. File made for: {m.project.get("RequirementsVersion", "an earlier version")}')
    if m.local: print('No position on the map in the file: ' + (m.f.by_type('IfcProject')[0].Description or '').rpartition('Position on the map')[2].strip(' .'))
    out = file_report(m, uses); print('\n'.join(('NO   ' + x for x in out)) or 'ok   R15 every must value is in its place')
    if a.json: pathlib.Path(a.json).write_text(json.dumps(dict(version=req.version, uses=uses, findings=out), ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(out)} rows open' if out else 'All must values are in the file'); return bool(out)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); sys.exit(main())
