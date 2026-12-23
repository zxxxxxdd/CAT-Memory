"""Optional small, local-only Quick validation. Requires pinned local BGE and Qwen3-Embedding-0.6B weights.
Run with python -B tools/check_quick_prefix.py NEW-OUTPUT.json. No real receipts, paid decision or scoring.
"""
import argparse,contextlib,hashlib,json,os,random,socket,sys,tempfile,time
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
from xiaojing_memory import run_many
import memory,sleep_clean
from run import Go
from small_models import Small

def H(v):return hashlib.sha256(v).hexdigest()
def jhash(v):return H(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
def tree(d):return {p.relative_to(d).as_posix():H(p.read_bytes()) if p.is_file() else 'D' for p in d.rglob('*')}
def cases():
    rng=random.Random(482321)
    start=datetime(2025,9,1,8,tzinfo=timezone.utc);hist=[]
    labels=['玻璃铃','书签','绘图纸','小风车','印章']
    for i in range(1,19):
        u='我把'+rng.choice(labels)+'放到了'+rng.choice(['一层陈列柜','花房','柜台','厨房','窗台'])+'，是第'+str(rng.randrange(1000))+'号。'
        hist.append(dict(turn=i,time=(start+timedelta(minutes=i)).isoformat(),user=u,assistant='好，我知道了。'))
    def q(i,k,text):return dict(id=k,now=hist[i-1]['time'],cutoff_turn=i,question=text)
    return hist,{k['id']:k for k in (q(14,'A','上次说的玻璃铃放在哪？'),q(14,'B','绘图纸放到哪去了？'),q(7,'U','车上有多少乘客？'),q(18,'F','现在地点是哪里？'))}
def main(out):
    import torch,small_models
    if not sys.dont_write_bytecode:raise SystemExit('use python -B for strict read-only retrieval')
    if out.exists():raise FileExistsError(out)
    h,qs=cases()
    # These short new histories deliberately have no completed organizer block.
    assert not list(sleep_clean.blocks(memory.normalize(h,'s')))
    measure=[];active=[False];forbidden=[]
    def audit(e,a):
        if not active[0]:return
        if (e=='open' and (isinstance(a[1],str) and any(c in a[1] for c in 'wax+') or a[2]&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))) or e in ('os.remove','os.rename','os.mkdir','os.rmdir','os.truncate','os.utime','os.link','os.symlink','subprocess.Popen','os.system') or e.startswith('socket.'):
            forbidden.append(e);raise PermissionError('write/network forbidden inside retrieval')
    sys.addaudithook(audit)
    with patch.object(socket.socket,'connect',side_effect=RuntimeError('offline')),patch.object(socket,'getaddrinfo',side_effect=RuntimeError('offline')):
        begin=time.perf_counter();model=Small('emb',budget=2700);load_s=time.perf_counter()-begin
        with tempfile.TemporaryDirectory() as td,patch.object(small_models,'Small',return_value=model):
            d=Path(td);original=memory.Memory.recall;target={};collector={};oldgo=Go(d/'empty',0,False)
            def read_twice(m,q,now):
                key=(len(m.raw),q);before=tree(d);active[0]=True;status='';pin=[]
                def miss(p,b):
                    pin.append(p);return oldgo(p,b)  # actual offline Go object, deliberately lacks receipt
                try:
                    a=original(m,q,now);m.decide=miss
                    try:
                        b=original(m,q,now);status=b['decision']
                    except ValueError as e:
                        if str(e)!='no exact decision in offline cache':raise
                        status='blocked:no-exact-Go-receipt'
                    finally:m.decide=None
                finally:active[0]=False
                assert before==tree(d)
                collector[key]=dict(reference_sha=H(a['reference'].encode()),used=a['used_turns'],prompt_sha=H(a['prompt'].encode()),base_status=a['status'],typed_status=status,first_real_pin=pin[:1])
                return a
            altered=h[:14]+[dict(r,user='未来的标牌换成了琥珀色。') for r in h[14:]]
            for name,keys,hist in [('soloA',['A'],h),('soloB',['B'],h),('earlier',['U','A','B'],h),('reverse',['B','A'],h),('future',['F','A','B'],h),('future_changed',['B','F','A'],altered)]:
                t=time.perf_counter();stats=dict(model.stats());collector.clear()
                with patch.object(memory.Memory,'recall',read_twice):
                    rs=list(run_many({'s':(hist,[qs[k] for k in keys])},mode='quick',cache=d))
                now=model.stats();row={'schedule':name,'elapsed_s':round(time.perf_counter()-t,3),'inference_delta':{k:now[k]-stats[k] for k in ('steps','examples','tokens','padded')},'targets':{}}
                for _,r in rs:
                    if r['id'] in ('A','B'):
                        k=r['id'];v=collector[14,qs[k]['question']]
                        assert v['used'] and all(0<i<=14 for i in v['used']) and '琥珀色' not in r['reference']
                        if k not in target:target[k]=v
                        row['targets'][k]={'vs_solo_same':v==target[k],**v}
                measure.append(row)
        obj=dict(distribution='real native BGE + real Qwen3-Embedding-0.6B + real Quick reader; fresh short histories with no closed card block; no API, no real Go receipt',load_s=round(load_s,3),peak_gpu_mib=round(torch.cuda.max_memory_allocated()/2**20,1),model_stats=model.stats(),forbidden=forbidden,observations=measure)
    out.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    total=sum(len(r['targets']) for r in measure);same=sum(v['vs_solo_same'] for r in measure for v in r['targets'].values())
    print(f'same targets: {same}/{total}; forbidden events: {forbidden}; actual model: {obj["model_stats"]}')
    if same!=total or forbidden:raise SystemExit(1)
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('out',type=Path);main(ap.parse_args().out)
