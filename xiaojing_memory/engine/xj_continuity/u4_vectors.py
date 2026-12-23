"""Optional local semantic search. Only most recently authorized and visible rows are eligible."""
from collections import Counter,defaultdict
from ._core.memory_index import neat
from .u4_source import good,encode_card
from .retrace import acceptable
import re,hashlib
def sha(x):
    return hashlib.sha256(x).hexdigest()
def prepare_queries(q,plan):
    return [neat(q)]
def querytexts(q,plan):
    qs=prepare_queries(q,plan)
    return ['Instruct: Retrieve chat history that can help respond to the current message, including relevant prior events, personal constraints, promises and preferences.\nQuery:'+qs[0]]+qs
def sections(s):
    """Offsets only. Whole clauses, preserving every character and their original order."""
    if len(s)<=86:yield 0,len(s);return
    boundary=[a.end()for a in re.finditer(r'[。！？；\n]|(?<=\S)[…]{2}|(?<=[\u4e00-\u9fff])[.](?!\d)',s)]
    start=0
    while start<len(s):
        if len(s)-start<=100:end=len(s)
        else:
            possible=[k for k in boundary if start+38<=k<=start+105]
            end=min(possible,key=lambda k:abs(k-start-70)) if possible else min(len(s),start+98)
        if s[start:end].strip():yield start,end
        start=end
def legal(t,ts,s):
    return good(s)and acceptable(t,ts,s)
def documentation(h,cards,future):
    valid={t for t,(ts,s)in h.items()if legal(t,ts,s)}
    for t in sorted(valid):
        s=h[t][1]
        for a,b in sections(s):
            yield ('clause',t,(t,),s[a:b].strip(),a,b,-1)
    for j,c in enumerate(cards):
        if not set(c.ids)<=valid:continue
        short=encode_card(c,h)
        if not short:continue
        for kind,text in [('key',c.k),('ask',c.q),('scene','\n'.join(short))]:
            yield (kind,c.visible_at,c.ids,text,0,0,j)
        if j in future:
            ready,lines=future[j]
            assert ready>=c.visible_at>=max(c.ids)
            for kind,text in zip(('near','far'),lines):
                yield (kind,ready,c.ids,text,0,0,j)
def maps(data):
    texts={};mapping=[];stats=Counter()
    for kind,ready,ids,text,a,b,j in data:
        assert max(ids)<=ready and min(ids)>=1 and len(text)>0
        token=sha(text.encode())
        if token not in texts:texts[token]=text
        else:assert texts[token]==text
        mapping.append([kind,ready,list(ids),token,a,b,j]);stats[kind]+=1
    return texts,mapping,dict(stats)
class Table:
    """visible sort and search are per lane. No corpus statistics depend on future rows."""
    def __init__(self,mp,vec,loc):
        import numpy as np
        self.channels={}
        by=defaultdict(list)
        for k,n,ids,token,a,b,j in mp:
            if n<max(ids)or min(ids)<1:raise ValueError('early visibility')
            by[k].append((n,tuple(ids),token,a,b,j))
        for kind,records in by.items():
            records.sort(key=lambda r:r[0])
            mat=vec[[loc[x[2]]for x in records]].astype('f')
            visible=np.asarray([x[0]for x in records])
            self.channels[kind]=visible,records,mat
    def top(self,cut,qv,keep=80):
        import numpy as np
        out={}
        for kind,(vis,rec,m)in self.channels.items():
            stop=int(vis.searchsorted(cut,side='right'))
            if not stop:continue
            assert vis[stop-1]<=cut
            # Same memory vectors, two independent question views. Hypothetical situations
            # resemble an utterance. Historical clauses benefit from the retrieval instruction.
            a=.30 if kind in ('near','far','ask') else .74
            v=qv[0]*a+qv[1]*(1.-a)
            scores=m[:stop]@v
            order=np.argsort(-scores,kind='stable')
            rows=[];seen=set()
            for ii in order:
                n,ids,tok,b,e,j=rec[int(ii)]
                s=round(float(scores[ii]),6)
                for t in ids:
                    if t in seen:continue
                    seen.add(t)
                    rows.append([t,s,n,b,e,j])
                if len(rows)>=keep:break
            out[kind]=rows[:keep]
        return out
def queryvec(q,qs):
    return [qs[sha(t.encode())]for t in querytexts(q,{})[:2]]
