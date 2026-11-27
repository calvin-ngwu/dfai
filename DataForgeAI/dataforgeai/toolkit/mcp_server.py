"""Local legacy MCP stdio subset. No third-party SDK, no networking."""
import argparse,json,sys
from v5tools import Catalog
VERSIONS=('2025-11-25','2025-06-18','2025-03-26');LIMIT=4*1024*1024
class Server:
    def __init__(self,cat,allow_writes=False):self.cat=cat;self.allow=allow_writes;self.phase='NEW'
    def error(self,id,code,message):return {'jsonrpc':'2.0','id':id,'error':{'code':code,'message':message}}
    def handle(self,r):
        if not isinstance(r,dict) or r.get('jsonrpc')!='2.0' or not isinstance(r.get('method'),str):return self.error(None,-32600,'Invalid request')
        id=r.get('id');notification='id' not in r
        if not notification and (id is None or type(id) not in (str,int)):return self.error(None,-32600,'Invalid request ID')
        method=r['method'];params=r.get('params',{})
        if not isinstance(params,dict):return None if notification else self.error(id,-32602,'Invalid params')
        if notification:
            if method=='notifications/initialized' and self.phase=='NEGOTIATED':self.phase='READY'
            return None
        if method=='initialize':
            if self.phase!='NEW':return self.error(id,-32600,'Already initialized')
            version=params.get('protocolVersion');
            if not isinstance(version,str) or not isinstance(params.get('capabilities'),dict) or not isinstance(params.get('clientInfo'),dict):return self.error(id,-32602,'Invalid initialize params')
            self.phase='NEGOTIATED';result={'protocolVersion':version if version in VERSIONS else VERSIONS[0],'capabilities':{'tools':{'listChanged':False}},'serverInfo':{'name':'dataforge-ai','version':'5.0.0'},'instructions':'Use shared roles and workflow state. Approval and deployment are excluded.'}
        elif method=='ping':result={}
        elif self.phase!='READY':return self.error(id,-32002,'Initialize first')
        elif method=='tools/list':result={'tools':self.cat.list(self.allow)}
        elif method=='tools/call':
            name=params.get('name');args=params.get('arguments',{})
            if not isinstance(name,str) or not isinstance(args,dict):return self.error(id,-32602,'Invalid tool parameters')
            try:
                value=self.cat.call(name,args,self.allow);text=json.dumps(value,ensure_ascii=False,allow_nan=False);result={'content':[{'type':'text','text':text}],'isError':False}
            except Exception as e:result={'content':[{'type':'text','text':str(e)[:6000]}],'isError':True}
        else:return self.error(id,-32601,'Method not found')
        return {'jsonrpc':'2.0','id':id,'result':result}
    def serve(self):
        inp=sys.stdin.buffer;out=sys.stdout.buffer
        while True:
            line=inp.readline(LIMIT+1)
            if not line:break
            if len(line)>LIMIT:
                while line and not line.endswith(b'\n'):line=inp.readline(LIMIT+1)
                r=self.error(None,-32600,'Message too large')
            else:
                try:r=self.handle(json.loads(line))
                except (ValueError,UnicodeError,RecursionError):r=self.error(None,-32700,'Parse error')
            if r is None:continue
            b=json.dumps(r,ensure_ascii=False,allow_nan=False).encode()
            if len(b)>LIMIT:b=json.dumps(self.error(r.get('id'),-32000,'Result too large; request one dataset or smaller scope')).encode()
            out.write(b+b'\n');out.flush()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--allow-workspace-writes',action='store_true');a=p.parse_args();Server(Catalog(),a.allow_workspace_writes).serve()
if __name__=='__main__':main()
