"""Small offline CPU scaling diagnostic. No actual embeddings/chat and not a quality benchmark."""
import collections
import json
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from check_official_stream import data,ts,vec,fake_post
from xiaojing_memory.official.core import Entrant

def main():
    calls=collections.Counter()
    def rpc(k,args):
        calls[k]+=1
        if k in ('docs','query'):return [vec(s) for s in args]
        msgs=([{'role':'system','content':args[0]}] if len(args)==2 else []) + [{'role':'user','content':args[-1]}]
        return fake_post('',{'messages':msgs},'fake')['choices'][0]['message']['content']
    a=Entrant(rpc);h=data();times=[];t0=time.perf_counter()
    for i in range(1,257):
        t=h[(i-1)%len(h)]
        a.ingest(dict(t,time=ts(i),turn=i,user=t['user']+f'今天用了{i}枚木扣。'))
        if i not in (32,128,256):continue
        t1=time.perf_counter()
        result=a.retrieve('上回我把陶铃放在哪里了，画了什么标记？',ts(i+1),i)
        times.append({'visible':i,'retrieve_seconds':round(time.perf_counter()-t1,4),
                      'resident_numpy_document_vectors':len(a.data.vec),
                      'document_vector_bytes_only':sum(v.nbytes for v in a.data.vec.values()),
                      'used_turns':len(result['used_turns']),'actual_card_count':len(a.data.cards)})
    return {'fixture':'synthetic vectors+decisions; no HTTP; single process, not RSS/real latency',
            'samples':times,'wall_seconds':round(time.perf_counter()-t0,3),'simulated_calls':dict(calls)}
if __name__=='__main__':print(json.dumps(main(),ensure_ascii=False))
