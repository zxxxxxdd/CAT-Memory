"""Isolated transports: no external services, credentials, benchmark fixtures or real receipts."""
import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from xiaojing_memory import ENGINE
from run import Go,signature
import go_backend as native
import bailian_go

def snap(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else '<directory>' for p in root.rglob('*')}
def request(tag):
    b={'model':native.MODEL,'state':{'text':tag},'questions':{'x':{'type':'noul'}}}
    return signature(b),b
def ans(k):return {'request':k,'answers':{'x':{'type':'noul','noul':0.25}}}
class DecisionReadOnly(unittest.TestCase):
    def test_preloaded_hit_deep_copy_and_offline_miss(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);k,b=request('one');f=d/'go'/(k+'.json');f.parent.mkdir();f.write_text(json.dumps(ans(k)))
            before=snap(d)
            for switch in ('0','1'):
                with patch.dict(os.environ,{'XJ_GO_READONLY':switch,'GO_DUMP_DIR':str(d/'dump'),'XJ_GO_ONLINE':'1','BAILIAN_GO':'1'}):
                    g=Go(d,3,False);g(k,b)['answers'].clear()
                    self.assertEqual(g(k,b),ans(k))
                    with self.assertRaisesRegex(ValueError,'offline cache'):g(*request('not preloaded'))
                    self.assertEqual(g.count,0)
            self.assertEqual(snap(d),before)
    def test_both_providers_failure_success_order_and_debug_no_files(self):
        for provider in ('bailian','go'):
            with self.subTest(provider=provider),tempfile.TemporaryDirectory() as td:
                d=Path(td);before=snap(d)
                env={'XJ_RUN_DIR':str(d/'run'),'GO_DUMP_DIR':str(d/'dump'),'XJ_GO_READONLY':'0','BAILIAN_GO':'1' if provider=='bailian' else '0',
                     'XJ_GO_ONLINE':'1','BAILIAN_API_KEY':'unit-test-only','OPENCODE_GO_API_KEY':'unit-test-only'}
                def bl(body,key,max_tokens):
                    if body['state']['text']=='failure':raise ValueError('synthetic error')
                    return {'usage':{'prompt_tokens':10,'completion_tokens':3},'choices':[{'finish_reason':'stop','message':{'content':'{"answers":{"x":{"type":"noul","noul":0.25}}}'}}]}
                def go(body,key):
                    if body['state']['text']=='failure':return 500,{}
                    return 200,{'answers':ans('x')['answers'],'usage':{'cost':0,'opencode':{'billing_source':'go'},'prompt_tokens':10,'completion_tokens':3}}
                with patch.dict(os.environ,env),patch.object(bailian_go,'_call',side_effect=bl),patch.object(native,'post',side_effect=go),patch.object(native,'usage'),patch.object(bailian_go.time,'sleep'):
                    for order in (('one','two'),('two','one')):
                        g=Go(d,5,True)
                        for key in (*order,order[0]):
                            k,b=request(key);self.assertEqual(g(k,b),ans(k))
                            self.assertEqual(before,snap(d))
                        self.assertEqual((g.count,g.meter['prompt_tokens'],g.meter['completion_tokens']),(2,20,6))
                        with self.assertRaises((ValueError,RuntimeError)):g(*request('failure'))
                        self.assertEqual(before,snap(d))
    def test_module_import_no_files(self):
        # Exercise import-time side effects also when debug/run dirs do not yet exist.
        import importlib
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);before=snap(d)
            with patch.dict(os.environ,{'XJ_RUN_DIR':str(d/'outside'),'GO_DUMP_DIR':str(d/'dump')}):importlib.reload(bailian_go)
            self.assertEqual(before,snap(d))
