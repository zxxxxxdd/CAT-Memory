"""A natural probe tail may reuse the turn numbers of not-yet-visible main history."""
import sys,unittest,tempfile,types
from pathlib import Path
from unittest.mock import patch
from xiaojing_memory import ENGINE
from test_batch_invariance import fixtures,Enc,np
import memory
@unittest.skipUnless(np is not None,'Quick optional extras not installed')
class NaturalHorizon(unittest.TestCase):
 def test_all_shared_semantic_channels_respect_branch_cutoff(self):
    sys.path.insert(0,str(ENGINE.parents[1]/'bench'));import run_quick
    h,qs=fixtures(97613);h=h[:10]
    def natural(hist,d):
        ctx=memory.normalize(hist,'s');q=qs['x']['question'];t=ctx[-1]['逻辑时间']
        cs=[memory.xc.Card('玻璃柜','邮票册放在几层',(2,),4),memory.xc.Card('未来图鉴','以后才能知道',(9,),10)]
        sm=memory.Semantic('s',ctx,[(len(h),t,0,q,'x')],cs,{0:(4,['玻璃柜','旧邮票'])},lambda:Enc(1024),d)
        with patch.object(memory,'encoder',return_value=Enc(512).native):
            n=run_quick.NaturalQuick('s',sm,cs,None)
            n2=run_quick.NaturalQuick('s',sm,cs,None)
            for r in hist[:7]:n.ingest(r)
            n.begin_tail()
            n.ingest(dict(turn=8,time=hist[7]['time'],user='我手上的画册该放哪里？',assistant=''))
            assert getattr(n2.sem,'card_cut',None) is None
            v=n.retrieve(q,t,8)
            # Inspect actual prepared Matrix and typed-association Table, not just masked final IDs.
            ms=n.sem.lookup(q,{},types.SimpleNamespace(cards=[cs[0]]))
            self.assertTrue(ms and ms['cards']==[0])
            self.assertTrue(all(i<=7 for k,ids in ms.items() if k not in ('cards','cardexp') for i in ids))
            g=types.SimpleNamespace(check=lambda:None,db=types.SimpleNamespace(binding=(None,None,'s')),first=types.SimpleNamespace(text=q))
            tb,vec=n.sem.bind(g,q)
            uv=memory.uv;results=tb.top(8,uv.queryvec(q,vec))
            self.assertTrue(results and 'clause' in results)
            self.assertTrue(all(t<=ready<=7 for rows in results.values() for t,_,ready,_,_,_ in rows))
            n.rewind(7)
            return v.prompt,v.used_turns,ms,results
    # Rows following 7 are replaced, except the injected tail whose content is fixed in both.
    with tempfile.TemporaryDirectory() as td:
        other=h[:7]+[dict(r,user='未来温室的红色钟。') for r in h[7:]]
        self.assertEqual(natural(h,Path(td)),natural(other,Path(td)))
