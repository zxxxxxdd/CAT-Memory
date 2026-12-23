"""Fresh fictional test histories, instrumented batch-sensitive encoders, actual retrieval/ranking.
These are functional checks, not model-quality tests. Optional dependencies used by Quick required.
"""
from datetime import datetime,timedelta,timezone
import hashlib,json,random,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
try:import numpy as np
except ImportError:np=None
from xiaojing_memory import run_many
import memory

def fixtures(seed):
    rng=random.Random(seed)
    places=['藤柜','木箱','走廊','门后','柜台','窗台']
    objects=['橙色邮票册','紫色放大镜','绘画铅笔','展览手册']
    base=datetime(2025,3,5,8,tzinfo=timezone.utc)
    h=[dict(turn=i,time=(base+timedelta(minutes=i)).isoformat(),user=f'我的{rng.choice(objects)}上次放在{rng.choice(places)}，编号为{rng.randrange(2000)}。',assistant='好，我记下了。') for i in range(1,34)]
    qs={k:dict(id=k,question=q,now=h[n-1]['time'],cutoff_turn=n) for k,n,q in [('x',23,'之前我把紫色放大镜放哪里了？'),('y',23,'橙色邮票册我放哪儿了？'),('irrelevant',8,'红茶几分钟泡好？'),('late',33,'走廊的温度怎么样？')]}
    return h,qs
class Enc:
    # Same content with different numerical batchmates demonstrably returns different vectors.
    def __init__(self,dim):self.dim=dim;self.groups=[]
    def block(self,seq):
        self.groups.append(tuple(seq));g=hashlib.sha256(json.dumps(seq,ensure_ascii=False).encode()).digest()
        out=[]
        for t in seq:
            v=np.frombuffer(hashlib.shake_256(t.encode()+g[:2]).digest(self.dim),dtype=np.uint8).astype('f')/255
            out.append(v/np.linalg.norm(v))
        return np.array(out)
    def embed(self,seq):return self.block(seq)
    def native(self,seq,batch_size=32):
        return np.concatenate([self.block(seq[i:i+batch_size]) for i in range(0,len(seq),batch_size)])

def tree(d):
    return {str(p.relative_to(d)):hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else 'dir' for p in d.rglob('*')}
@unittest.skipUnless(np is not None,'Quick optional extras not installed')
class BatchInvariant(unittest.TestCase):
    def test_semantic_processing_inputs_and_scratch_budget(self):
        from stable_vectors import document_matrix,question_vectors
        def group(vals):return {hashlib.sha256(v.encode()).hexdigest():v for v in vals}
        key=lambda t:next(iter(group([t])))
        with tempfile.TemporaryDirectory() as td:
            enc=Enc(1024);d=Path(td);a,pos=document_matrix({1:group(['甲','乙']),2:group(['丙','甲'])},lambda:enc,d)
            b,loc=document_matrix({3:group(['丁','乙']),2:group(['甲','丙']),1:group(['乙','甲'])},lambda:enc,d)
            self.assertTrue(all(np.array_equal(a[k],b[loc[token]]) for token,k in pos.items()))
            self.assertEqual(enc.groups[0],enc.groups[2])
            before=tree(d);q=question_vectors(group(['同一个问题']),lambda:enc);q2=question_vectors(group(['无关','同一个问题']),lambda:enc)
            self.assertTrue(np.array_equal(q[key('同一个问题')],q2[key('同一个问题')]))
            self.assertEqual(before,tree(d))
            del a,b   # release read-only mappings before removing the temporary tree on Windows
    def test_same_visible_prefix_all_stages_before_go(self):
        import small_models
        from stable_vectors import document_matrix
        self.assertNotEqual(Enc(8).embed(['a','b'])[0].tolist(),Enc(8).embed(['a'])[0].tolist())
        for seed in (40731,62022,71013):
            h,qs=fixtures(seed)
            with tempfile.TemporaryDirectory() as td:
                d=Path(td)
                def run(keys,hist,record=False):
                    bge,sem=Enc(512),Enc(1024);calls=[]
                    # Minimal test organizer: the no-card case. Also test the real organizer separately.
                    def observed(self,q,plan,v):
                        r=orig(self,q,plan,v);calls.append((q,json.dumps(r,sort_keys=True)));return r
                    orig=memory.Semantic.lookup
                    with patch.object(memory,'encoder',return_value=bge.native),patch.object(memory,'organize',return_value={'s':([], {})}),patch.object(small_models,'Small',return_value=sem),patch.object(memory.Semantic,'lookup',observed):
                        return {r['id']:r for _,r in run_many({'s':(hist,[qs[k] for k in keys])},'quick',cache=d)},dict(calls)
                solo,ls=run(['x'],h);solo_y,ly=run(['y'],h)
                for ordered in (['y','x'],['irrelevant','x','y'],['late','y','irrelevant','x']):
                    out,lanes=run(ordered,h)
                    self.assertEqual(out['x'],solo['x']);self.assertEqual(out['y'],solo_y['y']);self.assertTrue(out['x']['used_turns'])
                    self.assertIn(qs['x']['question'],ls);self.assertEqual(ls[qs['x']['question']],lanes[qs['x']['question']])
                    self.assertTrue(all(0<n<=23 for n in out['x']['used_turns']))
                # Do not let a later row change either the reference or retrievable source at this cutoff.
                other=h[:23]+[dict(r,user='今后的新地点：未来温室。') for r in h[23:]]
                alt,_=run(['late','x'],other);self.assertEqual(solo['x'],alt['x']);self.assertNotIn('未来温室',alt['x']['reference'])
