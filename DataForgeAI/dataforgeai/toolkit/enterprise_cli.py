import json,time,copy
from pathlib import Path
from enterprise import snapshot,federate,observe,read_events
from lineage_sql import audit,collect_sources

def run(a):
 import da
 root,base=da.ROOT,da.BASE
 def load(path):return json.loads(da.safe_path(root,path).read_text(encoding='utf-8'))
 def save(path,value):da.atomic_write(da.safe_path(root,path),json.dumps(value,indent=2)+'\n');return {'path':path}
 if a.cmd in ('snapshot','extract-sql','runtime'):
  m=load(a.model);da.validate(m)
  if a.cmd=='snapshot':return save(a.out,snapshot(m,a.project_id))
  if a.cmd=='extract-sql':
   sources,diagnostics=collect_sources(root,m,a.sql_map,a.sql_dir);r=audit(m,sources,diagnostics);return {**save(a.out,r),'status':r['status'],'datasets':len(r['reports'])}
  r=observe(m,read_events(da.safe_path(root,a.events)),load(a.mapping));return {**save(a.out,r),'runs':len(r['runs']),'diagnostics':r['diagnostics']}
 if a.cmd=='federate':
  m=federate(root,load(a.manifest));save(a.out,m);return {**da.publish(m,base/'generated'/'site'),'model_path':a.out}
 if a.cmd=='benchmark':
  if not 1<=a.datasets<=10000:raise ValueError('Benchmark supports 1–10000 datasets')
  m,_=da.sample();m.update(project='Synthetic scale benchmark',grain='One synthetic record per dataset',tables=[],table_edges=[],column_edges=[],relationships=[],layers=['source','bronze','silver','raw_vault','business_vault','gold']);m['conceptual_model']={'entities':[],'relationships':[]};m['logical_model']={'entities':[],'relationships':[]};m['tests']=[];m['artifacts']=[]
  # 6 layer wide graph, bounded depth; not a worst-case arbitrary DAG.
  width=(a.datasets+5)//6
  for i in range(a.datasets):
   id=f'dataset_{i:05}';p=f'dataset_{i-width:05}' if i>=width else None
   m['tables'].append({'id':id,'layer':m['layers'][min(i//width,5)],'description':'Synthetic scale fixture','inputs':[p] if p else [],'sql':'','evidence_ids':['E1'],'columns':[{'name':'key','type':'BIGINT','expression':'key'}]})
   if p:m['table_edges'].append({'source':p,'target':id});m['column_edges'].append({'source':p+'.key','target':id+'.key','kind':'VALUE','expression':'key'})
  t=time.perf_counter();r=da.publish(m,base/'generated'/'benchmark');r['build_seconds']=round(time.perf_counter()-t,3);r.pop('topological_order',None);return r
 if a.cmd=='enterprise-demo':
  m,checks=da.sample();folder=base/'generated'/'enterprise';folder.mkdir(parents=True,exist_ok=True)
  # consumer deliberately separate repository snapshot with an external contract and report.
  c=copy.deepcopy(m);src=copy.deepcopy(next(t for t in m['tables'] if t['id']=='report_claim_line'));src.update(id='claims_contract',layer='source',inputs=[],sql='');out=copy.deepcopy(src);out.update(id='claims_consumer',layer='gold',inputs=['claims_contract'],sql='SELECT * FROM claims_contract');c.update(project='Claims consumer',layers=['source','gold'],tables=[src,out],table_edges=[{'source':'claims_contract','target':'claims_consumer'}],column_edges=[{'source':'claims_contract.'+x['name'],'target':'claims_consumer.'+x['name'],'kind':'VALUE','expression':x['name']} for x in src['columns']],relationships=[])
  for name,model in [('claims',m),('analytics',c)]:da.atomic_write(folder/(name+'.json'),json.dumps(snapshot(model,name),indent=2))
  manifest={'name':'Claims • cross-repository architecture','snapshots':[(folder/(n+'.json')).relative_to(root).as_posix() for n in ('claims','analytics')],'bridges':[{'source':'claims__report_claim_line','target':'analytics__claims_contract','reason':'Explicit fictional consumer contract','columns':{x['name']:x['name'] for x in src['columns']}}]}
  fm=federate(root,manifest);a_id='claims__hub_patient';b_id='claims__sat_patient';mapping={'demo::hub_patient':a_id,'demo::sat_patient':b_id};event={'eventType':'COMPLETE','eventTime':'2026-01-01T00:00:00Z','run':{'runId':'00000000-0000-4000-8000-000000000001'},'job':{'namespace':'demo','name':'satellite_load'},'inputs':[{'namespace':'demo','name':'hub_patient'}],'outputs':[{'namespace':'demo','name':'sat_patient','facets':{'columnLineage':{'fields':{'hk':{'inputFields':[{'namespace':'demo','name':'hub_patient','field':'hk','transformations':[{'type':'DIRECT'}]}]}}}}}]}
  runtime=observe(fm,[event],mapping);ext={'runtime':runtime};da.atomic_write(folder/'manifest.json',json.dumps(manifest,indent=2));da.atomic_write(folder/'runtime.json',json.dumps(runtime,indent=2));return da.publish(fm,folder,extensions=ext)
