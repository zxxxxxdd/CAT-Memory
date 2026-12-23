"""Dev retrieval component. Receives only a chronological stream, question and time.
No filesystem, labels, models, answer production, or prompt rendering here.
"""
import re,math
from collections import Counter,defaultdict
from datetime import datetime

def terms(text):
    for s in re.findall(r'[\u3400-\u9fff]+|[a-z0-9]+',text.casefold()):
        if s.isascii():
            yield s
            continue
        for n in (2,3,4):
            for i in range(len(s)-n+1):
                yield s[i:i+n]

def chunks(s):
    # No loss at a cut. Keep original offsets for later attribution.
    a=0
    while a<len(s):
        b=min(len(s),a+160)
        if b<len(s):
            ends=[m.end() for m in re.finditer(r'[。？！；\n]',s[a+84:b])]
            if ends:b=a+84+ends[-1]
        yield a,b
        if b==len(s):return
        a=b-28

class Lane:
    def __init__(self):
        self.docs=[]
        self.index=defaultdict(list)
        self.size=0

    def add(self,turn,text,start,end):
        features=Counter(terms(text[start:end]))
        if not features:return
        d=len(self.docs)
        self.docs.append((turn,start,end))
        self.size+=end-start
        for w,n in features.items():
            self.index[w].append((d,n,end-start))

    def top(self,query,cap):
        N=len(self.docs)
        if not N:return []
        avg=self.size/N
        scores=defaultdict(float)
        for term in sorted(set(terms(query))):
            docs=self.index.get(term,())
            if not docs:continue
            idf=math.log((N+1)/(len(docs)+.5))
            for d,f,L in docs:
                scores[d]+=idf*(2.2*f)/(f+1.2*(.25+.75*L/avg))
        seen=set()
        result=[]
        for d in sorted(scores,key=lambda d:(-scores[d],-d)):
            t,a,b=self.docs[d]
            if t in seen:continue
            seen.add(t)
            result.append((t,a,b))
            if len(result)>=cap:break
        return result

def fuse(previous, whole, cutoff):
    """Previous = best per-query ranks from a frozen retriever. Same turn budget.
    No persona, question ids, evidence, answers, or evaluation data accepted.
    """
    if len(set(whole))!=len(whole):raise ValueError("repeat")
    new={t:i for i,t in enumerate(whole,1)}
    shared=previous.keys()|new.keys()
    if any(type(t)!=int or not 1<=t<=cutoff for t in shared):
        raise ValueError("future turn")
    if any(type(r)!=int or r<=0 for r in previous.values()):
        raise ValueError("invalid rank")
    def rr(source,t):
        return 1/(20+source[t]) if t in source else 0
    ranked=sorted(shared,key=lambda t:(-rr(previous,t)-rr(new,t),-t))
    return ranked

def merge(lanes,weights,limit):
    ranks=defaultdict(float)
    for lane,w in zip(lanes,weights,strict=True):
        for r,val in enumerate(lane,1):
            ranks[val[0]]+=w/(20+r)
    return sorted(ranks,key=lambda t:(-ranks[t],-t))[:limit]

class Retriever:
    def __init__(self):
        self.full,self.excerpt,self.assistant=Lane(),Lane(),Lane()
        self.seen=0
        self.last=None

    def ingest(self,t,iso,user,assistant):
        stamp=datetime.fromisoformat(iso)
        if t!=self.seen+1 or self.last and stamp<self.last:
            raise ValueError("out of order")
        self.seen=t
        self.last=stamp
        self.full.add(t,user,0,len(user))
        for a,b in chunks(user):self.excerpt.add(t,user,a,b)
        for a,b in chunks(assistant):self.assistant.add(t,assistant,a,b)

    def retrieve(self,query,now):
        if self.last and self.last>datetime.fromisoformat(now):raise ValueError("future turn")
        f,x,a=[lane.top(query,240) for lane in (self.full,self.excerpt,self.assistant)]
        # Assistant can locate a turn, never establish a user statement.
        return dict(full=f,excerpt=x,assistant_locator=a,owner_mix=merge((f,x),(1,1),240),
                    mixed_locator=merge((f,x,a),(1,1,.65),240))
