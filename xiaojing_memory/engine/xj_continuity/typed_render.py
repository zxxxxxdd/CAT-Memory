"""Owner-only evidence presentation. The rendered packet has no unconstrained model text.
Answerer always sees the original, unabridged owner turns attached to a selected item.
Prior authority checks, due-day framing, and explicit assistant attributions are atomic.
"""
import re,sys,math,json
from .u4_reader import *
from .u3_render import today,line,active_pool
from ._core.weigh import TAGS
from ._core.interpret import NEWCLAIM,ASK_WIDE,CORRECTNOW
from ._core.terse import fmt
from .u3_links import local
MAX=4245;N=12
BORING={'可能有更新或例外，核对是否同一件事','核对前情或变化，未核实现状','优先核对，未核实现状','核对有无矛盾，未核实现状'}
DETAIL=re.compile('约定|答应|准备|下次|例外|定下|确认|以后|如果|之前|先|要是|说好|[得别要]去|改口|其实|后来|才是|不是|至今|尤其|条件|已经|从来|没[得还用]|只能|最后|说错|发誓|坚持|改成|又把|补[了给]|之前是')
DRAFT=re.compile(r'怎么[回说写问跟开提讲聊答表]|说啥|说什么|写什么|想说|发条|措辞|口气|短信|话头|开场|跟.{0,8}提|卡片|祝福|评语|讲什么|说得|写[句一封首点]|招呼|怎么谢|发个|发给|给.{0,6}写|问[问她他]|打个?电话|代[转拟]|发消息|帮我拟|回[他她]|朋友圈')
ACT=re.compile(r'怎么办|要不要|拿不准|打算|给.{0,13}(?:[送买带选找]点?|准备|挑)|想(?:去|买|给|带|换|送|挑|听|看|帮|写|做|学|问|约)|合适|不知道|帮我|你觉得|推荐|不好|行吗|行不行|在想|准备|该[怎带]|怎么[才做]|你看|有什么[需得要]|留意|介意|纠结|有啥|适合|我想把|会不会|改天|约[我他她]|怎么[办改]|有点[怕烦]|愁|担心|建议|没想好|盘盘|列个')
COUNT=re.compile(r'一起算|加起来|多少笔|几笔|总共|一共|列[出个张]|分开算|各自|分别|要[个一]清单|总数|算算账|盘一盘|[清对记做理]账|算下来|所有|按天|都有哪些|总价|多少[天笔钱]|算一下|哪几|清一清|盘点')
TIMEQ=re.compile(r'日子|什么时候|哪天|哪日|几月|几号|多久|星期几|周几|上次|多少天|那次|当时|几点|哪[一几]回|农历|阴历|[下本上]个?月|[本上这下]周|月份|春节前|日历|过期|到期|提前|还得等|约在|几时|还差几天|明天|后天')
DISCOVER=re.compile(r'还有|提过|说好|说了|回忆|当初|还记|记不|记得|是什么|分别|对不对|[哪几]个|哪儿|还[是有]|谁|到底|之后|之后又|怎么来的|原因|后来|过程|经过|什么事|什么名字|那[个次支位件笔]|最后|结果|怎么说的|什么来着')
PRICES=re.compile(r'报[账销]|预算|多少钱|记[的个]?账|开销|费用|花了|还款|欠账|借了?|[笔项][钱账]|还没还|借钱|垫[了付的]|一共|算[算一下]|加起来|报个账|进账|花销|[付收还]钱|[块元]钱|房租|电费|水费|金额')
def protect(z,selected=()):
    old=set(z['used'])
    return (set(z.get('core',()))|set(z.get('due',()))|set(z.get('check',()))|set(t[0]for t in z.get('support',()))|
            set(t[0]for t in z.get('mark_evidence',()))|set(selected))&old
def tag(a):return a[4] if len(a)==5 and isinstance(a[4],str)else ''
def into(a,hint=None):
    if tag(a)and tag(a)not in BORING:return list(a)
    return list(a[:4])+([hint]if hint else [])
def dayline(d):
    kind,score,dt,token=d
    if kind=='date' and 0<len(token)<=24 and not re.search('[<>【】\n]',token):return '当时的“'+token+'”可能指'+dt+'，有无改期另核'
    if kind=='week':return '核对'+dt+'是否仍按每周约定'
    return ''
def stage(q,z,b,has_date):
    if z.get('angle')=='sum' or COUNT.search(q)or b['kind']=='tally':return 'count'
    if not NEWCLAIM.search(q)and(b['opposite'] or b['kind']=='correct' or z.get('angle')=='correct' or VERIFY.search(q)):return 'premise'
    if has_date or b['kind']=='condition'or z.get('angle')=='condition':return 'condition'
    if DRAFT.search(q):return 'express'
    if ACT.search(q) or b['kind']=='choice' or z.get('angle')=='apply':return 'action'
    if PROCESS.search(q) or DISCOVER.search(q) or b['next']:return 'story'
    return 'fact'
def guidance(q,ts,z,b,lead,dif,has_date,small=False):
    task=stage(q,z,b,has_date)
    instructions={
     'count':'逐项认清是谁、哪次、多少和进展再算。重复说的只算一次。列明已知分项再给总数。未核实的分开。',
     'premise':'逐一核实问法里的每个前提。记对的照认，记岔的直接说准确版本并讲清出入，再把他这次要办的事答完。',
     'condition':'把相关的旧约、时间、条件、例外与现在的处境对上。说清哪些适用，哪些还得确认，然后给实际建议。',
     'express':'留意对方的个人细节或没办完的事。把有关的细节真正用进这次措辞里，给一句现在用得上的说法，别只回忆。',
     'action':'顺着眼下这件事想起会改变做法的具体经历、约定和在意的细节。让它们实际影响你的建议，照顾他这次要办的事。',
     'story':'顺着同一件事，说全相关的人、当时细节、前因和后来变化。缺结局别补。',
     'fact':'直接回答问到的各点，带上能核实的具体细节和最后进展。'
    }
    primary='、'.join(str(t)for t in lead[:6])
    now='当前'+today(ts)+'。'
    reasoning=('先核对第'+primary+'轮和同一件事的后续。' if primary else '')
    parts=[]
    if narrow(q) or DRAFT.search(q):
        parts+=['给本人的私下建议和向旁人说的话分开。对外不泄露或暗示隐私，不捏造理由。']
    if DRAFT.search(q)and task!='express'and not small:parts+=['需要回应别人就给出具体说法。']
    if TIMEQ.search(q)or has_date:parts+=['相对时间从说话当天推算，另核事件日期。']
    if PRICES.search(q):parts+=['金额按对象、用途、月份分清，不能把旧账当新账。']
    if dif and not small:parts+=['第'+'、'.join(str(t)for t in dif[:2])+'轮可能另有所指，先辨清。']
    main=instructions[task]
    if not small:
        main+='留意一句话里的几件事和容易漏的小条件，分开不同人、前后两次和例外。'
        if task in ('action','express','condition','premise'):
            main+='说清是以前哪件具体的事让你这样建议，给出当下可以做或说的内容。建议和已经发生的事分清。'
    ending='同一件事才合并。用原话支持的人名、时间、数字和结果回答，想做不算做过，缺哪项就说哪项不清楚。像平时聊天，不报编号或核对过程。'
    if small:ending='只说能证实的细节，不串人串事。计划不等于结果，缺的直说。自然回答，不报编号。'
    else:ending+='答全他关心的各点，不编造场景、心理、动作或原话。'
    return now+reasoning+main+''.join(parts)+ending
def evidence_ids(check):
    return unique(*[[t for t,a,b in check[k]]for k in ('anchor','opposite','next','detail')])
def validate_pointer(e,rows):
    t,a,b=e
    if t not in rows or not all(type(k)is int for k in e):raise ValueError('foreign reference')
    s=rows[t][3]
    if (a,b)not in set(clause_offsets(s)):raise ValueError('not a primary span')
    return s[a:b]
def marks(q,rows,check,used,*,cap=4):
    if narrow(q):return []
    loc=[];n=Counter();seen=set()
    per={'anchor':0,'next':0,'detail':0,'opposite':0}
    for k in ['anchor','opposite','next','detail','anchor','detail','next','anchor','detail','opposite','next','detail']:
        while per[k]<len(check[k]):
            t,a,b=check[k][per[k]];per[k]+=1
            if t not in used or n[t]>=2:continue
            raw=validate_pointer([t,a,b],rows)
            norm=raw.strip()
            if not fieldlimits(norm) or norm in seen or SENSITIVE.search(norm):continue
            seen.add(norm)
            local=[t,a,b]
            loc.append((local,js([t,TAGS[k],raw])))
            n[t]+=1;break
        if len(loc)>=cap:break
    return loc
def answerable(q,z,v,first,check):
    if not first or not check or not first['pivot'] or not check['anchor']:return False
    if first['kind']=='unknown'or check['kind']=='unknown':return False
    if z['status']!='selected'or z['due']or z.get('angle')=='respect'or not z['used']or z['format']!='terse':return False
    if any(z.get(k) for k in ('checks','replies','confirmed_pairs','boundary')):return False
    if v['route']not in ('private','calendar','read'):return False
    return True
def identity(s,z,why):
    return s,z,dict(mode='unchanged',cause=why,add=[],drop=[],new_pool=[],old_pool=[],marked=[],claims=[])
def propose(q,z,v,first,check,plan,rr):
    used=set(z['used']);pool=set(z['pool'])
    learn=set(first['pivot']+first['later']+first['link'])
    out=evidence_ids(check)
    dates={int(t):d for t,d in v.get('dates',{}).items()}
    primary=set(t for t,a,b in check['anchor']+check['opposite'])
    verified=set(t for t,a,b in check['next'])
    paths={t:(path,src,k)for t,path,src,k in plan['steps']}
    fresh=set(out)-used
    order=[]
    for t in out:
        if t not in fresh:continue
        if v['route']=='read'and t not in pool:continue
        if v['route']=='calendar'and t not in dates:continue
        trace=paths.get(t,['none'])[0]
        liter=trace in ('literal','work','when','adjacent')
        agreement=t in learn
        if not(agreement or liter or t in primary or t in dates):continue
        score=4*(t in primary)+2.6*(t in verified)+2.1*agreement+1.6*(t in dates)+1.35*liter+.7*(t in pool)+(.9 if t in first['pivot'] else 0)
        if score<2.:continue
        order.append((round(score,3),t))
    order.sort(key=lambda p:(-p[0],out.index(p[1]),p[1]))
    return [t for s,t in order if t in primary or t in verified or (t in learn and rr.get(t,-6)>-.28) or paths.get(t,[''])[0]in ('literal','work','when','adjacent')][:4],out,dates
def render(q,ts,z,s,body,v,first,check,plan,rr,rows,variant='full',*,owner_private):
    """Returns the unchanged packet when no permissible delta is proven.
    Caller must not deliver any packet if its access or revision check fails."""
    if owner_private is not True:raise PermissionError('not an owner-private request')
    if not answerable(q,z,v,first,check):return identity(s,z,'ineligible')
    if policy(q,ts,z,owner_private=owner_private)!=v['route']:raise PermissionError('stale rights')
    if sha(s.encode())!=z['sha']or z['chars']!=len(s)or [r[0]for r in body]!=z['used']:raise ValueError('stale packet')
    for k in (*CUES0,'other'):
        for address in check[k]:validate_pointer(address,rows)
    original=z['used'];oldset=set(original);look={a[0]:list(a)for a in body}
    offers,positives,dates=propose(q,z,v,first,check,plan,rr)
    assert all(t<=v['cut']for t in positives)
    reviewed=set(first['pivot']+first['link']+first['later'])
    support=set(positives)&reviewed
    double=bool(support)
    leadturns=unique([a[0]for a in check['anchor']],first['pivot'])
    other=[t for t,a,b in check['other']if t not in set(positives)]
    # A novel link is tentative. If both reads disagreed entirely, only restore an exact
    # same-title / original selected phrase follow-up, never rebuild the old packet around it.
    if not double:
        traced={t for t,k,o,w in plan['steps'] if k in ('literal','work','when')}
        offers=[t for t in offers if t in traced]
        if not offers:return identity(s,z,'unstable')
    for t in offers:
        a=rows[t]
        if t not in rows or a[0]!=t or len(a)!=4 or not good(a[3]):raise ValueError('unapproved source')
        if not (t<=v['cut']and a[1][:10]<=ts[:10]):raise ValueError('source newer than query')
        if narrow(q)and SENSITIVE.search(a[3]):raise ValueError('sensitive source')
        look[t]=list(a)
        if t in dates:
            note=dayline(dates[t])
            if note:look[t].append(note)
    locked=protect(z,unique(positives,first['pivot'],first['later']))| (oldset-set(v['retained']))
    # Earlier rows indicating corrections or a binding date/condition are protected.
    locked.update(t for t in original if (tag(look[t]) and tag(look[t])not in BORING)or CORRECTNOW.search(look[t][3]))
    outside=[t for t in original if t not in locked]
    def score(t):
        return (2.5*(t in reviewed)+.75*(t in z.get('also',()))-.45*(t in first.get('apart',()))-1.15*(t in other)
            +.65*bool(DETAIL.search(look[t][3]))+.40*math.tanh(rr.get(t,-6)*.2)-original.index(t)*.025)
    outside.sort(key=lambda t:(score(t),-original.index(t)))
    if variant not in ('full','recovery','clean','anchored','trim'):raise ValueError('unknown strategy')
    def lead(ids):
        return [t for t in unique(leadturns,[x[0]for x in check['opposite']+check['next']],positives,z.get('core',())) if t in ids][:6]
    def arrange(ids,verbose=False):
        keys=lead(ids)
        hint=guidance(q,ts,z,check,keys,[t for t in other if t in ids],any(t in dates for t in ids),not verbose)
        chosen=marks(q,rows,check,set(ids),cap=4)
        parts=[];memo=[]
        for t in ids:
            a=look[t]
            if t in locked and t not in v['retained']:parts.append(line(a));continue
            p=into(a)
            parts.append(line(p))
        text='\n'.join([MARK,hint,*parts])
        extra=MAX-len(text);stems=''
        for loc,arg in chosen:
            prefix=' 关键原句已定位，须看上下文。' if not stems else ''
            if len(prefix)+len(arg)>extra:continue
            stems+=prefix+arg;extra-=len(prefix)+len(arg);memo.append(loc)
        if stems:text='\n'.join([MARK,hint+stems,*parts])
        return text,memo
    def attempt(ids):
        out,memo=arrange(ids,True)
        if len(out)>MAX:out,memo=arrange(ids)
        return out,memo
    ids=list(original);added=[]
    for t in offers:
        if variant=='anchored'and t not in support:continue
        proposal=list(ids)
        # Keep relative order of shared rows intact. Only replace low-support original tails.
        proposal.append(t)
        for u in outside:
            if len(proposal)<=N and len(attempt(proposal)[0])<=MAX:break
            if u in proposal:proposal.remove(u)
        if len(proposal)>N or len(attempt(proposal)[0])>MAX:continue
        if len(set(original)-set(proposal))>min(4,len(added)+2):continue
        ids=proposal;added.append(t)
    if variant=='recovery' and not added:return identity(s,z,'recovery_only')
    if variant=='clean'and not added and not CHECK_DETAIL.search(q):return identity(s,z,'detail_only')
    if not added and not set(positives)&set(first['pivot']):return identity(s,z,'unchanged_no_agreement')
    if variant=='trim':
        # Check removing purely distracting tails. Only select items explicitly rejected
        # at both stages, never protected legacy material or an old source of a date.
        both=set(other)&set(first['apart'])
        ids=[t for t in ids if t not in both or t in locked or t in added]
    if not added and not double:return identity(s,z,'no_verified_add')
    if not added and not set(leadturns)&oldset:return identity(s,z,'no_pivot')
    ordered=ids
    if added:
        # Preserve the original baseline order among prior rows, and lead with the strongest additions.
        front=[t for t in added if t in leadturns or t in dates]
        ordered=unique(front,ids)
    text,memo=attempt(ordered)
    if len(text)>MAX or not ordered or not locked<=set(ordered):return identity(s,z,'bounded')
    if not added and not memo and variant=='anchored':return identity(s,z,'no_mark')
    assert len(ordered)<=N and len(set(ordered))==len(ordered)
    assert all(list(raw[:4])==json.loads(ln)[:4]for raw,ln in zip((look[t]for t in ordered),text.split('\n')[2:],strict=True))
    assert set(added)==set(ordered)-oldset
    # Charge all additional visible slots to the one bounded candidate pool. An outside
    # probe is only a proposal until it passes the second reader or the nominated shortlist.
    chosen=unique(added,[t for t in positives if t not in oldset and t in rows and t in reviewed],
         [t for t in first['pivot']if t not in oldset and t in rows])
    if v['route']=='calendar':chosen=[t for t in chosen if t in dates]
    if v['route']=='read':chosen=[t for t in chosen if t in z['pool']]
    pool,removed=active_pool(z['pool'],original,chosen)
    assert set(ordered)<=set(pool)
    meta=dict(z,used=ordered,full=ordered,pool=pool,sha=sha(text.encode()),chars=len(text),
              mark_count=len(memo),mark_evidence=memo,mark_turns=unique([t for t,a,b in memo]),
              reading=check['kind'],reader='two_stage')
    trace=dict(mode=stage(q,z,check,bool(set(added)&set(dates))),add=added,drop=[t for t in original if t not in set(ordered)],
         new_pool=[t for t in pool if t not in z['pool']],old_pool=removed,marked=memo,claims=positives,
         kept=lead(ordered),double=double,novel=[t for t in added if t not in reviewed],routed=True)
    return text,meta,trace
CUES0=('anchor','detail','next','opposite')
CHECK_DETAIL=re.compile(r'怎么|为什|你说|你觉得|[想打]算|帮我|记得|写|说|合适|[哪几]个|要不要|打算|我想|如何|行吗')
