"""Provider-independent tool bridge and orchestration. Installed alongside V4."""
import copy,hashlib,importlib,json,os,re,subprocess,sys,tempfile
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def require(ok,msg):
    if not ok:raise ValueError(msg)
def now():return datetime.now(timezone.utc).isoformat()
def hash_bytes(b):return hashlib.sha256(b).hexdigest()
def digest(v):return hash_bytes(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode())
def clean(v):v=copy.deepcopy(v);v.pop('revision',None);return v
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True);fd,tmp=tempfile.mkstemp(dir=p.parent,prefix='.v5-')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:Path(tmp).unlink(missing_ok=True)
def slug(x):
    require(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}',x),'Invalid identifier');return x
def safe(root,rel):
    require(isinstance(rel,str) and rel and '\\' not in rel and not re.match(r'^[A-Za-z]:',rel),'Path must be repository-relative POSIX path');p=Path(rel);require(not p.is_absolute() and '..' not in p.parts,'Unsafe path: '+rel);p=root/p
    require(p.resolve().is_relative_to(root) and not any(x.is_symlink() for x in (p,*p.parents) if x.is_relative_to(root)),'Unsafe or symlink path: '+rel);return p
def scoped(root,rel,allowed):
    p=safe(root,rel);require(any(p.is_relative_to(a) for a in allowed),'Outside permitted paths: '+rel);return p
@contextmanager
def locked(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    try:fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError:raise ValueError('Run locked; investigate stale lock before removal')
    try:
        with os.fdopen(fd,'w') as f:f.write(str(os.getpid()))
        yield
    finally:path.unlink(missing_ok=True)

class Backend:
    """Known V4 API contract: reads via Registry, writes via fixed CLI argv."""
    def __init__(self,root=ROOT):self.root=Path(root).resolve();self.toolkit=self.root/'dataforgeai/toolkit';self.da=None;self.life=None
    def modules(self):
        if self.da is None:
            # Code in this explicitly selected repository is trusted executable code.
            sys.path.insert(0,str(self.toolkit));self.da=importlib.import_module('da');self.life=importlib.import_module('lifecycle')
            for mod in (self.da,self.life):require(Path(mod.__file__).resolve().is_relative_to(self.toolkit),'Incorrect V4 backend loaded')
        return self.da,self.life
    def registry(self):return self.modules()[1].Registry(self.root)
    def state(self):return self.registry().state()
    def resolve(self,ref):r=self.registry();return r.resolve(r.state(),ref)
    def model(self,ref):r=self.registry();return r.model(r.resolve(r.state(),ref))
    def cli(self,*args):
        require(all(isinstance(x,str) and '\x00' not in x for x in args),'Invalid CLI argument')
        p=subprocess.run([sys.executable,str(self.toolkit/'da.py'),*args],cwd=self.root,capture_output=True,text=True,timeout=180)
        require(p.returncode==0,'V4 command failed: '+(p.stderr or p.stdout)[-6000:]);return json.loads(p.stdout)
    def validate(self,m):return self.modules()[0].validate(m,self.root)
    def scope(self,base,m,policy):return self.modules()[1].scope_check(base,m,policy)
    def trace(self,m,object_id,direction,level):return self.modules()[0].trace(m,object_id,direction,level)
    def compare(self,a,b):return self.modules()[1].diff(a,b)
    def fingerprints(self,m):return self.modules()[1].fingerprints(m,self.root)
    def create(self,workspace,base,requirement,datasets,layers,allow_new=False,allow_global=False,allow_breaking=False):
        slug(workspace);base=self.resolve(base);require(requirement.strip(),'Requirement required');args=['workspace','create','--id='+workspace,'--base='+base,'--requirement='+requirement]
        for x in datasets:args+=['--allow-dataset='+slug(x)]
        for x in layers:args+=['--allow-layer='+slug(x)]
        for k,v in [('new',allow_new),('global',allow_global),('breaking',allow_breaking)]:
            if v:args+=['--allow-'+k]
        return self.cli(*args)
    def save(self,workspace,head,message,author):return self.cli('revision','create','--workspace='+slug(workspace),'--expected-head='+head,'--message='+message,'--author='+author)

class Workflow:
    def __init__(self,backend):self.b=backend;self.root=backend.root;self.intel=safe(self.root,'dataforgeai/intelligence')
    def run_dir(self,r):return safe(self.root,'dataforgeai/intelligence/runs/'+slug(r))
    def paths(self,r):d=self.run_dir(r);return d/'state.json',d/'write.lock'
    def manifest(self,name):
        m=read(safe(self.root,'dataforgeai/intelligence/workflows/'+slug(name)+'.json'));mode=m['mode'];st=m['stages'];require(m['schema']==1 and m['id']==name and mode==('bootstrap' if name=='greenfield' else 'read' if name=='impact_analysis' else 'workspace'),'Invalid workflow manifest');ids=[slug(x['id']) for x in st];require(st and len(set(ids))==len(ids),'Duplicate or empty workflow stages');require(all(x['gate'] in ('manual','validate','save','publish') for x in st),'Invalid gate');required=['validate','save','publish'] if mode=='workspace' else ['validate','publish'] if mode=='bootstrap' else [];require([x['gate'] for x in st if x['gate']!='manual']==required,'Invalid gate order');require(all(x['id']==x['gate'] for x in st if x['gate']!='manual'),'Gate stage ID mismatch');require(all(self.role(x['role'])['id']==x['role'] for x in st),'Unresolved role');return m
    def role(self,name):return read(safe(self.root,'dataforgeai/intelligence/agents/'+slug(name)+'.json'))
    def wsdir(self,w):return safe(self.root,'dataforgeai/workspaces/'+slug(w))
    def candidate(self,s):
        return self.wsdir(s['workspace'])/'candidate.json' if s['mode']=='workspace' else self.run_dir(s['id'])/'candidate.json'
    def state(self,r):p,_=self.paths(r);return read(safe(self.root,p.relative_to(self.root).as_posix()))
    def start(self,run_id,workflow,requirement,workspace=None,revision=None):
        require(requirement.strip(),'Requirement required');m=self.manifest(workflow);mode=m['mode'];p,l=self.paths(run_id)
        with locked(l):
            require(not p.exists(),'Run already exists');base=head=None
            if mode=='workspace':
                require(workspace and revision is None,'Existing workspace required, no separate revision');w=self.b.state()['workspaces'][slug(workspace)];require(not w.get('promoted'),'Workspace already promoted');base=w['base'];head=w['head']
            elif mode=='read':require(workspace is None,'Impact workflow does not edit a workspace');head=base=self.b.resolve(revision or 'latest-approved')
            else:require(workspace is None and revision is None,'Greenfield has no approved base');require(not safe(self.root,'dataforgeai/registry/state.json').exists(),'Registry exists; use incremental workflow')
            s={'schema':1,'id':run_id,'workflow':workflow,'manifest_hash':digest(m),'mode':mode,'requirement':requirement,'workspace':workspace,'base':base,'head':head,'sequence':0,'completed':[],'blocked':None,'events':[],'created_at':now()};write(p,s);return self.status(run_id)
    def check(self,s,seq):
        require(s['sequence']==seq,'Stale workflow sequence; refresh status');m=self.manifest(s['workflow']);require(digest(m)==s['manifest_hash'],'Workflow definition changed; start a new run')
        if s['mode']=='workspace':
            w=self.b.state()['workspaces'][s['workspace']];require(not w.get('promoted') and w['head']==s['head'] and w['base']==s['base'],'V4 workspace changed; inspect and explicitly rebind')
        if s['mode']=='bootstrap':require(not safe(self.root,'dataforgeai/registry/state.json').exists(),'Registry now exists; start a workspace run')
        return m
    def status(self,r):
        s=self.state(r);m=self.manifest(s['workflow']);next_stage=m['stages'][len(s['completed'])] if len(s['completed'])<len(m['stages']) else None;drift=None
        try:self.check(s,s['sequence'])
        except (ValueError,KeyError,OSError) as e:drift=str(e)
        return {**s,'next_stage':next_stage,'next_role':self.role(next_stage['role']) if next_stage else None,'status':'STALE' if drift else 'BLOCKED' if s['blocked'] else 'COMPLETE' if next_stage is None else 'IN_PROGRESS','drift':drift,'candidate':self.candidate(s).relative_to(self.root).as_posix() if s['mode']!='read' else None}
    def artifacts(self,s,paths):
        allowed=[self.run_dir(s['id'])]+([self.wsdir(s['workspace'])] if s['workspace'] else []);out={}
        for rel in paths:
            p=scoped(self.root,rel,allowed);require(p.is_file(),'Missing artifact: '+rel);require(p!=self.candidate(s) and p.name not in ('state.json','write.lock'),'Use stable stage report, not mutable state/candidate');out[rel]=hash_bytes(p.read_bytes())
        return out
    def verify_artifacts(self,s):
        for c in s['completed']:
            require(self.artifacts(s,list(c['artifacts']))==c['artifacts'],'Stage artifact changed: '+c['stage']+'; rewind and review')
    def snap(self,s):
        p=self.candidate(s);m=clean(read(safe(self.root,p.relative_to(self.root).as_posix())));fp=self.b.fingerprints(m);return m,{'model_hash':digest(m),'referenced_files':fp}
    def event(self,p,s,kind,detail):s['sequence']+=1;s['events'].append({'kind':kind,'at':now(),**detail});write(p,s);return self.status(s['id'])
    def advance(self,run_id,expected_sequence,stage,notes='',artifacts=None,provider='unspecified'):
        p,l=self.paths(run_id)
        with locked(l):
            s=self.state(run_id);m=self.check(s,expected_sequence);require(not s['blocked'],'Resolve blocker first');i=len(s['completed']);require(i<len(m['stages']),'Workflow already complete');st=m['stages'][i];require(st['id']==stage,'Expected stage: '+st['id']);self.verify_artifacts(s);art=self.artifacts(s,artifacts or []);result={};gate=st['gate']
            if gate=='manual':require(notes.strip() and art,'Manual stage requires notes and stable report artifact(s)')
            else:
                candidate,fingerprint=self.snap(s)
                if gate=='validate':
                    result={'validation':self.b.validate(candidate),'fingerprint':fingerprint}
                    if s['mode']=='workspace':w=self.b.state()['workspaces'][s['workspace']];result['scope_diff']=self.b.scope(self.b.model(s['base']),candidate,w['policy'])
                elif gate in ('save','publish'):
                    v=next(x['result']['fingerprint'] for x in s['completed'] if x['stage']=='validate');require(v==fingerprint,'Candidate or referenced files changed since validation; rewind to validate');self.b.validate(candidate)
                    if gate=='save':
                        require(s['mode']=='workspace','Save requires workspace');saved=self.b.save(s['workspace'],s['head'],notes or s['requirement'],provider);new=saved['revision'];require(self.b.state()['workspaces'][s['workspace']]['head']==new and digest(clean(self.b.model(new)))==fingerprint['model_hash'],'Save outcome differs; inspect V4 registry and rebind');s['head']=new;result={'revision':new}
                    elif s['mode']=='workspace':
                        require(digest(clean(self.b.model(s['head'])))==fingerprint['model_hash'],'Saved revision no longer matches candidate');result=self.b.cli('lifecycle-build')
                    else:result=self.b.cli('build','--model='+self.candidate(s).relative_to(self.root).as_posix())
                else:raise ValueError('Unknown gate')
            s['completed'].append({'stage':stage,'notes':notes,'artifacts':art,'provider':provider,'at':now(),'result':result});return self.event(p,s,'advance',{'stage':stage,'provider':provider})
    def block(self,run_id,expected_sequence,reason):
        p,l=self.paths(run_id)
        with locked(l):
            s=self.state(run_id);m=self.check(s,expected_sequence);require(not s['blocked'] and len(s['completed'])<len(m['stages']) and reason.strip(),'Cannot block; reason and active run required');s['blocked']=reason;return self.event(p,s,'block',{'reason':reason})
    def resume(self,run_id,expected_sequence,resolution):
        p,l=self.paths(run_id)
        with locked(l):
            s=self.state(run_id);self.check(s,expected_sequence);require(s['blocked'] and resolution.strip(),'Blocked run and resolution required');s['blocked']=None;return self.event(p,s,'resume',{'resolution':resolution})
    def rewind(self,run_id,expected_sequence,stage,reason):
        p,l=self.paths(run_id)
        with locked(l):
            s=self.state(run_id);m=self.check(s,expected_sequence);ids=[x['id'] for x in m['stages']];require(stage in ids and ids.index(stage)<len(s['completed']) and reason.strip(),'Choose a completed stage and reason');i=ids.index(stage);require(not any(x['stage']=='save' for x in s['completed'][i:]),'Saved revision exists; start new run or rebind');s['completed']=s['completed'][:i];s['blocked']=None;return self.event(p,s,'rewind',{'stage':stage,'reason':reason})
    def rebind(self,run_id,expected_sequence,reason):
        p,l=self.paths(run_id)
        with locked(l):
            s=self.state(run_id);require(s['sequence']==expected_sequence and s['mode']=='workspace' and reason.strip(),'Expected sequence, workspace run and reason required');require(digest(self.manifest(s['workflow']))==s['manifest_hash'],'Workflow changed');w=self.b.state()['workspaces'][s['workspace']];require(not w.get('promoted'),'Workspace promoted');s.update(base=w['base'],head=w['head'],completed=[],blocked=None);return self.event(p,s,'rebind',{'reason':reason})
    def handover(self,run_id):
        s=self.status(run_id);return {'run_id':run_id,'workflow':s['workflow'],'requirement':s['requirement'],'workspace':s['workspace'],'base_revision':s['base'],'current_revision':s['head'],'sequence':s['sequence'],'status':s['status'],'next_stage':s['next_stage'],'next_role':s['next_role'],'completed_stages':[{k:v for k,v in c.items() if k!='result'} for c in s['completed']],'blocker':s['blocked'],'drift':s['drift'],'candidate':s['candidate'],'events':s['events'],'note':'Provider labels are self-reported. Review artifacts and registry before continuing; no approval implied.'}
