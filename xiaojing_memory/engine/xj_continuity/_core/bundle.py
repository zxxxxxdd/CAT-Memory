"""Source-bounded event bundles. Edges guide lookup; they do not assert equality."""
from collections import defaultdict
from dataclasses import dataclass
from .experience import local,anchors,SCOPE,UPDATE,DETAIL,Span,Plan,ap,safe,SUPPRESS
import re
@dataclass(frozen=True)
class Bundle:
    seed:int
    members:tuple
    key:str
    role:str
    score:float
def best_phrase(idx,a,b):
    # Require a distinctive phrase or two disjoint keys for distant associations.
    common=idx.terms[a]&idx.terms[b]
    rare=sorted((k for k in common if len(k)==2 and idx.counts[k]<=65),key=lambda k:(idx.counts[k],k))
    phrases=sorted((k for k in common if len(k)>=3 and idx.counts[k]<=24),key=lambda k:(idx.counts[k],-len(k),k))
    if phrases:return phrases[0]
    for i,s in enumerate(rare):
        if any(t[1]!=s[0] and t[0]!=s[1] for t in rare[i+1:]):return s
    return ''
def facet(s):
    return ('update' if UPDATE.search(s) else 'scope' if SCOPE.search(s) else
            'detail' if DETAIL.search(s) else 'context')
def expand(idx,t,limit=3):
    # Bounded second search using the source's own handles, even if absent from the query.
    rare=sorted((k for k in idx.terms[t] if len(k)==2 and 1<idx.counts[k]<=65),key=lambda k:(idx.counts[k],k))
    out=[]
    for u in sorted({n for k in rare[:14] for n in idx.postings[k]}):
        if t==u or SUPPRESS.search(idx.text[u]):continue
        key=best_phrase(idx,t,u)
        if not key:continue
        shared=idx.terms[t]&idx.terms[u]
        amount=sum(1 for k in shared if len(k)==2 and idx.counts[k]<65)
        typ=facet(idx.text[u])
        strength=min(amount,9)+dict(scope=3,update=3,detail=1,context=0)[typ]
        if strength>=5:out.append(Bundle(t,(t,u),key,typ,strength))
    return sorted(out,key=lambda b:(-b.score,-b.members[-1]))[:limit]

def windows(idx,q,ranked):
    # Does a short local exchange cover parts of the question that no single turn does?
    qkeys={k for k in anchors(q)if len(k)==2 and 0<idx.counts[k]<120}
    if len(qkeys)<2:return []
    out=[]
    for t in ranked[:60]:
        if not idx.terms[t]&qkeys or len(idx.text[t])>230:continue
        group={t}
        for z in idx.adjacent[t]:
            group.add(z)
            group.update(idx.adjacent[z])
        group=sorted(k for k in group if len(idx.text[k])<=230 and not SUPPRESS.search(idx.text[k]))
        keys={k:qkeys&idx.terms[k]for k in group}
        for u in group:
            if u>=t or t-u>2 or not keys[u]-keys[t] or not keys[t]-keys[u]:continue
            pair=keys[u]|keys[t]
            if len(pair)<2:continue
            raw=[z for z in group if u<=z<=t]
            if len(raw)!=t-u+1:continue
            if not any(DETAIL.search(idx.text[z])or SCOPE.search(idx.text[z])for z in raw):continue
            score=sum(idx.weight(k)for k in sorted(pair))/(1+.12*(t-u))
            out.append(Bundle(t,tuple(raw),sorted(pair)[0],'conversation',score))
    return sorted(out,key=lambda b:(-b.score,-b.seed))[:1]
def assemble(idx,ranked,q):
    edges=[]
    for t in ranked[:4]:
        links=expand(idx,t,2)
        edges.extend(links)
    result=[]
    # One context switch per answer. Preserve the leading retrieved evidence.
    for b in windows(idx,q,ranked):
        if not all(t in ranked[:8] for t in b.members):result.extend(b.members)
    for b in sorted(edges,key=lambda b:(-b.score,-b.seed)):
        if b.role=='context':continue
        if b.members[-1] not in ranked[:6]:result.append(b.members[-1])
    return list(dict.fromkeys(result))[:3]
def day_group(idx,events):
    """Allow repeated references to one event, never count them as independent votes."""
    strong=[e for e in events if e.weight>=6]
    if not strong:return ()
    e=strong[0]
    others=[]
    for o in strong[1:]:
        if e.named or o.named or e.turn==o.turn:return ()
        if not best_phrase(idx,e.turn,o.turn):return ()
        if not (e.keys&o.keys):return ()
        others.append(o.turn)
    return (e,tuple(others))
def support_for_date(idx,e,others,view):
    # Collect a second reference only for the same date or a local accompanying detail.
    if others:return list(others)[:2]
    related=[]
    # Search for retellings that supply missing details, even when the query has
    # no content keywords. Avoid using the second hop as a new search seed.
    from . import dates
    opts=[]
    for u,_,_ in idx.full.top(idx.text[e.turn],32):
        if u==e.turn or len(idx.text[u])>250 or SUPPRESS.search(idx.text[u]):continue
        delta=abs((view.at-local(view.owner(u).sent)).total_seconds())
        if delta>30*86400:continue
        other=idx.text[u]
        if re.search('假如|假设|没说过|别再|不一定|说错|取消|暂缓|作废|改到|不用提醒|[？?]',other):continue
        same=False;different=False
        for tok in dates.scan_date_tokens(other):
            if tok['narrative'] or tok['kind'] not in ('md','dom_month','iso','weekday'):continue
            day=dates.resolve_date(tok,local(view.owner(u).sent).date())
            if day==e.when:same=True
            elif day:different=True
        if different:continue
        if same and re.fullmatch(r'(?:好|行|记了|嗯|对|记住了|记下了)[，, ]*.{2,9}',other) and u==e.turn+1 and u in idx.adjacent[e.turn]:
            opts.append((8,u));continue
        key=best_phrase(idx,e.turn,u)
        if not key:continue
        score=len({k for k in idx.terms[u]&e.keys if len(k)==2 and idx.counts[k]<45})
        if same:score+=4
        if facet(other)!='context':score+=1
        if score>=4:opts.append((score,u))
    for _,u in sorted(opts,reverse=True)[:2]:related.append(u)
    for z in idx.adjacent[e.turn]:
        s=idx.text[z]
        if len(s)>220 or SUPPRESS.search(s):continue
        delta=abs((local(view.owner(e.turn).sent)-local(view.owner(z).sent)).total_seconds())
        if delta>240 or z in related:continue
        if (len(e.keys&idx.terms[z])>=1 and facet(s)!='context') or re.search(
            r'^(?:它|他|她|那天|到时候|别忘|记得|必须|我看他|我看她)',s) and (
            z==e.turn+1 and (SCOPE.search(s) or DETAIL.search(s) or len(s)<=48)):
            related.append(z)
    return related[:2]

def echo(idx,q,ranked,exclude):
    """A distinctive shared phrase + a missing qualification. No date requirement.
    On ambiguous collisions, withhold the reference. One row is never synthesized
    from several people, and a gap in history is not filled from the current question.
    """
    if len(q)>145 or re.search('假如|如果|万一|假设|听说|说不定|我朋友|[“”「」]|别提|你讨厌|你必须|帮我.{0,15}(?:回复|发|写|转达)|发.{0,6}群|群里|写一句话|怎么回|转发',q):return
    if not re.search('我想|想再|还想|又想|打算|准备|正要|记不|记得|我该|帮我|怎么办|上次|之前|明天|试着|下次|再去|想给|还有|问我|我也想|今天要',q):return
    terms=anchors(q)
    candidates=[]
    for t in ranked[:12]:
        s=idx.text[t]
        if t in exclude or len(s)>480 or SUPPRESS.search(s) or re.search('如果是|要是我|好像|也许|说不定|可能是|听说|举例|[？?]',s):continue
        if not re.search('其实|我纠正|固定|只有|只限|别的|其他|除非|才会|否则|只要|最晚|之前|每周|每次|只在|我不|我喜欢|我答应|欠|上次|我怕|我得|以后|我想要|为了|所以|习惯|改成|换成',s):continue
        shared=terms & idx.terms[t]
        # Shared pronouns, common time units and discourse fragments are weak
        # even when statistically rare within a small personal history.
        rare=[k for k in shared if len(k)==2 and idx.counts[k]<45
              and not re.search(r'[我他她它你的了]|提前|分钟|小时|时候|发条|消息|还有|上次|记得|随后|再去|去买|你说|几号|准备|明天|之前|今天|一[个次]',k)]
        if not any(a!=b and a[1]!=b[0] and b[1]!=a[0]for a in rare for b in rare):continue
        if re.search(r'欠|借|垫|帮.{0,3}忙|还钱|答应',q) and not any(not re.search(r'欠|借|钱|还|答应|帮|人情|[一二三四五六七八九十百千万零0-9]',k)for k in rare):continue
        score=sum(idx.weight(k)for k in sorted(rare))+.8*bool(SCOPE.search(s) or UPDATE.search(s))
        candidates.append((score,t))
    if not candidates:return
    candidates.sort(reverse=True)
    score,t=candidates[0]
    if len(candidates)>1 and candidates[1][0]>=.8*score and not best_phrase(idx,t,candidates[1][1]):return
    if any(u>t and (u not in idx.text or idx.terms[u] & terms)for u in idx.resets):return
    if any(u>t and best_phrase(idx,u,t) for u in idx.changes):return
    if any(u in idx.terms and (u==t or best_phrase(idx,u,t)) for u in exclude):return
    return t
