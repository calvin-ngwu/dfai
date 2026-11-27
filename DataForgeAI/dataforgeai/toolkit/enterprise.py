"""Local, explicit federation and OpenLineage observation import. No network or SQL execution."""
import copy, hashlib, json, re
from collections import defaultdict
from pathlib import Path
from datetime import datetime

def load(p):return json.loads(p.read_text(encoding='utf-8'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def snapshot(m,project_id):
 if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*',project_id):raise ValueError('Invalid project ID')
 # Share only design metadata, not repository files, SQL or evidence excerpts by default.
 tables=[]
 for raw in m['tables']:
  t={k:copy.deepcopy(raw[k]) for k in ('id','layer','inputs')};t.update(description='Shared dataset contract',sql='',columns=[{'name':c['name'],'type':c['type'],'expression':'',**({'origin':c['origin']} if c.get('origin') else {})} for c in raw['columns']]);tables.append(t)
 return {'format':'dataforgeai.snapshot.v1','project_id':project_id,'project':m['project'],'layers':m['layers'],'tables':tables,'table_edges':[{k:e[k] for k in ('source','target')} for e in m['table_edges']],'column_edges':[{**{k:e[k] for k in ('source','target','kind')},'expression':'Shared design declaration'} for e in m['column_edges']],'relationships':[{k:e[k] for k in ('source','target','kind') if k in e} for e in m['relationships']],'source_revision':hashlib.sha256(json.dumps(m,sort_keys=True).encode()).hexdigest()}

def federate(root,manifest):
 from da import safe_path,validate
 result={'project':manifest.get('name','Federated architecture'),'grain':'Per dataset; see project contracts','architecture':'Federated design snapshots','status':'PROPOSED','layers':[],'tables':[],'table_edges':[],'column_edges':[],'relationships':[],'conceptual_model':{'entities':[],'relationships':[]},'logical_model':{'entities':[],'relationships':[]},'evidence':[],'assumptions':['Imported snapshots are design declarations, not verified execution. Cross-project bridges are explicitly supplied.'],'tests':[],'decisions':[],'artifacts':[],'projects':[]}
 ids=set();index={};prefixes=set()
 for item in manifest['snapshots']:
  p=safe_path(root,item);s=load(p);pid=s['project_id'];prefix=pid+'__'
  if s['format']!='dataforgeai.snapshot.v1' or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*',pid) or pid in ids:raise ValueError('Invalid or duplicate project snapshot: '+pid)
  ids.add(pid);prefixes.add(prefix);eid='snapshot-'+pid;result['evidence'].append({'id':eid,'document':item,'locator':'Shared metadata snapshot','sha256':digest(p),'status':'IMPORTED_DECLARATION'});result['projects'].append({'id':pid,'name':s['project'],'source_revision':s['source_revision'],'snapshot':item,'sha256':digest(p)})
  for l in s['layers']:
   if l not in result['layers']:result['layers'].append(l)
  for t0 in s['tables']:
   t=copy.deepcopy(t0);t['id']=prefix+t['id'];t['inputs']=[prefix+i for i in t['inputs']];t['project_id']=pid;t['evidence_ids']=[eid];t['sql']='';
   for c in t['columns']:c['evidence_ids']=[eid]
   if t['id'] in index:raise ValueError('Federated ID collision: '+t['id'])
   index[t['id']]=t;result['tables'].append(t)
  for k in ('table_edges','column_edges','relationships'):
   result[k].extend([{**e,'source':prefix+e['source'],'target':prefix+e['target']} for e in s[k]])
 if manifest.get('layers'):
  if set(manifest['layers'])!=set(result['layers']):raise ValueError('Manifest layers must match imported layers')
  result['layers']=manifest['layers']
 for bridge in manifest.get('bridges',[]):
  a,b=bridge['source'],bridge['target'];ta,tb=index[a],index[b]
  if ta['project_id']==tb['project_id']:raise ValueError('Bridge must span projects')
  if a in tb['inputs']:raise ValueError('Duplicate bridge')
  if not bridge.get('reason'):raise ValueError('Bridge reason required')
  tb['inputs'].append(a);result['table_edges'].append({'source':a,'target':b,'provenance':'CROSS_PROJECT_DECLARED','reason':bridge['reason']})
  for x,y in bridge.get('columns',{}).items():result['column_edges'].append({'source':a+'.'+x,'target':b+'.'+y,'kind':'VALUE','expression':bridge['reason'],'provenance':'CROSS_PROJECT_DECLARED'})
  result['decisions'].append({'title':'Cross-project bridge','decision':a+' → '+b,'reason':bridge['reason']})
 validate(result,root);return result

def observe(model,events,mapping):
 """Map explicit namespace/name to canonical IDs; dedup event payload; no inferred column edges."""
 tables={t['id']:t for t in model['tables']};cols={t['id']:{c['name'] for c in t['columns']} for t in model['tables']};decl={(e['source'],e['target']) for e in model['table_edges']};declc={(e['source'],e['target'],e['kind']) for e in model['column_edges']};edges={};cedges={};runs={};warnings=[];seen=set()
 def mapped(d):
  key=d['namespace']+'::'+d['name'];v=mapping.get(key)
  if v not in tables:warnings.append('Unmapped runtime dataset: '+key);return None
  return v
 for e in events:
  h=hashlib.sha256(json.dumps(e,sort_keys=True).encode()).hexdigest()
  if h in seen:continue
  seen.add(h)
  try:
   typ=e['eventType'];rid=e['run']['runId'];job=e['job'];stamp=e['eventTime'];parsed=datetime.fromisoformat(stamp.replace('Z','+00:00'))
   if not parsed.tzinfo or typ not in ('START','RUNNING','COMPLETE','FAIL','ABORT','OTHER'):raise ValueError('Invalid event type/time')
   key=(job['namespace'],job['name'],rid);run=runs.setdefault(key,{'namespace':job['namespace'],'job':job['name'],'run_id':rid,'events':[]});run['events'].append({'type':typ,'time':stamp})
   if typ!='COMPLETE':continue
   ins=[(d,mapped(d)) for d in e.get('inputs',[])];outs=[(d,mapped(d)) for d in e.get('outputs',[])];insmap={(d['namespace'],d['name']):v for d,v in ins}
   for od,b in outs:
    if not b:continue
    for _,a in ins:
     if a:
      k=(a,b);x=edges.setdefault(k,{'source':a,'target':b,'status':'OBSERVED_DECLARED' if k in decl else 'OBSERVED_ONLY','runs':set(),'evidence':'Completed job input/output association; not proof of pairwise value derivation'});x['runs'].add(rid)
    facet=od.get('facets',{}).get('columnLineage',{}).get('fields',{})
    for target,meta in facet.items():
     if target not in cols[b]:warnings.append('Unmapped output column: '+b+'.'+target);continue
     for src in meta.get('inputFields',[]):
      a=insmap.get((src['namespace'],src['name']));field=src['field']
      if not a or field not in cols[a]:warnings.append('Unmapped runtime input column: '+str(a)+'.'+field);continue
      tr=src.get('transformations',[]); kinds={'CONTROL' if z.get('type')=='INDIRECT' else 'VALUE' if z.get('type')=='DIRECT' else 'UNKNOWN' for z in tr} or {'UNKNOWN'}
      for kind in kinds:
       k=(a+'.'+field,b+'.'+target,kind);x=cedges.setdefault(k,{'source':k[0],'target':k[1],'kind':kind,'status':'OBSERVED_DECLARED' if k in declc else 'OBSERVED_ONLY','runs':set(),'evidence':'OpenLineage columnLineage facet'});x['runs'].add(rid)
  except (KeyError,TypeError,ValueError,AttributeError) as ex:warnings.append('Invalid event: '+str(ex))
 for r in runs.values():r['events'].sort(key=lambda x:datetime.fromisoformat(x['time'].replace('Z','+00:00')));r['latest']=r['events'][-1]['type'] if r['events'] else 'UNKNOWN'
 def clean(vals):return [{**v,'runs':sorted(v['runs'])} for v in vals]
 return {'runs':list(runs.values()),'table_edges':clean(edges.values()),'column_edges':clean(cedges.values()),'diagnostics':sorted(set(warnings)),'event_count':len(seen),'model_sha256':hashlib.sha256(json.dumps(model,sort_keys=True).encode()).hexdigest(),'scope':'Only completed runs contribute observations. Observations are separate from the design DAG; no absence-of-event inference.'}

def read_events(path):
 s=path.read_text(encoding='utf-8');
 try:x=json.loads(s);return x if isinstance(x,list) else [x]
 except json.JSONDecodeError:return [json.loads(l) for l in s.splitlines() if l.strip()]
