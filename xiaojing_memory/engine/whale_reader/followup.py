"""One evidence-grounded second search, then close the loop.
Consumes previous search output, no labels. Never interpolate generated words into a reference.
Run on the same visible prefix. Optionally refresh the capped pool rather than just rerank.
"""
from __future__ import annotations
from pathlib import Path
import sys,json,time,math,hashlib,os,re
from collections import defaultdict


from .assembly import (candidates,pick,meaningful,overlap,info,freq,tick,calendar_tag,
    COUNT,SPECIFIC,CORRECT,COUNT,DECIDED,FACT,DIRECT,VERIFY,AGG,ANCHOR,CARRY)
from .memory_index import (keys,archive_ok,top,nonoverlap,rankmap,uniq,rrf,local,eligible)

from .retrieval import CAP,ROUTE_LIMIT

from itertools import chain

def excerpts(c,request,cues,anchors):
    # Use search strings and reproducible terms present in an anchor to point to different dates.
    rawq=meaningful(keys(request))
    lanes=[]
    for e in cues:
        ck=top(c.lookup,e,18)
        card=uniq(t for j in ck for t in c.cards[j].ids)
        lanes.append(rrf([(top(c.full,e,70),1.),(top(c.parts,e,60),.88),(top(c.assist,e,45),.46),
                          (top(c.window,e,30),.46),(card,.81)],9)[0])
    return lanes

HOPE=re.compile(r'要是|如果|得看|也许|可能|还没|再说|得等|答应|说定|改到|改成|以后|原定|不再|后来|当时|没去|回头|约好|原来|现在|终于|最后|还是|一共|第一次|其实|我说错了|忘了')
STATUS=re.compile(r'记错|原来|之前|当时|后来|补给|齐了|办妥|给过|还过|试了|交给|见了|帮了|没办|没去|没来|没成|已[经还]|还了|没还|发过|完成|换成|改成|错了|过期|退了|再也不|解决|弄好|推迟|已发|到手|取了|成了|算了|取消|拖到|失败|没回|作废|不去了|更正|收到了')
def source_links(c,q,roots,candidate,seen,angle):
    """Get neighbors and corrections of selected anchors; weak jumps must have a second cue."""
    qkeys=meaningful(keys(q))
    seen=set(seen);selected=set(roots)
    rel=defaultdict(float)
    for j,t in enumerate(roots[:5]):
        e=meaningful(c.tok[t]);fresh=e-qkeys
        if not e:continue
        top_terms=sorted(fresh,key=lambda s:(-freq(c,s)-.2*len(s),s))
        # Use 2/3-grams that are unusual within this history, never the generated card prose as facts.
        handles=nonoverlap([b for b in top_terms if 2<len(b)<=4 and 1<c.df.get(b,0)<=len(c.ok)*.038])
        handles=sorted(handles,key=lambda s:(-freq(c,s),s))[:8]
        links=[t2 for k in sorted(c.byturn[t] if t in c.byturn else [])for t2 in c.cards[k].ids]
        nearby=c.nearby(t,3)
        crosses=top(c.full,' '.join(handles),26)if handles else []
        for u in set(links+nearby+crosses+candidate[:24])-selected:
            if u not in c.ok:continue
            text=c.rows[u].text
            shared=overlap(c,fresh,c.tok[u]);direct=overlap(c,qkeys,c.tok[u])
            status=bool(STATUS.search(text))
            critical=bool(ANCHOR.search(text)or HOPE.search(text) or SPECIFIC.search(text))
            near=bool(u in nearby and abs(t-u)<=2)
            leads=bool((near and (CARRY.search(c.rows[max(u,t)].text) or len(c.rows[max(t,u)].text)<26)))
            same=u in links
            strong=shared>=4.4 or direct>=4.5
            if not same and not near and not (strong and (direct>=3.2 or shared>=7. or status)):continue
            if near and not same and not (critical or leads or strong):continue
            score=(2.85*same+1.16*near+.66*leads+1.03*status+.45*critical+.27*min(shared,10)+.22*min(9,direct)
                   +.25*int(u>t)+.32*int(angle in ('revision','promise','condition')and status)-.21*j)
            if u in seen:score-=.72
            rel[u]=max(rel[u],score)
    return sorted(rel,key=lambda t:(-rel[t],-t)),rel

def requery(c,q,case,plan,initial,lane,dense=None,open_search=True):
    if not eligible(q)or not case['paths']:return [],{}
    orig=case['pools'][lane]
    core=plan['core'];also=plan['also'];look=plan['look'];angle=plan['angle']
    assert set(core+also)<=set(plan['seen'])<=set(orig)<=c.ok
    roots=uniq(core+also+initial[:2])[:8]
    dense=dense or []
    targets=excerpts(c,q,look,roots)if open_search else []
    channels=targets+dense
    extra,_=rrf([(s,1.0)for s in channels],7)
    links,ls=source_links(c,q,roots,extra,plan['seen'],angle)
    if not open_search:
        links=[u for u in links if u in orig];ls={u:v for u,v in ls.items()if u in orig}
    # First pass and refresh pass both cap at 120. Keep all model-visible anchors, plus upper-ranked originals.
    selected=uniq(core+also+initial[:16]+plan['seen']+orig[:25]+links[:7]+
        [a[j]for j in range(9)for a in channels if j<len(a)]+extra+orig)[:ROUTE_LIMIT]
    if not open_search:selected=orig
    assert len(selected)<=ROUTE_LIMIT and set(core+also+initial[:12])<=set(selected)<=c.ok
    return selected,dict(roots=roots,anchors=core,also=also,considered=plan['seen'],angle=angle,look=look,
       links=links[:28],strength={str(t):round(ls[t],4)for t in links[:28]},
       direct=[u[:32]for u in targets],dense=[u[:32]for u in dense],extra=extra[:40],original=orig)
