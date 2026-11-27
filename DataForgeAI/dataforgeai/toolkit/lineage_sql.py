"""Conservative, offline SELECT lineage. Never executes SQL. Unsupported is explicit."""
import re
from collections import defaultdict
TOKEN=re.compile(r"--[^\n]*|/\*[\s\S]*?\*/|'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|`[^`]*`|\[[^\]]*\]|[A-Za-z_][\w$]*|\d+(?:\.\d+)?|<>|!=|<=|>=|::|[^\s]")
KEY=set('select distinct all from join inner left right full outer cross on where group by having order asc desc limit offset as and or not null true false is in between like case when then else end over partition rows range current row unbounded preceding following filter cast int integer bigint text varchar string decimal numeric double float date timestamp boolean interval exists escape nulls first last qualify union intersect except'.split())
def tokens(s): return [x for x in TOKEN.findall(s) if not x.startswith(('--','/*'))]
def ident(x): return x.strip('"`[]').lower()
def top(ts):
 d=0
 for i,x in enumerate(ts):
  if x==')': d-=1
  if d==0: yield i,x.lower()
  if x=='(': d+=1
 if d: raise ValueError('Unbalanced parentheses')
def split(ts):
 out=[]; start=0
 for i,x in top(ts):
  if x==',': out.append(ts[start:i]);start=i+1
 return out+[ts[start:]]
def close(ts,i):
 d=0
 for j in range(i,len(ts)):
  d+=(ts[j]=='(')-(ts[j]==')')
  if not d:return j
 raise ValueError('Unclosed subquery')
def name_token(x):return bool(re.fullmatch(r'[A-Za-z_][\w$]*|"[^"]+"|`[^`]+`|\[[^\]]+\]',x))
class Resolver:
 def __init__(self,model,target):
  self.tables={};self.target=target;self.warnings=[];self.inputs=set();self.controls=set()
  for t in model['tables']:
   if t['id']==target:continue
   schema={ident(c['name']):{t['id']+'.'+c['name']} for c in t['columns']}
   for n in {t['id'].lower(),str(t.get('physical_name',t['id'])).lower()}:self.tables.setdefault(n,[]).append((t['id'],schema))
 def warn(self,msg):
  if msg not in self.warnings:self.warnings.append(msg)
 def refs(self,ts,scope):
  refs=set();i=0
  while i<len(ts):
   x=ts[i];k=ident(x)
   if x.lower()=='select':raise ValueError('Scalar/correlated subqueries are not supported')
   if name_token(x) and i+2<len(ts) and ts[i+1]=='.' and name_token(ts[i+2]):
    col=ident(ts[i+2]);s=scope.get(k,{})
    if col not in s:self.warn('Unresolved qualified column: '+k+'.'+col)
    else:refs.update(s[col])
    i+=3;continue
   if name_token(x) and (k not in KEY or x[0] in '"`[') and not(i+1<len(ts) and ts[i+1]=='('):
    found=[s[k] for s in scope.values() if k in s]
    if len(found)==1:refs.update(found[0])
    elif len(found)>1:self.warn('Ambiguous column: '+k)
    else:self.warn('Unresolved column or expression token: '+k)
   i+=1
  return refs
 def query(self,ts,ctes=None):
  ctes=dict(ctes or {});ts=list(ts)
  if not ts:raise ValueError('Empty SQL')
  if ts[0].lower()=='with':
   i=1
   if ts[i].lower()=='recursive':raise ValueError('Recursive CTE unsupported')
   while True:
    n=ident(ts[i]);i+=1
    if ts[i].lower()!='as' or ts[i+1]!='(':raise ValueError('CTE column lists/materialization unsupported')
    end=close(ts,i+1);ctes[n]=self.query(ts[i+2:end],ctes);i=end+1
    if ts[i]!=',':break
    i+=1
   ts=ts[i:]
  if ts[0].lower()!='select':raise ValueError('Only SELECT and nonrecursive WITH supported')
  marks=list(top(ts));
  if any(x in ('union','intersect','except','qualify','lateral','pivot','unpivot','window','fetch') for _,x in marks):raise ValueError('Unsupported set operation or SQL clause')
  f=next((i for i,x in marks if x=='from'),len(ts)); end=next((i for i,x in marks if i>f and x in ('where','group','having','order','limit','offset')),len(ts));scope={};i=f+1
  # Read FROM/JOIN relations and ON expressions; explicit schemas only.
  while i<end:
   if ts[i].lower() in ('inner','left','right','full','outer','cross','join',','):i+=1;continue
   if ts[i].lower()=='on':
    j=next((j for j,x in top(ts[i+1:end]) if x in ('join','inner','left','right','full','cross',',')),end-i-1)+i+1
    self.controls.update(self.refs(ts[i+1:j],scope));i=j;continue
   if ts[i].lower() in ('using','natural'):raise ValueError('USING/NATURAL JOIN unsupported; use explicit ON')
   if ts[i]=='(':
    j=close(ts,i);schema=self.query(ts[i+1:j],ctes);n=None;i=j+1
   else:
    if not name_token(ts[i]):raise ValueError('Unsupported FROM relation')
    parts=[ident(ts[i])];i+=1
    while i+1<end and ts[i]=='.':parts.append(ident(ts[i+1]));i+=2
    n='.'.join(parts)
    if n in ctes:schema=ctes[n]
    else:
     matches=self.tables.get(n,[])
     if len(matches)!=1:raise ValueError('Unknown or ambiguous relation: '+n)
     tid,schema=matches[0];self.inputs.add(tid)
   if i<end and ts[i].lower()=='as':i+=1
   alias=n.split('.')[-1] if n else None
   if i<end and name_token(ts[i]) and ts[i].lower() not in KEY and ts[i].lower() not in ('using','natural'):alias=ident(ts[i]);i+=1
   if not alias or alias in scope:raise ValueError('Missing or duplicate relation alias')
   scope[alias]=schema
  select=ts[1:f];select=select[1:] if select and select[0].lower() in ('distinct','all') else select
  out={}
  for part in split(select):
   if not part:raise ValueError('Empty SELECT expression')
   if part==['*'] or len(part)==3 and part[1:]==['.','*']:
    sources=scope.values() if part==['*'] else [scope[ident(part[0])]]
    for src in sources:
     for k,v in src.items():
      if k in out:raise ValueError('Duplicate star output: '+k)
      out[k]=set(v)
    continue
   a=next((i for i,x in top(part) if x=='as'),None)
   if a is not None:
    if a!=len(part)-2 or not name_token(part[-1]):raise ValueError('Invalid alias')
    alias=ident(part[-1]);expr=part[:a]
   elif len(part)==1 and name_token(part[0]) or len(part)==3 and part[1]=='.':alias=ident(part[-1]);expr=part
   else:raise ValueError('Expressions need explicit AS alias: '+' '.join(part))
   if alias in out:raise ValueError('Duplicate output: '+alias)
   out[alias]=self.refs(expr,scope)
   if not out[alias] and any(x.lower() in ('count','row_number','rank','dense_rank') for x in expr):self.warn('Row-set/function dependence needs review: '+alias)
  if end<len(ts):
   # Conservative: controls apply to all projected columns, including nested CTEs.
   control_scope=dict(scope); # output aliases are resolved only if not also input names
   alias_only={k:v for k,v in out.items() if not any(k in src for src in scope.values())}
   if alias_only:control_scope['@output']=alias_only
   self.controls.update(self.refs(ts[end:],control_scope))
   if any(x.lower() in ('limit','offset') for x in ts[end:]):self.warn('LIMIT/OFFSET row-set semantics need review')
  if any(x.lower()=='over' for x in ts):self.warn('Window expression value/control classification needs review')
  return out

def extract(model,target,sql):
 r=Resolver(model,target); t=next(t for t in model['tables'] if t['id']==target); ts=tokens(sql); edges=[];outs={}
 try:
  if ts and ts[-1]==';':ts.pop()
  if ';' in ts:raise ValueError('Multiple statements unsupported')
  if ts and ts[0].lower()=='create':
   a=next((i for i,x in top(ts) if x=='as'),None)
   if a is None or not any(x.lower() in ('view','table') for x in ts[:a]):raise ValueError('Only CREATE VIEW/TABLE AS SELECT supported')
   ts=ts[a+1:]
  outs=r.query(ts)
  declared={ident(c['name']):c['name'] for c in t['columns']}
  for k in sorted(set(outs)-set(declared)):r.warn('Undeclared SQL output: '+k)
  for k in sorted(set(declared)-set(outs)):r.warn('Missing SQL output: '+k)
  for k,refs in outs.items():
   if k not in declared:continue
   for kind,origins in [('VALUE',refs),('CONTROL',r.controls)]:
    for src in sorted(origins):edges.append({'source':src,'target':target+'.'+declared[k],'kind':kind,'expression':'SQL extraction: '+k,'provenance':'SQL_EXTRACTED'})
 except (ValueError,KeyError,IndexError) as e:r.warn(str(e));edges=[]
 return {'target':target,'status':'REVIEW_REQUIRED' if r.warnings else 'EXTRACTED','inputs':sorted(r.inputs),'column_edges':edges,'diagnostics':r.warnings,'coverage':'Conservative SELECT subset; not proof of semantic completeness.'}

def audit(model, sql_sources=None, source_diagnostics=None):
 reports=[];sql_sources=sql_sources or {}
 for t in model['tables']:
  source=sql_sources.get(t['id']);sql=source['sql'] if source else t['sql']
  if not sql.strip():continue
  rep=extract(model,t['id'],sql);rep['source']=source['path'] if source else 'canonical model SQL snippet';rep['source_sha256']=source['sha256'] if source else None;decl={(e['source'],e['target'],e['kind']) for e in model['column_edges'] if e['target'].split('.')[0]==t['id']};actual={(e['source'],e['target'],e['kind']) for e in rep['column_edges']};rep['not_declared']=[list(x) for x in sorted(actual-decl)];rep['not_extracted']=[list(x) for x in sorted(decl-actual)];rep['table_inputs_difference']=sorted(set(rep['inputs'])^set(t['inputs']));reports.append(rep)
 return {'reports':reports,'source_diagnostics':source_diagnostics or [],'status':'REVIEW_REQUIRED' if source_diagnostics or any(r['diagnostics'] or r['not_declared'] or r['not_extracted'] or r['table_inputs_difference'] for r in reports) else 'EXTRACTED','scope':'Independent static extraction; declared design is not modified.'}


def collect_sources(root,model,sql_map=None,sql_dir=None):
 """Resolve approved repository files. Explicit mapping wins; discovery never guesses ambiguous IDs."""
 from da import safe_path
 import json,hashlib
 targets={t['id'] for t in model['tables']};sources={};diagnostics=[];mapping={}
 if sql_map:
  mapping=json.loads(safe_path(root,sql_map).read_text(encoding='utf-8'))
  if not isinstance(mapping,dict):raise ValueError('SQL map must be an object of dataset ID to repository-relative .sql path')
 if sql_dir:
  directory=safe_path(root,sql_dir)
  if not directory.is_dir():raise ValueError('SQL directory not found')
  candidates=defaultdict(list)
  for f in sorted(directory.rglob('*.sql')):
   if f.is_symlink() or not f.resolve().is_relative_to(root.resolve()):continue
   if f.stem in targets:candidates[f.stem].append(f.relative_to(root).as_posix())
   else:diagnostics.append('Unmatched SQL file: '+f.relative_to(root).as_posix())
  for k,paths in candidates.items():
   if k in mapping:continue
   if len(paths)!=1:diagnostics.append('Ambiguous SQL filenames for '+k+': '+', '.join(paths));continue
   mapping[k]=paths[0]
 for k,v in mapping.items():
  if k not in targets:raise ValueError('Unknown SQL-map target: '+k)
  p=safe_path(root,v)
  if p.suffix.lower()!='.sql' or not p.is_file():raise ValueError('Expected SQL file: '+v)
  raw=p.read_bytes();sources[k]={'sql':raw.decode('utf-8'),'path':v,'sha256':hashlib.sha256(raw).hexdigest()}
 return sources,diagnostics
