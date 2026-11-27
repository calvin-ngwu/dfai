import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'toolkit'))
import da
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.model,cls.checks=da.sample()
    def test_demo(self):
        r=da.validate(self.model); self.assertEqual(r['datasets'],21); self.assertEqual(len(self.checks['tests']),13); self.assertTrue(all(t['status']=='PASS' for t in self.checks['tests']))
    def test_trace(self):
        r=da.trace(self.model,'report_claim_line.paid_cents','upstream','column'); self.assertIn('src_claim_line.paid_cents',r['nodes'])
        r=da.trace(self.model,'fact_claim_line','downstream','table'); self.assertIn('report_claim_line',r['nodes'])
    def test_hub_satellite_dependency(self):
        for n in ('patient','provider','claim_line'):
            h='hub_'+n; sat='sat_'+n
            self.assertIn({'source':h,'target':sat},self.model['table_edges'])
            self.assertTrue(any(e['source']==h+'.hk' and e['target']==sat+'.hk' and e['kind']=='VALUE' for e in self.model['column_edges']))
            self.assertIn(h,da.trace(self.model,sat,'upstream','table')['nodes'])
    def test_dangling(self):
        m=copy.deepcopy(self.model);m['column_edges'][0]['source']='missing.bad';self.assertRaises(ValueError,da.validate,m)
    def test_inputs_mismatch(self):
        m=copy.deepcopy(self.model);m['table_edges'].pop();self.assertRaises(ValueError,da.validate,m)
    def test_cycle(self):
        m=copy.deepcopy(self.model);m['tables'][0]['inputs'].append('bronze_patient');m['table_edges'].append({'source':'bronze_patient','target':'src_patient'});self.assertRaisesRegex(ValueError,'cycle',da.validate,m)
    def test_path(self): self.assertRaises(ValueError,da.safe_path,da.ROOT,'../outside')
    def test_stale_evidence(self):
        m=copy.deepcopy(self.model);m['evidence'][0]['sha256']='bad';self.assertRaisesRegex(ValueError,'hash changed',da.validate,m)
    def test_custom_layers(self):
        m=copy.deepcopy(self.model);m['layers']=['upstream','downstream'];m['tables']=[m['tables'][0],m['tables'][1]];m['tables'][0]['layer']='upstream';m['tables'][1]['layer']='downstream';m['table_edges']=[e for e in m['table_edges'] if e['target']=='bronze_patient'];m['column_edges']=[e for e in m['column_edges'] if e['target'].startswith('bronze_patient.')];m['relationships']=[];self.assertEqual(da.validate(m)['datasets'],2)
if __name__=='__main__':unittest.main()
