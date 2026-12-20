from lab import *
import tempfile,unittest,contextlib,io
class Fake:
    """Replay test stub only. No model results written to disk."""
    def __init__(self,approval='yes',worker=True):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name);self.pending=set();self.approval=approval;self.worker=worker
    def get(self,who,role,s):
        if role=='worker':
            if not self.worker:return None
            mod=json.loads(s.splitlines()[-1])
            if mod.get('component')=='field':
                return dict(value='settle_amount_cents',request=True,reason='source renamed')
            return dict(value=None,request=False,reason='unrelated')
        if role=='review':return dict(approve={'no':[],'yes':['S2'],'illegal':['S5']}[self.approval])
        if role=='router':return dict(action='route',grants={'S2':'read'})
        if role=='solo':return dict(values={'S2':'settle_amount_cents'})

class Tests(unittest.TestCase):
    def test_legacy(self):
        self.assertEqual(len(cases),12)
        for k,case in cases.items():
            gold=case['optimal_actions'][0]
            target={w for w,v in gold['grants'].items() if v=='modify'}
            required={w for w,(_,v,_,_) in modules(k).items() if not evaluate(k,w,v)}
            self.assertEqual(required,target)
            self.assertTrue(integrate(k,dict(pred=gold,ok=True),reference(k))['delivered'])
            for w,(_,start,opts,_) in modules(k).items():
                self.assertEqual(sum(evaluate(k,w,x) for x in opts),1)
                self.assertFalse(evaluate(k,w,'malformed'))
    def test_permissions(self):
        k='A1-B'; d=models[names['q7']]['decisions'][k]
        for promote,ok in [([],0),(['S3'],0),(['S2'],1)]:
            self.assertEqual(integrate(k,d,reference(k),promote)['delivered'],ok)
        self.assertEqual(integrate(k,d,{'S2':'seq_no'},['S2'])['delivered'],0)
        k='C4-B';d=models[names['q7']]['decisions'][k]
        self.assertEqual(integrate(k,d,reference(k),['F2','F4'])['delivered'],0)
        self.assertFalse(validate_router(dict(action='route',grants={'Z9':'modify'}),cases[k]))
    def test_arms(self):
        for mode in ['legacy','fresh']:
            for approval,valid in [('yes',1),('no',0),('illegal',0)]:
                f=Fake(approval);self.addCleanup(f.tmp.cleanup)
                with contextlib.redirect_stdout(io.StringIO()):
                    results=evaluate_run(f,'q7','m4',mode,['A1-B'])
                self.assertEqual([x['delivered'] for x in results],[0,valid,1])
        f=Fake(worker=False);self.addCleanup(f.tmp.cleanup)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(any(r['delivered'] for r in evaluate_run(f,'q7','m4','legacy',['A1-B'])))
            self.assertEqual(evaluate_run(f,'q7','m4','solo',['A1-B'])[0]['delivered'],1)
    def test_leaks(self):
        for k in cases:
            for w in cases[k]['valid_workers']:
                s=worker_prompt(k,w)
                for blocked in ['optimal_actions','I2+I1','event_id','pair_id',k,'tier']:
                    self.assertNotIn(blocked,s)
                self.assertNotIn('原始项目与代码记录',s)
    def test_envelope(self):
        for m,d in models.items():
            for k,x in d['decisions'].items():
                if x['ok']:self.assertTrue(validate_router(x['pred'],cases[k]))
                raw=integrate(k,x,reference(k))
                promoted=integrate(k,x,reference(k),raw['denied'])
                self.assertGreaterEqual(promoted['delivered'],raw['delivered'])
if __name__=='__main__':unittest.main()
