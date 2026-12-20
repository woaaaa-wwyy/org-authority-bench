from pathlib import Path
import tempfile,unittest,contextlib,io
from unittest.mock import patch
import lab
from record import record
from lab import tag,encode,worker_prompt,Session,evaluate_run
class DiskTest(unittest.TestCase):
    def test_resume(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lab,'ROOT',Path(tmp)),contextlib.redirect_stdout(io.StringIO()):
            def replay():
                return evaluate_run(Session('unit'),'q7','m4','legacy',['A1-B'])
            self.assertEqual(replay(),[])
            for w,val in [('S2','settle_amount_cents'),('S3',None)]:
                record('unit','m4','worker',tag(worker_prompt('A1-B',w)),'stub',encode(dict(value=val,request=bool(val),reason='test')))
            self.assertEqual([x['delivered'] for x in replay()],[0,1])
            f=next((Path(tmp)/'sessions/unit/tasks/q7/review').glob('*.txt'))
            record('unit','q7','review',f.stem,'stub','{"approve":["S2"]}')
            self.assertEqual([x['delivered'] for x in replay()],[0,1,1])
            with self.assertRaises(FileExistsError):record('unit','q7','review',f.stem,'stub','{}')
