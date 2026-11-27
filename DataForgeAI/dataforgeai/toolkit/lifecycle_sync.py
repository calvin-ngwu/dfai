"""Read-only repository and environment observations, with explicit coverage."""
import hashlib, json
from pathlib import Path, PurePosixPath
from collections import defaultdict
import da
from lifecycle import digest, req, now, tablemap
from lineage_sql import audit

def repository(reg,model,ref='WORKTREE',sql_dir='models',manifest=None,previous=None):
    root=reg.root;directory=da.safe_path(root,sql_dir);rel=directory.relative_to(root).as_posix();files={};diagnostics=[];commit=None
    def git(args):
        p=reg.git(args);req(p.returncode==0,'Git read failed: '+p.stderr.decode(errors='replace'));return p.stdout
    if ref=='WORKTREE':
        p=reg.git(['rev-parse','HEAD']);commit=p.stdout.decode().strip() if p.returncode==0 else None
        req(directory.is_dir(),'SQL directory missing: '+rel)
        for f in sorted(directory.rglob('*.sql')):
            if f.is_symlink() or not f.resolve().is_relative_to(root):continue
            files[f.relative_to(root).as_posix()]=f.read_bytes()
    else:
        req(not ref.startswith('-'),'Invalid Git ref');commit=git(['rev-parse','--verify',ref+'^{commit}']).decode().strip()
        for path in git(['ls-tree','-r','--name-only','-z',commit,'--',rel]).decode().split('\0'):
            if path.endswith('.sql'):files[path]=git(['show',commit+':'+path])
    by_name=defaultdict(list);known=tablemap(model)
    for path in files:
        name=PurePosixPath(path).stem
        if name in known:by_name[name].append(path)
        else:diagnostics.append('Unmatched SQL file: '+path)
    sources={}
    for name,paths in by_name.items():
        if len(paths)>1:diagnostics.append('Ambiguous SQL files for '+name);continue
        p=paths[0];raw=files[p];sources[name]={'sql':raw.decode('utf-8'),'path':p,'sha256':hashlib.sha256(raw).hexdigest()}
    if manifest:
        p=da.safe_path(root,manifest);raw=p.read_bytes() if ref=='WORKTREE' else git(['show',commit+':'+p.relative_to(root).as_posix()]);mf=json.loads(raw);candidates=defaultdict(list)
        for uid,node in mf.get('nodes',{}).items():
            if node.get('resource_type')!='model':continue
            name=node.get('name');sql=node.get('compiled_code') or node.get('compiled_sql')
            if name not in known:diagnostics.append('Unmatched dbt model: '+str(name));continue
            if sql:candidates[name].append((uid,sql))
            else:diagnostics.append('No compiled SQL in manifest: '+str(name))
        for name,items in candidates.items():
            if len(items)>1:diagnostics.append('Ambiguous dbt model: '+name);continue
            uid,sql=items[0];sources[name]={'sql':sql,'path':manifest+'#'+uid,'sha256':hashlib.sha256(sql.encode()).hexdigest()}
    # Audit only actual scanned SQL, never fallback to canonical snippets.
    m=__import__('copy').deepcopy(model)
    for t in m['tables']:t['sql']=''
    hashes={k:hashlib.sha256(v).hexdigest() for k,v in files.items()};old=(previous or {}).get('files',{});mf=digest(model);prior=(previous or {})
    cached={r['target']:r for r in prior.get('audit',{}).get('reports',[])} if prior.get('model_hash')==mf else {};reused=[];reports=[]
    for k,v in sources.items():
        oldr=cached.get(k)
        if oldr and oldr.get('source_sha256')==v['sha256'] and oldr.get('source')==v['path']:reports.append(oldr);reused.append(k)
        else:reports.extend(audit(m,{k:v})['reports'])
    result={'reports':reports,'source_diagnostics':diagnostics,'status':'REVIEW_REQUIRED' if diagnostics or any(r['diagnostics'] or r['not_declared'] or r['not_extracted'] or r['table_inputs_difference'] for r in reports) else 'EXTRACTED','scope':'Mapped repository SQL only; no physical schema or execution proof.'}
    return {'ref':ref,'commit':commit,'sql_dir':rel,'manifest':manifest,'captured_at':now(),'model_hash':mf,'files':hashes,'changes':{'added':sorted(hashes.keys()-old.keys()),'removed':sorted(old.keys()-hashes.keys()),'modified':sorted(k for k in hashes.keys()&old.keys() if hashes[k]!=old[k])},'mapped':sorted(sources),'code_comparison':[{ 'dataset':k,'status':'TEXT_MATCH' if v['sql'].strip()==known[k]['sql'].strip() else 'TEXT_DIFFERENCE', 'file':v['path']} for k,v in sorted(sources.items())],'unknown':sorted(set(known)-set(sources)),'reused':sorted(reused),'audit':result}

def environment(model,metadata,env):
    req(isinstance(metadata.get('complete'),bool),'complete boolean required');scope=metadata['scope'];req(isinstance(scope,list) and all(isinstance(x,str) for x in scope) and len(set(scope))==len(scope),'Invalid scope');A=tablemap(model);req(set(scope)<=set(A),'Unknown expected scope dataset');observed={}
    for t in metadata['datasets']:
        k=t['id'];req(isinstance(k,str) and k not in observed,'Duplicate observed ID');cols={}
        for c in t['columns']:
            req(isinstance(c['name'],str) and isinstance(c['type'],str) and c['name'] not in cols,'Invalid observed column');cols[c['name']]=c['type']
        observed[k]={'columns':cols,'physical_name':t.get('physical_name')}
    rows=[]
    for k in sorted(A.keys()|observed.keys()):
        if k not in A:rows.append({'dataset':k,'status':'UNEXPECTED_OBSERVATION','details':[]});continue
        if k not in observed:rows.append({'dataset':k,'status':'MISSING' if metadata['complete'] and k in scope else 'UNKNOWN','details':[]});continue
        x=A[k];C={c.get('physical_name',c['name']):c['type'] for c in x['columns']};D=observed[k]['columns'];details=[]
        for c in sorted(C.keys()|D.keys()):
            if c not in C:details.append({'column':c,'status':'UNEXPECTED_COLUMN','observed':D[c]})
            elif c not in D:details.append({'column':c,'status':'MISSING_COLUMN' if metadata['complete'] and k in scope else 'UNKNOWN_COLUMN','expected':C[c]})
            elif C[c].casefold()!=D[c].casefold():details.append({'column':c,'status':'TYPE_DIFFERENCE','expected':C[c],'observed':D[c]})
        if x.get('physical_name') and observed[k]['physical_name'] and x['physical_name']!=observed[k]['physical_name']:details.append({'status':'PHYSICAL_NAME_DIFFERENCE','expected':x['physical_name'],'observed':observed[k]['physical_name']})
        status='DIFFERENCE' if any(d['status']!='UNKNOWN_COLUMN' for d in details) else 'UNKNOWN' if details else 'SCHEMA_MATCH' if metadata['complete'] and k in scope else 'PARTIAL_MATCH'
        rows.append({'dataset':k,'status':status,'details':details})
    return {'environment':env,'source_captured_at':metadata.get('captured_at'),'complete':metadata['complete'],'scope':scope,'datasets':rows,'model_hash':digest(model),'metadata':{'complete':metadata['complete'],'scope':scope,'captured_at':metadata.get('captured_at'),'datasets':[{'id':k,'columns':[{'name':c,'type':typ} for c,typ in v['columns'].items()],**({'physical_name':v['physical_name']} if v['physical_name'] else {})} for k,v in sorted(observed.items())]},'note':'Literal type comparison only; schemas do not establish transformation or deployment equivalence.'}

def git_status(reg,remote=None,branch=None,fetch=False):
    """Compare local refs; fetch only an explicitly named branch into a remote-tracking ref."""
    def call(args,required=True):
        p=reg.git(args)
        if required:req(p.returncode==0,'Git operation failed: '+p.stderr.decode(errors='replace'))
        return p.stdout.decode(errors='replace').strip() if p.returncode==0 else None
    head=call(['rev-parse','--verify','HEAD']);local_branch=call(['branch','--show-current']);dirty=call(['status','--porcelain','--untracked-files=normal'])
    if remote or branch:
        req(remote and branch,'Both --remote and --branch required');req(remote in call(['remote']).splitlines() and not remote.startswith('-'),'Unknown remote')
        req(not branch.startswith('-') and call(['check-ref-format','refs/heads/'+branch],False) is not None,'Invalid branch')
        tracking='refs/remotes/'+remote+'/'+branch;req(call(['check-ref-format',tracking],False) is not None,'Invalid tracking ref')
        if fetch:call(['fetch','--no-tags','--no-recurse-submodules',remote,'refs/heads/'+branch+':'+tracking])
    else:
        req(not fetch,'Explicit remote and branch required for fetch');tracking=call(['rev-parse','--symbolic-full-name','@{upstream}'],False)
    tip=call(['rev-parse','--verify',tracking+'^{commit}'],False) if tracking else None;counts=call(['rev-list','--left-right','--count',head+'...'+tip],False) if tip else None
    ahead,behind=map(int,counts.split()) if counts else (None,None)
    return {'head':head,'branch':local_branch,'dirty':bool(dirty),'tracking_ref':tracking,'tracking_commit':tip,'ahead':ahead,'behind':behind,'fetched':fetch,'checked_at':now(),'note':'Ahead/behind uses local remote-tracking refs; no pull, merge or checkout.'}
