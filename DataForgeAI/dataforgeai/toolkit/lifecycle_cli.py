"""V4 CLI and read-only lifecycle Studio publication."""
import copy,json,tempfile
from pathlib import Path
import da
from lifecycle import Registry,read,write,diff,digest,req
from lifecycle_sync import repository,environment,git_status
from enterprise import observe,read_events

def register(sub):
    def group(name):return sub.add_parser(name).add_subparsers(dest='action',required=True)
    def opts(p,*names):
        for n in names:p.add_argument('--'+n,required=True)
        return p
    g=group('registry');p=opts(g.add_parser('init'),'version','reviewer');p.add_argument('--model',default='dataforgeai/design/model.json');g.add_parser('status');g.add_parser('verify')
    g=group('workspace');p=opts(g.add_parser('create'),'id','requirement');p.add_argument('--base',default='latest-approved');p.add_argument('--mode',choices=['extend','modify','regenerate','refactor','alternative','restore'],default='extend');p.add_argument('--allow-dataset',action='append',default=[]);p.add_argument('--allow-layer',action='append',default=[])
    for n in ('new','delete','column-delete','global','breaking'):p.add_argument('--allow-'+n,action='store_true')
    opts(g.add_parser('patch'),'id','expected-head','patch');opts(g.add_parser('checkout'),'revision','out');opts(g.add_parser('rebase'),'id','base','expected-head');opts(g.add_parser('restore'),'id','revision','expected-head')
    g=group('revision');p=opts(g.add_parser('create'),'workspace','expected-head','message');p.add_argument('--candidate');p.add_argument('--author',default='local');opts(g.add_parser('approve'),'revision','reviewer')
    opts(sub.add_parser('compare'),'base','target');g=group('baseline');opts(g.add_parser('promote'),'workspace','version','expected-base','expected-head')
    g=group('sync');p=g.add_parser('git');p.add_argument('--remote');p.add_argument('--branch');p.add_argument('--fetch',action='store_true');p=g.add_parser('status');p.add_argument('--max-age-hours',type=float,default=24);p=g.add_parser('repository');p.add_argument('--ref',default='WORKTREE');p.add_argument('--revision',default='latest-approved');p.add_argument('--sql-dir',default='models');p.add_argument('--manifest');p.add_argument('--incremental',action='store_true')
    p=opts(g.add_parser('environment'),'environment','metadata');p.add_argument('--revision',default='latest-approved')
    p=opts(g.add_parser('runtime'),'events','mapping');p.add_argument('--revision',default='latest-approved')
    p=sub.add_parser('drift');p.add_argument('--design',default='latest-approved');p.add_argument('--environment',required=True)
    sub.add_parser('lifecycle-build');sub.add_parser('lifecycle-demo')

def payload(reg):
    s=reg.state();models={};meta={}
    for h in s['revisions']:
        m=reg.model(h);r=reg.get('revisions',h);m['revision']=h[:12];models[h]={'model':m,'validation':r['validation'],'checks':None,'extensions':{},'sql':'\n\n'.join('-- '+t['id']+'\n'+t['sql'] for t in m['tables'] if t['sql'])};meta[h]={k:v for k,v in r.items() if k not in ('tables','properties','validation')}
    observations=[dict(reg.get('observations',o),id=o) for o in s['observations']]
    for o in observations:
        if o['kind']=='runtime':models[o['revision']]['extensions']['runtime']=o['report']
        if o['kind']=='repository':models[o['revision']]['extensions']['sql_audit']=o['report']['audit']
    return {'state':s,'models':models,'meta':meta,'observations':observations}

def build(reg,directory):
    reg.verify();life=payload(reg);h=life['state']['latest'];m=reg.model(h)
    # Revision-specific immutable publication files; initial HTML includes only latest.
    for key,value in life['models'].items():write(directory/'revisions'/(key+'.json'),value)
    write(directory/'revision-index.json',list(life['models']))
    life['models']={h:life['models'][h]}
    return da.publish(m,directory,extensions={**life['models'][h]['extensions'],'lifecycle':life},historical=True)

def demo():
    m,checks=da.sample();m.pop('revision',None)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);reg=Registry(root)
        for e in m['evidence']:
            p=root/e['document'];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((da.ROOT/e['document']).read_bytes())
        p={'datasets':['dim_patient','dim_provider','hub_patient','sat_patient','report_patient_region'],'layers':[],'allow_new':True,'allow_delete':False,'allow_column_delete':False,'allow_global':False,'allow_breaking':True}
        h=reg.init(m,'v1.0','Fictional architecture reviewer');reg.create('REQ-042','v1.0',['BR-042 — Normalize patient region for reporting'],{**p,'allow_global':True});reg.create('REQ-043','v1.0',['BR-043 — Provider specialty definition'],p)
        a=copy.deepcopy(m);t=next(t for t in a['tables'] if t['id']=='dim_patient');t['description']+=' Approved reporting region normalization.';t['requirement_ids']=['BR-042'];t['columns'].append({'name':'region_normalized','type':'TEXT','expression':'UPPER(TRIM(s.region))','requirement_ids':['BR-042']});t['sql']=t['sql'].replace(' FROM hub_patient',', UPPER(TRIM(s.region)) AS region_normalized FROM hub_patient');a['column_edges'].append({'source':'sat_patient.region','target':'dim_patient.region_normalized','kind':'VALUE','expression':'UPPER(TRIM(s.region))'});a['column_edges'] += [{'source':k,'target':'dim_patient.region_normalized','kind':'CONTROL','expression':'h.hk=s.hk'} for k in ('hub_patient.hk','sat_patient.hk')];new={'id':'report_patient_region','layer':'gold','description':'Patient-region reporting contract at one row per current patient','grain':'One row per patient','inputs':['dim_patient'],'evidence_ids':['E1','E2'],'requirement_ids':['BR-042'],'columns':[{'name':'patient_hk','type':'TEXT','expression':'patient_hk'},{'name':'region_normalized','type':'TEXT','expression':'region_normalized','requirement_ids':['BR-042']}],'sql':'SELECT patient_hk, region_normalized FROM dim_patient'};a['tables'].append(new);a['table_edges'].append({'source':'dim_patient','target':new['id']});a['column_edges'] += [{'source':'dim_patient.'+c['name'],'target':new['id']+'.'+c['name'],'kind':'VALUE','expression':c['name']} for c in new['columns']];a['tests'] += [{'name':'region_normalization','sql':'SELECT * FROM report_patient_region WHERE region_normalized IS NOT NULL AND region_normalized <> UPPER(TRIM(region_normalized))','requirement_ids':['BR-042']},{'name':'region_report_grain','sql':'SELECT patient_hk FROM report_patient_region GROUP BY patient_hk HAVING COUNT(*) <> 1','requirement_ids':['BR-042']}];write(reg.candidate('REQ-042'),a);x=reg.save('REQ-042',a,h,'Add normalized region and reporting contract')['revision'];reg.approve(x,'Fictional reviewer');reg.promote('REQ-042','v1.1',h,x)
        b=copy.deepcopy(m);t=next(t for t in b['tables'] if t['id']=='dim_provider');t['description']+=' Proposed specialty terminology.';t['requirement_ids']=['BR-043'];write(reg.candidate('REQ-043'),b);y=reg.save('REQ-043',b,h,'Clarify provider specialty')['revision'];reg.rebase('REQ-043','latest-approved',y)
        # Offline production export represents older schema; complete only within declared scope.
        meta={'complete':True,'scope':['dim_patient','dim_provider'],'captured_at':'2026-11-27T00:00:00Z','datasets':[{'id':'dim_patient','columns':[{'name':c['name'],'type':'VARCHAR' if c['name']=='birth_year' else c['type']} for c in t['columns'] if c['name']!='region_normalized']} for t in a['tables'] if t['id']=='dim_patient']}
        reg.observe('environment',x,environment(a,meta,'prod'))
        models=root/'models';models.mkdir();(models/'dim_patient.sql').write_text(next(t['sql'] for t in a['tables'] if t['id']=='dim_patient'));reg.observe('repository',x,repository(reg,a));
        mapping={'demo::hub_patient':'hub_patient','demo::sat_patient':'sat_patient'};event={'eventType':'COMPLETE','eventTime':'2026-11-27T00:00:00Z','run':{'runId':'00000000-0000-4000-8000-000000000001'},'job':{'namespace':'demo','name':'satellite_load'},'inputs':[{'namespace':'demo','name':'hub_patient'}],'outputs':[{'namespace':'demo','name':'sat_patient'}]};reg.observe('runtime',x,observe(a,[event],mapping))
        life=payload(reg);life['demo']=True;life['models'][h]['checks']=checks;from sample_engine import run_checks;fixtures=read(da.BASE/'examples'/'fixtures.json');life['models'][x]['checks']=run_checks(a,fixtures);req(all(t['status']=='PASS' for t in life['models'][x]['checks']['tests']),'Demo SQL check failed');return da.publish(a,da.BASE/'generated'/'lifecycle-demo',extensions={**life['models'][x]['extensions'],'lifecycle':life},historical=True)

def run(a):
    reg=Registry(da.ROOT);load=lambda p:read(da.safe_path(da.ROOT,p));cmd=a.cmd
    if cmd=='lifecycle-demo':return demo()
    if cmd=='registry':
        if a.action=='init':return {'revision':reg.init(load(a.model),a.version,a.reviewer)}
        return reg.verify() if a.action=='verify' else reg.state()
    if cmd=='lifecycle-build':return build(reg,da.BASE/'generated'/'lifecycle')
    if cmd=='sync' and a.action=='git':return git_status(reg,a.remote,a.branch,a.fetch)
    s=reg.state();resolve=lambda x:reg.resolve(s,x)
    if cmd=='workspace':
        if a.action=='create':
            p={'datasets':a.allow_dataset,'layers':a.allow_layer,**{k:getattr(a,k) for k in ('allow_new','allow_delete','allow_column_delete','allow_global','allow_breaking')}};return {'head':reg.create(a.id,a.base,[a.requirement],p,a.mode),'candidate':str(reg.candidate(a.id).relative_to(da.ROOT))}
        if a.action=='patch':return reg.patch(a.id,a.expected_head,load(a.patch))
        if a.action=='checkout':
            p=da.safe_path(da.ROOT,a.out);req(not p.exists(),'Checkout never overwrites an existing file');write(p,reg.model(resolve(a.revision)));return {'path':a.out}
        if a.action=='rebase':return {'head':reg.rebase(a.id,a.base,a.expected_head)}
        return reg.restore(a.id,a.revision,a.expected_head)
    if cmd=='revision':
        if a.action=='approve':return {'approved':reg.approve(a.revision,a.reviewer)}
        p=da.safe_path(da.ROOT,a.candidate) if a.candidate else reg.candidate(a.workspace);return reg.save(a.workspace,read(p),a.expected_head,a.message,a.author)
    if cmd=='compare':return {'base':resolve(a.base),'target':resolve(a.target),**diff(reg.model(resolve(a.base)),reg.model(resolve(a.target)))}
    if cmd=='baseline':return {'revision':reg.promote(a.workspace,a.version,a.expected_base,a.expected_head)}
    if cmd=='sync':
        if a.action=='status':
            from datetime import datetime,timezone
            req(a.max_age_hours>0,'Positive freshness threshold required');latest={}
            for oid in s['observations']:
                o=reg.get('observations',oid);r=o['report'];key=o['kind']+(':'+r['environment'] if o['kind']=='environment' else ':'+str(r.get('ref','')))
                ts=r.get('source_captured_at') if o['kind']=='environment' else o['captured_at'];age=None
                if ts:
                    try:age=max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(ts.replace('Z','+00:00'))).total_seconds()/3600)
                    except (ValueError,TypeError):pass
                latest[key]={'observation':oid,'design_revision':o['revision'],'captured_at':ts,'age_hours':round(age,2) if age is not None else None,'freshness':'UNKNOWN' if age is None else 'STALE' if age>a.max_age_hours else 'RECENT','matches_approved_revision':o['revision']==s['latest']}
            return {'latest_approved':s['latest'],'workspaces':{w:{'head':x['head'],'base':x['base'],'needs_rebase':x['base']!=s['latest'] and not x.get('promoted')} for w,x in s['workspaces'].items()},'observations':latest,'note':'Freshness is age of recorded capture/import, not proof of deployment.'}
        h=resolve(a.revision);m=reg.model(h)
        if a.action=='repository':
            prev=None
            if a.incremental:
                for oid in reversed(s['observations']):
                    o=reg.get('observations',oid);r=o['report']
                    if o['kind']=='repository' and r['sql_dir']==a.sql_dir and r.get('manifest')==a.manifest:prev=r;break
            r=repository(reg,m,a.ref,a.sql_dir,a.manifest,prev)
        elif a.action=='environment':r=environment(m,load(a.metadata),a.environment)
        else:r=observe(m,read_events(da.safe_path(da.ROOT,a.events)),load(a.mapping))
        return {'observation':reg.observe(a.action,h,r),'report':r}
    if cmd=='drift':
        h=resolve(a.design)
        for oid in reversed(s['observations']):
            o=reg.get('observations',oid)
            if o['kind']=='environment' and o['report']['environment']==a.environment:
                
                if o['revision']==h:return {'status':'MATCHING_REVISION','design':h,'observation':o}
                meta=copy.deepcopy(o['report']['metadata']);meta['scope']=[k for k in meta['scope'] if k in {t['id'] for t in reg.model(h)['tables']}];return {'status':'RECOMPARED_OLDER_OBSERVATION','design':h,'observation_revision':o['revision'],'captured_at':o['captured_at'],'report':environment(reg.model(h),meta,a.environment)}
        return {'status':'UNKNOWN','reason':'No environment observation'}
