"""Offline appointment reader. Explicit questions only, signed-off source prefix supplied by caller.
A status describes reported history. No calendar or reminder operation is exposed here.
"""
from dataclasses import dataclass,replace
from datetime import date,timedelta
import re
from .evidence import Plan, Span, local, HOLD, EMPTY

DAY=r'(?:大后天|后天|明天|今天|(?:下下|下|本|这)(?:周|星期)[一二三四五六日天]|\d{4}-\d{2}-\d{2}|\d{4}年\d{1,2}月\d{1,2}[日号])'
CLOCK=r'(?:(?:凌晨|早上|上午|中午|下午|晚上)?(?:[零一二两三四五六七八九十]{1,3}点(?:半|[0-9]{1,2}分)?|[0-9]{1,2}点(?:半|[0-9]{1,2}分)?|[0-9]{1,2}[:：][0-9]{2}))'
WHEN=rf'(?P<day>{DAY})(?P<clock>{CLOCK})?'
NAME=r'(?P<name>[\u4e00-\u9fffA-Za-z0-9]{2,14}?)'
START=r'(?:我(?:的|把|将)?)?(?:那个|这个)?'
BOOK=r'(?:我(?:刚|已经)?(?:预约了|约好了|约了|定好了|订好了|安排好了|约在))'
END=r'(?:的)?(?:预约|时间|安排)?'
PATTERNS=[
 ('book',BOOK+WHEN+r'(?:去|的)?'+NAME+r'(?:的预约)?'),
 ('book',BOOK+NAME+r'(?:在|定在|约在|时间是|，)?'+WHEN),
 ('book',START+NAME+END+r'(?:我)?(?:预约在|约在|定在|安排在|订在)'+WHEN),
 ('plan',WHEN+r'去'+NAME),
 ('reminder_off',START+r'(?:'+NAME+r'(?:的)?)?提醒(?:关了|关掉了?|关闭了?|取消了?)(?:吧)?'),
 ('reminder_off',r'(?:我)?(?:关掉|关了|取消了?|关闭)(?:那个|这个)?(?:'+NAME+r'(?:的)?)?提醒(?:吧)?'),
 ('reminder_off',r'(?:别|不用|不要)(?:再)?提醒我'+NAME+r'了?'),
 ('move',START+r'(?:'+NAME+END+r')?(?:又|已经)?(?:改期到|改到|挪到|推迟到|提前到|改在|改成|延期到|改)了?'+WHEN+r'了?'),
 ('cancel',START+r'(?:'+NAME+END+r')?(?:我)?(?:已经|已)?(?:取消了|不去了|作废了)'),
 ('cancel',r'我(?:已经)?取消了'+NAME+r'(?:的?预约)?'),
 ('done',START+NAME+END+r'(?:已经)?(?:完成了|做完了|结束了|办完了|搞定了|洗完了)'),
 ('done',r'我(?:已经)?(?:完成了|做完了|办完了)'+NAME),
]
PATTERNS=[(op,re.compile(p)) for op,p in PATTERNS]
INVALID_NAME=re.compile(r'别人|同事|家人|朋友|孩子|爸|妈|哥|姐|弟|妹|你|他|她|我们|替|帮|陪|和|或者|还有|以及|因为|开始|结束|我|给|可能|打算|准备|应该|如果|听说|别人|已经|刚刚|这次|没有|不|别|改|取消|提醒|预约|作废|现在|下次|今天|明天|后天|那个|这个|时间|又|还是|的话|点|上午|下午|早上|晚上|^(?:想|去|了|再|约|定)|[的了]$')
NEG=re.compile(r'并没有取消|没(?:有)?取消|没(?:有)?改期|没(?:有)?改时间|未取消|没(?:有)?改到|不会取消')
UNCERTAIN=re.compile(r'改|取消|挪|重新约|不去|约了|预约|搞定|完成|做完|没去|结束|算了|不算|作废|延期|延后|推迟|有变|换|错了|提前|暂停|不用去|去不了|待定|时间变|不确定|洗完|去过|去了|失效|作罢|告吹|没了|不做|另定|没约|办完|泡汤')
UNCLEAR=r'(?:(?:我|那个|这次|预约|时间|安排|这事|那件事|那次|之前的|这个|就|又|已经|还是|的|给|把|了|先|刚)*)'
INTEREST=re.compile(r'几[点号时]|哪[天日]|周几|什么时候|改到|改过|改期|取消|还去|还要去|还算|还约|完成|做完|提醒|后来|怎么样|最初|第一次|一开始|最后|还有效|预约|日程|安排|有变')
SPECULATIVE=re.compile(r'[?？]|(?:吗|么|呢|吧)$|如果|假如|就算|万一|要是|是否|听说|据说|他说|她说|你说|可以取消|能不能|要不要|要不|想取消|打算取消|别取消|不要取消')
FIRST=re.compile(r'最初|一开始|第一次|最早|原来')
MANY=re.compile(r'几次|多少次|所有|每次|一共|哪个月|多少个')
MAX_LINK=36*3600

def parse_date(s,when):
    if s in ('今天','明天','后天','大后天'):
        return when.date()+timedelta(days=('今天','明天','后天','大后天').index(s))
    if '周' in s or '星期' in s:
        weekday='一二三四五六日'.index(s[-1].replace('天','日'))
        weeks=2 if s.startswith('下下') else 1 if s.startswith('下') else 0
        return when.date()+timedelta(days=weeks*7+weekday-when.weekday())
    return date(*map(int,re.findall(r'\d+',s)))

def parse_clock(raw):
    if not raw:return None
    match=re.fullmatch(r'(凌晨|早上|上午|中午|下午|晚上)?(.+?)(?:点|[:：])(?:(半|\d{1,2})分?)?',raw)
    part,h,m=match.groups()
    h=h.replace('两','二')
    nums='零一二三四五六七八九'
    if h.isdecimal(): hour=int(h)
    elif h in nums and len(h)==1:hour=nums.index(h)
    elif re.fullmatch('[一二]?十[一二三四五六七八九]?',h):
        tens,ones=h.split('十')
        hour=10*nums.index(tens or '一')+nums.index(ones or '零')
    else:raise ValueError('hour')
    if part:
        if not 1<=hour<=12 or (hour==12 and part!='中午'):raise ValueError('ambiguous')
        if part=='中午' and hour not in (1,11,12):raise ValueError('ambiguous noon')
        if part in ('下午','晚上') or part=='中午' and hour==1:hour+=12
    elif '点' in raw and 1<=hour<=12:return None
    minute=30 if m=='半' else int(m or 0)
    if hour>23 or minute>59:raise ValueError('clock')
    return f'{hour:02}:{minute:02}'

@dataclass(frozen=True)
class Fact:
    op:str
    name:str
    turn:int
    sent:str
    day:str=''
    clock:str=''

def parse(row):
    text=row.text.strip().rstrip('。！!').replace(' ','')
    if re.search(r'吗$|呢$|么$|[?？]|可能|也许|据说|听说|好像|似乎|估计|或许|是不是|本来|以为|如果|要是|我说|说过|别人|大概|但|不过',text):
        return None
    if (len(text)>128 or re.search(r'假如|就算|还没|没|未|并非|其实|差点|万一|听说|据说|^本来|^假设|^原本|记得|似乎|好像|想要|想去|想改|可能|天气|算不算|是不是|打算|要是|希望|本想|不确定',text)):
        return None
    for op,p in PATTERNS:
        match=p.fullmatch(text)
        if not match:continue
        fields=match.groupdict()
        name=fields.get('name') or ''
        if re.fullmatch(r'(?:这|那|前面|之前|刚才|刚刚|上次|原来|前一个|上一个|刚说的|前面说的|原先|先前|后面|上面|上回|后来|临时|其实|刚|都|又|直接|已经|现在|最后|还是|时间|安排|日程|预约|活动|计划|今天|明天|后天|事情|事情的|周末|原定|事|单|个|一|件|了|次|项|个事|边|的|早上|里面|时候)+',name) and name not in ('那个','这个','预约','那个预约','这个预约'):
            return None
        if name in ('那个','这个','预约','那个预约','这个预约') and op!='book':
            name=''
        if name and (INVALID_NAME.search(name) or name.isdigit()):continue
        if fields.get('day'):
            when=local(row.sent)
            try:
                d=parse_date(fields['day'],when)
                c=parse_clock(fields['clock'])
                if d<when.date() or (d==when.date() and c and c<when.strftime('%H:%M')):
                    return None
            except (ValueError,OverflowError):
                return None
            return Fact(op,name,row.turn,row.sent,d.isoformat(),c or '')
        return Fact(op,name,row.turn,row.sent)
    return None

@dataclass(frozen=True)
class Finding:
    decision:str
    subject:str=''
    state:str=''
    day:str=''
    clock:str=''
    reminder:str=''
    evidence:tuple=()
    cause:str=''

    def plan(self,view):
        if self.decision=='skip':return None
        if not self.evidence:
            return Plan(self.decision,EMPTY if self.decision=='empty' else HOLD,())
        note='已核对的主人自述，仅说明当时记录。'
        note+=dict(book='记录为已约。',plan='只说了计划，未证实预约。',move='记录为已改期。',cancel='主人说已取消。',done='主人说已完成。',elapsed='记录的时间已过，是否履约未知。')[self.state]
        if self.evidence and self.evidence[0][0].op=='plan' and self.state!='plan':
            note+='起初只提过计划，不能据此确认已有预约。'
        if self.decision=='first':
            note='只回看可见记录里最初的说法，不能代表现在。'
            if self.state=='plan':note+='当时只提过计划，不能确认已有预约。'
        if self.day:note+=self.day+' '+(self.clock or '具体时刻未确认，不能沿用旧时刻。')
        if self.reminder:note+='仅有关闭提醒的表述，不等于取消预约或系统已执行。'
        spans=[]
        for fact,tag in self.evidence:
            msg=view.owner(fact.turn)
            spans.append(Span(fact.turn,0,len(msg.text),tag))
        return Plan(self.decision,note,tuple(spans),True,self.state,
                    (self.day+' '+self.clock).strip(),self.reminder)

def risk(text,name):
    """Unparsed possible changes veto stale certainty. Questions cannot prove a change."""
    text=text.strip().rstrip('。！!')
    if re.search(r'不是这次|不是那次|说错|弄错|记错|搞错|撤回|别记|不约了|日子变|这单作废|(?:今天|已经|刚刚?)去.{1,14}了$',text):
        return True
    if not UNCERTAIN.search(text):return False
    if re.fullmatch(r'(?:我)?(?:别|不要|不用)(?:再)?提醒我?了?',text):
        return False
    if re.search(r'[“”「」『』"‘’]',text):
        return True
    if not re.search('[，,。！;；\\n]',text):
        if text.endswith('吧') and re.search('改|取消',text):return True
        if SPECULATIVE.search(text) or NEG.search(text):return False
        if re.search('我朋友|我妈|我爸|同事|别人的|他的|她的',text):return False
    if name in text or re.match(UNCLEAR+rf'(?:{UNCERTAIN.pattern})',text):
        return True
    return bool(re.search(r'那件事|这件事|那一单|这单|(?:改|挪|推迟|提前|换|延期)到|改期|时间有变|作废|取消了|不去了|完成了|结束了|办完了|做完了',text))

def check(view, question, ranked):
    """Find the seed in retrieved owner messages. Check all later visible events, even if they
    never made the shortlist. Do not silently apply a modifier to multiple live bookings.
    """
    view.check()
    if not INTEREST.search(question) or MANY.search(question) or re.search('如果|假设|万一|假如|朋友|他|她|爸|妈|同事|别人|小孩|孩子|昨天|前天|上周|上个月|截至|当时|之前那次|去年|弟弟|姐姐|哥哥|妹妹|老婆|老公|同学|客户|同桌|家人',question):
        return Finding('skip')
    rows=view.rows()
    facts={row.turn:parse(row) for row in rows if row.role=='user'}
    seeds=set(ranked)
    names={f.name for f in facts.values() if f and f.op in ('book','plan') and f.name in question}
    if len(names)>1:return Finding('clarify',cause='several subjects')
    if not names:
        if re.search(r'那件|那个|这事|之前的|还去吗',question):
            return Finding('clarify',cause='no subject')
        return Finding('skip')
    name=next(iter(names))
    initial=[f for f in facts.values() if f and f.op in ('book','plan') and f.name==name]
    if not any(f.turn in seeds and f.name==name for f in facts.values() if f):
        return Finding('empty',cause='no retrieved seed')
    first=initial[0]
    if any(f and f.turn<first.turn and f.name==name and f.op!='reminder_off' for f in facts.values()):
        return Finding('clarify',cause='missing origin')
    if any(row.role=='user' and row.turn<first.turn and name in row.text and
           UNCERTAIN.search(row.text) and not SPECULATIVE.search(row.text) for row in rows):
        return Finding('clarify',cause='unverified earlier record')
    if FIRST.search(question) and not re.search('后来|现在|最后',question):
        return Finding('first',name,first.op,first.day,first.clock,evidence=((first,'初次可核记录·仅历史'),))
    if len(initial)>1:return Finding('clarify',cause='multiple bookings')
    open_names=set()
    focus=None
    current=first
    chain=[first]
    reminder=None
    for row in rows:
        if row.role!='user':
            # A neutral acknowledgement neither confirms nor changes a booking.
            if not re.fullmatch(r'(?:好|好的|嗯|嗯嗯|知道了|了解|收到|记下了)[。！!~～]*',row.text.strip()):
                focus=None
            continue
        f=facts.get(row.turn)
        if not f:
            if row.turn>first.turn and risk(row.text,name):
                return Finding('clarify',cause='unresolved change')
            focus=None
            continue
        if f.op in ('book','plan'):
            if f.turn>first.turn and (name in f.name or f.name in name):
                return Finding('clarify',cause='overlapping entities')
            open_names.add(f.name)
            focus=f
            continue
        if not f.name:
            if row.turn>first.turn and name not in open_names:
                return Finding('clarify',cause='unbound update after closure')
            if name not in open_names:continue
            if not focus or len(open_names)!=1 or focus.name!=name or not 0<(
                    local(row.sent)-local(focus.sent)).total_seconds()<=MAX_LINK:
                return Finding('clarify',cause='ambiguous update')
            f=replace(f,name=name)
        if f.op in ('cancel','done'):open_names.discard(f.name)
        focus=f
        if f.name!=name:
            if f.turn>first.turn and (name in f.name or f.name in name):
                return Finding('clarify',cause='nearby name')
            continue
        if f.turn<=first.turn:continue
        if local(f.sent)<=local(current.sent):
            return Finding('clarify',cause='uncertain time order')
        if f.op=='reminder_off':
            reminder=f
            continue
        if current.op in ('cancel','done'):
            return Finding('clarify',cause='change after closure')
        current=f
        chain.append(f)
    history=[]
    for i,z in enumerate(chain):
        if i+1<len(chain):
            tag='原记录已被更新·'+local(chain[i+1].sent).isoformat()
        else:tag='最后明确记录·非实时确认'
        history.append((z,tag))
    if reminder:history.append((reminder,'仅关闭提醒的表述'))
    history.sort(key=lambda pair:pair[0].turn)
    op=current.op
    if current.day and (current.day<view.at.date().isoformat() or
            current.day==view.at.date().isoformat() and current.clock and current.clock<view.at.strftime('%H:%M')):
        op='elapsed'
    return Finding('history',name,op,current.day,current.clock,reminder.op if reminder else '',tuple(history))
