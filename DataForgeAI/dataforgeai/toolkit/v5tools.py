"""One typed catalog for CLI, MCP and portable roles."""
import inspect,json,re,shutil,sys,zipfile
from pathlib import Path
from v5core import Backend,Workflow,ROOT,require,safe,scoped,slug,read,digest,write,clean

def schema(t='string',**kw):return {'type':t,**kw}
S=schema(minLength=1,maxLength=16384);ID=schema(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$');SEQ=schema('integer',minimum=0);STRINGS=schema('array',items=S,maxItems=1000);BOOL=schema('boolean')
def enum(*x):return schema(enum=list(x))
def check(v,s,path):
    t=s['type'];valid={'string':lambda:isinstance(v,str),'integer':lambda:type(v) is int,'boolean':lambda:type(v) is bool,'array':lambda:isinstance(v,list),'object':lambda:isinstance(v,dict)}
    require(valid[t](),'Invalid '+path+' type; expected '+t)
    if t=='string':require(len(v)>=s.get('minLength',0) and len(v)<=s.get('maxLength',16384),'Invalid '+path+' length');require('pattern' not in s or re.fullmatch(s['pattern'],v),'Invalid '+path+' format')
    if t=='integer':require(v>=s.get('minimum',-10**12),'Invalid '+path+' value')
    if 'enum' in s:require(v in s['enum'],'Invalid '+path+' choice')
    if t=='array':require(len(v)<=s.get('maxItems',1000),'Too many items');[check(x,s['items'],path+'[]') for x in v]
    if t=='object':
        require(set(s.get('required',[]))<=set(v),'Missing required arguments: '+', '.join(sorted(set(s.get('required',[]))-set(v))));require(not(set(v)-set(s['properties'])),'Unknown arguments: '+', '.join(sorted(set(v)-set(s['properties']))))
        for k,x in v.items():check(x,s['properties'][k],path+'.'+k)

class Catalog:
    def __init__(self,backend=None):
        self.b=backend or Backend();self.root=self.b.root;self.w=Workflow(self.b);self.tools={}
        def add(name,desc,fn,props=None,required=(),mut=False):self.tools[name]=({'name':name,'description':desc,'inputSchema':{'type':'object','properties':props or {},'required':list(required),'additionalProperties':False},'annotations':{'readOnlyHint':not mut,'destructiveHint':False,'openWorldHint':False}},fn,mut)
        add('get_registry_status','Read V4 architecture registry and workspace references.',self.b.state)
        add('list_revisions','List immutable revisions and baseline labels.',self.revisions)
        add('read_model','Read a selected saved model or one dataset.',self.model,{'revision':S,'dataset':ID},['revision'])
        add('trace_lineage','Trace upstream/downstream dependencies using V4 graph engine.',self.trace,{'revision':S,'object_id':S,'direction':enum('upstream','downstream'),'level':enum('table','column')},['revision','object_id','direction','level'])
        add('analyze_impact','Compute downstream table/column impact via V4 trace.',lambda revision,object_id,level:self.trace(revision,object_id,'downstream',level),{'revision':S,'object_id':S,'level':enum('table','column')},['revision','object_id','level'])
        add('compare_revisions','V4 semantic comparison of two saved revisions.',lambda base,target:self.b.compare(self.b.model(base),self.b.model(target)),{'base':S,'target':S},['base','target'])
        add('validate_model','Validate a saved revision or a named candidate; not execution proof.',self.validate,{'revision':S,'run_id':ID},[])
        add('list_roles','List shared roles, skills and workflow names.',self.roles)
        add('read_role','Read the portable role and its skill references.',self.w.role,{'name':ID},['name'])
        add('read_skill','Read a shared SKILL.md; supporting resources remain in repository.',self.skill,{'name':ID},['name'])
        add('read_workflow','Read a portable workflow manifest before starting.',self.w.manifest,{'name':ID},['name'])
        add('list_runs','Find saved workflow runs for cross-provider handover.',self.runs)
        add('workflow_status','Read run progress and next specialist.',lambda run_id:self.w.status(run_id),{'run_id':ID},['run_id'])
        add('workflow_handover','Return cross-provider handover and current sequence.',self.w.handover,{'run_id':ID},['run_id'])
        add('create_workspace','Create a V4 scoped workspace; deletion permissions are excluded.',self.b.create,{'workspace':ID,'base':S,'requirement':S,'datasets':STRINGS,'layers':STRINGS,'allow_new':BOOL,'allow_global':BOOL,'allow_breaking':BOOL},['workspace','base','requirement','datasets','layers'],True)
        add('stage_patch','Apply a V4 scoped patch from inside the named workspace.',self.patch,{'workspace':ID,'expected_head':S,'patch':S},['workspace','expected_head','patch'],True)
        add('save_revision','Save a scoped V4 candidate using exact expected head; no approval.',self.save,{'workspace':ID,'expected_head':S,'message':S,'author':S},['workspace','expected_head','message'],True)
        add('sync_repository','Import repository SQL observations; local HEAD or WORKTREE only.',self.sync,{'revision':S,'sql_dir':S,'ref':enum('HEAD','WORKTREE'),'manifest':S},['revision','sql_dir'],True)
        add('publish_studio','Build V4 lifecycle Studio locally without launching server or deployment.',lambda:self.b.cli('lifecycle-build'),mut=True)
        add('workflow_start','Start persistent workflow; existing workspace or greenfield/impact mode.',self.w.start,{'run_id':ID,'workflow':enum('greenfield','incremental','modernization','reverse_engineering','impact_analysis'),'requirement':S,'workspace':ID,'revision':S},['run_id','workflow','requirement'],True)
        add('workflow_advance','Record manual evidence or execute next deterministic gate.',self.w.advance,{'run_id':ID,'expected_sequence':SEQ,'stage':ID,'notes':S,'artifacts':STRINGS,'provider':S},['run_id','expected_sequence','stage'],True)
        add('workflow_block','Record unresolved blocker.',self.w.block,{'run_id':ID,'expected_sequence':SEQ,'reason':S},['run_id','expected_sequence','reason'],True)
        add('workflow_resume','Resume after documented blocker resolution.',self.w.resume,{'run_id':ID,'expected_sequence':SEQ,'resolution':S},['run_id','expected_sequence','resolution'],True)
        add('workflow_rewind','Invalidate completed stages without deleting saved history.',self.w.rewind,{'run_id':ID,'expected_sequence':SEQ,'stage':ID,'reason':S},['run_id','expected_sequence','stage','reason'],True)
        add('workflow_rebind','Explicitly bind to changed V4 workspace head; reset stage progress.',self.w.rebind,{'run_id':ID,'expected_sequence':SEQ,'reason':S},['run_id','expected_sequence','reason'],True)
    def list(self,allow_writes=False):return [x[0] for x in self.tools.values() if allow_writes or not x[2]]
    def call(self,name,args,allow_writes=False):
        require(name in self.tools,'Unknown tool: '+str(name));spec,fn,mut=self.tools[name];require(allow_writes or not mut,'Write tool disabled; explicitly enable workspace writes');check(args,spec['inputSchema'],'arguments');return fn(**args)
    def runs(self):
        d=safe(self.root,'dataforgeai/intelligence/runs');return [{'id':s['id'],'workflow':s['workflow'],'workspace':s['workspace'],'sequence':s['sequence'],'completed':len(s['completed']),'blocked':s['blocked']} for p in sorted(d.glob('*/state.json')) for s in [self.w.state(p.parent.name)]]
    def revisions(self):s=self.b.state();return {k:s[k] for k in ('latest','baselines','revisions','workspaces')}
    def model(self,revision,dataset=None):
        m=self.b.model(revision)
        if dataset is None:return m
        return next(t for t in m['tables'] if t['id']==dataset)
    def trace(self,revision,object_id,direction,level):return self.b.trace(self.b.model(revision),object_id,direction,level)
    def validate(self,revision=None,run_id=None):
        require(bool(revision)!=bool(run_id),'Provide exactly one revision or run_id')
        if revision:return self.b.validate(self.b.model(revision))
        s=self.w.state(run_id);require(s['mode']!='read','Read-only run has no candidate');return self.b.validate(self.w.snap(s)[0])
    def roles(self):
        intel=self.w.intel;return {'roles':[read(p)['id'] for p in sorted((intel/'agents').glob('*.json'))],'skills':[p.parent.name for p in sorted((self.root/'.agents/skills').glob('da-*/SKILL.md'))],'workflows':[p.stem for p in sorted((intel/'workflows').glob('*.json'))]}
    def skill(self,name):
        require(name.startswith('da-') and name in self.roles()['skills'],'Unknown DataForge skill');p=safe(self.root,'.agents/skills/'+slug(name)+'/SKILL.md');return {'path':p.relative_to(self.root).as_posix(),'content':p.read_text(encoding='utf-8')}
    def patch(self,workspace,expected_head,patch):
        p=scoped(self.root,patch,[self.w.wsdir(workspace)]);require(p.is_file() and p.suffix=='.json','Patch must be workspace JSON');head=self.b.resolve(expected_head);require(head==expected_head,'Exact expected-head hash required');return self.b.cli('workspace','patch','--id='+workspace,'--expected-head='+head,'--patch='+patch)
    def save(self,workspace,expected_head,message,author='unspecified'):
        head=self.b.resolve(expected_head);require(head==expected_head,'Exact expected-head hash required');return self.b.save(workspace,head,message,author)
    def sync(self,revision,sql_dir,ref='WORKTREE',manifest=None):
        require(safe(self.root,sql_dir).is_dir() or ref=='HEAD','SQL directory missing');args=['sync','repository','--revision='+self.b.resolve(revision),'--sql-dir='+sql_dir,'--ref='+ref,'--incremental']
        if manifest:safe(self.root,manifest);args+=['--manifest='+manifest]
        return self.b.cli(*args)
    def doctor(self):
        index=self.roles();require(len(index['roles'])>=16 and len(index['skills'])>=18,'Incomplete migrated role/skill library');roles=set(index['roles']);skills=set(index['skills']);gates={'manual','validate','save','publish'}
        for n in roles:
            r=self.w.role(n);require(r['id']==n and set(r['skills'])<=skills and set(r['tools'])<=set(self.tools),'Unresolved role reference: '+n);safe(self.root,r['policy']).read_text()
        for n in skills:
            content=self.skill(n)['content'];require(content.startswith('---') and re.search(r'^name:\s*[\"\']?'+re.escape(n)+r'[\"\']?\s*$',content,re.M),'Invalid skill: '+n)
        for n in index['workflows']:
            w=self.w.manifest(n);st=w['stages'];ids=[x['id'] for x in st];require(w['id']==n and len(set(ids))==len(ids) and all(x['role'] in roles and x['gate'] in gates for x in st),'Invalid workflow: '+n)
            require(w['mode'] in ('bootstrap','workspace','read'),'Invalid mode');expected=['validate','save','publish'] if w['mode']=='workspace' else ['validate','publish'] if w['mode']=='bootstrap' else [];require([x['gate'] for x in st if x['gate']!='manual']==expected,'Invalid gate ordering: '+n)
        for n,(spec,fn,mut) in self.tools.items():
            params=inspect.signature(fn).parameters;require(set(spec['inputSchema']['properties'])==set(params),'Tool signature mismatch: '+n);require(set(spec['inputSchema']['required'])=={k for k,v in params.items() if v.default is inspect.Parameter.empty},'Tool required argument mismatch: '+n)
        da,life=self.b.modules();require(all(callable(getattr(da,x,None)) for x in ('trace','validate')) and all(callable(getattr(life,x,None)) for x in ('Registry','diff','scope_check','fingerprints')),'V4 API mismatch')
        return {'status':'PASS','roles':len(roles),'skills':len(skills),'workflows':len(index['workflows']),'tools':len(self.tools),'read_only_tools':len(self.list()),'note':'Structural/interface verification; not a real provider session or full V4 regression.'}

def export_plugin(c,out):
    # Export only the maintained skill library; no project or registry data.
    p=safe(c.root,out);require(not p.exists(),'Export path exists');require(p.is_relative_to(c.root/'dataforgeai/generated'),'Plugin export must be under generated/');c.doctor();p.mkdir(parents=True)
    try:
        for n in c.roles()['skills']:
            src=safe(c.root,'.agents/skills/'+n);require(not any(x.is_symlink() for x in src.rglob('*')),'Symlink in skill export');shutil.copytree(src,p/'skills'/n,ignore=shutil.ignore_patterns('__pycache__','.git'))
        write(p/'plugin.json',{'$schema':'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json','name':'dataforge-ai','version':'5.0.0','description':'Shared DataForge engineering skills and read-only repository tool bridge'})
        write(p/'mcp.json',{'$schema':'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json','mcpServers':{'dataforge':{'type':'stdio','command':'python','args':['${PLUGIN_ROOT}/bridge.py']}}})
        (p/'bridge.py').write_text('''import os,sys\nfrom pathlib import Path\nroot=os.environ.get("DATAFORGE_REPO_ROOT")\nif not root:sys.exit("Set DATAFORGE_REPO_ROOT to the trusted installed V5 repository")\np=Path(root).resolve()/"dataforgeai/toolkit/mcp_server.py"\nif not p.is_file():sys.exit("Install the DataForge V5 overlay first")\nos.execv(sys.executable,[sys.executable,str(p)])\n''',encoding='utf-8')
        (p/'README.md').write_text('Generated from the repository skill library. Review all copied skills before sharing. Set DATAFORGE_REPO_ROOT in the MCP client environment to the trusted installed repository. Read-only bridge. Do not load duplicate skill libraries. Client installation not tested.\n',encoding='utf-8')
    except BaseException:shutil.rmtree(p);raise
    return {'path':out,'skills':len(c.roles()['skills']),'mode':'read-only','note':'Exported package; client installation not verified.'}
