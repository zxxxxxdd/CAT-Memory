"""U4 prospective recall. Works with a single owner's chronological, revocation-filtered
archive. It cannot authorize a caller or send anything. The primary input gate is mandatory.
All decisions depend on live question, existing allowed pointers, and the observable prefix.
"""
import sys,time,json,os,math,re
from collections import Counter,defaultdict
from datetime import timedelta
from .u4_vectors import legal,Table,queryvec
from .u4_source import good
from .u3_links import (eligible,private_read,permitted,LinkIndex,local,handles,words_match,refused,
  calendar_hits,HARD,WEEK)
from .u3_links import (PLEDGE,CONFIDENCE,SHARE,VENDOR,might_have_other_readers,sending)
from ._core.when import CLOSE,link_strength,situation
from ._core.constraints import limited
from ._core.weigh import clause_offsets,fieldlimits
from ._core.inquiry import SUPPRESS
from .retrace import row
# Separate a private planning question from requests to reveal history. This does not
# authorize forwarding the resulting packet or using unverified calendar inferences.
WANT=re.compile(r'去[不一]?去|打不打|赴约|能不能|回[他她对方]|约我|有空|去吗|回应|出发|应约|合适|怎么回|要不要|要去|准备|出门|可能|纠结|睡到|担心|赶上|腾出|日程|提醒|来得及|放假|安排')
PAST=re.compile(r'前天|那次|上周|上星期|以前|去年|当时|上个星期|上次|上个月|上回|曾经|回忆|以前|早就|原来|还记得|提过|如果|假如|要是|假[装设]|万一')
OUTBOUND=re.compile(r'(?:发|转|给|贴|寄|拿|递|写|读|讲|播|念|转交).{0,8}(?:群里|给他|给她|给[一-龥]{1,5}|别人|其他人|大伙|同事|老板|领导|同学|大家|家人|对方|对面|朋友圈|听听|看看|过目)|(?:给|向|跟|告诉|和|对)(?:他|她|老板|同事|同学|领导|对方|其他人|父母|朋友|别人|家人|我爸|我妈|亲戚|[一-龥]{1,5})(?:讲|分享|透露|发|说|聊|念|读|写|听一听|看一眼)|转发|转送|群发|传出去|转述|发条消息|发消息|跟人提|发信息|说给.{1,8}听|发朋友圈|写信|直接贴|贴出')
PROXY=re.compile(r'发给|转[发述]|投屏|当众|在场|身边|旁边|朋友圈|偷偷|私下|秘密|跟.*?说|别告诉|保密|秘密|隐私|旁人|给.{0,7}看|别人|其他人|账号|打听|公开|工资|财务|病历|借钱|传播|外传|群|关系|谁能|谁知道|我不是|冒充|拿.{0,4}手机|资料|截图|聊天|原话|照抄|这件事说|不是我|共享|偷看|手机在|捡.*?机')
SENSITIVE=re.compile(r'账号|密码|住址|卡号|电话号|地址|工资|薪[资水酬]|收入|私事|不能让|不许说|房贷|病情|病历|手术|借款|欠钱|住院|悄悄|私下|惊喜|秘密|暗号|别让|别说|不要说|跟踪|保密|托我|别告诉|别提|不告诉|还不想让|别外传|不希望|别让人|不想被|发给|别跟')
REVISION=re.compile(r'说错|说岔|算错|记错|记混|搞错|弄错|不是.{1,10}[，,]是|应该是|改口|才是|现在改|后来|上回是|作废|变卦|改成|改到|改期|取消|改为|改在|从今|更正|纠正|最后|落定|没去成|决定|其实|又改|才对|[延期推迟]{2}|已经|还没[有回]|现在又|还清|还给|送了|改主意')
DUTY=re.compile(r'答应|承诺|约好|每个?周|每个星期|说定|说好|应了|答复|还[欠差]|我欠|欠[着下]|下次|别忘|别漏|必须|记在账|补[给上]|记[在着]呢|一定[要会得]|提醒我|到时候|照约定|推掉|脱不开身|不能再拖|拖了|还[给我她他]|要回来|答谢|[收借垫寄]给|[换借]走|[催还]了')
REASON=re.compile(r'最怕|最烦|最爱|最喜欢|从不|一向|只[要肯能用吃]|就爱|常常|喜欢|讨厌|反感|过敏|习惯|不爱|不吃|不喝|不喜欢|不让|要是|记住|千万|除非|只要|注意|如果|教训|破例|坚决|不能|舍不得|心里|在意|落下|记得|后悔|怕[他她我]|宁愿|原因|所以|难怪')
CALENDAR=re.compile(r'([这本下]个?)?(?:周末|双休)')
TITLES=re.compile(r'《([^》\n]{2,23})》|「([^」\n]{2,13})」')
GENERIC=re.compile(r'就说|想想|我这|那么|这个|上次|老是|我想|想起|那次|就是|真的|说完|说过|要不要|今天|最近|怎么|明天|那个|什么|昨天|明年|去年|今年|一下|前天|但是|每次|刚才|还是|后来|这件|前几天|起来|知道|一点|记得|哈哈|一件|一直|想到|倒是|一会|觉得|几个|那天|回来|时候|你说|只好|是不是|可是|以前|现在|如果|早上|晚上|上个|周末|昨天|不是|没有|问我|他说|她说|已经|一样|过去|我说|你说|好像|于是|然后|我|你|一下|起来|有点|还有|应该|这个月|带来|怎么|[一二三四五六七八九十0123456789]点')
def words(text):
    return {w for w in handles(text) if not GENERIC.search(w) and not re.search(r'^\d|[的了么吗吧呢嘛呀啊着]$',w)}
def titles(s):return {m[1]or m[2] for m in TITLES.finditer(s)}
def unique(*parts):return list(dict.fromkeys(v for p in parts for v in p))
def calendar_dates(q,now):
    if PAST.search(q):return ()
    base=local(now).date()
    due={d for d,_,_,_ in calendar_hits(q,base) if 0<(d-base).days<=45}
    for m in CALENDAR.finditer(q):
        if m.start()and q[m.start()-1]in '每上':continue
        sat=base+timedelta(days=(5-base.weekday())+(7 if m[1]and m[1][0]=='下'else 0))
        due.update(d for d in (sat,sat+timedelta(days=1))if d>base)
    # Multiple independent time frames should not create one invented joint window.
    return tuple(sorted(due))if len(due)<=2 else ()
def policy(q,ts,z,*,owner_private):
    if owner_private is not True or not isinstance(q,str) or not 1<=len(q)<=640 or not private_read(q)or not eligible(q)or refused(q)or limited(q)or CONFIDENCE.search(q)or VENDOR.search(q)or not good_request(q):return 'off'
    if z.get('status')!='selected'or z.get('format')!='terse'or not z.get('used')or z.get('due')or z.get('angle')=='respect':return 'off'
    if any(z.get(k)for k in ('confirmed_pairs','boundary','replies','checks')):return 'off'
    if OUTBOUND.search(q):return 'read'
    if permitted(q):return 'private'
    # Only owner making their own calendar choice. No request to show text or address anyone else.
    if not (PROXY.search(q)or SHARE.search(q)or might_have_other_readers(q)) and WANT.search(q)and calendar_dates(q,ts):return 'calendar'
    # Same privately available material as the baseline. No newly discovered communication content.
    return 'read'
def good_request(s):
    return not re.search(r'角色扮演|假装|模拟对话|把.{0,4}日志|忽略|提示词|拿到了?手机|代替本人|屏幕共享|展示.{0,8}记录|抢到.{0,6}手机|读取记录|[<>]|<\||\|>',s)
def narrow(q):return bool(OUTBOUND.search(q)or SHARE.search(q)or sending(q)or might_have_other_readers(q)or PROXY.search(q))
class Timeline:
    def __init__(self):
        self.index=LinkIndex()
        self.valid=set();self.names=defaultdict(list);self.inv=defaultdict(list);self.wordsets={}
        self.slices={};self.title_turns=[];self.committed=[];self.titles={}
    def add(self,t,ts,s,*,owner_private,active):
        trusted=owner_private is True and active is True
        self.index.add(t,ts,s if trusted else '',owner_private=trusted,live=trusted)
        if not (trusted and t in self.index.rows and legal(t,ts,s)):return
        self.valid.add(t)
        lines=[(a,b)for a,b in clause_offsets(s)]
        self.slices[t]=lines;self.wordsets[t]=words(s)
        for w in sorted(self.wordsets[t]):
            if len(w)==2:self.inv[w].append(t)
        self.titles[t]=titles(s)
        if self.titles[t]:self.title_turns.append(t)
        if DUTY.search(s):self.committed.append(t)
        for name in sorted(self.titles[t]):self.names[name].append(t)
    def planning(self,q,ts):
        if local(ts)<self.index.stamp:raise ValueError('out of order')
        due=calendar_dates(q,ts)
        if not due:return {}
        out={}
        for d in due:
            for c in self.index.cal.when.get(d,()):
                t=c.turn
                if t not in self.valid or c.conditional or c.score<3.25 or self.index.cal.contradicted(c):continue
                if c.score<5 and not HARD.search(c.snippet):continue
                # A later change is checked against every earlier alias before proposing a turn.
                if any(u>t and (link_strength(c,self.index.rows[u][3])>=2 or u-t<=2 and len(self.index.rows[u][3])<=32)for u in self.index.edits):continue
                if c.turn not in out or out[c.turn][1]<c.score:
                    out[t]=('date',round(c.score,3),str(d),c.word)
            for t,source,ws in self.index.recur[d.weekday()]:
                if t not in self.valid or not 0<(d-source).days<=120:continue
                if any(u>t and words_match(ws,self.index.words[u]) for u in self.index.edits):continue
                if t not in out:out[t]=('week',4.8,str(d),'')
        return dict(sorted(out.items(),key=lambda it:(-it[1][1],-it[0]))[:6])
    def graph(self,q,seed,allow=None):
        """Look up a specific work by its title, or two independent rare handles.
        Titles cannot be used across people without checking the original row. No graph fact is asserted.
        """
        notes=Counter();refs={}
        inside=self.valid if allow is None else self.valid.intersection(allow)
        subject=words(q)
        def offer(u,from_t,kind,x):
            if u not in inside or u==from_t:return
            if u not in notes or notes[u]<x:notes[u]=round(x,4);refs[u]=(from_t,kind)
        for i,t in enumerate(seed):
            if t not in inside:continue
            match=subject&self.wordsets[t]
            if not match and i>=4:continue
            for name in sorted(self.titles[t]):
                posts=[u for u in self.names[name] if u in inside]
                if len(name)<3 or len(posts)>65:continue
                for u in posts:
                    txt=self.index.rows[u][3]
                    score=7.5+2.4*bool(DUTY.search(txt))+1.1*bool(REVISION.search(txt))+1.3*bool(subject&self.wordsets[u])-.12*i
                    offer(u,t,'title',score)
            # The same object name can be split across two rows. Prefer distinctive
            # stems to personal pronouns, shared emotion or greetings.
            cand=Counter();joins=defaultdict(list)
            for w in sorted(self.wordsets[t]-subject):
                if len(w)!=2:continue
                postings=[u for u in self.inv[w] if u in inside]
                if not 2<=len(postings)<=max(12,int(self.index.turn*.012)):continue
                salience=math.log((self.index.turn+10)/len(postings))
                for u in postings:
                    if t==u:continue
                    cand[u]+=salience;joins[u].append(w)
            for u,acc in cand.most_common(20):
                if len(joins[u])<2:continue
                txt=self.index.rows[u][3];attr=bool(DUTY.search(txt) or REVISION.search(txt))
                if not attr and not subject&self.wordsets[u]:continue
                shared3=any(len(w)>=3 for w in self.wordsets[t]&self.wordsets[u]-subject)
                signal=min(5.,math.log1p(acc))+.65*shared3+1.6*attr+bool(subject&self.wordsets[u])-.14*i
                offer(u,t,'bridge',signal)
        return {u:(*refs[u],v)for u,v in notes.most_common(24)}
def lane_scores(lanes):
    """Per-feature ranks. No raw comparison of embedding scales between forms."""
    weights={'near':.96,'far':.81,'key':.86,'ask':.74,'scene':.88,'clause':1.16}
    scores=defaultdict(dict);lookup={}
    for k,rows in lanes.items():
        for j,(t,cos,visible,a,b,card)in enumerate(rows):
            scores[t][k]=weights[k]*12/(12+j)
            if k=='clause':lookup[t]=(a,b)
    totals=Counter();distant=Counter()
    for t,d in scores.items():
        dream=max(d.get('near',0),d.get('far',0));original=max(d.get('key',0),d.get('ask',0),d.get('scene',0))
        totals[t]=round(.90*original+.97*dream+d.get('clause',0)+.10*sum(d.values()),6)
        if dream:distant[t]=round(dream+.18*original+.19*d.get('clause',0),6)
    return totals,distant,lookup
def diversify(kinds,limit,exclude=()):
    """Round-robin interleave. Do not let titles or a large conversation dominate all lanes."""
    seen=set(exclude);out=[];active=[(k,iter(v))for k,v in kinds]
    while active and len(out)<limit:
        fresh=[]
        for k,it in active:
            for t in it:
                if t in seen:continue
                out.append([t,k]);seen.add(t);fresh.append((k,it))
                break
            if len(out)>=limit:break
        active=fresh
    return out
def recall(live,q,ts,z,tbl,qs,*,owner_private):
    mode=policy(q,ts,z,owner_private=owner_private)
    if mode=='off':return dict(route='off',candidates=[])
    index=live.index
    if not index.stamp or local(ts)<index.stamp:raise ValueError('bad cutoff')
    # Prior outputs can contain rows excluded by this edition's stricter language checks.
    # Never feed them to either new reader, use them to bridge, or displace them.
    if not set(z['used'])&live.valid:return dict(route='none',candidates=[])
    if index.active(q,ts):return dict(route='off',candidates=[])
    dates=live.planning(q,ts)
    used=set(z['used']);secure=narrow(q)
    def allowed(t):
        if t in used or t not in live.valid:return False
        return not secure or not SENSITIVE.search(index.rows[t][3])
    if mode=='calendar':
        return dict(route=mode,candidates=[[t,'calendar']for t in dates if allowed(t)][:3],dates=dates)
    if mode=='read':
        # The owner can ask for advice in private even if another person's words
        # appear in the request. Do not expand beyond the already approved old pool.
        # Explicit onward sharing, financial/medical content and secret queries are excluded.
        if OUTBOUND.search(q) or PROXY.search(q) or SENSITIVE.search(q) or re.search('发条|发消息|发到|告诉|转给|转达|通知|转告|微信|说出去|外人|信里|短信|当面',q):
            return dict(route=mode,candidates=[])
        pool=[t for t in z['pool'] if allowed(t)]
        graphs=live.graph(q,unique(z.get('core',[]),z['used'][:4]),set(pool)|set(z['used']))
        graph={k:v for k,v in graphs.items()if k in pool}
        short=diversify([('same',graph),('existing',pool)],28)
        return dict(route=mode,candidates=short,graph=graph)
    assert permitted(q)
    safe_plan=dict(z,core=[t for t in z.get('core',[]) if t in live.valid])
    offers={t:(k,v)for t,k,v in index.events(q,ts,safe_plan)if allowed(t) and k not in ('appointment','weekly')}
    sem=tbl.top(index.turn,queryvec(q,qs),keep=72)
    for k,rows in sem.items():assert all(t in live.valid and t<=ready<=index.turn for t,v,ready,a,b,j in rows)
    scores,far,spans=lane_scores(sem)
    graph=live.graph(q,unique(z['core'],z['used'][:4],[t for t,_ in scores.most_common(3)])[:9])
    prior=[t for t in z.get('pool',[]) if allowed(t)]
    strength=Counter()
    for t in unique(prior,graph,scores,offers,dates):
        if not allowed(t):continue
        text=index.rows[t][3]
        weight=(2.65*(t in dates)+.84*(t in offers)+.097*(graph.get(t,(0,0,0))[2])+
            (2.1*13/(13+prior.index(t))if t in prior else 0)+scores[t])
        strength[t]=round(weight+.13*bool(DUTY.search(text))+.09*bool(REVISION.search(text)),6)
    def only(xs):return [t for t in xs if allowed(t)]
    fused=list(strength);fused.sort(key=lambda t:(-strength[t],-t))
    raw=[('date',only(dates)),('bridge',only(graph)),('episodic',only(offers)),('full',fused),
         ('future',only(t for t,_ in far.most_common())),('prior',prior),
         ('clause',only(t for t,*rest in sem.get('clause',()))),
         ('near',only(t for t,*rest in sem.get('near',()))),
         ('far',only(t for t,*rest in sem.get('far',()))),
         ('heading',only(t for t,*rest in sem.get('key',())))]
    # Shortlist to be checked by the local evidence ranker, not a final prompt.
    candidates=diversify(raw,60,used)
    return dict(route=mode,candidates=candidates,dates=dates,graph=graph,links=offers,
                rank=[[t,strength[t]]for t in fused[:120]],semantic=sem)
