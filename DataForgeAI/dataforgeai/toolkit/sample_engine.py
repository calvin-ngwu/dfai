"""Documentation-first compiler. No data connection or AI required for structured input."""
import re, hashlib, json, sqlite3
from collections import defaultdict, deque

LAYERS = ['source','bronze','silver','raw_vault','business_vault','gold']
TYPES={'TEXT','INTEGER','REAL','NUMERIC','BLOB'}
RESERVED=set('select from where join on as group order by table view create drop insert update delete index primary foreign key references null is in and or not limit offset union having case when then else end distinct values into check constraint default unique with recursive window over left right full inner outer cross natural using desc asc collate alter add exists except intersect returning transaction commit rollback between like glob escape true false filter match do replace current_date current_time current_timestamp cast generated rowid'.split())
IDENT=re.compile(r'^[a-z][a-z0-9_]{0,62}$')
def ident(s):
    if not isinstance(s,str) or not IDENT.fullmatch(s) or s in RESERVED: raise ValueError(f'Invalid identifier: {s!r}')
    return s

def validate_input(dictionary, req):
    if not isinstance(dictionary,dict) or not isinstance(req,dict): raise ValueError('Expected JSON objects')
    sources=dictionary['sources']; dims=req['dimensions']; measures=req['measures']
    if not isinstance(sources,list) or not 1<=len(sources)<=20 or not isinstance(dims,list) or not isinstance(measures,list): raise ValueError('Expected 1–20 sources and arrays for dimensions/measures')
    if req['architecture']!='lakehouse_vault_star': raise ValueError('Only lakehouse_vault_star is implemented')
    if not isinstance(req['project'],str) or not req['project'].strip() or not isinstance(req['grain'],str) or not req['grain'].strip(): raise ValueError('Project and grain required')
    by={}
    for s in sources:
        n=ident(s['name']); k=ident(s['key']); cs=s['columns']
        if n in by or not isinstance(cs,dict) or not 1<=len(cs)<=100 or k not in cs: raise ValueError('Duplicate source, invalid columns or missing key')
        for c,t in cs.items():
            ident(c)
            if t not in TYPES or c in {'hk','hashdiff','record_source','load_dts','link_hk','fact_hk','link_ref'} or c.endswith('_hk'): raise ValueError(f'Unsupported type or reserved name: {c}')
        by[n]=s
    f=by[ident(req['fact'])]; used=set(); fks=set()
    for d in dims:
        n=ident(d['source']); fk=ident(d['foreign_key'])
        if n==f['name'] or n in used or fk in fks or n not in by or fk not in f['columns'] or fk==f['key']: raise ValueError('Invalid or duplicate dimension relationship')
        if f['columns'][fk]!=by[n]['columns'][by[n]['key']]: raise ValueError('Foreign key type mismatch')
        used.add(n); fks.add(fk)
    if set(by)!=(used|{f['name']}): raise ValueError('Each source must participate as fact or dimension in this reference compiler')
    if len(set(measures))!=len(measures) or any(m not in f['columns'] or f['columns'][m] not in {'INTEGER','REAL','NUMERIC'} or m in fks or m==f['key'] for m in measures): raise ValueError('Measures must be unique numeric fact attributes')
    return by

class Builder:
    def __init__(self): self.tables={}; self.edges=[]; self.tests=[]
    def add(self,name,layer,columns,sql,inputs=(),description='',controls=()):
        if name in self.tables: raise ValueError('Generated table collision: '+name)
        self.tables[name]={'id':name,'layer':layer,'description':description,'columns':[], 'sql':sql,'inputs':list(inputs)}
        for c,t,refs,expr in columns:
            self.tables[name]['columns'].append({'name':c,'type':t,'expression':expr})
            for src,col in refs: self.edges.append({'source':src+'.'+col,'target':name+'.'+c,'kind':'VALUE','expression':expr})
            for src,col in controls: self.edges.append({'source':src+'.'+col,'target':name+'.'+c,'kind':'CONTROL','expression':'join / row selection'})
    def cols(self,t): return self.tables[t]['columns']
    def copy(self,t): return [(c['name'],c['type'],[(t,c['name'])],c['name']) for c in self.cols(t)]
    def test(self,name,sql): self.tests.append({'name':name,'sql':sql})

def compile_model(dictionary,req):
    by=validate_input(dictionary,req); b=Builder(); f=req['fact']; dims=req['dimensions']; grain=req['grain']
    for n,s in by.items():
        k=s['key']; cs=s['columns']; src='src_'+n; br='bronze_'+n; sl='silver_'+n; h='hub_'+n; sat='sat_'+n
        b.add(src,'source',[(c,t,[],c) for c,t in cs.items()], 'CREATE TABLE '+src+' ('+', '.join(c+' '+t for c,t in cs.items())+');',description='Documented source contract; no database access')
        for dest,layer,prev in [(br,'bronze',src),(sl,'silver',br)]:
            b.add(dest,layer,b.copy(prev),'SELECT '+', '.join(cs)+' FROM '+prev,[prev],description='Snapshot pass-through; production ingestion and normalization not implemented')
        hk=f"sha256_key({k})"; attrs=[c for c in cs if c!=k]; hd='sha256_key('+', '.join(attrs or [k])+')'
        b.add(h,'raw_vault',[('hk','TEXT',[(sl,k)],hk),(k,cs[k],[(sl,k)],k),('record_source','TEXT',[],repr(n))],f"SELECT DISTINCT {hk} AS hk, {k}, '{n}' AS record_source FROM {sl}",[sl],description='Hub snapshot; business key uniqueness is a prerequisite')
        # Demo uses an explicit hub lookup so actual SQL and lineage demonstrate intra-layer dependencies.
        hd='sha256_key('+', '.join('s.'+c for c in (attrs or [k]))+')'
        b.add(sat,'raw_vault',[('hk','TEXT',[(h,'hk')],'h.hk'),('hashdiff','TEXT',[(sl,c) for c in (attrs or [k])],hd)]+[(c,cs[c],[(sl,c)],'s.'+c) for c in attrs],f'SELECT h.hk AS hk, {hd} AS hashdiff'+(' , '+', '.join('s.'+c for c in attrs) if attrs else '')+f' FROM {sl} s JOIN {h} h ON s.{k}=h.{k}',[sl,h],description='Satellite snapshot with explicit hub key lookup; no load timestamp, historization or CDC',controls=[(sl,k),(h,k)])
        b.test(src+'_key_not_null',f'SELECT * FROM {src} WHERE {k} IS NULL')
        b.test(src+'_key_unique',f'SELECT {k} FROM {src} GROUP BY {k} HAVING COUNT(*) > 1')
    fs=by[f]; fk0=fs['key']; sl='silver_'+f; link='link_'+f; hs='hub_'+f; st='sat_'+f; bv='bv_'+f
    dimnames=[d['source'] for d in dims]; keycols=[('fact_hk',fk0)]+[(d['source']+'_hk',d['foreign_key']) for d in dims]
    linkexpr='sha256_key('+', '.join(k for _,k in keycols)+')'
    b.add(link,'raw_vault',[('link_hk','TEXT',[(sl,k) for _,k in keycols],linkexpr)]+[(c,'TEXT',[(sl,k)],f'sha256_key({k})') for c,k in keycols],f'SELECT DISTINCT {linkexpr} AS link_hk, '+', '.join(f'sha256_key({k}) AS {c}' for c,k in keycols)+f' FROM {sl}',[sl],description='Relationship snapshot derived from fact keys')
    for d in dims:
        n=d['source']; fk=d['foreign_key']; dk=by[n]['key']; b.test(f'{f}_{fk}_reference',f'SELECT a.{fk} FROM src_{f} a LEFT JOIN src_{n} d ON a.{fk}=d.{dk} WHERE d.{dk} IS NULL')
    attrs=[c for c in fs['columns'] if c!=fk0 and c not in {d['foreign_key'] for d in dims}]
    vcols=[(fk0,fs['columns'][fk0],[(hs,fk0)],'h.'+fk0)]+[(c,fs['columns'][c],[(st,c)],'s.'+c) for c in attrs]+[(c,'TEXT',[(link,c)],'l.'+c) for c,_ in keycols if c!='fact_hk']
    controls=[(hs,'hk'),(st,'hk'),(link,'fact_hk')]
    sql='SELECT '+', '.join(expr+' AS '+c for c,_,_,expr in vcols)+f' FROM {hs} h JOIN {st} s ON h.hk=s.hk JOIN {link} l ON h.hk=l.fact_hk'
    b.add(bv,'business_vault',vcols,sql,[hs,st,link],description='Current snapshot integration; no adjudication or currency rule inferred',controls=controls)
    for n in dimnames:
        h='hub_'+n; s='sat_'+n; key=by[n]['key']; cs=by[n]['columns']; cols=[(n+'_hk','TEXT',[(h,'hk')],'h.hk'),(key,cs[key],[(h,key)],'h.'+key)]+[(c,t,[(s,c)],'s.'+c) for c,t in cs.items() if c!=key]
        b.add('dim_'+n,'gold',cols,'SELECT '+', '.join(expr+' AS '+c for c,_,_,expr in cols)+f' FROM {h} h JOIN {s} s ON h.hk=s.hk',[h,s],description='Current dimension; not SCD2',controls=[(h,'hk'),(s,'hk')])
    gold='fact_'+f
    b.add(gold,'gold',b.copy(bv),'SELECT '+', '.join(c['name'] for c in b.cols(bv))+' FROM '+bv,[bv],description=grain)
    b.test(gold+'_grain',f'SELECT {fk0} FROM {gold} GROUP BY {fk0} HAVING COUNT(*)<>1')
    b.test(gold+'_row_count',f'SELECT 1 WHERE (SELECT COUNT(*) FROM {gold})<>(SELECT COUNT(*) FROM src_{f})')
    for m in req['measures']: b.test(gold+'_'+m+'_reconcile',f'SELECT 1 WHERE (SELECT SUM({m}) FROM {gold}) IS NOT (SELECT SUM({m}) FROM src_{f})')
    relationships=[{'source':gold+'.'+n+'_hk','target':'dim_'+n+'.'+n+'_hk','kind':'FOREIGN_KEY'} for n in dimnames]
    # Consumer-friendly detail view also demonstrates same-layer lineage and joins.
    if dimnames:
        report='report_'+f; rc=[(c['name'],c['type'],[(gold,c['name'])],'f.'+c['name']) for c in b.cols(gold)]
        joins=[]; inputs=[gold]; control=[]
        for i,n in enumerate(dimnames):
            dim='dim_'+n; alias='d'+str(i); hk=n+'_hk'; inputs.append(dim)
            joins.append(f'LEFT JOIN {dim} {alias} ON f.{hk}={alias}.{hk}')
            control.extend([(gold,hk),(dim,hk)])
            rc.extend((n+'_'+c['name'],c['type'],[(dim,c['name'])],alias+'.'+c['name']) for c in b.cols(dim) if c['name']!=hk)
        b.add(report,'gold',rc,'SELECT '+', '.join(expr+' AS '+c for c,_,_,expr in rc)+' FROM '+gold+' f '+' '.join(joins),inputs,description='Denormalized claim-grain consumption view; same-layer fact and dimension dependencies',controls=control)
        b.test(report+'_row_count',f'SELECT 1 WHERE (SELECT COUNT(*) FROM {report})<>(SELECT COUNT(*) FROM {gold})')
    table_edges=[{'source':a,'target':t['id']} for t in b.tables.values() for a in t['inputs']]
    # Dependencies are derivation edges; ER relationships separate (not DAG inputs).
    model={'project':req['project'],'grain':grain,'architecture':req['architecture'],'layers':LAYERS,'tables':list(b.tables.values()),'table_edges':table_edges,'column_edges':b.edges,'relationships':relationships,'tests':b.tests,'evidence':[{'document':n,'status':'declared evidence reference; contents not independently verified'} for n in sorted({str(x.get('evidence','source dictionary contract')) for x in by.values()}|{str(req.get('evidence','requirements contract'))})], 'assumptions':['Snapshot only; no historical Data Vault loads or SCD2','All keys are non-null and source-grain unique; referential integrity required','Hash algorithm is demo-only, no production cross-engine hash contract','Business rules beyond supplied measures and grain need approval','No production metadata or records were accessed'],'requirements':req,'dictionary':dictionary,'status':'PROPOSED'}
    model['conceptual_model']={'entities':[{'name':n,'role':'event' if n==f else 'business entity'} for n in by], 'relationships':[{'from':f,'to':d['source'],'cardinality':'many-to-one (proposed; source grain and FK checks required)'} for d in dims]}
    model['logical_model']={'entities':[{'name':n,'business_key':s['key'],'attributes':[{'name':c,'type':t} for c,t in s['columns'].items()]} for n,s in by.items()], 'relationships':[{'from':f+'.'+d['foreign_key'],'to':d['source']+'.'+by[d['source']]['key'],'cardinality':'many-to-one'} for d in dims], 'grain':grain,'measures':req['measures']}
    model['revision']=hashlib.sha256(json.dumps(model,sort_keys=True).encode()).hexdigest()[:16]
    validate_graph(model)
    return model

def validate_graph(model):
    tables={t['id']:t for t in model['tables']}; cols={t['id']+'.'+c['name'] for t in tables.values() for c in t['columns']}
    for t in tables.values():
        names=[c['name'] for c in t['columns']]
        if len(names)!=len(set(names)): raise ValueError('Duplicate generated columns in '+t['id'])
    graph=defaultdict(list); indegree={t:0 for t in tables}
    for e in model['table_edges']:
        a,z=e['source'],e['target']
        if a not in tables or z not in tables: raise ValueError('Dangling table dependency')
        if LAYERS.index(tables[a]['layer'])>LAYERS.index(tables[z]['layer']): raise ValueError('Layer order violation')
        graph[a].append(z); indegree[z]+=1
    q=deque(t for t in indegree if not indegree[t]); seen=[]
    while q:
        n=q.popleft(); seen.append(n)
        for z in graph[n]:
            indegree[z]-=1
            if not indegree[z]: q.append(z)
    if len(seen)!=len(tables): raise ValueError('Dependency cycle')
    for e in model['column_edges']:
        if e['source'] not in cols or e['target'] not in cols: raise ValueError('Dangling column edge')
        if e['source'].split('.')[0] not in tables[e['target'].split('.')[0]]['inputs']: raise ValueError('Column dependency absent from table inputs')
    return seen

def script(model):
    by={t['id']:t for t in model['tables']}; return '\n\n'.join('-- '+by[n]['description'].replace('\n',' ').replace('\r',' ')+'\n'+(by[n]['sql'] if by[n]['layer']=='source' else f'CREATE VIEW {n} AS\n'+by[n]['sql']+';') for n in validate_graph(model))+'\n'

def connection():
    conn=sqlite3.connect(':memory:')
    def sha(*args): return hashlib.sha256(json.dumps(args,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    conn.create_function('sha256_key',-1,sha,deterministic=True); return conn

def run_checks(model,fixtures):
    conn=connection()
    try:
        conn.executescript(script(model)); by={s['name']:s for s in model['dictionary']['sources']}
        for n,rows in fixtures.items():
            if n not in by: raise ValueError('Unknown fixture table')
            cols=list(by[n]['columns']); conn.executemany('INSERT INTO src_'+n+' ('+', '.join(cols)+') VALUES ('+', '.join('?' for _ in cols)+')',[[r[c] for c in cols] for r in rows])
        result=[]
        for t in model['tests']:
            rows=conn.execute(t['sql']).fetchall(); result.append({'name':t['name'],'status':'PASS' if not rows else 'FAIL','violations':len(rows)})
        gold='fact_'+model['requirements']['fact']; cursor=conn.execute('SELECT * FROM '+gold); sample=[dict(zip([c[0] for c in cursor.description],r)) for r in cursor.fetchall()]
        return {'tests':result,'sample':sample,'mode':'synthetic SQLite execution'}
    finally: conn.close()
