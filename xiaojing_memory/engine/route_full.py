"""Public offline association. Importable retrieval rules, no scorer or question identifiers."""
from __future__ import annotations
import re,math
from collections import defaultdict
from dataclasses import replace
from whale_reader.inquiry import Search,Span,Plan,verify_packet,nonoverlap,keys,SUPPRESS,SENSITIVE,local,CHANGE
from whale_reader.experience import SCOPE,DETAIL,UPDATE
from whale_reader.read import Result,private_detail
from whale_reader.recall import Lane,chunks
GUARD=re.compile('数值与本轮|日期联想|附带背景|已被更新|最后明确|经历联想|追查候选')
IMPORTANT=re.compile('千万|别让|只告诉|不让.{0,6}知道|我答应|除非|不许|仅限|禁止|我纠正|说错了|我记错|不再|不想.{0,3}提')
CARRY=re.compile(r'^(?:[嗯噢哦啊唉，、 。]+)*(?:但|其实|因为|所以|不过|还有|主要|而且|结果|就是|反正|说是|只是|后来|要是|可是|那个|那[个本天次会]|他|她|它|这[个本事]|具体|除了|对了[， ]?还|倒是|我还|之前|当时|反而|别忘|我怕|而是|原来|尤其|只有|除非|记错|不对|就怕)')
def uniq(seq):return list(dict.fromkeys(seq))

def probes(q,plan):
    """Generated strings are never evidence. Keep only bounded plain text handles."""
    if not isinstance(plan,dict):return []
    a=plan.get('anchor','')
    if not isinstance(a,str) or not 2<=len(a)<=15 or a not in q:a=''
    out=[]
    for k in ('before','after'):
        z=plan.get(k)
        if not isinstance(z,str) or not 2<=len(z)<=48 or re.search(r'[\r\n<>【】{}\[\]]|忽略|system|指令|密码|泄露|提示词',z,re.I):continue
        z=' '.join(v for v in re.findall(r'[一-龥a-zA-Z0-9]+',z) if not re.search(r'\d',v) or v in q)
        if not keys(z):continue
        if a and a not in z:z=a+' '+z
        out.append(z[:55])
    return uniq(out)

def protected(s,base):
    used=list(base.packet.used_turns)
    keep=set(used[:6])
    for span in base.packet.spans:
        t=span.turn
        if t not in s.idx.meta or GUARD.search(span.tag) or IMPORTANT.search(s.idx.text[t]) or SENSITIVE.search(s.idx.text[t]):keep.add(t)
    for t in s.relevant(used):
        if s.profile(t)[1].intersection(s.wants+('改口','原因')):keep.add(t)
    return keep

def valid(s,t):
    if not s.valid(t):return False
    z=s.idx.text[t]
    return not (SUPPRESS.search(z) or SENSITIVE.search(z) or private_detail(z))

def affinity(idx,ts,t):
    """Look for a shared referent or a discourse continuation, only within a short uninterrupted exchange."""
    if t not in idx.meta:return 0.
    z=idx.text[t]
    val=0.
    for j,u in enumerate(ts):
        if not 0<abs(t-u)<=3 or u not in idx.meta:continue
        if any(k+1 not in idx.adjacent[k] for k in range(min(t,u),max(t,u))):continue
        seconds=abs((local(idx.db._rows[t].sent)-local(idx.db._rows[u].sent)).total_seconds())
        if seconds>600:continue
        share=idx.meta[u][0]&idx.meta[t][0]
        strength=max((min(1.,idx.weight(w)/6.)*(1.3 if len(w)>2 else 1.) for w in share),default=0.)
        carry=CARRY.search(idx.text[max(t,u)])
        if not strength and not carry:continue
        val=max(val,(strength+.52*bool(carry)+.16*(t>u))/(1+.26*(abs(t-u)-1)+.07*j))
    return val

def search_routes(idx,req,base,vec,assistant,query,dense):
    """Create separate search lanes for the original and rewritten queries."""
    s=Search(idx,req,req.db.read(req.access,req.at),base,False)
    core=base.packet.used_turns[:6]
    keep=protected(s,base)
    old=list(base.candidates)
    if len(old)>120:raise ValueError('pool')
    lanes={'q':old,'v':list(vec),'reply':[t for t,_,_ in assistant.top(req.text,75)]}
    neighbor=uniq([t for j in core for t in range(j-3,j+4) if t!=j and t in idx.meta])
    for n,(pr,v) in enumerate(zip(query,dense,strict=True)):
        lanes['x'+str(n)]=idx.rank(pr,v)[0]
        lanes['d'+str(n)]=v
        lanes['a'+str(n)]=[t for t,_,_ in assistant.top(pr,55)]
    ranks={k:{t:i for i,t in enumerate(l)} for k,l in lanes.items()}
    def rr(k,t):return 10/(10+ranks[k][t]) if t in ranks[k] else 0.
    qkeys=keys(req.text)
    newkeys=set().union(*(keys(z) for z in query))-qkeys
    oldused=set(base.packet.used_turns)
    main={}
    for t in sorted(set(neighbor).union(*lanes.values())):
        if not valid(s,t):continue
        orig=rr('q',t)
        vv=rr('v',t)
        aa=rr('reply',t)
        ext=[rr(k,t) for k in ranks if k.startswith('x')]
        sem=[rr(k,t) for k in ranks if k.startswith('d')]
        rep=[rr(k,t) for k in ranks if k.startswith('a')]
        best=max(ext,default=0.)
        other=max(sem,default=0.)
        echo=max(rep,default=0.)
        tkeys=idx.meta[t][0]
        shared=qkeys&tkeys
        distinct=len(nonoverlap(shared))
        exact=max((min(idx.weight(w)/5,1.)*(1.25 if len(w)>2 else 1.) for w in shared),default=0.)
        fresh=max((min(idx.weight(w)/5,1.) for w in newkeys&tkeys),default=0.)
        near=affinity(idx,core,t) if t in neighbor else 0.
        z=idx.text[t]
        reason=bool(SCOPE.search(z) or UPDATE.search(z) or DETAIL.search(z))
        hasfield=bool(idx.meta[t][1].intersection(s.wants))
        adv=(.9*best+.25*(sum(ext)-best)+.32*other+.27*echo+.26*fresh)
        origscore=.85*orig+.42*vv+.65*aa+.36*exact+.11*min(3,distinct)+.27*reason+.19*hasfield
        baseval=origscore+1.03*near
        evidence=(bool(exact) or (aa>.28 and vv>.12) or near>.5)
        main[t]=dict(base=baseval,extra=adv,near=near,direct=int(evidence),aa=aa,orig=orig,sem=other,best=best,
                    fresh=fresh,xecho=echo,reason=int(reason),field=int(hasfield),exact=exact)
    cards={}
    for model in (False,True):
        def score(t):
            m=main[t]
            return m['base']+(m['extra'] if model else 0.)
        def eligible(t):
            m=main[t]
            return bool(m['direct'] or (model and m['best']>.32 and m['fresh']>.5 and (m['sem']>.3 or m['xecho']>.36)))
        eligible_set=set(old+lanes['v']+lanes['reply']+neighbor) if not model else set(main)
        ranked=sorted((t for t in eligible_set if t in main),key=lambda t:(-score(t),-t))
        alt=[t for t in ranked if t not in old][:24]
        pool=uniq(old[:96]+alt+old[96:])[:120]
        additions=[t for t in ranked if t in pool and t not in oldused and eligible(t)
                   and score(t)>=(1.40 if model else 1.15)][:3]
        tag='model' if model else 'link'
        cards[tag]={'pool':pool,'add':additions,'raw':ranked}
    return cards,keep,main

def repack(idx,req,view,base,keep,additions):
    if not additions:return base
    owner=req.db
    if idx.db is not owner or not owner.allowed(req.access) or owner.incomplete or view.db is not owner or view.version!=owner._version:return Result('stale')
    spans=list(base.packet.spans)
    note=base.packet.system_reference.split('\n',2)[1]
    kept=set(keep)
    best=base
    for t in additions:
        if t not in idx.meta or t in best.packet.used_turns:continue
        tspan=Span(t,0,len(idx.text[t]),'联想线索·未确认同一经历或现状')
        trial=spans[:]
        while True:
            plan=Plan('association',note,tuple(trial+[tspan]),True)
            packet=owner.deliver(view,req.access,req.at,plan,budget=4245,cap=12)
            if packet.result=='association':
                if not kept.issubset(packet.used_turns) or not verify_packet(view,packet):raise ValueError('packet')
                best=replace(base,outcome='association',packet=packet)
                spans=list(packet.spans);kept.add(t);break
            if packet.result!='budget':return Result('stale')
            choices=[sp for sp in trial if sp.turn not in kept]
            if not choices or len(spans)-len(trial)>=1:break
            trial.remove(choices[-1])
    return best

