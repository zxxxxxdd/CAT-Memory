"""Public entry. Caller supplies a fresh, trusted snapshot twice under a revision lock."""
import sys,re
from pathlib import Path
from .experience import (Index,Span,Packet,Plan,verify_packet,c2,ap,cues,safe,SUPPRESS,MAYBE,
    SCOPE,DETAIL,UPDATE,RETRY,ASK,anchors,local,episode)
from dataclasses import dataclass
from itertools import islice
from .bundle import assemble,day_group,support_for_date,echo
@dataclass(frozen=True)
class Request:
    db:object
    access:object
    at:str
    text:str
    trusted:bool=False
    visible:tuple=()       # msg ids from the actual visible window, no arbitrary tail
    exposed:tuple=()       # already referenced source ids from this private session
    occupied:bool=False
@dataclass(frozen=True)
class Result:
    outcome:str
    packet:Packet=Packet('skip','')
    candidates:tuple=()
    due:tuple=()
    stance:str=''
    checks:tuple=()
    @property
    def system_reference(self):
        return '\n'.join(t for t in (self.stance,self.packet.system_reference) if t)

def stance(view,visible,text):
    if not visible:return ''
    # Do not infer a visible window from the whole archive. Require a contiguous suffix.
    rows=view.rows()
    if tuple(r.turn for r in rows[-len(visible):])!=visible:return ''
    tail=[]
    for r in rows[-len(visible):]:
        if not safe(r.text):tail=[];continue
        if r.role=='user':tail.append((r.text,''))
        elif tail and not tail[-1][1]:tail[-1]=(tail[-1][0],r.text)
        else:tail=[]
    return c2._c2_render(c2._c2_trace(text,tail[-24:]))

# Compare a typed quantity attached to the same local actor and action. Never update
# the archive with the query, infer identity by repetition, or treat the old value as current.
NUM=r'[0-9零〇一二两三四五六七八九十百千万]+'
VALUE=re.compile(r'(?P<verb>涨薪|涨|借给|借|欠|垫付|垫|花|付|赔|预支|转账|转了|省|降|收|还款|还了|扣|退了|报销|加薪)(?:了|的|那|我|他|她|给|钱|有|共|整|才){0,5}(?P<num>'+NUM+r')(?P<unit>块钱|块|元|万|页|斤|个|次|天|公斤|分|年|月|点|岁|张)?')
def number(t):
    if t.isdigit():return int(t)
    if any(c.isdigit()for c in t):return None
    total=0;current=0;lastunit=100000
    for c in t:
        if c in '十百千万':
            u={'十':10,'百':100,'千':1000,'万':10000}[c]
            if u>=lastunit:return None
            total+=(current or 1)*u;lastunit=u;current=0
        elif c in '零〇':current=0
        elif c in dates_num:
            if current:return None
            current=dates_num[c]
        else:return None
    if current and lastunit>=100 and lastunit<100000 and '零' not in t:return None
    return total+current
dates_num={ch:i for i,ch in enumerate('零一二三四五六七八九')};dates_num['两']=2
def facts(s):
    for clause in re.split(r'[，,。；;\n！？!?]',s):
        if re.search('没|不是|别|不想|要是|如果|假如|能否|能不能|万一|假设|好像|可能|听说|据说|大概|估计|比如|[“”「」]',clause):continue
        for m in VALUE.finditer(clause):
            n=number(m['num'])
            if n is None or not n or clause[m.end():].startswith(('.', '多','左右','到','至','上下','来','余','几')):continue
            unit=m['unit']or ''
            if not unit and m['verb'] not in ('涨','涨薪','加薪','借','垫','欠','预支','报销'):continue
            yield (m['verb'],n,('元' if unit in ('块','元','块钱','') else unit),clause[:m.start()])
def conflict(index,q,ranked):
    if re.search('如果|假设|要是|万一|就算|比如|听说|[“”「」]|纠正|我改口|我说错|我记错|更正|现在涨到|后来又',q):return []
    flagged=[]
    for verb,n,unit,who in facts(q):
        keys=anchors(who)
        if not keys:continue
        matches=[]
        for t in ranked[:50]:
            txt=index.text[t]
            if not (keys & index.terms[t]) or MAYBE.search(txt) or len(txt)>360:continue
            for v,m,u,subject in facts(txt):
                if v!=verb or u!=unit:continue
                shared=keys & anchors(subject)
                if not shared:
                    # Only recheck pronouns within the same short statement, with one known antecedent.
                    if len(txt)>145 or not re.search(r'给[他她]|[他她]的',subject) or len(re.findall('他|她',txt))>4:continue
                    previous=re.split('[，,。；;\n]',txt)
                    if not any(keys & anchors(s) for s in previous[:2]):continue
                    if re.search('和|以及|另外|还有|但|反而|至于|另一个|别人',txt):continue
                matches.append((t,m))
        # A fresh corroborating mention makes a simple mismatch inconclusive.
        if matches and len(set(m for t,m in matches))==1 and matches[0][1]!=n:
            flagged.append(max(matches)[0])
    return list(dict.fromkeys(flagged))[:1]

def graph_plan(index,q,ranked,related,dispute):
    selected=[]
    for t in dispute+ranked[:6]+related[:3]+ranked[6:]:
        if t in selected:continue
        selected.append(t)
        if len(selected)==12:break
    checks=[]
    if dispute:checks.append('数值待核')
    if any(SCOPE.search(index.text[t]) for t in selected[:3]):checks.append('范围和例外')
    if any(UPDATE.search(index.text[t]) for t in selected[:3]):checks.append('可能有后续更正')
    if c2._c1_signals(q)&{'pressure','interpretation'}:checks.append('施压或解读不作证据')
    if re.search('如果|要是|假设|万一|假如',q):checks.append('假设不作事实')
    spans=[]
    for t in selected:
        tag=('数值与本轮可能不一致，核对人物、事项和后续变化' if t in dispute else
             '关联候选·不可据此合并不同经历' if t in related and t not in ranked[:4] else '历史线索·现状及有效性未核')
        spans.append(Span(t,0,len(index.text[t]),tag))
    note='同人同事再关联。注意区分旧记录、本轮说法和已证实的更新。'
    if checks:note+='核对项包括'+'、'.join(checks)+'。'
    return Plan('clues',note,tuple(spans),False),tuple(checks)
def make(index,view,req,vec,mode):
    q=req.text
    today=index.today(view)
    due=tuple(dict.fromkeys(e.turn for e in today))
    ranked,bm=index.rank(q,vec)
    if mode=='lex':ranked=bm
    if mode in ('lex','mix'):
        return Plan('clues','历史线索，当前状态未核。',tuple(Span(t,0,len(index.text[t])) for t in ranked[:12]),False),ranked,due,()
    if mode=='auto':
        if req.occupied or SUPPRESS.search(q) or re.search('假设|假如|要是|万一|如果|(?:发|转).{0,5}群|群里|帮我.{0,10}(?:写|发|回)|转达|代发|你随便问|怎么回|我要回复|别告诉|只听我说',q):
            return None,[],due,('quiet',)
        excluded=set(req.visible+req.exposed)
        experience=index.resume(view,q)
        if experience:
            if excluded.intersection(experience.turns):return None,[],due,('already_seen',)
            spans=tuple(Span(t,0,len(index.text[t]),'同对象历史·不等于本次结果')for t in experience.turns)
            return Plan('continue','这次也提到了同一对象。区分当时的经过和刚才的新情况，是否同一原因还不确定。',spans,True,experience.status),list(experience.turns),due,('continuity',)
        triggers=index.trigger(view,q)
        if len(triggers)==1 and triggers[0] not in excluded:
            t=triggers[0]
            return Plan('occasion','当时谈过这个场景。当前需要与否未核，只作联想。',(Span(t,0,len(index.text[t]),'原先意愿·仍须核对'),)),[t],due,('occasion',)
        if triggers:return None,[],due,('hold',)
        dispute=conflict(index,q,ranked)
        if dispute and dispute[0] not in excluded and not any(k>dispute[0] and (k not in index.text or anchors(q)&index.terms[k])for k in index.resets):
            t=dispute[0]
            return Plan('compare','这次说法与一条旧记录的数值可能有出入。先核对对象和后来是否更新，不能凭旧记录认定对方记错。',(Span(t,0,len(index.text[t]),'历史自述·新旧待核'),)),[t],due,('数值待核',)
        twin=echo(index,q,ranked,excluded)
        if twin:
            return Plan('echo','当前话题与一条旧经历有关，留意当时的原因和适用范围。没有后续依据时不推断现在仍然如此。',(Span(twin,0,len(index.text[twin]),'经历联想·未核现状'),)),[twin],due,('echo',)
        if re.search(r'[?？]|请问|查一下|帮我|怎么办|我想问|怎么|你觉得|能不能|对吧|说说|是不是|为什么|有多|记得|应不应该|要不要|哪[个天]|说了算|假装|说着玩|我想|算算|一共|还有多少|我该|你说|我也想|我要|[谁几哪]号?|主动|提醒|起个话头|做什么|明天|以前|以前|之前|准备|打算|我得|算一下|气死|难过|伤心|委屈|好烦|生气|不舒服|喘不过气|不想动|别想叫|想找|他说|她说',q) or len(q)>45:
            return None,[],due,('foreground',)
        group=day_group(index,today)
        if not group or group[0].turn in excluded:
            return None,[],due,('ambiguous_or_weak',)
        e,others=group
        if not e.named and not re.search(r'早[上啊安呀]|起床|刚醒|醒[了得]|刚到|到家|上班|下班|出门|工位|到单位|回家|天亮|午饭|早饭|午休|好困|好累|吃完|出发|路上|刚刚|刚把|风大|有点困|随便聊|没事干|吃饭|到了|收工|刚回',q):
            return None,[],due,('no_opportunity',)
        if re.search('(?:刚|刚才|刚刚)把.{1,18}(?:换|扔|收|修|做|写|画|交|整理|弄|洗).{0,5}了|冻僵|冷死|累死|好难受|烦死|好伤心|不想动|不想说话',q) and not anchors(q)&e.keys:
            return None,[],due,('listen',)
        if e.named:
            f=ap.check(view,e.named+'安排后来怎么样了',[e.turn])
            if f.decision!='history' or any(z.turn in excluded for z,_ in f.evidence):return None,[],due,('hold',)
            return f.plan(view),[e.turn],due,('booking',)
        s=index.text[e.turn]
        lo=s.rfind('\n',0,e.start)+1
        hi=s.find('\n',e.end)
        hi=len(s) if hi<0 else hi
        if len(s)<=160 and not re.search(r'\n\s*\n',s):lo,hi=0,len(s)
        if re.search(r'我怕|担心|要不要|是不是|犹豫|不一定|也许|要是|不答应|不打算|我希望|随口|万一|等消息|搞不清',s[e.start:e.end]):
            return None,[],due,('uncertain',)
        if hi-lo>420 or re.search(r'不确定|取消|改期|不去了|不去|算了|原定|算不算|假设|改到|忘了这事|保密|别告诉|私下|别外传|不要告诉|别让.+知道|只能你知道',s[lo:hi]):
            return None,[],due,('hold',)
        if any(k in excluded for k in others):return None,[],due,('already_seen',)
        linked=[z for z in support_for_date(index,e,others,view) if z not in excluded]
        spans=[Span(e.turn,lo,hi,'日期联想·不证明现状或已经执行')]
        for z in linked:
            if len(index.text[z])<=200:spans.append(Span(z,0,len(index.text[z]),'附带背景·同一件事尚待核对'))
        return Plan('date_hint',f'按原话「{e.word}」推算可能关联今天 {e.when.isoformat()}。履行、变更、是否愿意谈均未核实。优先回应当下，允许不提。',tuple(spans)),[e.turn]+linked,due,('date',)
    if mode!='read':raise ValueError('mode')
    if ap.INTEREST.search(q) and (any(f.name and f.name in q for f in index.facts.values()) or re.search('那件事|那个预约|之前的安排',q)):
        f=ap.check(view,q,ranked)
        if f.decision!='skip':return f.plan(view),ranked,due,('booking',)
    obj=re.fullmatch(r'(?:上次|之前|那个|我的|我那台)*?([\u4e00-\u9fffA-Za-z0-9]{2,14}?)(?:的)?(?:问题)?(?:后来怎么样了|后来解决了吗|解决了吗|修好了吗|还不行吗|又坏了吗)[？?。]?',q)
    if obj:
        subject=re.sub(r'^(?:(?:上次|之前|那个|我的|我那台))+','',obj[1])
        f=episode(view,subject)
        if f.turns:
            note={'reported_resolved':'最后一次明确报过解决，不能保证现在正常。','open':'有困难，未证实解决。','still_open':'后来仍有困难。','attempt':'只看到尝试，未确认结果。','recurred':'此前报过解决，后来又有问题。'}[f.status]
            return Plan('episode',note,tuple(Span(t,0,len(index.text[t]),'经历进展·仅当时自述')for t in f.turns),True,f.status),ranked,due,('episode',)
        return None,ranked,due,('no_verified_state',)
    link=assemble(index,ranked,q)
    dispute=conflict(index,q,ranked)
    plan,checks=graph_plan(index,q,ranked,link,dispute)
    return plan,ranked,due,checks

def inspect(index,snapshot,*,mode='auto',vectors=(),budget=4245):
    start=snapshot()
    if not isinstance(start,Request) or start.trusted is not True or start.db is not index.db or start.db.incomplete:return Result('denied')
    q=start.text
    view=start.db.read(start.access,start.at)
    if view is None:return Result('denied')
    if not q.strip() or len(q)>640 or not safe(q) or SUPPRESS.search(q) or c2._c1_signals(q)&{'news','owner_news','retract','other','return'}:return Result('quiet')
    if mode in ('auto','joined') and (start.occupied or cues.BLOCK.search(q)):return Result('quiet')
    if mode not in ('lex','mix','auto','read','joined'):return Result('denied')
    index.sync(view)
    choice=stance(view,start.visible,q) if mode in ('read','auto','joined') else ''
    plan,ranked,due,checks=make(index,view,start,vectors,'read' if mode=='joined' else mode)
    if mode=='joined' and not choice and not cues.BLOCK.search(q) and plan and plan.status=='clues':
        auto,_,_,why=make(index,view,start,vectors,'auto')
        if auto and auto.spans and auto.status!='compare' and all(not private_detail(view.owner(s.turn).text) for s in auto.spans):
            # Atomic core and spare-slot filler. Do not add a date without its qualifiers.
            # Keep the complete source if it was already going to be shown in full.
            before={s.turn:s for s in plan.spans}
            ids={s.turn for s in auto.spans}
            base=view.db.deliver(view,start.access,start.at,auto,budget=budget,cap=12)
            if len(base.spans)==len(ids):
                core=tuple(Span(s.turn,0,len(index.text[s.turn]),s.tag) if s.turn in before and s.turn in index.text else s for s in auto.spans)
                candidate=Plan('joined',auto.note+' '+plan.note,core+tuple(s for s in plan.spans if s.turn not in ids),False)
                probe=view.db.deliver(view,start.access,start.at,candidate,budget=budget,cap=12)
                if ids.issubset(probe.used_turns):plan=candidate;checks=why+checks
    end=snapshot()
    if end!=start or end.db is not start.db or end.db.incomplete or end.db._version!=view.version:return Result('stale')
    if budget<=0 or budget>4245:return Result('budget')
    if mode=='auto' and (start.occupied or choice):plan=None
    if plan and any(not view.owner(s.turn) or not safe(view.owner(s.turn).text) for s in plan.spans):return Result('withheld')
    if plan and mode=='auto' and any(private_detail(view.owner(s.turn).text)for s in plan.spans):return Result('withheld')
    if start.occupied and mode=='auto':choice=''
    packet=Packet('skip','')
    if plan:
        packet=end.db.deliver(view,end.access,end.at,plan,budget=budget-len(choice)-int(bool(choice)),cap=12)
        if not verify_packet(view,packet):return Result('invalid')
        if mode=='auto' and not packet.spans:packet=Packet('skip','')
    if len(choice)>budget or len(choice)+len(packet.system_reference)+int(bool(choice and packet.system_reference))>budget:return Result('budget')
    return Result(packet.result if not choice else 'stance',packet,tuple(ranked),due,choice,checks)
def private_detail(text):
    return re.search(r'保密|别告诉|私下|别外传|别往外传|不要告诉|别让.+知道|只能你知道|别跟.{1,8}说|[0-9]{9,}',text)
def read(*args,**kwargs):
    try:return inspect(*args,**kwargs)
    except Exception:return Result('unavailable')
