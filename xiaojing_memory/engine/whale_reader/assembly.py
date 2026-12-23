"""Materialize source-only packets inside the archive/permission boundary.

No benchmark IDs, rubric, known answers, chosen examples or calendar derived from question IDs.
The archive's own encoder and verifier are used as the last step. Never quote a directory entry.
"""
from __future__ import annotations
import math, re, json, hashlib
from dataclasses import dataclass
from datetime import timedelta
from collections import defaultdict
from .memory_index import (eligible, keys, nonoverlap, local, signals, CERTAIN, neat, AGG, EXPLICIT, CHIT, MENTION,
    archive_ok,rankmap,uniq,situation)
from .retrieval import (order,CAP,BUDGET,MONETARY,CORRECT,PREF,CONFIRM,FORMER,FIRST,BROAD,
    TIMEQUERY,qfeatures,CARRY,Span,Plan,verify_packet,Packet)
from .when import calendar_hits,HARD,CLOSE,UNCERTAIN
from .evidence import HEADER
from . import terse
from .discretion import rule_note,might_have_other_readers

SHORT=re.compile(r'^(?:嗯+|对啊|好吧|好的|算了|行吧|知道了|好嘞|收到|谢啦|笑死|[哦嗯好行对哈哈噢啊呀\s])+[。！.!~～]*$')
TALK=re.compile(r'^(?:小.{0,1}[，,])?(?:早|中午|晚|上午|下午|今晚|今天|明天|晚上|这会|累|困|看了|忙完|终于|刚|下班|吃完|我回|好久|没什么|先.+休息|回到)')
DECIDED=re.compile(r'说好|说定|答应|欠|借|还没|约好|约了|给我记|记在|提醒|记得|别忘|得给|约的是|保证|定了|请客|说准|想送|你别|一定要|每周|例外|留给|到时候|那天|我负责|交代|承诺|限期|打赌|打算|要是|以防|除非|之前必须|只[用吃喝买]|帮我记|作废|叫我|换成|不再|以后')
SPECIFIC=re.compile(r'[\d零一二三四五六七八九十百千两]+(?:年|月|日|号|点|天|周|分|块|万|钱|元|斤|岁|次|笔|个|瓶|公里|趟|包|件|小时|分钟|张)|《[^》\n]{1,25}》')
FACT=re.compile(r'当时|以前|上次|之前|最早|发生|断断续续|弄错|记错|搞错|又|不是|从来|从没|一直|昨[晚天]|原来|其实|特意|回来|之后|那天|了[，。！]|第一次|现在|不再|后来|结果|最后|原因|因为|反而|所以')
PROPOSE=re.compile(r'刚|好累|醒了|早上|周[一二三四五六日天]|一会|今天|到[家了]|明天|下班|好困|小睡|睡醒|忙完|空闲|有空|吃过|早[啊安]|早[，。,！!]|现在|起来|晚[上安]|休息|散步|出门|中午|午饭|午休|上班|起床|缓[个一]|这会')
DIRECT=re.compile(r'我问|你知道|你记得|你还记得|之前|帮我|上回|提醒|什么时候|几[号点天次个]|什么来着|谁|哪里|哪天|一共|记不清|记得吗|忘记|算算|问你|说过|当时|上次|那件事|那笔|还记不记得')
FOLLOW=re.compile(r'上次|后来|过吗|说过|还记|最近|之后|刚刚|刚才|刚|这两天|今天|昨[晚天]|明[晚天]|最近|现在|上回|那件事|对了|怎么|一直|又|再|还没|那个|这件事|这回|之前|还在|回去|那事|答应|究竟|先|一会')
COUNT=re.compile(r'一共|清一清|一笔|盘点|总共|加起来|还了没|没还|谁欠|多少|核对|记账|还有哪些|分别|几次|几笔|理清|理理|理一理|整理')
ANCHOR=re.compile(r'说好|答应|决定|确定|取消|已经|改期|改到|前提|条件|归还|借|承诺|说定|确认|记错|纠正|没去|不去|复发|第一次|算错|没有|改口|以后|只限|仅限|不准|不该|禁止|不要|那天|约了|定在|约定|到期|答复')
BUSY=re.compile(r'不想再|不想聊|只想|先别|别提|别管|不用你说|别打扰|到时候再说|我就问|说正事|回头聊|听我说|不要[再多]?管|不聊了|就陪|就这样')
VERIFY=re.compile(r'记得|是不是|是吧|[对是]吗|对不对|没错吧|对吧|这么说|这样[说写讲]|这样行|核对|确认|没记错|这样可以吗|来着|当时|我说的|我以为|我记成|记不清|我想说')
WANT_DATE=re.compile(r'哪天|几号|日期|哪一[天日]|星期几|什么时间|哪[个一]月|什么时候|还有几天|多少天|哪一年|周几|前几天|今天|明天|后天|时间|当天|农历|阴历|阳历|生日|取|约好|到期')
GENERIC_WORD=re.compile(r'时候|然后|所以|怎么|就是|这个|那个|这边|那边|今天|明天|昨天|当天|之前|有点|有些|感觉|这样|现在|今晚|最近|下来|一下|什么|怎么|这周|一会|两个|一个|那些|这里|那里|这么|那么|一点|每天|晚上|上午|下午|中午|早上|我说|你说|你看|时候|想起|是我|以后|这几|这两|昨天|出来|的话|那天|还有|后来|咱俩|有个|上次|对了|还没|好像|发现|今天|一天|大家|干嘛|知道|不是|刚才|但是|一直|这样|哪个|哪个|一次|已经|了吗|会不|能不|要不|不会|可以|记得|因为|是不是|已经|给我|记得|见信|如晤|觉得|特别|好像|一个|我想|怎么办|要是|时间|想问')
def meaningful(ts):
    return {k for k in ts if not GENERIC_WORD.search(k)}
def freq(c,k):return min(7.8,math.log((len(c.ok)+3)/(c.df.get(k,0)+1)))
def overlap(c,x,y):
    words=x & y
    if not words:return 0.
    ss=sorted((freq(c,z)+.45*(len(z)>2)+.35*(len(z)>3) for z in nonoverlap(words)),reverse=True)
    return round(ss[0]+.55*sum(ss[1:4]),3) if ss else 0.
def tick(pos,k=5):
    return 0. if not pos else k/(k-1+pos)
def confidence(v):
    return 1/(1+math.exp(max(-25.,min(25.,-v*.62))))
def numbers(text):
    return set(SPECIFIC.findall(text))
def info(c,t):
    s=c.rows[t].text
    return min(1.9,.26*c.signals[t]+.31*bool(DECIDED.search(s))+.22*bool(FACT.search(s))+
                 .32*bool(SPECIFIC.search(s))+.32*bool(CORRECT.search(s))+.1*(len(s)>20))

def moment(c,q,at,paths,allowed):
    """Current civil day is a key. Do not propose an unrelated calendar event in a focused question."""
    if not allowed or not paths.get('due_info') or BUSY.search(q):return []
    query=meaningful(keys(q))
    atday=local(at).date()
    focus_intent=bool(re.search(r'我想|想去|想问|想给|该|得去|打算|怕|准备|顺便|顺路|怎么办|应该|为啥|咋|算一算|咋办|不知[道不]咋|要不|有点担心|帮|还得|没回|张罗|拿不准|请假|的话|问我|跟.{1,4}说|你说|入手|提议|不太|做了|能不能|明天|后天|上周|下周|过年|快到|送.{0,5}什么|下回|再去|想买|会不会|约|打电话|下个|周末想',re.sub(r'随便跟你说|随口跟你说|跟你说(?:一声|两句|说闲话)','闲聊',q)))
    general=situation(q) and not DIRECT.search(q) and not focus_intent and len(q)<=100
    greetings=bool(CHIT.search(q)or PROPOSE.search(q) or TALK.search(q)or len(q)<12)
    direct_time=bool(re.search('今天.{0,6}(?:有啥|有事|有[什哪]|得|要|办|日程|还得|该|记|安排|忘|约)|(?:忘|漏|提醒).{0,6}今天',q))
    out=[]
    for t,v,word,cond in paths['due_info']:
        if t not in c.ok:continue
        match=[e for e in c.cal.sources.get(t,[])if e.day==atday and word==e.word and cond==e.conditional]
        if not match:continue
        z=max(match,key=lambda e:e.score)
        focus=overlap(c,query,z.keys)
        close=focus>=7.2 or (focus>=4.5 and direct_time)
        sure=bool(HARD.search(z.snippet) or DECIDED.search(z.snippet) or SPECIFIC.search(z.snippet))
        weight=v+.38*min(9,focus)+.45*sure+.55*(z.distance>=3)
        past=bool(re.search('回味|还记得|回想|过得|上周|昨天.{0,9}去过|上个月|那时|当时|那天还|真香|之前就|回来以后|老样子|上个星期|每个星期|每到|有一次|那顿|总在|每个?周|每逢',z.snippet))
        if past and not HARD.search(z.snippet):continue
        if (general and (greetings or v>=4.6) and weight>=2.45) or (close and v>=2.45) or (direct_time and weight>=2.45):
            out.append((weight,t,word,cond))
    if not out:return []
    out.sort(key=lambda r:(-r[0],-r[1]))
    # Targeted questions can use one or two supporting dates.
    # A day can contain several independent important events. Never drop a credible event
    # solely because two other clauses mention the same day.
    if general and len(out)>2 and out[2][0]>=5.7:return out[:3]
    return out[:2]

def candidates(c,q,at,paths,pool,arm,logits=None):
    """Compute only features which an arm has access to. Scores are not sent to the answering model."""
    used_time=arm in ('nodream','all','onlytime','context','whole')
    used_cards=arm in ('dream','all','whole')
    if not pool:return {},[],{},{}
    ids=set(pool)
    proposed,weights=order(c,paths,q,arm)
    if proposed!=pool or len(ids)!=len(pool) or not ids<=c.ok:raise ValueError('bad pool')
    active={k:rankmap(paths.get(k,[])) for k in ('base','lex','prior','fresh','sem','dialog','ctx')}
    if arm not in ('raw','onlytime'):active.update({k:rankmap(paths.get(k,[]))for k in ('r1','sv','exp')})
    if used_cards:active['card']=rankmap(paths['card'])
    if arm in ('context','whole'):
        channels=('pending',) if c.density()>.75 and not paths.get('counted') else ('series','routine','pending')
        active.update({k:rankmap(paths.get(k,[])) for k in channels})
    if used_time:active['planned_days']=rankmap(paths['planned_days'])
    if arm=='onlytime':
        for k in ['sem','dialog','ctx']:active.pop(k,None)
    calendar=[e for e in moment(c,q,at,paths,used_time)if e[1] in ids]
    due={v[1]:v for v in calendar}
    supp={}
    for weight,t,word,cond in calendar:
        event=next(e for e in c.cal.sources[t] if e.day==local(at).date()and e.word==word)
        members=c.supplement(q,(weight,event))
        for j,u in enumerate(members,1):
            if u not in ids or u==t:continue
            f=overlap(c,meaningful(c.tok[t]),c.tok[u])
            support=2.05*tick(j,3)+.72*min(2.,f/5)+.6*(u in c.nearby(t))+.5*info(c,u)
            supp[u]=max(supp.get(u,0),support)
    f=qfeatures(q);atnow=local(at)
    seen=meaningful(keys(neat(q)))
    no_targets=len(seen)<2
    likely_new=bool(CHIT.search(q) or f['everyday'] or FOLLOW.search(q) or not f['ask'])
    logits={t:float(logits[t])for t in ids}if logits is not None else {}
    if any(not math.isfinite(v)for v in logits.values()):raise ValueError('bad rerank score')
    modelpos=rankmap(sorted(logits,key=lambda t:(-logits[t],-t)))
    fusion=rankmap(sorted(ids,key=lambda t:(-weights.get(t,0),-t)))
    detail={}
    vals={}
    for t in ids:
        z=c.rows[t].text
        ts=local(c.rows[t].sent)
        age=(atnow-ts).total_seconds()/3600.
        if age<0:raise ValueError('future row')
        dt=len(c.rows)-t
        slot={k:v.get(t) for k,v in active.items()}
        v=lambda k,decay=4:tick(slot.get(k),decay)
        sig=info(c,t)
        ofs=overlap(c,seen,c.tok[t])
        narrow=min(1.6,ofs/7.)
        fused=tick(fusion[t],10)
        old=v('base',6)
        orig=v('lex')+.42*v('prior')+.76*v('sem')+.39*v('dialog')+.31*v('ctx')
        ext=.65*v('exp')+.53*v('sv')+.66*v('r1')
        direct=.79*orig+.8*ext+.98*v('card',6)
        related=0.
        if arm in ('context','whole'):
            broad=paths['counted']
            related=(2.68 if broad else 1.10)*v('series',9 if broad else 5)+1.3*v('routine',5)+1.24*v('pending',5)
            if broad and slot.get('series') and slot['series']<17:related+=.8
            if not broad and not calendar and (slot.get('pending') or slot.get('routine')):related+=.2
            related*=1.-c.density()*(.88 if broad else .93)
        event=0.
        if used_time:
            event=1.65*v('planned_days',5) if f['time']or WANT_DATE.search(q)else .5*v('planned_days',3)
        similarity=0.
        if logits:
            n=modelpos[t];s=confidence(logits[t]+1.5)
            similarity=(3.05+1.8*s)*tick(n,6)+1.65*s
        rank=1.38*old+1.67*fused+direct+.83*narrow+event
        value=(.69 if logits else 1.)*rank+similarity+related*(.8 if logits else 1)
        # Every source must still have direct relevance or contextual support.
        value+=sig*(.46+.31*fused+.35*(ofs>3.8)+.24*int(f['wide']))
        if f['once']:value+=.55*(1-t/max(1,len(c.rows)))+.57*bool(FORMER.search(z))
        if f['money'] or f['wide']:value+=.5*bool(MONETARY.search(z))+.22*bool(SPECIFIC.search(z))
        if PREF.search(q) and PREF.search(z):value+=.4
        if VERIFY.search(q):value+=.36*bool(ANCHOR.search(z))
        if CORRECT.search(z) and (ofs>3.7 or old>.25):value+=.44
        if SHORT.fullmatch(z.strip()):value-=1.65
        elif len(z.strip())<7 and not SPECIFIC.search(z):value-=.47
        # A nearby remark in this ongoing conversation can matter even if no noun recurs.
        recency=(.86 if likely_new else .43)*math.exp(-age/29)
        value+=recency*(.85+.42*sig+.56*(dt<7)+.34*(dt<20))+.35*(dt<4)
        if t in due:value+=8.1+min(due[t][0],8)*.48
        if t in supp:value+=supp[t]
        detail[t]=(round(value,4),round(ofs,2),round(sig,2),slot.get('base'),modelpos.get(t),round(supp.get(t,0.),2))
        vals[t]=value
    return vals,calendar,detail,supp

def pick(c,q,at,paths,pool,arm,logits=None):
    vals,calendar,details,supp=candidates(c,q,at,paths,pool,arm,logits)
    if not vals:return [],[],{},{}
    use_cards=arm in ('dream','all','whole')
    qkeys=meaningful(keys(q));terms={t:meaningful(c.tok[t])for t in vals}
    rows={t:c.rows[t].text for t in vals}
    fingerprint={t:re.sub(r'[\W_]+','',z)for t,z in rows.items()}
    costs={t:len(json.dumps(z,ensure_ascii=False))+140 for t,z in rows.items()}
    initial=sorted(vals,key=lambda t:(-vals[t],-t))
    calendar_set={v[1]for v in calendar}
    first=initial[:3]
    # Select a small connected bundle instead of ranking every old line as a separate answer.
    pair=defaultdict(dict)
    for a in initial[:3]:
        near=set(c.nearby(a))
        members=set()
        if use_cards:
            for j in c.byturn.get(a,()):members.update(c.cards[j].ids)
        others=set(vals)-{a}
        for t in others:
            shared=terms[a]&terms[t]
            f=overlap(c,terms[a]-qkeys,terms[t]) if shared else 0.
            continuity=.0
            if t in members and fingerprint[a]!=fingerprint[t]:
                continuity+=.73+.3*(len(rows[a])<90)+.29*bool(ANCHOR.search(rows[t]))
            if t in near:
                left=min(a,t);right=max(a,t);s=rows[right]
                continuation=bool(CARRY.search(s) or SPECIFIC.search(rows[t])or ANCHOR.search(rows[t]))
                continuity+=.48+.48*(abs(t-a)==1)+.56*continuation
            if f>=3.65:
                continuity+=min(1.3,(f-3.5)*.3+.34)
            if a in calendar_set and t in supp:
                continuity+=.44
            if continuity:pair[a][t]=min(2.25,continuity)
    # A narrow query can be decided by a revised value or a condition outside the best literal match.
    # Duplicates cost slots. Repetitions with different numbers, negation or qualifications are retained.
    bonus=defaultdict(float)
    seen=set()
    taken=[]
    reasons={}
    for step in range(min(len(vals),CAP+4)):
        def utility(t):
            if t in seen:return -999.
            weight=vals[t]+bonus[t]
            if step>=6 and costs[t]>410:weight-=min(.6,(costs[t]-410)/900)
            if any(fingerprint[t]==fingerprint[a] for a in taken):weight-=4.6
            return weight
        t=max(initial,key=utility)
        if t in seen:break
        reasons[t]=[round(vals[t]+bonus[t],3),round(bonus[t],3)]
        taken.append(t)
        seen.add(t)
        if t not in first and t not in calendar_set:continue
        for u,gain in pair.get(t,{}).items():
            bonus[u]=max(bonus[u],gain)
    return taken,calendar,details,reasons

def note_for(q,at,calendar,selected,rows):
    # Only generic reasoning guidance. Words, examples, hints and guesses generated by search are excluded.
    day=local(at).date()
    week='一二三四五六日'[day.weekday()]
    text=['当前是'+day.isoformat()+'（周'+week+'）。主人原话按相关度列出，时间看发言。把不同人物和不同事情分开，只用真正有关的原话。']
    if VERIFY.search(q) or SPECIFIC.search(q) or re.search(r'该|应该|能不能|怎么|好不好|合适|我想|开口|坐什么|带什么|行不行',q):
        text.append('先逐项比对本轮说法与同一件事的原话。数字、对象、日期有出入时直接说明有据的版本和差异，不能编出第二次经历来圆场。')
    if might_have_other_readers(q):
        text.append('涉及其他人时，先核对能说到什么程度，避免替人透露隐私或擅自公布。')
    if calendar:
        text.append('有日期落在今天的线索。先接眼前这句话，若核实是今天、仍有效且没被叫停的重要事项，顺口提一件具体的，带上人物、约定和条件。别凭安排断言已做或未做，也别提前催别天的事。')
    elif situation(q) and not DIRECT.search(q):
        text.append('闲聊先接当下，旧事若影响今天的选择、约定或感受，可顺口带出具体关联。没关系就不提，别提前催。')
    if AGG.search(q) or COUNT.search(q):
        text.append('涉及多笔多次时合并同一件事的复述，更正、结清与未决分开，交代相关分项与合计。')
    if FORMER.search(q):
        text.append('问最初或第一次，按时间找当时的版本，后来改动分开说。')
    elif WANT_DATE.search(q):
        text.append('相对时间以说话当日为准。历法换算是线索，以原话为准，留意改期与取消。')
    if not calendar:
        text.append('有旧约定、顾虑、例外或前次教训会影响眼前的事，就用具体经过解释。')
    text.append('新说法不等于历史事实。优先同一件事最近明确的更正，缺的部分直说没记到，不猜。')
    return ''.join(text)
def calendar_tag(c,t,q,at,due):
    items=[]
    first=local(at).date()
    raw=c.rows[t].text
    hints=c.cal.sources.get(t,[])
    if t in due:
        word,cond=due[t]
        cues=[v for v in hints if v.day==first and v.word==word]
        if cues:
            items.append('日期线索 '+word+'→今天'+str(first)+('，有条件' if cond else '，核对条件'))
    if not items and WANT_DATE.search(q):
        for cue in hints:
            if cue.word not in raw or cue.score<2.4:continue
            if c.cal.contradicted(cue):continue
            items.append(cue.word+'→'+cue.day.isoformat()+'周'+'一二三四五六日'[cue.day.weekday()])
            if len(items)>=2:break
    if items:return '历史·'+ '，'.join(items)+'，现状未核'
    if CORRECT.search(raw):return '可能有更新或例外，核对是否同一件事'
    return '历史原话·现状未核'

def packet(c,db,access,view,at,q,case,arm,logits=None,compact=False):
    if not db.allowed(access):return Packet('denied',''),{}
    if view is None or view.db is not db or view.version!=db._version or local(at)!=view.at or db.incomplete:return Packet('stale',''),{}
    if not eligible(q) or not case['paths']:return Packet('quiet',''),{}
    if len(c.rows)!=case['cut'] or case['revision']!=view.version:raise ValueError('stale pool')
    c.validate(at)
    pool=case['pools'][arm]
    ranked,calendar,features,reasons=pick(c,q,at,case['paths'],pool,arm,logits)
    due={d[1]:(d[2],d[3])for d in calendar}
    metadata={'due':list(due),'top':ranked,'scores':{t:list(features[t])+reasons[t] for t in ranked}}
    if not ranked:
        explicit=bool(DIRECT.search(q))
        return Packet('missing','没记到足以核对的原话。' if explicit else ''),metadata
    note=note_for(q,at,calendar,ranked,c.rows)
    indices=c.obligations.lookup(q)
    privacy=rule_note(view,indices)
    if privacy:
        note+=privacy
        metadata['boundary']=list(indices)
    spans=[]
    for t in ranked:
        orig=view.owner(t)
        if not orig or t not in c.ok or orig.text!=c.rows[t].text or orig.sent!=c.rows[t].sent or not archive_ok(orig.text):
            raise ValueError('wrong source')
        spans.append(Span(t,0,len(orig.text),calendar_tag(c,t,q,at,due) if arm in ('all','nodream','onlytime','context','whole') else '历史原话·现状未核'))
    plan=Plan('selected',note,tuple(spans),False)
    if compact:
        p=terse.deliver(db,view,access,at,plan,BUDGET,CAP,required=due)
        metadata['format']='terse'
    else:p=db.deliver(view,access,at,plan,budget=BUDGET,cap=CAP)
    if not terse.valid(view,p)or not set(p.used_turns)<=set(pool)or len(p.system_reference)>BUDGET:raise ValueError('unverifiable')
    if not set(due)<=set(p.used_turns):raise ValueError('date without source')
    return p,metadata
