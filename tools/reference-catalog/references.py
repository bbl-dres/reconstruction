"""Find and validate a building evidence library without loading a 3D model."""
from pathlib import Path
import argparse,json,hashlib,re,sys,shutil,datetime

FOLDERS=('photos','floor-plans','sections','elevations','site','documents','derived')

def schema_errors(manifest,root):
 """Findings of manifest.schema.json beside the manifest; None when it cannot be tested."""
 f=root/'manifest.schema.json'
 if not f.exists():return None
 try:import jsonschema
 except ImportError:return None
 out=[]
 for e in jsonschema.Draft202012Validator(json.loads(f.read_text(encoding='utf-8'))).iter_errors(manifest):
  k=list(e.absolute_path);rows=manifest.get('assets',[]);who=rows[k[1]].get('path',k[1])if len(k)>1 and k[0]=='assets'else'manifest';out.append(f"Format, {who}: {'.'.join(map(str,k[2:]if who!='manifest'else k))} {e.message[:160]}")
 return out

def write(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def promote(a,m,root):
 """Moves one looked-at file from incoming/ to its folder, writes its record, removes the intake entry. Changes nothing when something is missing."""
 stop=lambda text:sys.exit('not promoted: '+text)
 if not a.folder or not a.kind or not a.title or not a.rights:stop('--folder, --kind, --title and --rights are needed; --rights unknown is allowed')
 if a.number and not re.fullmatch(r'[A-Z]{2}-S\d{3}',a.number):stop('--number looks like MH-S001')
 ip=root/'incoming/manifest.json';intake=json.loads(ip.read_text(encoding='utf-8'))if ip.exists()else{'schemaVersion':1,'entries':[]}
 e=next((x for x in intake['entries']if x['status']=='pending-review'and Path(a.promote).name==Path(x['path']).name),None)or stop(f'{a.promote} is not registered in incoming/; use --intake first')
 folder=a.folder.replace('\\','/').strip('/');old=root/e['path'];new=root/folder/old.name
 if folder.split('/')[0]not in FOLDERS or '..'in folder.split('/'):stop('--folder begins with one of: '+', '.join(FOLDERS))
 if not old.is_file()or hashlib.sha256(old.read_bytes()).hexdigest()!=e['sha256']:stop(f"{e['path']} is missing or was changed after the intake")
 if new.exists():stop(f'{folder}/{old.name} exists')
 if any(r['sha256']==e['sha256']for r in m['assets']):stop('a record with the same content exists')
 today=datetime.date.today().isoformat();web=e['source'].startswith(('http://','https://'));created=a.created or e.get('intendedDate')
 r={'id':'ref-'+e['sha256'][:16],'aliases':[a.number]if a.number else[],'path':f'{folder}/{old.name}','originalFileNames':[e['originalFileName']],'ingestedFileName':old.name,'title':a.title,'description':a.title,'kind':a.kind,'collectionId':folder,'sha256':e['sha256'],'bytes':e['bytes'],
  'location':{'buildingId':m['projectId'],'spaces':[a.space]if a.space else[],'levels':[k for k in(a.level or'').split(',')if k],'facades':[],'basis':'title of the source','confidence':'medium'},
  'dates':{'created':created,'createdBasis':'given at intake or filing'if created else'unknown','acquired':[e['receivedAt'][:10]]},'orientation':{'north':None,'view':None,'note':None},'scale':{'value':None,'unit':None,'basis':None},
  **({'availability':{'status':a.available,'where':a.available_where or e['source']}}if a.available else{}),
  'rights':{'license':a.licence,'status':a.rights,'publicationAllowed':{'yes':True,'no':False}.get(a.publication),'notes':[]},'provenance':{'urls':[e['source']]if web else[],'originalPaths':[]if web else[e['source']],'legacyRecords':[]},
  'derivation':None,'legacyPaths':[],'tags':[]if e.get('buildingState','unknown')=='unknown'else['state-'+e['buildingState']],'review':{'status':'inspected','reviewedOn':today,'limitations':[a.note or e.get('note')or'not checked against a second source']}}
 bad=schema_errors({**m,'assets':[r]},root)
 if bad:stop('; '.join(bad))
 new.parent.mkdir(parents=True,exist_ok=True);shutil.move(old,new);m['assets'].append(r);m['updated']=today;write(a.manifest,m);intake['entries'].remove(e);write(ip,intake);print(json.dumps(r,ensure_ascii=False,indent=2));return 0

def run():
 # Records hold «», → and accents: print UTF-8 even on a Windows console or pipe (cp1252 would raise UnicodeEncodeError)
 for st in (sys.stdout,sys.stderr):
  try:st.reconfigure(encoding='utf-8',errors='replace')
  except Exception:pass
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',type=Path,default=Path.cwd()/'references/manifest.json');p.add_argument('--workspace',type=Path,help='Building workspace, e.g. reconstructions/<id>/work; overrides --manifest');p.add_argument('--available',choices=['public','not public','unknown'],help='with --promote: can anyone see this source? Not the same as rights');p.add_argument('--available-where',help='with --available: page, book or tour; default the source');p.add_argument('--number',help='with --promote: number in the source list, e.g. MH-S001; several files of one source share it');p.add_argument('--kind');p.add_argument('--space');p.add_argument('--level');p.add_argument('--query');p.add_argument('--resolve');p.add_argument('--validate',action='store_true');p.add_argument('--intake',type=Path);p.add_argument('--source');p.add_argument('--intended-date');p.add_argument('--building-state',choices=['existing','historic','proposed','unknown'],default='unknown');p.add_argument('--source-role',choices=['photographic-record', 'historic-record', 'alteration-drawing', 'seating-snapshot', 'contextual-document', 'navigation-aid', 'unknown']);p.add_argument('--strict',action='store_true',help='with --validate: warnings count as errors (for new buildings)');p.add_argument('--promote',metavar='FILE',help='move a looked-at file from incoming/ to --folder and write its record');p.add_argument('--folder',help='e.g. photos/exterior');p.add_argument('--title');p.add_argument('--rights',help='rights status, e.g. unknown');p.add_argument('--licence');p.add_argument('--publication',choices=['yes','no'],help='may it be published; leave out when not known');p.add_argument('--created',help='date of the drawing or photograph');p.add_argument('--gaps',action='store_true');p.add_argument('--note',default='');a=p.parse_args()
 if a.workspace:a.manifest=a.workspace/'references/manifest.json'
 m=json.loads(a.manifest.read_text(encoding='utf-8'));root=a.manifest.resolve().parent;rows=m['assets']
 if a.intake:
  src=a.intake.resolve();assert src.is_file(),'Intake file does not exist'
  h=hashlib.sha256(src.read_bytes()).hexdigest();existing=next((r for r in rows if r['sha256']==h),None)
  if existing:print(json.dumps({'status':'already-cataloged','assetId':existing['id'],'path':existing['path'],'note':'Append the additional provenance to this record; no duplicate copied.'},indent=2));return 0
  incoming=root/'incoming';incoming.mkdir(exist_ok=True);ip=incoming/'manifest.json';intake=json.loads(ip.read_text(encoding='utf-8'))if ip.exists()else{'schemaVersion':1,'entries':[]}
  existing=next((r for r in intake['entries']if r['sha256']==h and r['status']=='pending-review'),None)
  if existing:print(json.dumps(existing,indent=2));return 0
  dest=incoming/src.name
  if dest.exists()and hashlib.sha256(dest.read_bytes()).hexdigest()!=h:dest=incoming/(src.stem+'-'+h[:8]+src.suffix)
  if src!=dest.resolve():shutil.copy2(src,dest)
  assert hashlib.sha256(dest.read_bytes()).hexdigest()==h
  entry={'id':'incoming-'+h[:16],'path':dest.relative_to(root).as_posix(),'originalFileName':src.name,'source':a.source or str(src),'receivedAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'sha256':h,'bytes':src.stat().st_size,'status':'pending-review','note':a.note,'promotedAssetId':None,'intendedDate':a.intended_date,'buildingState':a.building_state};intake['entries'].append(entry);ip.write_text(json.dumps(intake,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(entry,ensure_ascii=False,indent=2));return 0
 if a.promote:return promote(a,m,root)
 if a.gaps:
  gaps=[{'id':r['id'],'path':r['path'],'missing':[k for k,missing in [('acquisition-source',not r['provenance']['urls']and not r['provenance']['originalPaths']and not r.get('derivation')),('capture-or-creation-date',r['dates']['created']is None),('source-role',r.get('sourceRole',{}).get('value','unknown')=='unknown')]if missing]}for r in rows]
  print(json.dumps([r for r in gaps if r['missing']],ensure_ascii=False,indent=2));return 0
 if a.validate:
  errors=[];warnings=[];ids=set();paths=set();hashes=set()
  for n,r in enumerate(rows):
   lost=[k for k in('id','path','sha256','bytes')if k not in r]
   if lost:errors.append(f"Record {n+1} ({r.get('path')or r.get('id')}): no {', '.join(lost)}");continue
   if not str((r.get('rights')or{}).get('status')or'').strip():warnings.append('No rights: '+r['path']+' (write "unknown" when not known)')
   i=r['id'];f=(root/r['path']).resolve()
   if i in ids:errors.append('Duplicate ID: '+i)
   if r['path']in paths:errors.append('Duplicate path: '+r['path'])
   if r['sha256']in hashes:errors.append('Duplicate content: '+r['path'])
   ids.add(i);paths.add(r['path']);hashes.add(r['sha256'])
   if not f.is_relative_to(root):errors.append('Path escapes library: '+r['path']);continue
   if f.suffix.lower()in['.glb','.gltf','.ifc','.ifczip','.blend','.b3dm']:errors.append('Model binary in evidence: '+r['path'])
   if not f.is_file():errors.append('Missing: '+r['path']);continue
   if f.stat().st_size!=r['bytes']or hashlib.sha256(f.read_bytes()).hexdigest()!=r['sha256']:errors.append('Changed content: '+r['path'])
  found=schema_errors(m,root);warnings+=found or[]
  for r in rows:
   if'id'not in r:continue
   for parent in (r.get('derivation')or{}).get('sourceAssetIds',[]):
    if parent not in ids or parent==r['id']:errors.append('Invalid derivative parent: '+r['id'])
  decision_file=root/'research/decisions.json'
  if not decision_file.exists():decision_file=root.parent/'research/decisions.json'  # pre-2026-10-12 layout
  if decision_file.exists():
   decisions=json.loads(decision_file.read_text(encoding='utf-8'))['decisions'];decision_ids=set()
   for decision in decisions:
    if decision['id']in decision_ids:errors.append('Duplicate decision ID: '+decision['id'])
    decision_ids.add(decision['id'])
    for source in decision['sourceIds']:
     if source not in ids:errors.append('Unknown decision source: '+source)
    if decision['status']=='adopted'and not decision.get('resolution'):errors.append('Adopted decision missing resolution: '+decision['id'])
  support={'incoming/README.md','incoming/manifest.json','README.md','INDEX.md','INDEX.html','manifest.json','manifest.schema.json'}
  pending=[]
  for f in root.rglob('*'):
   if f.is_file()and f.is_relative_to(root/'incoming')and f.name not in ['README.md','manifest.json']:pending.append(f.relative_to(root).as_posix());continue
   if f.is_file()and f.is_relative_to(root/'research'):continue  # interpretation, not evidence (research/ inside references/ since 2026-10-12)
   if f.is_file()and f.name!='README.md'and f.relative_to(root).as_posix()not in paths|support:errors.append('Unindexed file: '+f.relative_to(root).as_posix())
  if pending:warnings.append(f'{len(pending)} files in incoming/ have no record yet (--promote)')
  fail=bool(errors or a.strict and(warnings or found is None))
  print(json.dumps({'status':'FAIL'if fail else'PASS','assets':len(rows),'pendingIncomingFiles':len(pending),'format':'not tested: manifest.schema.json or the Python package jsonschema is missing'if found is None else'tested','errors':errors,'warnings':warnings},ensure_ascii=False,indent=2));return fail
 out=[]
 for r in rows:
  if a.source_role and r.get('sourceRole',{}).get('value')!=a.source_role:continue
  if a.kind and r['kind']!=a.kind:continue
  if a.space and a.space not in r['location']['spaces']:continue
  if a.level and a.level not in r['location']['levels']:continue
  if a.query and a.query.casefold()not in json.dumps(r,ensure_ascii=False).casefold():continue
  if a.resolve:
   q=a.resolve.replace('\\','/');q=q.removeprefix('references/')
   if q not in [r['id'],r['path'],r['ingestedFileName'],*r['legacyPaths'],*r['aliases'],*r['originalFileNames']]:continue
  out.append(r)
 print(json.dumps(out,ensure_ascii=False,indent=2));return 0 if out else 1
if __name__=='__main__':sys.exit(run())
