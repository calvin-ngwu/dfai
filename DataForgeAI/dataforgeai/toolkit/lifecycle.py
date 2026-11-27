"""File-based lifecycle registry. No database or network access."""
import copy, hashlib, json, os, re, subprocess, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import da

def now(): return datetime.now(timezone.utc).isoformat()
def encoded(x): return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def digest(x): return hashlib.sha256(encoded(x).encode()).hexdigest()
def clean_model(m):
    m=copy.deepcopy(m);m.pop("revision",None);return m
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def write(p,x): da.atomic_write(p,json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def req(ok,msg): da.require(ok,msg)
def label(x):
    req(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}',x) and x not in ('latest-approved','HEAD'), 'Invalid or reserved identifier: '+str(x)); return x

def keyed(items, fn):
    out={}
    for x in items:
        k=fn(x);req(k not in out,'Duplicate identity: '+k);out[k]=x
    return out

def fingerprints(m,root):
    return {path:hashlib.sha256(da.safe_path(root,path).read_bytes()).hexdigest() for path in sorted({e['document'] for e in m['evidence']}|{a['path'] for a in m.get('artifacts',[])})}
def tablemap(m): return keyed(m['tables'],lambda t:t['id'])
def edgekey(e): return encoded([e['source'],e['target'],e.get('kind'),e.get('expression')])
def colmap(t): return keyed(t['columns'],lambda c:c['name'])

def diff(a,b):
    A,B=tablemap(a),tablemap(b);changes=[];affected=set();breaking=[]
    def change(kind,path,before,after,ids=(),risk=False):
        c={'kind':kind,'path':path,'before':before,'after':after,'datasets':sorted(set(ids)),'potentially_breaking':risk};changes.append(c);affected.update(ids)
        if risk:breaking.append(path)
    for k in sorted(A.keys()|B.keys()):
        if k not in A:change('ADD','tables/'+k,None,B[k],[k]);continue
        if k not in B:change('REMOVE','tables/'+k,A[k],None,[k],True);continue
        x,y=A[k],B[k];C,D=colmap(x),colmap(y)
        for c in sorted(C.keys()|D.keys()):
            if C.get(c)==D.get(c):continue
            old,new=C.get(c),D.get(c);risk=old is not None and (new is None or any(old.get(f)!=new.get(f) for f in ('type','nullable','physical_name','key','expression')))
            change('ADD' if old is None else 'REMOVE' if new is None else 'UPDATE',f'tables/{k}/columns/{c}',old,new,[k],risk)
        if [c for c in C if c in D]!=[c for c in D if c in C]:change('UPDATE',f'tables/{k}/column_order',list(C),list(D),[k],True)
        for f in sorted((x.keys()|y.keys())-{'columns','id'}):
            if (f in x)!=(f in y) or x.get(f)!=y.get(f):change('UPDATE',f'tables/{k}/{f}',x.get(f),y.get(f),[k],f in ('grain','keys','physical_name','layer','inputs','sql','historization','materialization'))
    for field in ('table_edges','column_edges','relationships'):
        X,Y=keyed(a[field],edgekey),keyed(b[field],edgekey)
        for k in sorted(X.keys()|Y.keys()):
            if X.get(k)==Y.get(k):continue
            e=X.get(k) or Y[k];ids=[e['source'].split('.')[0],e['target'].split('.')[0]]
            change('ADD' if k not in X else 'REMOVE' if k not in Y else 'UPDATE',field+'/'+k,X.get(k),Y.get(k),ids,k in X)
    for f in sorted((a.keys()|b.keys())-{'tables','table_edges','column_edges','relationships','revision','status'}):
        if (f in a)!=(f in b) or a.get(f)!=b.get(f):change('UPDATE',f,a.get(f),b.get(f))
    adj={}
    for e in a['table_edges']+b['table_edges']:adj.setdefault(e['source'],set()).add(e['target'])
    downstream=set(affected);q=list(affected)
    while q:
        for n in adj.get(q.pop(),()):
            if n not in downstream:downstream.add(n);q.append(n)
    statuses={k:('ADDED' if k not in A else 'REMOVED' if k not in B else 'MODIFIED' if k in affected else 'UNCHANGED') for k in sorted(A.keys()|B.keys())}
    return {'changes':changes,'datasets':statuses,'affected':sorted(affected),'downstream_impact':sorted(downstream-affected),'potentially_breaking':breaking}

def scope_check(a,b,p):
    d=diff(a,b);A,B=tablemap(a),tablemap(b);allowed=set(p['datasets']);layers=set(p['layers'])
    for k in d['affected']:
        t=B.get(k,A.get(k));req(k in allowed or all(v['layer'] in layers for v in (A.get(k),B.get(k)) if v is not None),'Out of scope dataset: '+k)
        if k not in A:req(p['allow_new'],'New datasets not allowed: '+k)
        if k not in B:req(p['allow_delete'],'Dataset deletion not allowed: '+k)
    for c in d['changes']:
        req(c['datasets'] or p['allow_global'],'Global change not allowed: '+c['path'])
        if c['kind']=='REMOVE' and '/columns/' in c['path']:req(p['allow_column_delete'],'Column deletion not allowed: '+c['path'])
    req(p['allow_breaking'] or not d['potentially_breaking'],'Potentially breaking change requires permission: '+', '.join(d['potentially_breaking'][:5]))
    return d

MISSING=object()
def merge(base,ours,theirs):
    conflicts=[]
    def rec(b,o,t,path):
        if o==t:return o
        if o==b:return t
        if t==b:return o
        if all(isinstance(x,dict) for x in (b,o,t)):
            r={}
            for k in sorted(b.keys()|o.keys()|t.keys()):
                v=rec(b.get(k,MISSING),o.get(k,MISSING),t.get(k,MISSING),path+'/'+k)
                if v is not MISSING:r[k]=v
            return r
        if all(isinstance(x,list) for x in (b,o,t)):
            f=path.rsplit('/',1)[-1];fn={'tables':lambda x:x['id'],'columns':lambda x:x['name'],'table_edges':edgekey,'column_edges':edgekey,'relationships':edgekey}.get(f)
            if fn:
                bm,om,tm=(keyed(x,fn) for x in (b,o,t));r=rec(bm,om,tm,path);order=list(dict.fromkeys([*bm,*om,*tm]));return [r[k] for k in order if k in r]
        conflicts.append(path);return o
    out=rec(base,ours,theirs,'');return out,conflicts

class Registry:
    def __init__(self,root):
        self.root=Path(root).resolve();self.base=self.root/'dataforgeai';self.dir=self.base/'registry';self.state_path=da.safe_path(self.root,'dataforgeai/registry/state.json')
        req(self.dir.resolve().is_relative_to(self.root),'Registry escapes repository')
    @contextmanager
    def lock(self):
        self.dir.mkdir(parents=True,exist_ok=True);p=self.dir/'write.lock'
        try:fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        except FileExistsError:raise ValueError('Registry locked; investigate stale write.lock before removal')
        try:
            with os.fdopen(fd,'w') as f:f.write(str(os.getpid()))
            yield
        finally:p.unlink(missing_ok=True)
    def state(self):
        s=read(self.state_path);req(s['schema']==1,'Unsupported registry schema');return s
    def store(self,kind,value):
        h=digest(value);p=da.safe_path(self.root,'dataforgeai/registry/'+kind+'/'+h+'.json')
        if p.exists():req(digest(read(p))==h,'Immutable object corrupted: '+h)
        else:write(p,value)
        return h
    def get(self,kind,h):
        req(isinstance(h,str) and re.fullmatch('[0-9a-f]{64}',h),'Invalid hash');v=read(da.safe_path(self.root,'dataforgeai/registry/'+kind+'/'+h+'.json'));req(digest(v)==h,'Integrity error: '+h);return v
    def resolve(self,s,ref):
        if ref=='latest-approved':return s['latest']
        if ref in s['baselines']:return s['baselines'][ref]
        if ref.endswith(':latest'):return s['workspaces'][ref[:-7]]['head']
        req(ref in s['revisions'],'Unknown revision: '+ref);return ref
    def model(self,h):
        r=self.get('revisions',h);m={k:self.get('objects',v) for k,v in r['properties'].items()};m['tables']=[self.get('objects',v) for v in r['tables']];req(digest(m)==r['model_hash'],'Model hash mismatch');return m
    def git(self,args):
        p=subprocess.run(['git','-C',str(self.root),*args],capture_output=True,check=False);return p
    def revision(self,s,m,parents,workspace,requirements,message,author='local',historical=False):
        m=clean_model(m);report=da.validate(m,self.root,historical=historical)
        g=self.git(['rev-parse','HEAD']);commit=g.stdout.decode().strip() if g.returncode==0 else None;branch=self.git(['branch','--show-current']);dirty=self.git(['status','--porcelain','--untracked-files=normal'])
        r={'schema':1,'parents':parents,'workspace':workspace,'requirements':requirements,'message':message,'author':author,'created_at':now(),'git_commit':commit,'git_branch':branch.stdout.decode().strip() if branch.returncode==0 else None,'git_dirty':bool(dirty.stdout) if dirty.returncode==0 else None,'model_hash':digest(m),'file_fingerprints':fingerprints(m,self.root),'validation':report,'tables':[self.store('objects',t) for t in m['tables']],'properties':{k:self.store('objects',v) for k,v in m.items() if k!='tables'}}
        h=self.store('revisions',r);s['revisions'].append(h);return h
    def init(self,m,version,reviewer):
        label(version);req(reviewer.strip(),'Reviewer required')
        with self.lock():
            req(not self.state_path.exists(),'Registry already initialized');s={'schema':1,'latest':None,'baselines':{},'revisions':[],'workspaces':{},'approvals':{},'observations':[]}
            h=self.revision(s,m,[],None,[],'Initial approved baseline',reviewer);s['latest']=h;s['baselines'][version]=h;s['approvals'][h]={'reviewer':reviewer,'at':now(),'base':None};write(self.state_path,s);return h
    def candidate(self,w):return da.safe_path(self.root,'dataforgeai/workspaces/'+label(w)+'/candidate.json')
    def create(self,w,base,requirements,policy,mode='extend'):
        label(w);req(requirements and all(x.strip() for x in requirements),'Requirement required');req(policy['datasets'] or policy['layers'] or policy['allow_global'],'Explicit scope required')
        with self.lock():
            s=self.state();req(w not in s['workspaces'] and not self.candidate(w).parent.exists(),'Workspace already exists');h=self.resolve(s,base);m=self.model(h);req(set(policy['layers'])<=set(m['layers']) or policy['allow_global'],'Unknown allowed layer');write(self.candidate(w),m);(self.candidate(w).parent/'proposed').mkdir(exist_ok=True);da.atomic_write(self.candidate(w).parent/'requirements.md','# '+w+'\n\n'+'\n'.join('- '+v for v in requirements)+'\n');s['workspaces'][w]={'base':h,'original_base':h,'head':h,'requirements':requirements,'policy':policy,'mode':mode};write(self.state_path,s);return h
    def save(self,w,m,expected,message,author='local'):
        req(message.strip(),'Revision message required');m=clean_model(m)
        with self.lock():
            s=self.state();x=s['workspaces'][w];req(x['head']==expected,'Stale workspace head');req(not x.get('promoted'),'Workspace already promoted; create a new workspace');base_model=self.model(x['base']);req(m['status']==base_model['status'],'Model status is legacy; use registry approval commands');d=scope_check(base_model,m,x['policy']);prior=self.model(expected);fp=fingerprints(m,self.root);oldfp=self.get('revisions',expected)['file_fingerprints'];req(diff(prior,m)['changes'] or fp!=oldfp,'No semantic or referenced file changes to save');basefp=self.get('revisions',x['base'])['file_fingerprints'];req(x['policy']['allow_global'] or all(fp[k]==basefp[k] for k in fp.keys()&basefp.keys()),'Referenced file content changed; explicit global scope required');h=self.revision(s,m,[expected],w,x['requirements'],message,author);x['head']=h;write(self.state_path,s);return {'revision':h,'diff':d}
    def approve(self,ref,reviewer):
        req(reviewer.strip(),'Reviewer required')
        with self.lock():
            s=self.state();h=self.resolve(s,ref);r=self.get('revisions',h);w=r['workspace'];req(w and not s['workspaces'][w].get('promoted') and s['workspaces'][w]['head']==h,'Only current saved workspace head can be approved');da.validate(self.model(h),self.root);req(fingerprints(self.model(h),self.root)==r['file_fingerprints'],'Referenced evidence or artifact changed; save a new revision');s['approvals'][h]={'reviewer':reviewer,'at':now(),'base':s['workspaces'][w]['base']};write(self.state_path,s);return h
    def promote(self,w,version,expected_base,expected_head):
        label(version)
        with self.lock():
            s=self.state();x=s['workspaces'][w];h=x['head'];req(not x.get('promoted'),'Already promoted');req(s['latest']==expected_base==x['base'] and h==expected_head,'Stale baseline or workspace head; rebase and review');req(version not in s['baselines'],'Baseline label exists');req(h in s['approvals'] and s['approvals'][h]['base']==x['base'],'Exact head requires approval');req(h!=x['base'],'No workspace revision');req(digest(clean_model(read(self.candidate(w))))==digest(self.model(h)),'Unsaved candidate differs from approved head');da.validate(self.model(h),self.root);req(fingerprints(self.model(h),self.root)==self.get('revisions',h)['file_fingerprints'],'Referenced evidence or artifact changed after revision');scope_check(self.model(x['base']),self.model(h),x['policy']);s['baselines'][version]=h;s['latest']=h;x['promoted']=version;write(self.state_path,s);return h
    def rebase(self,w,base,expected):
        with self.lock():
            s=self.state();x=s['workspaces'][w];req(not x.get('promoted') and x['head']==expected,'Stale or promoted workspace');req(digest(clean_model(read(self.candidate(w))))==digest(self.model(expected)),'Unsaved candidate; save or export first');new=self.resolve(s,base);req(new!=x['base'],'Already based on requested revision');m,conflicts=merge(self.model(x['base']),self.model(expected),self.model(new));req(not conflicts,'Merge conflicts: '+', '.join(conflicts));scope_check(self.model(new),m,x['policy']);h=self.revision(s,m,[expected,new],w,x['requirements'],'Rebase onto '+new);x.update(base=new,head=h);write(self.state_path,s);write(self.candidate(w),m);return h
    def restore(self,w,ref,expected):
        s=self.state();m=self.model(self.resolve(s,ref));req(digest(clean_model(read(self.candidate(w))))==digest(self.model(expected)),'Unsaved candidate; save or export first');r=self.save(w,m,expected,'Restore design from '+ref);write(self.candidate(w),m);return r
    def verify(self):
        s=self.state();known=set(s['revisions']);req(len(known)==len(s['revisions']),'Duplicate revisions');req(s['latest'] in s['baselines'].values(),'Latest is not baseline')
        seen=set()
        for h in s['revisions']:
            r=self.get('revisions',h);req(all(p in seen for p in r['parents']),'Missing parent or invalid revision order');da.validate(self.model(h),self.root,historical=True);seen.add(h)
        for h,a in s['approvals'].items():req(h in known and (a['base'] is None or a['base'] in known) and a['reviewer'].strip(),'Invalid approval record')
        for h in s['baselines'].values():req(h in known and h in s['approvals'],'Invalid baseline')
        for w,x in s['workspaces'].items():req(x['base'] in known and x['head'] in known,'Invalid workspace refs: '+w)
        for o in s['observations']:req(self.get('observations',o)['revision'] in known,'Unknown observation revision')
        return {'status':'PASS','revisions':len(known),'objects':len(list((self.dir/'objects').glob('*.json'))),'observations':len(s['observations'])}
    def patch(self,w,expected,patch):
        """Stage a scoped declarative patch without touching registry head."""
        with self.lock():
            s=self.state();x=s['workspaces'][w];req(not x.get('promoted') and x['head']==expected,'Stale or promoted workspace');m=self.model(expected);req(digest(clean_model(read(self.candidate(w))))==digest(m),'Unsaved candidate; save or export first');req(set(patch)<= {'upsert_tables','remove_tables','replace_incoming','globals'},'Unknown patch keys');tables=tablemap(m)
            for t in patch.get('upsert_tables',[]):tables[t['id']]=t
            for k in patch.get('remove_tables',[]):req(k in tables,'Unknown removal: '+k);del tables[k]
            m['tables']=list(tables.values())
            for target,edges in patch.get('replace_incoming',{}).items():
                req(set(edges)<= {'table_edges','column_edges'},'Invalid incoming edge fields')
                for field in ('table_edges','column_edges'):
                    if field not in edges:continue
                    req(all(e['target'].split('.')[0]==target for e in edges[field]),'Incoming edge target mismatch');m[field]=[e for e in m[field] if e['target'].split('.')[0]!=target]+edges[field]
            for k,v in patch.get('globals',{}).items():
                req(k not in ('tables','table_edges','column_edges','revision','status'),'Protected global patch field');m[k]=v
            da.validate(m,self.root);d=scope_check(self.model(x['base']),m,x['policy']);write(self.candidate(w),m);return d
    def observe(self,kind,ref,report):
        with self.lock():
            s=self.state();h=self.resolve(s,ref);o={'kind':kind,'revision':h,'captured_at':now(),'report':report};oid=self.store('observations',o);s['observations'].append(oid);write(self.state_path,s);return oid
