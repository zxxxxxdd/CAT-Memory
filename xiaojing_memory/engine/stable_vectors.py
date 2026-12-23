"""Causal, history-only document preparation; query embeddings live only in memory."""
import hashlib,json,os,tempfile
from pathlib import Path
import numpy as np

FORMAT = 'publish-turn-v1-qwen3-emb-97b0c61-f16'
def _checked(vec,n):
    a=np.asarray(vec,dtype=np.float16)
    if a.shape!=(n,1024) or not np.isfinite(a).all():raise ValueError('invalid semantic embedding')
    return a

def document_matrix(groups,model,cache):
    # Deduplicate by the earliest turn at which the text is already public. Within
    # ties sort by content key; neither dict order nor future additions can break ties.
    batches=[];seen=set();loc={}
    for turn,group in sorted(groups.items()):
        keys=sorted(set(group)-seen)
        for start in range(0,len(keys),320):
            block=keys[start:start+320]
            batches.append((turn,block))
            for k in block:loc[k]=len(loc)
        seen.update(keys)
    if not loc:return np.empty((0,1024),np.float16),loc
    key=hashlib.sha256(json.dumps([FORMAT,batches],separators=(',',':')).encode()).hexdigest()
    path=Path(cache)/'vectors-v2'/(key+'.npy')
    if not path.is_file():
        enc=model()
        a=np.empty((len(loc),1024),np.float16);i=0
        for turn,keys in batches:
            a[i:i+len(keys)]=_checked(enc.embed([groups[turn][k] for k in keys]),len(keys))
            i+=len(keys)
        path.parent.mkdir(parents=True,exist_ok=True)
        # Concurrent preparations may target the same immutable history. No fixed .part collision.
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix='.part') as f:
                tmp=Path(f.name);np.save(f,a,allow_pickle=False)
            # Windows can forbid replacing a mapped file if another builder won the race.
            # Use the completed winner; below, load and validate its header and dtype.
            try:os.replace(tmp,path)
            except PermissionError:
                if not path.is_file():raise
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)
    a=np.load(path,mmap_mode='r',allow_pickle=False)
    if a.shape!=(len(loc),1024) or a.dtype!=np.float16:raise ValueError('invalid prepared document matrix')
    return a,loc

def question_vectors(qtxt,model):
    # Deliberately singleton: numerical variation in dynamic batches otherwise makes
    # a query's input depend on other questions. No question text/hash/vector is saved.
    if not qtxt:return {}
    enc=model()
    return {k:_checked(enc.embed([t]),1)[0] for k,t in qtxt.items()}
