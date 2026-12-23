from whale_reader.memory_index import owner_chunks,short_context
from whale_reader.retrieval import prepare_queries
import numpy as np,hashlib
def sha(b):return hashlib.sha256(b).hexdigest()
def rawrecords(c):
    for t in sorted(c.ok):
        r=c.rows[t]
        for a,b in owner_chunks(r.text,210):yield 'sem',t,t,r.text[a:b]
        if len(r.text)<=105:
            z=short_context(c,t)
            if z!=r.text:yield 'ctx',t,t,z
        if r.assistant:
            # Previous reply disambiguates a short acknowledgement. Never use generated text as user evidence.
            z='发言：'+r.text[:176]+'\n当时回复：'+r.assistant[:135]
            yield 'dialog',t,t,z
    for j,card in enumerate(c.cards):
        yield 'cards',j,card.visible_at,card.k+'\n'+card.q

def querytexts(q,plan):
    qs=prepare_queries(q,plan)
    return ['Instruct: Retrieve chat history that can help respond to the current message, including relevant prior events, personal constraints, promises and preferences.\nQuery:'+qs[0]]+qs
def topids(scores,ts,n=100):
    if not len(scores):return []
    order=np.argsort(-scores,kind='stable')
    return list(dict.fromkeys(int(ts[j])for j in order[:min(len(ts),n*5)]))[:n]
class Matrix:
    def __init__(self,path):
        self.doc={}
        with np.load(path,allow_pickle=False)as z:
            types,ids,visible,mat=[z[k]for k in ('types','ids','visible','mat')]
            assert len(types)==len(ids)==len(visible)==len(mat)
            for k in sorted(set(types)):
                mask=types==k
                self.doc[k]=(ids[mask],visible[mask],mat[mask].astype(np.float32))
                assert (np.diff(visible[mask])>=0).all()
            self.q={str(i):zv for i,zv in zip(z['qkeys'],z['queries'])}
    def get(self,n,qvecs,ncards,card_n=None):
        # Only prefix document vectors are scored. Never normalize or rank against the future.
        result={};sv=[]
        for k,(ts,vis,matrix) in self.doc.items():
            bound = card_n if (k == 'cards' and card_n is not None) else n
            last=int(vis.searchsorted(bound,side='right'))
            if not last:continue
            assert vis[last-1]<=bound
            if k=='cards':assert last==ncards
            else:assert ts[last-1]<=n
            sims=matrix[:last]@qvecs.T
            main=sims[:,0]*.72+sims[:,1]*.28
            result[k]=topids(main,ts[:last])
            if sims.shape[1]>2:
                expanded=sims[:,2:].max(axis=1)
                if k in ('sem','cards'):result['cardexp'if k=='cards'else'sv']=topids(expanded,ts[:last])
        return result
    def query(self,n,q,plan,ncards,card_n=None):
        qs=querytexts(q,plan)
        vectors=np.array([self.q[sha(t.encode())] for t in qs],dtype=np.float32)
        return self.get(n,vectors,ncards,card_n)
