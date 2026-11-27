"""Repository-local, read-only metadata validator and static workbench publisher."""
import argparse, hashlib, json, os, re, sys, tempfile
from collections import defaultdict, deque
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'dataforgeai'
ID = re.compile(r'^[A-Za-z_][A-Za-z0-9_-]*$')

def require(ok, msg):
    if not ok: raise ValueError(msg)

def safe_path(root, name):
    require(isinstance(name,str) and name and not Path(name).is_absolute(), 'Expected repository-relative path')
    p=(root/name).resolve(); require(p.is_relative_to(root.resolve()), 'Path escapes repository: '+name); return p

def validate(m, root=ROOT, historical=False):
    require(m['status'] in ('PROPOSED','REVIEWED'), 'Invalid design status')
    require(isinstance(m['project'],str) and m['project'].strip() and isinstance(m['grain'],str) and m['grain'].strip(), 'Project and grain required')
    layers=m['layers']; require(isinstance(layers,list) and layers and all(isinstance(x,str) and ID.fullmatch(x) for x in layers) and len(set(layers))==len(layers), 'Invalid or duplicate layers')
    tables={}; cols=set(); warnings=[]; edgekeys=set(); graph=defaultdict(list); indegree={}
    for t in m['tables']:
        n=t['id']; require(isinstance(n,str) and ID.fullmatch(n) and n not in tables, 'Invalid or duplicate dataset: '+str(n)); require(t['layer'] in layers, 'Unknown layer: '+n)
        require(isinstance(t['description'],str) and isinstance(t['sql'],str) and isinstance(t['inputs'],list) and len(set(t['inputs']))==len(t['inputs']), 'Invalid dataset fields: '+n)
        tables[n]=t; indegree[n]=0
        require(t['columns'], 'Missing columns: '+n)
        for c in t['columns']:
            k=c['name']; require(isinstance(k,str) and ID.fullmatch(k) and n+'.'+k not in cols, 'Invalid or duplicate column: '+n+'.'+str(k)); require(isinstance(c['type'],str) and c['type'].strip() and isinstance(c['expression'],str), 'Invalid column metadata: '+n+'.'+k); cols.add(n+'.'+k)
        if not t.get('evidence_ids'): warnings.append('Dataset lacks explicit evidence IDs: '+n)
    require(tables, 'At least one dataset required')
    for e in m['table_edges']:
        a,b=e['source'],e['target']; require(a in tables and b in tables and a!=b and (a,b) not in edgekeys, 'Invalid or duplicate table edge: '+str(e)); edgekeys.add((a,b)); graph[a].append(b); indegree[b]+=1
        if layers.index(tables[a]['layer'])>layers.index(tables[b]['layer']): warnings.append('Reverse layer dependency requires review: '+a+' -> '+b)
    declared={(a,b) for b,t in tables.items() for a in t['inputs']}; require(declared==edgekeys,'Table edges must equal dataset inputs')
    queue=deque(sorted(x for x in indegree if not indegree[x])); order=[]
    while queue:
        a=queue.popleft(); order.append(a)
        for b in graph[a]:
            indegree[b]-=1
            if not indegree[b]: queue.append(b)
    require(len(order)==len(tables),'Table dependency cycle')
    seen=set(); values=set()
    for e in m['column_edges']:
        a,b,k=e['source'],e['target'],e['kind']; require(a in cols and b in cols,'Dangling column edge: '+str(e)); require(k in ('VALUE','CONTROL') and isinstance(e['expression'],str),'Invalid lineage type/expression'); require((a.split('.')[0],b.split('.')[0]) in edgekeys,'Column edge must have a declared table dependency'); key=(a,b,k,e['expression']); require(key not in seen,'Duplicate column edge'); seen.add(key)
        if k=='VALUE': values.add(b)
    for t in tables.values():
        if t['inputs']:
            for c in t['columns']:
                if t['id']+'.'+c['name'] not in values and not c.get('origin') in ('CONSTANT','GENERATED','UNKNOWN'): warnings.append('No value lineage or explicit origin: '+t['id']+'.'+c['name'])
    for e in m['relationships']:
        require(e['source'] in cols and e['target'] in cols,'Dangling ER relationship')
    for key in ('conceptual_model','logical_model'):
        require(isinstance(m[key]['entities'],list) and isinstance(m[key]['relationships'],list),'Invalid '+key)
    evidence={}
    for e in m['evidence']:
        eid=e['id']; require(eid not in evidence and isinstance(eid,str) and eid,'Duplicate or missing evidence ID'); evidence[eid]=e
        p=safe_path(root,e['document']); require(isinstance(e['locator'],str) and e['locator'].strip(),'Evidence locator required'); require(historical or p.is_file(),'Missing evidence: '+e['document'])
        if e.get('sha256') and not historical: require(hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256'],'Evidence hash changed: '+e['document'])
        elif not e.get('sha256'): warnings.append('Evidence hash not recorded: '+eid)
    for t in tables.values():
        for item in [t,*t['columns']]:
            for eid in item.get('evidence_ids',[]): require(eid in evidence,'Unknown evidence ID: '+eid)
    for a in m.get('artifacts',[]):
        require(historical or safe_path(root,a['path']).is_file(),'Missing artifact: '+a['path']); require(a['status'] in ('PROPOSED','EXISTING','VALIDATED'),'Invalid artifact status')
    require(isinstance(m['assumptions'],list) and isinstance(m['tests'],list),'Assumptions and tests must be arrays')
    return {'status':'PASS_WITH_WARNINGS' if warnings else 'PASS','warnings':warnings,'topological_order':order,'datasets':len(tables),'table_edges':len(edgekeys),'column_edges':len(seen),'scope':'Structural metadata checks only; SQL semantics and evidence claims not verified.'}

def trace(m, start, direction, level):
    edges=m['column_edges' if level=='column' else 'table_edges']; universe={t['id'] for t in m['tables']} if level=='table' else {t['id']+'.'+c['name'] for t in m['tables'] for c in t['columns']}; require(start in universe,'Unknown node: '+start)
    a,b=('target','source') if direction=='upstream' else ('source','target'); seen={start}; queue=deque([start]); hits=[]; index=defaultdict(list)
    for e in edges: index[e[a]].append(e)
    while queue:
        for e in index[queue.popleft()]:
            hits.append(e)
            if e[b] not in seen: seen.add(e[b]); queue.append(e[b])
    return {'start':start,'direction':direction,'nodes':sorted(seen),'edges':hits}

def atomic_write(p,text):
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=p.parent,delete=False) as f: f.write(text); name=f.name
    os.replace(name,p)

def publish(m, directory, checks=None, extensions=None, historical=False):
    report=validate(m,historical=historical); m=dict(m); m.pop('revision',None); m['revision']=hashlib.sha256(json.dumps(m,sort_keys=True).encode()).hexdigest()[:16]
    data={'model':m,'validation':report,'checks':checks,'extensions':extensions or {},'sql':'\n\n'.join('-- '+t['id']+'\n'+t['sql'] for t in m['tables'] if t['sql'])}
    template=(BASE/'toolkit'/'viewer.html').read_text(encoding='utf-8'); payload=json.dumps(data,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    atomic_write(directory/'index.html',template.replace('__DATA__',payload,1)); atomic_write(directory/'validation.json',json.dumps(report,indent=2)); return report

def sample():
    from sample_engine import compile_model,run_checks
    d=BASE/'examples'; load=lambda n:json.loads((d/(n+'.json')).read_text(encoding='utf-8'))
    m=compile_model(load('source_dictionary'),load('requirements')); m['evidence']=[]
    for i,n in enumerate(('source_dictionary.json','requirements.json','business_need.md'),1):
        p=d/n; m['evidence'].append({'id':'E'+str(i),'document':p.relative_to(ROOT).as_posix(),'locator':'whole fictional example document','status':'sample reference','sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    for t in m['tables']:
        t['evidence_ids']=['E1','E2'];
        for c in t['columns']:
            if c['name']=='record_source': c['origin']='CONSTANT'
    return m,run_checks(m,load('fixtures'))

def serve(directory,port):
    require((directory/'index.html').is_file(),'Build the workbench first')
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get('Host') not in (f'127.0.0.1:{port}',f'localhost:{port}'): self.send_error(403); return
            revision_path=re.fullmatch(r'/revisions/[0-9a-f]{64}\.json',self.path) if directory.name=='lifecycle' else None
            if self.path not in ('/','/index.html','/validation.json') and not revision_path: self.send_error(404); return
            if revision_path:
                index=directory/'revision-index.json'
                if not index.is_file() or self.path.rsplit('/',1)[-1][:-5] not in json.loads(index.read_text(encoding='utf-8')):self.send_error(404);return
            name=self.path[1:] if revision_path or self.path=='/validation.json' else 'index.html'; path=(directory/name).resolve()
            if not path.is_relative_to(directory.resolve()) or not path.is_file():self.send_error(404);return
            body=path.read_bytes(); self.send_response(200); self.send_header('Content-Type','application/json' if name.endswith('json') else 'text/html; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    print(f'Open http://localhost:{port} (Ctrl+C to stop; refresh after rebuild)',flush=True); ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='cmd',required=True)
    for n in ('validate','build','trace'):
        s=sub.add_parser(n); s.add_argument('--model',default='dataforgeai/design/model.json')
        if n=='build': s.add_argument('--audit',action='store_true'); s.add_argument('--runtime-report'); s.add_argument('--sql-map'); s.add_argument('--sql-dir')
        if n=='trace': s.add_argument('node'); s.add_argument('--direction',choices=['upstream','downstream'],default='upstream'); s.add_argument('--level',choices=['table','column'],default='column')
    sub.add_parser('demo'); s=sub.add_parser('serve'); s.add_argument('--demo',action='store_true'); s.add_argument('--enterprise',action='store_true'); s.add_argument('--benchmark',action='store_true'); s.add_argument('--lifecycle',action='store_true'); s.add_argument('--lifecycle-demo',action='store_true'); s.add_argument('--port',type=int,default=8765)
    for n in ('extract-sql','snapshot','federate','runtime','enterprise-demo','benchmark'):
        q=sub.add_parser(n)
        if n in ('extract-sql','snapshot','runtime'):q.add_argument('--model',default='dataforgeai/design/model.json')
        if n=='extract-sql':q.add_argument('--out',default='dataforgeai/generated/sql-audit.json');q.add_argument('--sql-map');q.add_argument('--sql-dir')
        if n=='snapshot':q.add_argument('--project-id',required=True);q.add_argument('--out',required=True)
        if n=='federate':q.add_argument('--manifest',required=True);q.add_argument('--out',default='dataforgeai/generated/federated-model.json')
        if n=='runtime':q.add_argument('--events',required=True);q.add_argument('--mapping',required=True);q.add_argument('--out',default='dataforgeai/generated/runtime.json')
        if n=='benchmark':q.add_argument('--datasets',type=int,default=3000)
    from lifecycle_cli import register, run as lifecycle_run
    register(sub)
    a=p.parse_args()
    if a.cmd in ('registry','workspace','revision','compare','baseline','sync','drift','lifecycle-build','lifecycle-demo'):
        print(json.dumps(lifecycle_run(a),indent=2));return
    if a.cmd in ('extract-sql','snapshot','federate','runtime','enterprise-demo','benchmark'):
        from enterprise_cli import run
        print(json.dumps(run(a),indent=2));return
    if a.cmd=='serve': serve(BASE/'generated'/('lifecycle-demo' if a.lifecycle_demo else 'lifecycle' if a.lifecycle else 'benchmark' if a.benchmark else 'enterprise' if a.enterprise else 'demo' if a.demo else 'site'),a.port); return
    if a.cmd=='demo':
        from lineage_sql import audit
        m,checks=sample(); result=publish(m,BASE/'generated'/'demo',checks,{'sql_audit':audit(m)}); result['synthetic_checks']=checks['tests']
    else:
        m=json.loads(safe_path(ROOT,a.model).read_text(encoding='utf-8')); result=validate(m)
        if a.cmd=='build':
            from lineage_sql import audit,collect_sources
            ext={}
            if a.audit or a.sql_map or a.sql_dir:
                sources,diagnostics=collect_sources(ROOT,m,a.sql_map,a.sql_dir);ext['sql_audit']=audit(m,sources,diagnostics)
            if a.runtime_report:
                ext['runtime']=json.loads(safe_path(ROOT,a.runtime_report).read_text(encoding='utf-8'))
                require(ext['runtime'].get('model_sha256')==hashlib.sha256(json.dumps(m,sort_keys=True).encode()).hexdigest(),'Runtime report belongs to a different model; reimport events')
            result=publish(m,BASE/'generated'/'site',extensions=ext)
        if a.cmd=='trace': result=trace(m,a.node,a.direction,a.level)
    print(json.dumps(result,indent=2))
if __name__=='__main__':
    try: main()
    except (ValueError,KeyError,TypeError,OSError,AttributeError) as e: sys.exit('ERROR: '+str(e))
