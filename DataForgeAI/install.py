"""Install complete DataForge V5 in a new or existing repository without overwriting customer files."""
import argparse,sys,os,tempfile
from pathlib import Path
BASE=Path(__file__).resolve().parent
BEGIN='<!-- DATAFORGE-V5:BEGIN -->';END='<!-- DATAFORGE-V5:END -->'
def safe(root,rel):
 p=root/rel
 if not p.resolve().is_relative_to(root) or any(x.is_symlink() for x in (p,*p.parents) if x.is_relative_to(root)):raise ValueError('Unsafe path: '+str(rel))
 return p
def plan(root):
 if not root.is_dir():raise ValueError('Repository directory must already exist')
 if (root/'.dataarchitect').exists() or (root/'.github/skills/da-delivery/SKILL.md').exists():raise ValueError('Older installation detected. Follow upgrade_support instructions, not fresh install.')
 changes={};conflicts=[]
 files=[BASE/'AGENTS.md',*[f for d in ('.agents','dataforgeai') for f in (BASE/d).rglob('*') if f.is_file() and '__pycache__' not in f.parts and ('generated' not in f.parts or f.name=='.gitignore')]]
 for f in files:
  rel=f.relative_to(BASE);p=safe(root,rel);b=f.read_bytes();old=p.read_bytes() if p.is_file() else None
  if p.exists() and not p.is_file():conflicts.append(str(rel));continue
  if old==b:continue
  if old is not None:
   if rel==Path('AGENTS.md') and old.count(BEGIN.encode())==1 and old.count(END.encode())==1 and b.strip() in old:continue
   if rel==Path('AGENTS.md') and BEGIN.encode() not in old and END.encode() not in old:b=old+b'\n\n'+b
   else:conflicts.append(str(rel));continue
  changes[p]=(old,b)
 if conflicts:raise ValueError('No files written; review conflicts:\n'+'\n'.join(conflicts))
 return changes
def write(p,b):
 if b is None:p.unlink(missing_ok=True);return
 p.parent.mkdir(parents=True,exist_ok=True);fd,t=tempfile.mkstemp(dir=p.parent)
 try:
  with os.fdopen(fd,'wb') as f:f.write(b)
  os.replace(t,p)
 finally:Path(t).unlink(missing_ok=True)
def main():
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('repository',type=Path);a.add_argument('--dry-run',action='store_true');a=a.parse_args();r=a.repository.resolve();c=plan(r);done=[]
 for p in c:print(('Would write ' if a.dry_run else 'Write ')+str(p.relative_to(r)))
 if not a.dry_run:
  try:
   for p,(old,b) in c.items():
    if (p.read_bytes() if p.is_file() else None)!=old:raise ValueError('File changed during install: '+str(p))
    write(p,b);done.append(p)
  except BaseException:
   for p in reversed(done):write(p,c[p][0])
   raise
 print(str(len(c))+' files planned; existing identical files preserved.')
if __name__=='__main__':
 try:main()
 except (OSError,ValueError) as e:sys.exit(str(e))
