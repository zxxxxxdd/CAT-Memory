"""Local, network-free regression checks."""
from pathlib import Path
import sys,unittest,tempfile,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from xiaojing_memory import Memory,recall
ROOT=Path(__file__).resolve().parents[1]
from run import batch,read
class Checks(unittest.TestCase):
    def setUp(self):
        self.h=list(read(ROOT/'examples/book.jsonl'))
        self.q='那本蓝色的植物图鉴现在在哪？'
        self.at='2026-03-15T01:00:00+08:00'
    def test_before(self):
        a=recall(self.h,self.q,self.at)
        self.assertIn(2,a['used_turns']);self.assertNotIn('客厅',a['prompt'])
        self.assertIn('2026-03-14',a['reference'])
        self.assertEqual(a['cutoff_turn'],2)
    def test_bad_cut(self):
        with self.assertRaises(ValueError):recall(self.h,self.q,self.at,3)
        with self.assertRaises(ValueError):recall(self.h,self.q,self.at,-1)
    def test_session(self):
        m=Memory()
        m.ingest(self.h[0]);m.ingest(self.h[1])
        a=m.recall(self.q,self.at);m.recall('蓝色的植物图鉴现在存入XSECRET了吗？',self.at)
        self.assertEqual(a,m.recall(self.q,self.at))
        self.assertNotIn('XSECRET',a['prompt'])
    def test_group(self):
        for d in [dict(kind='group'),dict(role='assistant'),dict(verified=False),dict(withdrawn=True),dict(session='another')]:
            with self.assertRaises(ValueError):recall([{**self.h[0],**d}],self.q,self.at)
    def test_empty(self):
        a=recall([],self.q,self.at)
        self.assertEqual(a['used_turns'],[]);self.assertEqual(a['reference'],'')
    def test_batch(self):
        with tempfile.TemporaryDirectory()as d:
            p=Path(d)/'answers.jsonl';batch(ROOT/'examples/exam.jsonl',p)
            r=list(read(p));self.assertEqual([x['id']for x in r],['late','early','other'])
            self.assertNotIn('客厅',r[1]['prompt']);self.assertNotIn('小楚',r[2]['prompt'])
            self.assertIn('灶台',r[2]['prompt'])
            self.assertEqual(list(read(ROOT/'examples/result.jsonl')),r)
            with self.assertRaises(ValueError):batch(ROOT/'examples/exam.jsonl',p)
    def test_duplicate(self):
        with tempfile.TemporaryDirectory()as d:
            p=Path(d)/'q.jsonl';item=dict(id='x',history=self.h,question=self.q,now=self.at)
            p.write_text((json.dumps(item)+'\n')*2)
            with self.assertRaises(ValueError):batch(p,Path(d)/'out.jsonl')
    def test_no_gold(self):
        a=recall([{**x,'reference_answer':'DO_NOT_USE','facts':'DO_NOT_USE'}for x in self.h],self.q,self.at)
        self.assertNotIn('DO_NOT_USE',a['prompt'])
if __name__=='__main__':unittest.main()
