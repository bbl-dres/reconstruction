"""Write the attributes of the information requirements into an IFC4 file.

export_ifc.py calls apply() when the BIM data carry the block "project". Models without it are exported as before.
The requirements decide the place (set, name, type); this file only knows the kinds of places IFC has, and how to calculate the
rows that follow from another one (DERIVED, by IFC name). Nothing here depends on an attribute number.
"""
import json, math, pathlib, re, sys
from collections import defaultdict

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'tools' / 'requirements' / 'requirements_data.py').exists())
sys.path.append(str(ROOT / 'tools' / 'requirements'))
sys.path.append(str(ROOT / 'tools' / 'model-pipeline'))      # after the own folder, for the scripts that did not change
import geodesy, ifcopenshell
from bim_geometry import matrix
from requirements_data import filled, implied, load, number, path, pool, several

SCHEMA = ifcopenshell.schema_by_name('IFC4'); EMPTY = ('unknown', 'n/a')
QUANTITY = {'IfcQuantityLength': 'LengthValue', 'IfcQuantityArea': 'AreaValue', 'IfcQuantityVolume': 'VolumeValue', 'IfcQuantityCount': 'CountValue', 'IfcQuantityWeight': 'WeightValue'}
WORDS = ('IfcLabel', 'IfcText')      # only these can hold the words "unknown" and "n/a"
STATUS = ('NEW', 'EXISTING', 'DEMOLISH', 'TEMPORARY', 'OTHER', 'NOTKNOWN', 'UNSET')


def position(d, req):
    """(position, reason): the numbers of the map conversion, or None and the reason why it is left out"""
    P = d['project']; crs = P.get('crs'); row = next(a for a in req.attributes if a['key'] == 'project.crs')
    if crs == 'local': return None, 'the position on the map is not known'
    if not isinstance(crs, str) or req.problem(row, crs): return None, f'the map system {crs!r} is not an EPSG code of a projected system'
    v = [P.get(k) for k in ('originE', 'originN', 'originH', 'rotationDeg')]
    if not all(map(number, v)): return None, 'origin, height or rotation is missing'
    seen = [p for p in pool(d, 'referencePoints') if p.get('role') != 'origin' and isinstance(p.get('measured'), list) and len(p['measured']) > 1]
    if len(seen) < 3: return None, f'{len(seen)} of at least 3 measured reference points'
    g = geodesy.convergence(crs, *v[:2]); w = geodesy.to_wgs84(crs, *v[:2])
    return dict(crs=crs, E=float(v[0]), N=float(v[1]), H=float(v[2]), theta=float(v[3]), gamma=g, wgs84=w), ''


def lineage(name):
    """The class and its parents"""
    d = SCHEMA.declaration_by_name(name); out = set()
    while d: out.add(d.name()); d = d.supertype()
    return out


def records(v): return '\n'.join('; '.join(f'{k}: {", ".join(map(str, x)) if isinstance(x, list) else x}' for k, x in r.items() if filled(x)) for r in v) if isinstance(v, list) else v


def predefined(e, code):
    """Predefined type and object type: the own value, the only one of the code, or the one the category names"""
    allowed = code['predefinedType']; p = e.get('predefinedType') or (allowed[0] if len(allowed) == 1 else e['category'].replace('-', '').upper())
    if p not in allowed: p = 'NOTDEFINED' if e.get('predefinedType') == 'NOTDEFINED' or 'USERDEFINED' not in allowed else 'USERDEFINED'
    return p, (path(e, 'properties.objectType') or (code['objectType'][0] if code['objectType'] else e['category'].replace('-', '').upper())) if p == 'USERDEFINED' else None


def apply(f, d, products, types, storeys, building, site, project, context, gid, geometry=None, openings=None):
    req = load(); P = d['project']; new = f.create_entity; cache = {}; unknown = defaultdict(list); notes = defaultdict(list); type_codes = req.type_codes(d); method = f'Information requirements {P.get("requirementsVersion") or "before 0.4.0"}'
    root = lambda cls, kind, ident, name, **k: new(cls, GlobalId=gid(kind, ident), Name=name, **k)
    old = {(o.GlobalId, r.RelatingPropertyDefinition.Name): r.RelatingPropertyDefinition for r in f.by_type('IfcRelDefinesByProperties') for o in r.RelatedObjects}
    by_word = defaultdict(list)
    for a in req.attributes: by_word[a['applies']['word']].append(a)

    def prop(name, kind, v, status=False):
        if status:
            if 'status' not in cache: cache['status'] = new('IfcPropertyEnumeration', Name='PEnum_ElementStatus', EnumerationValues=[new('IfcLabel', s) for s in STATUS])
            return new('IfcPropertyEnumeratedValue', Name=name, EnumerationValues=[new('IfcLabel', str(v))], EnumerationReference=cache['status'])
        if kind == 'IfcPlaneAngleMeasure': v = math.radians(v)
        if kind == 'IfcLogical': v = v if v in (True, False) else 'UNKNOWN'
        elif kind == 'IfcBoolean': v = bool(v)
        elif kind in ('IfcInteger', 'IfcCountMeasure'): v = int(v)
        elif kind.endswith('Measure') or kind == 'IfcReal': v = float(v)
        else: v = records(v) if isinstance(v, list) and v and isinstance(v[0], dict) else ', '.join(map(str, v)) if isinstance(v, (list, tuple)) else str(v)
        if kind == 'IfcPositiveRatioMeasure' and v == 0: kind = 'IfcRatioMeasure'      # no glass is a value too; the positive type does not allow 0
        return new('IfcPropertySingleValue', Name=name, NominalValue=new(kind, v))

    def quantity(name, kind, v):
        text = None
        if isinstance(v, dict): text = '; '.join(str(x) for x in (v.get('method'), v.get('source'), 'confidence ' + v['confidence'] if v.get('confidence') else '', f'± {v["tolerancePercent"]:g} %' if number(v.get('tolerancePercent')) else '') if x); v = v['value']
        return new(kind, Name=name, Description=text, **{QUANTITY[kind]: float(v)})

    def put(o, ident, name, items):
        """One set on one object; a set the exporter wrote is continued, equal names are replaced."""
        qty = items[0].is_a('IfcPhysicalQuantity'); s = old.get((o.GlobalId, name)); k = 'Quantities' if qty else 'HasProperties'
        if o.is_a('IfcTypeObject'): s = next((x for x in o.HasPropertySets or () if x.Name == name), None)
        if s and hasattr(s, k): names = {i.Name for i in items}; setattr(s, k, [x for x in getattr(s, k) if x.Name not in names] + items); return
        s = root('IfcElementQuantity' if qty else 'IfcPropertySet', 'pset', ident + '/' + name, name, **{k: items}, **(dict(MethodOfMeasurement=method) if qty else {}))
        if o.is_a('IfcTypeObject'): o.HasPropertySets = list(o.HasPropertySets or ()) + [s]; return
        root('IfcRelDefinesByProperties', 'properties', ident + '/' + name, ident + '/' + name, RelatedObjects=[o], RelatingPropertyDefinition=s); old[(o.GlobalId, name)] = s

    DERIVED = {  # rows that follow from another one, by IFC name: value from (object of the BIM data, source value)
        'IsExternal': lambda x, v: {'true': True, 'false': False}.get(implied(req.values['Internal / external'][v]['implies']).get('external')) if 'kind' not in x else v == 'outdoor', 'RoomIds': lambda x, v: ', '.join(v) if v else None,
        'IsPermanentID': lambda x, v: True if filled(v) and v not in EMPTY else None, 'ObjectType': lambda x, v: 'VOID' if v == 'void' else None}

    def derive(a, x):
        src = req.row[a['allowed']['of']]; v = req.value(src, x)
        fn = DERIVED.get(a['ifc']['name']); return fn(x, v) if fn else None

    def convert(a, x, v):
        """The few values that are written in another form than they are stored"""
        n = a['ifc']['name']
        if n == 'FloorCovering' and v in req.values['Floor covering']: return f'{v} {req.values["Floor covering"][v]["meaning"] or req.values["Floor covering"][v]["german"]}'
        if n == 'PredefinedType' and 'kind' in x: return implied(req.values['Room kind'][v]['implies'])['ifc']
        if a['key'].endswith('unknownValues'): return named(several(v))
        return v

    def named(ids): return '; '.join(dict.fromkeys(f'{i} {req.row[i]["name"]}{": n/a" if rest == "n/a" else ""}' if i in req.row else i for i, _, rest in (y.partition(' ') for y in ids)))

    def fill(o, ident, x, words, cls=None, skip=()):
        """All rows whose "Applies to" fits the object x of the BIM data go to the IFC object o."""
        cls = cls or o.is_a(); sets = defaultdict(list); wanted = lineage(o.is_a())
        for a in (a for w in words for a in by_word[w]):
            i = a['ifc']; place, n, kind = i['set'], i['name'], i['type']
            if place in ('none', 'relation', 'class', 'classification', 'material') or n in skip or kind in ('IfcProductRepresentation', 'IfcObjectPlacement'): continue
            if not (set(i['entities']) & wanted or 'IfcElementType' in i['entities'] and o.is_a('IfcTypeObject') or cls in i['entities'] and not o.is_a('IfcTypeObject')): continue
            if not req.applies(a, x, d, type_codes): continue
            if place.startswith('common'): place = i['sets'].get(cls)
            if place is None: continue
            v = derive(a, x) if a['allowed']['kind'] == 'from' else req.value(a, x)
            if n == 'Name' and place == 'attribute' and 'kind' in x and v in (None, '', *EMPTY): v = x['id']      # a room without a number is named by its id
            if not filled(v) and v is not False or v in EMPTY and not (place != 'attribute' and kind in WORDS):
                if place != 'attribute' and kind == 'IfcLogical' and v == 'unknown': sets[place].append(prop(n, kind, None))
                if n == 'Status': sets[place].append(prop(n, kind, 'NOTKNOWN', True))
                if a['need']['Base'] == 'M' and a['allowed']['kind'] != 'from' and req.state(a, x) == 'unknown': unknown[ident].append(a['id'] + (' n/a' if v == 'n/a' else ''))
                continue
            if v not in EMPTY and a['allowed']['kind'] != 'from' and a['type'] in ('Number', 'Integer', 'Quantity') and req.problem(a, v): notes['valuesNotWritten'].append(f'{ident}: {a["id"]} {a["name"]}'); continue
            if v not in EMPTY: v = convert(a, x, v) if a['allowed']['kind'] != 'from' else v
            if n.endswith('*'): sets[place] += [prop(n[:-1] + k, kind, q['value']) if kind not in QUANTITY else quantity(n[:-1] + k, kind, q) for k, q in v.items()]
            elif place == 'attribute': setattr(o, n, float(v) if kind.endswith('Measure') else [v] if n == 'AddressLines' else ' '.join(v) if isinstance(v, list) else v)
            elif kind in QUANTITY: sets[place].append(quantity(n, kind, v))
            else: sets[place].append(prop(n, kind, v['value'] if isinstance(v, dict) else v, n == 'Status'))
        extra = x.get('unknownValues') or path(x, 'properties.unknownValues')
        if unknown[ident] and hasattr(o, 'GlobalId'):
            sets['ReconstructionEvidence'] = [p for p in sets['ReconstructionEvidence'] if p.Name != 'UnknownValues'] + [prop('UnknownValues', 'IfcText', named([*(several(extra) if filled(extra) else ()), *unknown[ident]]))]
        # one set holds either properties or quantities
        for name, items in sets.items():
            for kind in (True, False):
                part = [p for p in items if p.is_a('IfcPhysicalQuantity') == kind]
                if part: put(o, ident + ('/q' if kind and any(p.is_a('IfcPhysicalQuantity') != kind for p in items) else ''), name, part)

    # project, units, map position
    fill(project, 'project', d, ['project', 'site'], skip=('UnitsInContext', 'HeritageListing')); project.LongName = P.get('title')
    u = project.UnitsInContext; have = {x.UnitType for x in u.Units}; u.Units = list(u.Units) + [new('IfcSIUnit', UnitType=t, Name=n) for t, n in (('VOLUMEUNIT', 'CUBIC_METRE'), ('PLANEANGLEUNIT', 'RADIAN')) if t not in have]
    pos, why = position(d, req)
    if pos:
        a = math.radians(pos['theta']); datum = P.get('verticalDatum'); metre = next(x for x in u.Units if x.UnitType == 'LENGTHUNIT')
        crs = new('IfcProjectedCRS', Name=pos['crs'], VerticalDatum=datum if filled(datum) and datum not in EMPTY else None, MapUnit=metre)
        new('IfcMapConversion', SourceCRS=context, TargetCRS=crs, Eastings=pos['E'], Northings=pos['N'], OrthogonalHeight=pos['H'], XAxisAbscissa=math.cos(a), XAxisOrdinate=math.sin(a), Scale=1.)
        site.RefElevation = pos['H']
        if pos['wgs84']: site.RefLongitude, site.RefLatitude = map(geodesy.dms, pos['wgs84'])
        if pos['gamma'] is not None: context.TrueNorth = new('IfcDirection', DirectionRatios=geodesy.true_north(pos['theta'], pos['gamma']))
    else: project.Description = ((project.Description or '') + f' Position on the map is not proven: {why}.').strip()

    # reference points: a pyramid upside down, its tip is the point
    marks = []
    for x in pool(d, 'referencePoints'):
        if not (isinstance(x.get('model'), list) and len(x['model']) == 3): continue
        first = x.get('role') == 'origin'; h, w = (1.5, .3) if first else (.75, .15)
        shell = new('IfcTriangulatedFaceSet', Coordinates=new('IfcCartesianPointList3D', CoordList=[(0., 0., 0.), (-w, -w, h), (w, -w, h), (w, w, h), (-w, w, h)]), Closed=True, CoordIndex=[(1, 3, 2), (1, 4, 3), (1, 5, 4), (1, 2, 5), (2, 3, 4), (2, 4, 5)])
        rgb = (1., 0., 1.) if first else (1., .5, 0.); new('IfcStyledItem', Item=shell, Styles=[new('IfcSurfaceStyle', Name='Origin' if first else 'Reference point', Side='BOTH', Styles=[new('IfcSurfaceStyleShading', SurfaceColour=new('IfcColourRgb', None, *rgb))])])
        body = next(c for c in f.by_type('IfcGeometricRepresentationSubContext') if c.ContextIdentifier == 'Body')
        place = new('IfcLocalPlacement', PlacementRelTo=site.ObjectPlacement, RelativePlacement=new('IfcAxis2Placement3D', Location=new('IfcCartesianPoint', Coordinates=tuple(map(float, x['model'])))))
        o = root('IfcBuildingElementProxy', 'reference-point', x['id'], x['id'], ObjectType='ORIGIN' if first else 'REFERENCEPOINT', PredefinedType='USERDEFINED', ObjectPlacement=place, Representation=new('IfcProductDefinitionShape', Representations=[new('IfcShapeRepresentation', ContextOfItems=body, RepresentationIdentifier='Body', RepresentationType='Tessellation', Items=[shell])]))
        m = x.get('measured') or ([P.get(k) for k in ('originE', 'originN', 'originH')] if first else [])
        put(o, 'reference-point/' + x['id'], 'ReconstructionReferencePoint', [prop('Role', 'IfcLabel', x.get('role') or 'unknown')] + [prop(n, 'IfcLengthMeasure', v) for n, v in zip(('Eastings', 'Northings', 'Height'), m) if number(v)] + ([prop('Place', 'IfcText', x['place'])] if x.get('place') else []) + ([prop('Shows', 'IfcLabel', x['shows'])] if x.get('shows') else []) + ([prop('MapScale', 'IfcInteger', int(x['mapScale']))] if number(x.get('mapScale')) else [])); marks.append(o)
    if marks: root('IfcRelContainedInSpatialStructure', 'containment', 'reference-points', 'reference-points', RelatedElements=marks, RelatingStructure=site)

    # buildings and storeys: the exporter made one building; the others are added and take their storeys
    houses = {}; agg = next(r for r in f.by_type('IfcRelAggregates') if r.RelatingObject == building); inside = defaultdict(list)
    for n, b in enumerate(d['buildings']):
        o = building if not n else root('IfcBuilding', 'building', b['id'], b['name'], CompositionType='ELEMENT', ObjectPlacement=new('IfcLocalPlacement', PlacementRelTo=site.ObjectPlacement, RelativePlacement=building.ObjectPlacement.RelativePlacement)); houses[b['id']] = o; o.LongName = b.get('longName')
        address = new('IfcPostalAddress'); fill(address, 'building/' + b['id'], b, ['building'])
        if address.AddressLines or address.PostalCode or address.Town: o.BuildingAddress = address
        else: f.remove(address)
        fill(o, 'building/' + b['id'], b, ['building'])
        if pos: o.ElevationOfRefHeight = pos['H']
    lots = sorted({x for b in d['buildings'] if filled(b.get('egrid')) for x in several(b['egrid']) if x and x not in EMPTY})
    if lots: put(site, 'site', 'Pset_LandRegistration', [prop('LandID', 'IfcIdentifier', ', '.join(lots)), prop('IsPermanentID', 'IfcBoolean', True)])
    entries = P.get('heritageEntries')
    for x in (site, *houses.values()):
        ident = next((k for k, o in houses.items() if o == x), None)
        mine = [e for e in entries if isinstance(e, dict) and next((k for k in houses if re.search(rf'\b{re.escape(k)}\b', str(e.get('covers', '')))), None) == ident] if isinstance(entries, list) else []
        if mine: put(x, 'building/' + ident if ident else 'site', 'ReconstructionBuilding', [prop('HeritageListing', 'IfcText', records(mine))])
    if len(houses) > 1: r = next(r for r in f.by_type('IfcRelAggregates') if r.RelatingObject == site); r.RelatedObjects = list(houses.values())
    for s in d['storeys']:
        o = storeys.get(s['id'])
        if o is None: continue
        h = s.get('buildingId') or d['buildings'][0]['id']; inside[h].append(o); o.ObjectPlacement.PlacementRelTo = houses[h].ObjectPlacement; fill(o, 'storey/' + s['id'], s, ['storey'])
    for h, o in houses.items():
        if o == building:
            if inside[h]: agg.RelatedObjects = inside[h]
            else: f.remove(agg)
        elif inside[h]: root('IfcRelAggregates', 'aggregate', 'building-storeys/' + h, 'building-storeys/' + h, RelatingObject=o, RelatedObjects=inside[h])

    # elements and their types
    elements = [e for e in d['elements'] if e['id'] in products]; members = defaultdict(list); stuff = defaultdict(list); family = {x['id']: x for x in d['families']}; type_rows = {t['id']: t for t in d['types']}; seen = defaultdict(list); stay = defaultdict(list)
    for e in elements:
        o = products[e['id']]; cls = o.is_a(); code = path(e, 'properties.elementCode'); row = req.codes.get(code)
        if row is None: raise ValueError(f'{e["id"]}: element code {code!r} is not in the sheet Codes')
        if row['ifcClass'] != cls: raise ValueError(f'{e["id"]}: {cls} does not fit {code}')
        p, obj = predefined(e, row); op = path(e, 'properties.operationType')
        if cls == 'IfcDoor' and filled(op) and op != 'NOTDEFINED' and geometry is not None:      # left and right need local x along the wall
            lo, hi = geometry.bounds([c['id'] for c in e['components']], matrix(e['rootMatrix']))
            if hi[0] - lo[0] < hi[2] - lo[2]: op = None; notes['doorsWithoutDirection'].append(e['id'])
        seen[e['typeId']].append((p, obj, op or 'NOTDEFINED')); fill(o, e['id'], e, ['element'], cls, skip=('Tag', 'PredefinedType', 'ObjectType', 'OperationType')); o.PredefinedType, o.ObjectType = p, obj
        if cls == 'IfcDoor': o.OperationType = op or 'NOTDEFINED'
        for name, c in row['classification'].items(): members[name, c['code'], c['title']].append(o)
        members['Own element code', code, row['useItFor']].append(o)
        t = type_rows[e['typeId']]; stuff[str(path(e, 'properties.material') or 'unknown'), t.get('materialCategory') if t.get('materialCategory') not in EMPTY else None].append(o)
        for r in e['roomIds']: stay[r].append(o)
    material = {}
    def stuff_of(name, category=None):
        if (name, category) not in material: material[name, category] = new('IfcMaterial', Name=name, Category=category)
        return material[name, category]
    for tid, t in types.items():
        r = type_rows[tid]; p, obj, _ = seen[tid][0]; t.PredefinedType = p; ops = {x[2] for x in seen[tid]}; t.Tag = tid; t.ElementType = obj if p == 'USERDEFINED' else family[r['familyId']]['name']
        if t.is_a('IfcDoorType'): t.OperationType = ops.pop() if len(ops) == 1 else 'NOTDEFINED'
        fill(t, 'type/' + tid, r, ['type'], t.is_a()[:-4])
        layers = r.get('buildUp')
        if isinstance(layers, list) and layers:
            size = [float(x['thickness']) if re.fullmatch(r'\d*\.?\d+', str(x.get('thickness', ''))) else None for x in layers]
            if None in size: notes['buildUpWithoutThickness'].append(tid)
            else: root('IfcRelAssociatesMaterial', 'material-layers', tid, tid, RelatedObjects=[t], RelatingMaterial=new('IfcMaterialLayerSet', MaterialLayers=[new('IfcMaterialLayer', Material=stuff_of(x['material']), LayerThickness=s, Description=x.get('basis')) for x, s in zip(layers, size)], LayerSetName=r['name']))
    for x in d.get('openings') or ():
        o = (openings or {}).get(x['id'])
        if o is not None: fill(o, 'opening/' + x['id'], x, ['opening'])
    systems = {}

    def classify(name, code, title, objects):
        if name not in systems: s = implied(req.values['Classification system'][name]['implies']); systems[name] = new('IfcClassification', Source=s['source'], Edition=s['edition'], Name=name)
        root('IfcRelAssociatesClassification', 'classification', f'{name}/{code}/{title}', f'{name} {code}', RelatedObjects=objects, RelatingClassification=new('IfcClassificationReference', Identification=code, Name=title, ReferencedSource=systems[name]))
    for (name, code, title), objects in {k: v for k, v in members.items()}.items(): classify(name, code, title, list(dict.fromkeys(objects)))
    for (name, category), objects in stuff.items(): root('IfcRelAssociatesMaterial', 'material', f'{name}/{category}' if category else name, name, RelatedObjects=objects, RelatingMaterial=stuff_of(name, category))

    # rooms: a closed body where outline and height are given
    spaces = defaultdict(list); body = next(c for c in f.by_type('IfcGeometricRepresentationSubContext') if c.ContextIdentifier == 'Body'); areas = defaultdict(list); pt = lambda x: new('IfcCartesianPoint', Coordinates=tuple(float(v) for v in x))
    for r in d.get('rooms') or ():
        s = storeys[r['storeyId']]; z = float(r.get('floorZ', s.Elevation)) - s.Elevation; shape = None; height = next((r[k] for k in ('clearHeight', 'clearHeightLowest', 'clearHeightHighest') if number(r.get(k)) and r[k] > 0), None)
        if r.get('polygon') and height:
            ring = lambda q: new('IfcPolyline', Points=[pt(x) for x in (*q, q[0])]); kw = dict(ProfileType='AREA', OuterCurve=ring(r['polygon']))
            prof = new('IfcArbitraryProfileDefWithVoids', InnerCurves=[ring(h) for h in r['holes']], **kw) if r.get('holes') else new('IfcArbitraryClosedProfileDef', **kw)
            solid = new('IfcExtrudedAreaSolid', SweptArea=prof, Position=new('IfcAxis2Placement3D', Location=pt((0, 0, 0))), ExtrudedDirection=new('IfcDirection', DirectionRatios=(0., 0., 1.)), Depth=float(height))
            shape = new('IfcProductDefinitionShape', Representations=[new('IfcShapeRepresentation', ContextOfItems=body, RepresentationIdentifier='Body', RepresentationType='SweptSolid', Items=[solid])])
        o = root('IfcSpace', 'space', r['id'], r['id'], CompositionType='ELEMENT', Representation=shape, ObjectPlacement=new('IfcLocalPlacement', PlacementRelTo=s.ObjectPlacement, RelativePlacement=new('IfcAxis2Placement3D', Location=pt((0, 0, z)))))
        if shape and not number(r.get('clearHeight')): o.Description = f'The ceiling slopes or is vaulted. The body has the {"lowest" if number(r.get("clearHeightLowest")) and r["clearHeightLowest"] > 0 else "highest"} clear height, {height:g} m.'
        fill(o, 'space/' + r['id'], {'public': False, **r}, ['room']); spaces[r['storeyId']].append(o)
        if filled(r.get('areaType')) and r['areaType'] not in EMPTY: areas[r['areaType']].append(o)
        if stay.get(r['id']): root('IfcRelReferencedInSpatialStructure', 'room-reference', r['id'], r['id'], RelatedElements=stay.pop(r['id']), RelatingStructure=o)
    left = {k for k, v in stay.items() if v}
    if left: raise ValueError('Room ids without a room: %s' % sorted(left)[:5])
    for sid, o in spaces.items(): root('IfcRelAggregates', 'aggregate', 'storey-spaces/' + sid, 'storey-spaces/' + sid, RelatingObject=storeys[sid], RelatedObjects=o)
    for code, o in areas.items(): classify('BBL area kinds', code, req.values['Area kind'].get(code, {}).get('german', code), o)
    return dict(requirements=req.version, buildings=len(houses), spaces=len(f.by_type('IfcSpace')), referencePoints=len(marks), classificationReferences=len(f.by_type('IfcClassificationReference')), materials=len(stuff), mapConversion=len(f.by_type('IfcMapConversion')), mapConversionLeftOut=why,
                objectsWithUnknownValues=sum(map(bool, unknown.values())), **{k: v for k, v in notes.items()})
