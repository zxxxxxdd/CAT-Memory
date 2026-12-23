"""Read-only owner DM, no model/transport. One session + one vetted archive revision.
Time entries are *candidates*. A later turn is checked again before any use.
"""
import sys,re,math
from datetime import timedelta
from collections import defaultdict,Counter
from dataclasses import dataclass
from pathlib import Path
from .evidence import Archive, Message, Access, Packet, Span, Plan, local, verify_packet
from . import dates,cues,appointments as ap,judgment as c2
from .recall import Lane,chunks,merge
from . import festival

# A date alone cannot establish an intention.
RISK=re.compile(cues.UNSAFE.pattern.replace(r'|[\r\n]',''),re.UNICODE|re.IGNORECASE)
SUPPRESS=re.compile(r'别.{0,5}(?:提醒|再提|提了|说了|问了)|不用.{0,5}(?:提醒|再提)|不想.{0,5}(?:提|听|聊)|不要.{0,5}(?:说|提|提醒)|关.{0,4}提醒|提醒.{0,5}(?:关|取消)|别打扰|别回|不许提|撤回|删掉|别记|别管')
VETO=re.compile(r'取消|改期|改成|改到|挪到|推迟|改天|不去|不用了|不需要|别再|不必|没约|告吹|暂停|换时间|不算了|没空|搞定|解决了|完成了|已还|还了|取了|收到[了啦]|办完|结束了|记错|说错|作废|取消了|撤销|没办|不去了|延后|定不下来|做完|去过')
MAYBE=re.compile(r'也许|据说|听说|假设|如果|万一|要是|本来|还没定|好像|可能|说不定|不确定|开玩笑|打比方|举例|并没|假如|昨天说|以前说|来着|[“”「」?？]|(?:吗|么|呢)[。！!]*$')
STRONG=re.compile(r'答应|答复|别忘|记得|提醒|记着|约好|说好|约了|预约|安排好|等我|到期|截至|截止|轮到|务必|该我|负责|下单|订了|定了|约定|约在|必须|承诺|最迟|最晚|定在|到时候|我得|我会|我一定|我准备|我打算|计划|快递|包裹|生日|纪念日')
ACTION=re.compile(r'去|出发|送|拿|还给|得还|归还|给.{1,5}还|请|借|开会|上班|培训|考试|考[试科]|开门|见面|帮|交|接|陪|换|点到|等着|带|试|看|取|发给|聚会|报名|比赛|下单|寄|付款|还书|打电话|答复|到站|开学|值班|门诊|复查|检查|面试|报道|收货|上课')
SCOPE=re.compile(r'只限|仅限|随便|随时|除了|除非|前提|不然|不能|别再|别的|其他|只有|不许|不喜欢|别用|不要|条件|否则|才行|不算|不放|如果|就算|最晚|只要|其余|千万')
UPDATE=re.compile(r'后来|改了|更正|纠正|其实|现在是|说错|记错|不是.{1,12}是|最终|没去|取消|不再|变成|改成|改到|搞定|解决了|又坏|又出|复发|没好|还没|还是不|明确|确认')
DETAIL=re.compile(r'[0-9]|[一二三四五六七八九十百千两]+[个点元块天次月斤两页岁号日万]|因为|记得|别忘|当时|已经|每周|每月|每年')
RETRY=re.compile(r'又坏|又不行|又失败|又出|又没|复发|还是不行|还没好|还没解决|仍然失败|一直没|还是失败')
RESOLVED=re.compile(r'解决了|修好了|搞定了|已经完成|成功了|正常了|恢复了')
ASK=re.compile(r'[?？]|之前|记得|上次|后来|能不能|怎么|什么|哪[个天里]|多少|帮我|想问|有没有|怎么样|说说|当时|还要|打算|计划|第一次|最初')
FILLER=re.compile(r'见信如晤|说起来|说到这个|想起来了|又想起来|今天|昨天|明天|这次|上次|上回|事情|时候|下班|出门|刚刚|后来|之前|最近|其实|这样|知道|那个|这个|然后|因为|好像|觉得|提醒|晚上|可以|一点|就是|我自己|还是|真的|什么|一下|已经|问题|还有|今天|怎么|事情|你说|记得|[一二三四五六七八九十]+[点天号日月]|(?:周|星期)[一二三四五六日天]')
def anchors(text):
    return {k for k in cues.keys(FILLER.sub(' ',text)) if len(k)>=2 and not k.isnumeric()}
def safe(text):
    return bool(text.strip()) and not (RISK.search(text) or cues.IDENTITY.search(text) or cues.URGENT.search(text))
@dataclass(frozen=True)
class Occasion:
    turn:int
    when:object
    word:str
    start:int
    end:int
    weight:int
    keys:frozenset
    named:str=''
REVISION=re.compile(r'改到|改期|改成|推迟|改天|挪到|取消|不去|不来了|不用了|作废|告吹|不用提醒|提醒关|延到|换时间|记错|说错|失效|已经.{0,5}(?:取|办|拿|还|给|送|买|交|去|发)|(?:还|取|收到|交|拿|送|搞定|解决|完成|办完|去过|做完)了|没约|另约|不约|不参加|没空|没法去|别提|不提|别再|不要再|不用再|算了吧|别管|弄错|不算了')
BARE=re.compile(r'^(?:我|刚才|那个|原来|刚说的|之前|那件事|那个事|这个|那件|上次|了|还是|先|那|已经|就|刚|现在|算了|预约|时间|安排|，|。|\s){0,8}(?:取消|作废|不去|不约|算了|改到|改期|延到|改成|推迟|挪到|不参加|别提醒|不用提醒|关提醒|关了提醒|提醒关|已经还了|办完|已完成|搞定|完成了|解决了|收到了|取了|拿了|不来了|改天|不算了)')
EXPLICIT=re.compile(r'约好|说好|答应|欠|得还|还[我他她]|该还|要还|借.{0,8}还|培训|记得|别忘|提醒我|给答复|最迟|截止|到期|约了|定在|顶班|替[他她我]|考[试科]|值班|必须|面试|打算请|快递|生日|纪念日|还书|答复|请.{1,5}(?:喝|吃)|我得|我会|我去|我自己|就开始|定好|给.{0,4}带')
def dates_in(text,at):
    text=re.sub(r'每周一趟|每周一次','',text)
    if festival.HOLIDAY.search(text):
        yield from festival.occasion(text,at)
        return
    if re.search('农历|阴历|腊月|正月|初[一二三四五六七八九十]|上周|上星期|周末|每周|每个月|每月|每年|上个月|去年|上次说',text):return
    toks=[t for t in dates.scan_date_tokens(text) if not t['narrative']]
    if len(toks)>1 and toks[0]['kind']=='rel' and toks[0]['data']['off']==0 and re.search('说|讲|问|约|通知|打电话|刚|消息',text[toks[0]['e']:toks[1]['s']]):toks=toks[1:]
    delta=re.findall(r'([1-9]\d?|[一二三四五六七八九十]{1,3})天后',text)
    if len(toks)+len(delta)!=1:return
    if delta:
        d=dates.cn2int(delta[0])
        if d and 0<d<100:yield at+timedelta(days=d),delta[0]+'天后'
        return
    t=toks[0];word=text[t['s']:t['e']].strip()
    if t['kind'] in ('monthly','weekly','yearly','dom'):return
    if t['kind']=='weekday' and not t['data']['prefix'] and t['data']['wd']<=at.weekday():return
    if t['kind']=='weekday' and '上' in text[max(0,t['s']-2):t['s']]:return
    target=dates.resolve_date(t,at)
    if target and target>at and (target-at).days<=180:yield target,word

def occasions(row,fact):
    if row.role!='user' or not safe(row.text):return
    d=local(row.sent).date()
    if fact and fact.op in ('book','plan','move') and fact.day:
        if fact.name:
            from datetime import date
            yield Occasion(row.turn,date.fromisoformat(fact.day),'明确日程',0,len(row.text),10,frozenset(anchors(fact.name)),fact.name)
        return
    for m in re.finditer(r'[^。！？?!\n；;]+[。！？?!；;]?',row.text):
        s=m[0]
        if len(s)>250 or MAYBE.search(s) or VETO.search(s) or SUPPRESS.search(s) or re.search('是不是|要不要|能不能|会不会|有没有|能否|你说我|你记得吧|我不想|还得早起|上周|的话|打算不|我不去|我没|暂时不',s):continue
        for target,word in dates_in(s,d):
            context=row.text[max(0,m.start()-56):m.end()]
            context=re.split('[。！；？]',context)[-2 if context.endswith(('。','！','；','？')) else -1]
            holiday=bool(festival.HOLIDAY.search(s))
            support=bool(EXPLICIT.search(s) or holiday or re.search('记一下|约在|约定|到货|订好|录取|得带|借给|给我拿|该来|开考|考试|开学|定了|得交|开业|通知|讲好了|约定了|敲定|轮到|考完|送到|答应过',s))
            score=3*support+int(bool(STRONG.search(context)))+int(bool(ACTION.search(s)))+int(bool(DETAIL.search(s)))+2*bool(re.search('提醒我|别忘了|说好了|约好了|答应了|预约|截止|到期',s))
            score+=int((target-d).days>=2)+int((target-d).days>=4)
            score+=2*holiday+int(bool(re.search('下单|快递|开门|归还|抵达|来送|去接|借给|帮我|顶班|替她|交稿|培训|还她|还他|记一下|该来|别忘|答复|约好|请他|约在|请她|带上|得还|还我|还书|还钱|动身|生日|满.{1,4}岁',s)))
            if not support and not ACTION.search(s):continue
            keys=anchors(context.replace(word,' '))
            if keys:yield Occasion(row.turn,target,word,*m.span(),score,frozenset(keys))

@dataclass(frozen=True)
class State:
    turns:tuple
    status:str
    subject:str
    date:str=''
    reminder:str=''
    reason:str=''
def latest_status(text):
    if re.search(r'才怪|个鬼|个屁|并没有|个毛|开玩笑|骗你的|逗你|假装|我希望|我以为|说不定|愿望|希望|明天|等到|的话|要不|还以为|个锤子',text):return ''
    if MAYBE.search(text) or re.search(r'你说|他说|她说|有人说|没说|并非|不是|不确定|好像|应该|也许|似乎|以为|差点|大概',text):return ''
    if re.search('未解决|没有解决|没修好|没解决|没有好|没有修好|没成功',text):return 'still_open'
    if RETRY.search(text):return 'still_open'
    if RESOLVED.search(text) and not re.search('没|未|不|试试|待试|看看',text):return 'reported_resolved'
    if cues.PENDING.search(text):return 'open'
    if re.search(r'试了|尝试|重装|排查|重新|测试了',text):return 'attempt'
    return ''
def episode(view,subject):
    # Explicit object match only. No global union by topic.
    if not re.fullmatch(r'[\u4e00-\u9fffA-Za-z0-9]{2,18}',subject):return State((),'unclear','')
    rows=[];last='';solved=False
    for r in view.rows():
        if r.role!='user' or subject not in r.text or len(r.text)>180:continue
        if SUPPRESS.search(r.text) or not safe(r.text):return State((),'withheld',subject)
        if re.search('朋友|同事|爸|妈|别人|他的|她的|我哥|我姐|小明的',r.text):continue
        if not re.match(r'^(?:我的|我这边的|这台|那个|这个|刚才的)?'+re.escape(subject)+r'(?:又|还是|还|试|没|不|坏|修|故障|搞定|报错|成功|出|重|卡|依|仍|打|已|刚|正常|恢复|这次|终于|解决|失败|彻底|问题|，|。)',r.text):continue
        if re.search('，[^，]*[一-龥]{2,8}(?:修好了|解决了|成功了|坏了)',r.text):continue
        if len(re.findall(r'[。！；\n].+',r.text)) or re.search('但|可是|另外|不过|以及|还有|而且|和.+都|，.{2,12}(?:也|却|已经)',r.text):continue
        state=latest_status(r.text)
        if not state:continue
        if state=='reported_resolved':solved=True
        if state in ('open','still_open') and solved:state='recurred';solved=False
        if state=='attempt' and last=='reported_resolved':last='attempt'
        if state!='attempt' or not last:last=state
        rows.append(r.turn)
    return State(tuple(rows),last or 'unknown',subject)

class Index:
    def __init__(self,db):
        self.db=db
        self.full=Lane();self.chunks=Lane();self.by_date=defaultdict(list)
        self.terms={};self.counts=Counter();self.last=0;self.facts={};self.hooks=[]
        self.text={};self.changes=[];self.postings=defaultdict(list)
        self.resets=[];self.adjacent=defaultdict(list);self.ban_context={}
    def sync(self,view):
        if view.db is not self.db:raise ValueError('session')
        view.check()
        for row in view.rows():
            if row.turn<=self.last:continue
            t=self.last=row.turn
            if row.role!='user':continue
            if cues.IDENTITY.search(row.text) or SUPPRESS.search(row.text) or (not safe(row.text) and REVISION.search(row.text)):
                self.resets.append(t)
                self.ban_context[t]=[line for line in re.split('[。！？；\n]',row.text)
                    if SUPPRESS.search(line.replace('提前','早些').replace('要不要','是否')) or cues.IDENTITY.search(line)]
            if not safe(row.text):continue
            s=self.text[t]=row.text
            self.full.add(t,s,0,len(s))
            for a,b in chunks(s):self.chunks.add(t,s,a,b)
            f=ap.parse(row)
            if f:self.facts[t]=f
            for event in occasions(row,f):self.by_date[event.when].append(event)
            keys=self.terms[t]=anchors(s)
            self.counts.update(keys)
            if t-1 in self.text:
                prev=self.db._rows[t-1]
                if 0<=(local(row.sent)-local(prev.sent)).total_seconds()<=600 and not SUPPRESS.search(s) and not SUPPRESS.search(prev.text):
                    self.adjacent[t].append(t-1)
                    self.adjacent[t-1].append(t)
            for k in keys:
                if len(k)==2:self.postings[k].append(t)
            if REVISION.search(s) or SUPPRESS.search(s) or BARE.search(s.strip()) or cues.REVOKE.search(s) or re.search('不用|没必要|不带|不需要|已备|带好|不用再|别带|免了',s):self.changes.append(t)
            hook=cues.infer(row)
            if hook and hook.kind in ('requested','intention'):self.hooks.append(hook)
        view.check()
    def weight(self,k):
        return math.log((len(self.text)+1)/(self.counts[k]+1))
    def match(self,keys,t):
        shared=keys & self.terms[t]
        return max((self.weight(k)*(1+.23*(len(k)-2)) for k in shared),default=0.)
    def rank(self,q,vec=()):
        a=self.full.top(q,120);b=self.chunks.top(q,120)
        v=[(t,0,0)for t in vec if t in self.text][:120]
        return merge((a,b,v),(1,.7,1.15),120),[t for t,_,_ in a]
    def contrary(self,event):
        for t in self.resets:
            if t<event.turn:continue
            if t not in self.text:return t
            for line in self.ban_context[t]:
                if t-event.turn<=3 or cues.IDENTITY.search(line) or re.search('撤回|删掉|别记',line):return t
                if any(len(k)>=2 and (len(self.text)<100 or self.weight(k)>3.8) for k in event.keys & anchors(line)):return t
        for t in reversed(self.changes):
            if t<=event.turn:break
            s=self.text[t]
            # An elliptical change can block the immediately active thread.
            # A distant "forget it" about an unrelated conversation cannot cancel all dates.
            if BARE.search(s.strip()) and len(s)<52 and (t-event.turn<=3 or re.search('取消|改期|作废|不去|推迟|不参加|提醒|改到|改成|换时间',s)):return t
            if self.match(event.keys,t)<2.0 and len(self.text)>100:continue
            for line in re.split(r'[。！？；\n]',s):
                if not REVISION.search(line):continue
                if re.search('是不是|能不能|要不要|[？?]|如果|假如|万一|并未取消|没有取消',line):continue
                shared=event.keys & anchors(line)
                if len(self.text)>100 and all(len(k)<3 and self.counts[k]>20 for k in shared):continue
                if any((self.weight(k)>3.6 or len(self.text)<=100) and k not in ('就行','那个','一下','的话','已经','等我','下周','说好','时间','记得','事情','今天','明天') for k in shared):return t
        return None
    def today(self,view):
        opts=[]
        for e in self.by_date[view.at.date()]:
            if e.named:
                f=ap.check(view,e.named+'安排后来怎么样了',[e.turn])
                if (f.decision!='history' or f.state not in ('book','plan','move') or f.day!=e.when.isoformat()
                    or f.reminder or e.turn!=f.evidence[-1][0].turn):continue
                first=f.evidence[0][0].turn
                if any(t>=first and (t not in self.text or e.named in self.text[t] or t-e.turn<=3) for t in self.resets):continue
                if any(t>e.turn and (BARE.search(self.text[t]) or e.named in self.text[t] and REVISION.search(self.text[t]))for t in self.changes):continue
            elif self.contrary(e):continue
            opts.append(e)
        return sorted(opts,key=lambda e:(-e.weight,-e.turn,e.start))
    def trigger(self,view,q):
        if cues.signal(q)!='preparing' or MAYBE.search(q):return []
        hits=[]
        for h in self.hooks:
            if h.cue not in q or not h.action or self.resets and self.resets[-1]>h.turn:continue
            later=(self.text[t]for t in self.changes if t>h.turn)
            if any(h.cue in s or BARE.search(s.strip()) or anchors(s)&h.action or re.fullmatch(r'(?:我|都|早|早就|已经|刚刚?|这次|都已经)*(?:带了|带好|拿了|买了|好了|带上了|带好了|准备好了|做完了|搞定了)[。！!]*',s.strip()) for s in later):continue
            if h.action & anchors(q):continue
            hits.append(h.turn)
        return hits
    def resume(self,view,q):
        # A topic is required. A mention of a new malfunction is a reason to check
        # prior events, not enough to update or automatically join the old episode.
        m=re.fullmatch(r'(?:上次|之前|那台|那个|我那台|我的|这个)*?([一-龥a-zA-Z0-9]{2,12}?)(?:又|还是|依然|这次|仍然|现在)(?:修好了|坏了|没好|出问题了|报错了?|不行了?|失败了?|成功了?|打不开了?|卡住了?|没反应了?|搞定了|试了一次)[。！!~～]*',q)
        if not m:return
        name=re.sub(r'^(?:上次|之前|那台|那个|我那台|我的|这个)+','',m[1])
        if name in ('那个','之前','这个','这次','上次','这事','那件事','那个东西','之前那个','后来','现在','我这边','上次那个'):return
        f=episode(view,name)
        if not f.turns:return
        if any(t>f.turns[0] for t in self.resets):return
        if any(t>f.turns[-1] and (name in self.text[t] or BARE.search(self.text[t].strip())) for t in self.changes):return
        if view.at-local(view.owner(f.turns[-1]).sent)>timedelta(days=30):return
        return f
