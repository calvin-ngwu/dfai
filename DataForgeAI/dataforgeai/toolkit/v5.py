"""DataForge V5 command-line interface."""
import argparse,json,sys
from v5tools import Catalog,export_plugin

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True);sub.add_parser('tools');sub.add_parser('doctor');c=sub.add_parser('call');c.add_argument('name');g=c.add_mutually_exclusive_group();g.add_argument('--args',default='{}');g.add_argument('--stdin',action='store_true');e=sub.add_parser('plugin-export');e.add_argument('--out',required=True);a=p.parse_args();cat=Catalog()
    if a.action=='tools':r=cat.list(True)
    elif a.action=='doctor':r=cat.doctor()
    elif a.action=='plugin-export':r=export_plugin(cat,a.out)
    else:r=cat.call(a.name,json.load(sys.stdin) if a.stdin else json.loads(a.args),True)
    print(json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False))
if __name__=='__main__':
    try:main()
    except Exception as e:print(str(e),file=sys.stderr);sys.exit(1)
