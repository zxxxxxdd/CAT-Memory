"""In-memory prefix index built from trusted source metadata, local caller-provided models only.
No sending, disk cache or writes to the primary conversation, and no generation at search time.
"""
from __future__ import annotations
from dataclasses import dataclass
from .reader import Gate,require,Stop
from .u4_source import Batcher,js,parse,good,build
from .u4_vectors import sha,Table,documentation,maps,legal,querytexts

@dataclass(frozen=True,repr=False)
class Card:
    k:str       # headline, not evidence
    q:str       # search handle, not evidence
    ids:tuple[int,...]
    visible_at:int

def _vec(gate,embed,values,dim=None):
    import numpy as np
    out=[]
    for start in range(0,len(values),64):
        part=tuple(values[start:start+64])
        mat=np.array(gate.call(embed,part),dtype=np.float32,copy=True)
        require(mat.ndim==2 and len(mat)==len(part)and 1<=mat.shape[1]<=8192 and np.isfinite(mat).all(),'embedding')
        if not dim:dim=mat.shape[1]
        require(mat.shape[1]==dim,'embedding_dim')
        norms=np.linalg.norm(mat,axis=1)
        require(np.allclose(norms,1,atol=.003),'embedding_norm')
        out.append(mat)
    require(out,'no_documents')
    return np.vstack(out).astype('e')
class _Bound:
    def __init__(self,g,table,embed,dim):
        self.db=g.db;self.version=g.version;self.binding=g.binding;self.revision=g.first.revision
        self.table=table;self.embed=embed;self.dim=dim
    def bind(self,gate,q):
        gate.check()
        require(self.db is gate.db and self.version==gate.version and self.binding==gate.binding
                and self.revision==gate.first.revision,'index_stale')
        texts=querytexts(q,{})
        mat=_vec(gate,self.embed,texts,self.dim)
        return self.table,{sha(t.encode()):v.astype('f')for t,v in zip(texts,mat,strict=True)}

def create_index(state,cards,embed,*,imagine=None,timeout=600):
    """A full snapshot rebuild. Source rows remain owned by Archive. All model results
    are derived and must be discarded whenever this version is superseded."""
    gate=Gate(state,timeout)
    view=gate.db.read(gate.first.access,gate.first.instant)
    raw={r.turn:(r.sent,r.text)for r in view.rows()if r.role=='user'and r.unavailable is False}
    cards=tuple(cards)
    b=Batcher();future={}
    for i,c in enumerate(cards):
        gate.check()
        require(isinstance(c,Card)and type(c.ids)is tuple and 1<=len(c.ids)<=4 and
                all(type(t)is int and t in raw and legal(t,*raw[t])for t in c.ids) and
                len(set(c.ids))==len(c.ids) and type(c.visible_at)is int and
                max(c.ids)<=c.visible_at<=len(gate.db._rows),'card_scope')
        require(isinstance(c.k,str) and isinstance(c.q,str) and 1<=len(c.k)<=240 and 1<=len(c.q)<=640
                and good(c.k)and good(c.q),'card_label')
        batch=b.add(c.visible_at,c,i,raw)
        if batch and imagine is not None:
            visible,entries=batch
            text,fmt=build([a for j,a in entries])
            result=gate.call(imagine,text,fmt,1024)
            require(type(result)is str and len(result)<=5000,'index_reader')
            for ix,phrases in parse(result,len(entries)).items():
                future[entries[ix][0]]=(visible,phrases)
    texts,mp,_=maps(documentation(raw,cards,future))
    embeddings=_vec(gate,embed,list(texts.values()))
    index=Table(mp,embeddings,{k:i for i,k in enumerate(texts)})
    gate.check()
    return _Bound(gate,index,embed,embeddings.shape[1])
