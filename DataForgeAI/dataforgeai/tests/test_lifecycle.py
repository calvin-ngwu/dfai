import copy,json,sys,tempfile,unittest,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'toolkit'))
import da
from lifecycle import Registry,read,write,diff,digest,merge
from lifecycle_sync import repository,environment,git_status
from enterprise import observe

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.r=Registry(self.root);self.m,_=da.sample();self.m.pop('revision',None)
        for e in self.m['evidence']:
            p=self.root/e['document'];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((da.ROOT/e['document']).read_bytes())
        self.h=self.r.init(self.m,'v1.0','Human reviewer')
    def policy(self,ids=('dim_patient',),**kw):return {'datasets':list(ids),'layers':[],'allow_new':False,'allow_delete':False,'allow_column_delete':False,'allow_global':False,'allow_breaking':False,**kw}
    def ws(self,w='REQ-1',base='latest-approved',**kw):return self.r.create(w,base,[w+' requirement'],self.policy(**kw))
    def change(self,m=None,id='dim_patient',value='Changed'):
        m=copy.deepcopy(m or self.m);next(t for t in m['tables'] if t['id']==id)['description']=value;return m
    def save(self,w,m,head):write(self.r.candidate(w),m);return self.r.save(w,m,head,'Design change')['revision']
    def test_init_no_rewrite(self):
        self.assertEqual(self.r.model(self.h),self.m);self.assertEqual(self.r.state()['latest'],self.h);self.assertFalse((self.root/'dataforgeai/design/model.json').exists());self.assertRaises(ValueError,self.r.init,self.m,'v2','reviewer')
    def test_immutable_reuse_and_history(self):
        self.ws();m=self.change();h=self.save('REQ-1',m,self.h);a=self.r.get('revisions',self.h);b=self.r.get('revisions',h);self.assertEqual(len(set(a['tables'])&set(b['tables'])),20);self.assertEqual(self.r.model(self.h),self.m);self.assertEqual(self.r.state()['latest'],self.h);self.assertEqual(self.r.verify()['revisions'],2)
    def test_historical_branch(self):
        self.ws();a=self.save('REQ-1',self.change(),self.h);self.r.approve(a,'reviewer');self.r.promote('REQ-1','v1.1',self.h,a);self.ws('REQ-2','v1.0');self.assertEqual(read(self.r.candidate('REQ-2')),self.m)
    def test_unrelated_change_rejected(self):
        self.ws();m=self.change(id='dim_provider');self.assertRaisesRegex(ValueError,'Out of scope',self.r.save,'REQ-1',m,self.h,'bad');self.assertEqual(self.r.state()['revisions'],[self.h])
    def test_global_change_rejected(self):
        self.ws();m=self.change();m['grain']='new grain';self.assertRaisesRegex(ValueError,'Global change',self.r.save,'REQ-1',m,self.h,'bad')
    def test_drop_dataset_rejected(self):
        self.ws();m=copy.deepcopy(self.m);m['tables']=[t for t in m['tables'] if t['id']!='dim_patient'];self.assertRaisesRegex(ValueError,'deletion',self.r.save,'REQ-1',m,self.h,'bad')
    def test_breaking_column_rejected(self):
        self.ws();m=copy.deepcopy(self.m);next(t for t in m['tables'] if t['id']=='dim_patient')['columns'][0]['type']='INT';self.assertRaisesRegex(ValueError,'breaking',self.r.save,'REQ-1',m,self.h,'bad')
    def test_column_diff_and_impact(self):
        m=copy.deepcopy(self.m);next(t for t in m['tables'] if t['id']=='dim_patient')['columns'][0]['type']='INT';d=diff(self.m,m);self.assertIn('dim_patient',d['affected']);self.assertIn('report_claim_line',d['downstream_impact']);self.assertTrue(d['potentially_breaking'])
    def test_stale_head_and_approval(self):
        self.ws();h=self.save('REQ-1',self.change(),self.h);self.assertRaisesRegex(ValueError,'Stale',self.r.save,'REQ-1',self.change(value='two'),self.h,'bad');self.assertRaisesRegex(ValueError,'approval',self.r.promote,'REQ-1','v1.1',self.h,h);self.r.approve(h,'reviewer');h2=self.save('REQ-1',self.change(value='two'),h);self.assertRaisesRegex(ValueError,'approval',self.r.promote,'REQ-1','v1.1',self.h,h2);self.assertRaises(ValueError,self.r.approve,h,'reviewer')
    def test_approval_and_promote(self):
        self.ws();h=self.save('REQ-1',self.change(),self.h);self.r.approve(h,'reviewer');self.r.promote('REQ-1','v1.1',self.h,h);self.assertEqual(self.r.state()['latest'],h);self.assertEqual(self.r.model(self.h),self.m);self.assertRaises(ValueError,self.r.save,'REQ-1',self.change(value='again'),h,'bad')
    def test_unsaved_candidate_blocks_promotion(self):
        self.ws();h=self.save('REQ-1',self.change(),self.h);self.r.approve(h,'reviewer');write(self.r.candidate('REQ-1'),self.change(value='unsaved'));self.assertRaisesRegex(ValueError,'Unsaved',self.r.promote,'REQ-1','v1.1',self.h,h)
    def test_rebase_disjoint(self):
        self.ws('A');self.ws('B',ids=('dim_provider',));a=self.save('A',self.change(),self.h);b=self.save('B',self.change(id='dim_provider'),self.h);self.r.approve(a,'reviewer');self.r.promote('A','v1.1',self.h,a);self.assertRaisesRegex(ValueError,'Stale',self.r.promote,'B','v1.2',self.h,b);r=self.r.rebase('B','latest-approved',b);self.assertEqual(self.r.model(r),self.change(self.change(),id='dim_provider'));self.assertEqual(self.r.get('revisions',r)['parents'],[b,a])
    def test_rebase_conflict_atomic(self):
        self.ws('A');self.ws('B');a=self.save('A',self.change(value='A'),self.h);b=self.save('B',self.change(value='B'),self.h);self.r.approve(a,'reviewer');self.r.promote('A','v1.1',self.h,a);before=self.r.state();self.assertRaisesRegex(ValueError,'Merge conflicts',self.r.rebase,'B','latest-approved',b);self.assertEqual(self.r.state(),before);self.assertEqual(read(self.r.candidate('B')),self.change(value='B'))
    def test_restore_to_original(self):
        self.ws();h=self.save('REQ-1',self.change(),self.h);rest=self.r.restore('REQ-1','v1.0',h)['revision'];self.assertEqual(self.r.model(rest),self.m);self.assertEqual(self.r.model(h),self.change());self.assertEqual(len(self.r.state()['revisions']),3)
    def test_restore_after_promotion(self):
        self.ws();h=self.save('REQ-1',self.change(),self.h);self.r.approve(h,'reviewer');self.r.promote('REQ-1','v1.1',self.h,h);self.ws('RESTORE');r=self.r.restore('RESTORE','v1.0',h)['revision'];self.assertEqual(self.r.model(r),self.m);self.assertEqual(self.r.state()['latest'],h)
    def test_hash_integrity(self):
        h=self.r.get('revisions',self.h)['tables'][0];p=self.r.dir/'objects'/(h+'.json');m=read(p);m['description']='tampered';write(p,m);self.assertRaisesRegex(ValueError,'Integrity',self.r.verify)
    def test_historical_evidence_change(self):
        p=self.root/self.m['evidence'][0]['document'];p.write_text('changed');self.assertEqual(self.r.verify()['status'],'PASS');self.assertRaises(ValueError,da.validate,self.r.model(self.h),self.root)
    def test_lock(self):
        with self.r.lock():self.assertRaisesRegex(ValueError,'locked',self.r.create,'REQ-2','v1.0',['r'],self.policy())
    def test_patch(self):
        self.ws();t=next(t for t in self.change()['tables'] if t['id']=='dim_patient');d=self.r.patch('REQ-1',self.h,{'upsert_tables':[t]});self.assertIn('dim_patient',d['affected']);self.assertEqual(read(self.r.candidate('REQ-1')),self.change());self.assertEqual(self.r.state()['revisions'],[self.h])
    def test_patch_scope(self):
        self.ws();t=next(t for t in self.change(id='dim_provider')['tables'] if t['id']=='dim_provider');self.assertRaisesRegex(ValueError,'scope',self.r.patch,'REQ-1',self.h,{'upsert_tables':[t]});self.assertEqual(read(self.r.candidate('REQ-1')),self.m)
    def test_environment_unknown_and_missing(self):
        r=environment(self.m,{'complete':True,'scope':['dim_patient'],'datasets':[]},'prod');d={t['dataset']:t['status'] for t in r['datasets']};self.assertEqual(d['dim_patient'],'MISSING');self.assertEqual(d['dim_provider'],'UNKNOWN');self.r.observe('environment',self.h,r);self.assertEqual(self.r.state()['latest'],self.h)
    def test_environment_types(self):
        t=next(t for t in self.m['tables'] if t['id']=='dim_patient');r=environment(self.m,{'complete':False,'scope':['dim_patient'],'datasets':[{'id':t['id'],'columns':[{'name':t['columns'][0]['name'],'type':'unmatched'}]}]},'dev');d=next(x for x in r['datasets'] if x['dataset']==t['id']);self.assertEqual(d['status'],'DIFFERENCE');self.assertIn('UNKNOWN_COLUMN',[c['status'] for c in d['details']]);self.assertIn('TYPE_DIFFERENCE',[c['status'] for c in d['details']])
    def test_repository_incremental_and_unmapped(self):
        p=self.root/'models';p.mkdir();t=next(t for t in self.m['tables'] if t['id']=='dim_patient');(p/'dim_patient.sql').write_text(t['sql']);(p/'unknown.sql').write_text('select 1');a=repository(self.r,self.m);self.assertEqual(a['mapped'],['dim_patient']);self.assertTrue(a['unknown']);self.assertEqual(len(a['audit']['reports']),1);b=repository(self.r,self.m,previous=a);self.assertEqual(b['reused'],['dim_patient']);(p/'dim_patient.sql').write_text('SELECT 1');c=repository(self.r,self.m,previous=b);self.assertEqual(c['changes']['modified'],['models/dim_patient.sql']);self.assertEqual(c['reused'],[]);self.assertEqual(c['code_comparison'][0]['status'],'TEXT_DIFFERENCE')
    def test_git_commit_scan_not_worktree(self):
        def git(*args):subprocess.run(['git','-C',str(self.root),*args],check=True,capture_output=True)
        git('init');git('config','user.email','test@example.invalid');git('config','user.name','test');p=self.root/'models';p.mkdir();t=next(t for t in self.m['tables'] if t['id']=='dim_patient');(p/'dim_patient.sql').write_text(t['sql']);git('add','models');git('commit','-m','original');(p/'dim_patient.sql').write_text('SELECT 1');a=repository(self.r,self.m,'HEAD');b=repository(self.r,self.m);self.assertEqual(a['code_comparison'][0]['status'],'TEXT_MATCH');self.assertEqual(b['code_comparison'][0]['status'],'TEXT_DIFFERENCE')
    def test_git_tracking_explicit_local_fetch(self):
        def git(*args,root=None):return subprocess.run(['git','-C',str(root or self.root),*args],check=True,capture_output=True).stdout.decode().strip()
        git('init','-b','main');git('config','user.email','test@example.invalid');git('config','user.name','test');(self.root/'sample.txt').write_text('one');git('add','sample.txt');git('commit','-m','original');remote=self.root/'remote.git';remote.mkdir();git('init','--bare',root=remote);git('remote','add','origin',str(remote));git('push','origin','main');a=git_status(self.r,'origin','main',True);self.assertEqual(a['behind'],0);self.assertEqual(a['ahead'],0);self.assertTrue(a['fetched']);self.assertEqual(git('rev-parse','HEAD'),a['head']);self.assertRaises(ValueError,git_status,self.r,'origin','-bad',False)
    def test_runtime_observation_isolated(self):
        rep=observe(self.m,[],{});self.r.observe('runtime',self.h,rep);self.assertEqual(self.r.model(self.h),self.m);self.assertEqual(self.r.verify()['observations'],1)
    def test_dbt_compiled_manifest(self):
        p=self.root/'models';p.mkdir();t=next(t for t in self.m['tables'] if t['id']=='dim_patient');write(self.root/'manifest.json',{'nodes':{'model.demo.dim_patient':{'resource_type':'model','name':'dim_patient','compiled_code':t['sql']}}});r=repository(self.r,self.m,manifest='manifest.json');self.assertEqual(r['mapped'],['dim_patient']);self.assertIn('manifest.json#',r['audit']['reports'][0]['source'])
if __name__=='__main__':unittest.main()
