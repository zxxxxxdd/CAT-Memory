"""Offline prospective index. Supports planning the retrieval. Does not schedule notifications.
Do not copy computed dates to an answer without their original text and qualifying conditions.
"""
from __future__ import annotations
import re,calendar
from datetime import date,timedelta
from collections import defaultdict
from dataclasses import dataclass
from .inquiry import keys,clean,local,SENSITIVE,SUPPRESS
from .experience import festival,dates,safe
N=r'[零一二三四五六七八九十两廿0-9]{1,3}'
FUTURE=re.compile(r'定[在下了好]|答应|约(?:好|了|在|定)|下单|开门|到站|到货|送到|寄到|快递|承诺|限期|轮到|截止|到期|过期|最晚|之前|说好|说定|答复|记住|记一下|记在|备忘|别忘|提醒|借|欠|归还|还[你他她我款钱书给车]|帮忙|押金|垫|请[你他她我]|安排|通知|订了|预约|转账|培训|开考|复查|手术|体检|课表|值班|报名|候车|开会|生日|纪念日|岁|交[房稿费钱租]|去接|搬家|开学|还没定|交给|解禁|交差|比赛|复诊|考试|坐车|调班|要带|名额|办证|记得|得交')
HARD=re.compile(r'说好|讲好|敲定|约好|说定|约定|约了|约在|解禁|说准|雷打不动|再去医院|亲自|得交|答应|通知|预约|答复|之前必须|最晚|截止|明确|已定|定在|确认了|别忘|提醒我|生日|到期|纪念日|欠|还[你他她我款钱书给]|借[给了我]|下单|要还|开门|记一下|备忘|得给|到站|到货|务必|承诺|交租|交房租|还书|帮[我他她]|复查|培训|考试')
VERB=re.compile('要|得|约|给|上班|会|该|必须|打算|准备|轮到|负责|等着|计划|送|带|去|到|来|交|办|看|回|拿|见|帮|完|借|领|请|替|还|出发|开|培训|考|面试|跑|改|定|记|欠|答|守|生|满')
NARR=re.compile('上周|上个星期|上个月|去年|那次|前几天|前阵子|本来|之前说|上回|刚才说|以前|之前那次|刚过去|原来[是定]|没去|早就|没能|想当年')
CLOSE=re.compile(r'取消|延期|(?:改到|改成|改在|挪到|改为)(?=(?:本|这|上|下|明|今|后|大后|周|星期|礼拜|年后|月份?|春节|元旦|假期|[0-9零一二三四五六七八九十]+[.月天日号点]|早上|中午|午后|上午|下午|晚上|[0-9]{1,2}[:：]))|改期|推迟|作废|算了不|撤销|不去[了啦]|不用去|没必要了|不办|不参加|不去了|不用[我他她]去|说错了|记错了|已还|还清(?!楚|晰|爽|白|醒|亮|淡)|还给.{0,8}了|已[经拿].{0,10}(?:还了|完成|办了|送了|去过|处理完|搞定|收到|还给)|已经.{0,8}取了|取回来了|交完了|解决了')
BAD=re.compile(r'别提醒|不要提醒|不想再提|别再提|不用提醒|关掉提醒|不准提|别外传|别跟|保密|只跟你说|别跟别人|没约|不用去了|这次不去|不打算|不想去|不再|没答应|不答应|不去[了啦]|取消|不准备|不可能|假如|假设|假装|万一|举个例子|开玩笑|如果.{0,12}的话|随口说|别当真|要不要|去不去|能不能|是否|吗[？?。]|[？?]$')
UNCERTAIN=re.compile('如果|要是|还得看|可能|应该|不一定|还没定|好像|再看看|还没想好|看情况|有空的话|要不然|就算|再说吧')
WEEK='一二三四五六日'
MONTH_DAY=re.compile(rf'(?:(?P<year>20\d\d)年)?(?:(?P<month>{N})月|(?P<offset>下个月|下月|这个月|这月|本月|当月))(?P<day>{N})(?:号|日)')
MONTH_END=re.compile(r'(?:(?:下个|这个|下|本|这)月(?:月底|末|底)|月底|月末)')
DAY=re.compile(rf'(?<![月年生0-9])(?P<num>{N})号(?!楼|车|窗|线|位|柜|门|口|室|桌|房|站|床|箱|馆|队|公路|院|路|店|台|桥|病房|楼梯)')
DELTA=re.compile(rf'(?:(?P<off>{N})(?:个)?(?P<unit>天|周|礼拜|星期)(?:以|之)?后|(?:再过|过)(?P<over>{N})天)')
LUNAR=re.compile(r'(?<![月年])初[一二三四五六七八九十](?!年级|班|届|学生|男生|女生)')
def calendar_hits(s,at):
    """source civil day, independent of the memory-day cutoff; uncertain forms abstain."""
    busy=set()
    def accept(m):
        ids=set(range(m.start(),m.end()))
        if ids&busy:return False
        busy.update(ids)
        return True
    def month(y,m,d):
        try:return date(y,m,d)
        except (TypeError,ValueError):return None
    def permitted(day):
        return bool(day and at<day<=at+timedelta(days=185))
    for m in festival.HOLIDAY.finditer(s):
        if not accept(m):continue
        if re.search('去年|上一年|每年|前年|[0-9]{4}年',s[max(0,m.start()-5):m.start()]):continue
        if s[m.end():].startswith(('前','后')):continue
        for day,_ in festival.occasion(m[0],at):
            if permitted(day):yield day,m[0],m.start(),'holiday'
    for m in LUNAR.finditer(s):
        if not accept(m) or not (at.month in (1,2) and re.search('过年|年里|新年|走亲戚|大年|正月|春节',s)):continue
        for day,_ in festival.occasion('大年'+m[0],at):
            if permitted(day):yield day,m[0],m.start(),'lunar'
    for m in MONTH_DAY.finditer(s):
        if not accept(m):continue
        if re.search('去年|每年|农历|阴历|上个|上$',s[max(0,m.start()-3):m.start()]):continue
        mon=festival.num(m['month']) if m['month'] else at.month+int(m['offset'].startswith('下'))
        y=int(m['year'] or at.year)
        if not m['month'] and mon==13:mon=1;y+=1
        year_mark=s[max(0,m.start()-2):m.start()]
        if m['month'] and not m['year']:
            if year_mark=='明年':y+=1
            elif year_mark!='今年' and mon<at.month:y+=1
        d=month(y,mon,festival.num(m['day']))
        if permitted(d):yield d,m[0],m.start(),'month'
    for m in MONTH_END.finditer(s):
        if not accept(m):continue
        if re.search('上个?$|每个?$|上个.*月$',s[:m.start()]):continue
        y=at.year;mon=at.month+int(m[0].startswith('下'))
        if mon==13:mon=1;y+=1
        d=date(y,mon,calendar.monthrange(y,mon)[1])
        if permitted(d):yield d,m[0],m.start(),'end'
    for m in DELTA.finditer(s):
        if not accept(m) or m[0] in ('过两天','过几天'):continue
        if re.search('上回|前年|去年|当时|过去|前阵|那次|以前|等了|昨天|上周',s[max(0,m.start()-16):m.start()]):continue
        v=festival.num(m['off'] or m['over'])
        if m['unit'] and m['unit']!='天':v*=7
        if 0<v<=120:yield at+timedelta(days=v),m[0],m.start(),'relative'
    for m in DAY.finditer(s):
        if not accept(m) or re.search('每月|上个?月|农历|阴历|每个月|去年',s[max(0,m.start()-4):m.start()]):continue
        d=month(at.year,at.month,festival.num(m['num']))
        if permitted(d):yield d,m[0],m.start(),'bare'
    for a in dates.scan_date_tokens(s):
        i,j=a['s'],a['e']
        if busy.intersection(range(i,j)):continue
        word=s[i:j].strip()
        if a['kind'] not in ('rel','iso','weekday') or word.endswith('末'):continue
        if a['narrative']:continue
        if a['kind']=='weekday' and re.search(r'(?:周|星期|礼拜)[一二三四五六日天](?:到|至|[-~—])(?:周|星期|礼拜)?[一二三四五六日天]',s[max(0,i-5):j+6]):continue
        if re.search('上(?:个)?$|每(?:个)?$|上次|另一个|如果我说|那周',s[max(0,i-5):i]):continue
        if a['kind']=='weekday' and not a['data']['prefix'] and a['data']['wd']<=at.weekday():continue
        target=dates.resolve_date(a,at)
        if permitted(target):yield target,word,i,a['kind']

@dataclass(frozen=True)
class Cue:
    day:date
    turn:int
    source:date
    word:str
    snippet:str
    score:float
    kind:str
    keys:frozenset
    conditional:bool
    @property
    def distance(self):return (self.day-self.source).days

def cues(t,stamp,text):
    if not clean(text) or SUPPRESS.search(text) or SENSITIVE.search(text.replace('你听听','')):return
    at=local(stamp).date()
    for sent in re.finditer(r'[^。！？!?\n；;]+[。！？!?；;]?',text):
        line=sent[0].strip()
        if BAD.search(line):continue
        for day,word,off,kind in calendar_hits(line,at):
            region=line[max(0,off-64):off+len(word)+60]
            if re.search(r'以为是|误以为|错记成|记错成|误记为|不是$|从来没说|算错成|本来以为|错以为|原以为|本来是|原来是|原先是|之前是|早就过了',line[max(0,off-12):off]):continue
            if NARR.search(line[max(0,off-18):off]) and not re.search(r'改到|改在|挪到|改成|推迟到|原来是.{0,4}现在',region):continue
            if re.search(r'原定|原来|本来|从$',line[max(0,off-10):off]) and re.search(r'改到|改成|挪到|取消|延期',line[off:]):continue
            if re.search('本来|改到|改成|改在|挪到|推迟到',line[off+len(word):]):continue
            if re.search(r'每(?:个)?周|每月|每年|每个星期',region) and kind in ('weekday','bare','month'):continue
            context=text[max(0,sent.start()-65):min(len(text),sent.end()+55)]
            hard=bool(HARD.search(region))
            strong=bool(FUTURE.search(region))
            if not (strong or VERB.search(region) or HARD.search(context)):continue
            if kind=='bare' and not (strong or HARD.search(context)):continue
            uncertainty=bool(UNCERTAIN.search(line))
            dist=(day-at).days
            score=(1.7*hard+1.1*strong+.75*bool(HARD.search(context))+.8*bool(VERB.search(region))+
                   .55*bool(re.search('上午|中午|下午|晚上|凌晨|点半|点整|[一二三四五六七八九十0-9]点|放假|车站|医院|请客|到期',region))+
                   .8*(dist>=2)+.85*(dist>=4)+.4*(dist>=7)+.5*(kind in ('holiday','month','relative'))-
                   .9*uncertainty-.7*(kind=='bare'))
            handles=frozenset(k for k in keys(region.replace(word,' '))if not re.search('那天|记下|时候|到时|需要|下个|前天|星期|这个月|当时|上午|下午|晚上|知道|帮忙|就行|然后|下去|一趟',k))
            if not handles:continue
            yield Cue(day,t,at,word,region,score,kind,handles,uncertainty)

def link_strength(c,s):
    common=keys(s)&c.keys
    common={k for k in common if not re.search(r'日子|时候|这[个一几]|今天|还清|还没|白天|晚上|每[天周]|一周|一月|一个|这一|突然|上次|就行|都说|后来|要是|下次|有空|昨天|有点|那[些个几]|这样|可能|所以|觉得|有时候|反而|以前|事情|时候|周[一二三四五六日天]|去年|前天|工作室|(?<![加])工作|作室',k)}
    if not common:return 0
    biggest=max(map(len,common))
    bi={z for z in common if len(z)==2}
    return max(1,int(biggest>=3)+min(3,len(bi)))
def situation(q):
    if SUPPRESS.search(q) or not safe(q):return False
    q=re.sub(r'没什么|哪.{0,6}哪|随便跟你说',' ',q)
    return not (re.search(r'什么|为什么|怎样|怎么|如何|哪|多少|问题|请问|你说|帮我|之前|记得|上次|几点|几号|是不是|要不要|能不能|吗[？?。]?$|没回|不聊|不必|别再|不用|别说|有人|别提|只想|问你|[？?]',q) or len(q)>100)
class Calendar:
    def __init__(self):
        self.when=defaultdict(list);self.sources=defaultdict(list);self.text={};self.edits=[];self.cut=0
    def add(self,t,stamp,z):
        if t!=self.cut+1:raise ValueError('need chronological history')
        self.cut=t
        if not safe(z):return
        self.text[t]=z
        if CLOSE.search(z) or SUPPRESS.search(z) or re.search('不提|改期|取消|忘了这|放弃|别说|别记|提醒关',z):self.edits.append(t)
        for c in cues(t,stamp,z):
            self.when[c.day].append(c);self.sources[t].append(c)
    def contradicted(self,c):
        for u in reversed(self.edits):
            if u<=c.turn:break
            s=self.text[u]
            if not (CLOSE.search(s) or SUPPRESS.search(s) or re.search('别提|别记|放弃',s)):continue
            for line in re.split('[。！？；\\n]',s):
                if not (CLOSE.search(line) or SUPPRESS.search(line) or re.search('别提|别记|放弃',line)):continue
                if re.search('假如|如果|假设|要是|没有取消|没取消|没改期|没推迟|可能取消|万一|要不要|去不去|会不会|也许|才不去|的话|[?？]|(?:打算|想|希望|准备|计划|争取|尽量).{0,16}(?:还清|完成|办完|交完|解决)',line):continue
                strength=link_strength(c,line)
                if strength>=2 or strength>=1 and len(line)<45 or u-c.turn<=2 and len(line)<20:return True
        return False
    def today(self,at):
        day=local(at).date()
        cand=[]
        for c in self.when.get(day,[]):
            if self.contradicted(c):continue
            near=[a for a in self.when[day] if a.turn!=c.turn and link_strength(c,a.snippet)>=2]
            bonus=min(1.5,len(near)*.9)
            cand.append((c.score+bonus,c))
        result=[];seen=set()
        for score,c in sorted(cand,key=lambda a:(-a[0],-a[1].turn,a[1].word)):
            if c.turn in seen:continue
            seen.add(c.turn);result.append((score,c))
        return result
