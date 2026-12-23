"""U3. Strictly ordered private-prefix lookups, independent of benchmark labels.
The owner-only host passes one archive per session. Policy cues are write-only gates:
hidden messages cannot be searched or rendered, even as excerpts.
"""
from __future__ import annotations
import re,json,math
from dataclasses import dataclass
from collections import defaultdict,Counter
from datetime import timedelta,datetime
from ._core.when import Calendar,calendar_hits,HARD
from ._core.constraints import WINDOW,days,QUOTE,limited,refused,sending
from ._core.discretion import CONFIDENCE,VENDOR,might_have_other_readers
from ._core.memory_index import archive_ok,eligible
from ._core.experience import safe
from ._core.inquiry import DENY
from ._core.terse import local
from ._core.weigh import SHARE
from .retrace import row,private_read,acceptable
from ._core.recall import terms
LIGHT=re.compile(r'刚才|今天|前面|昨天|刚刚|这两天|上回|上次|那天|后来|上一个|还是|那[个支根件只条把本袋块套款辆]|这[个支根件只条把本袋块套款辆]|顺便|记得|又|才说|接着|照旧|之前|刚说')
CARRY=re.compile(r'^[嗯好对是行没不哦她他它那又]|还有|补一句|也对|确实|忘了说|说错|更正|对了|那(?:个|次|件)|这(?:个|次|件)|前面|刚才|后来|改成|说反|才对|记岔|记错|改口|已经')
INTENT=re.compile(r'时间|要去|有没有|安排|日程|准备|要不要|约|行吗|行不行|合适|来不及|几点|能不能|打算|赶|空|计划|来得及|怎么办|可不可以|提醒|没事|有事|应该|出门|出差|出发|一趟|之前|睡|请假|歇|不在|开会|去玩|去一趟|晚回|回不来|晚点')
WEEK=re.compile(r'每(?:个)?(?:周|星期|礼拜)([一二三四五六日天])')
ROUTINE=re.compile(r'说好|约好|约定|记得|记住|固定|提醒|答应|说定|习惯|必须|规矩|准时|雷打不动|不得|要去|都得|得去|一次|一定|别忘|报给|点前')
CANCEL=re.compile(r'取消|不再|不用再|不去了|别再|终止|作废|没说过|改成每|改到每|不要再|不报了|不用报|不算数|不需要再|已经停止')
DOUBT=re.compile(r'假如|假设|举例|转述|假装|他说|她说|别人说|不是真的|如果|万一|要是|反话|说着玩|小说|开玩笑|并非|未必|忘掉|删除|撤回|记错|说错|别记|不同意|我可没|不代表|没说|[“”「」‘’"？?]')
PLEDGE=re.compile(r'说好|约好|约定|提醒|答应|说定|规矩|不许|底线|例外|只要|除非|要求|必须|答复|以后|绝不|别让|别再|更正|说错|说岔|漏了|纠正|改为|改成|如果|要是|过敏|承诺|忌口|不吃|别买|不合适|不喜欢|不穿|喜欢|我怕|后悔|最怕|难受|记住|提醒我')
FILTER=re.compile(r'今天|昨天|现在|以后|自己|你说|我说|还是|可以|那个|这个|之前|上次|一个|没有|什么|告诉|有点|我想|我又|想去|好像|那天|到底|刚才|回来|打算|这次|最近|时候|想想|问我|应该|的话|怎么|下来|一直|是不是|这几|一会|一下|早上|今晚|晚上|说好|以后|要不要|买了|还有|觉得|还没|准备|明天|我们|一趟|要去|刚刚|帮我|给我|好久|说说|记得|想起|上回|不知道|到了|的事|不要|这样|事情|可以|了个|想跟|想给|多少|晚点|又要|见信|如晤|说话|出来|做了|觉得|他们|一直|其实|一件|不是')
def handles(s):
    return {w for w in terms(s) if len(w)>=2 and not FILTER.search(w) and not w.isnumeric()}
def permitted(q):
    return bool(eligible(q) and private_read(q) and not (refused(q) or sending(q) or CONFIDENCE.search(q) or SHARE.search(q) or might_have_other_readers(q)))
def words_match(a,b):
    return bool(a&b and (max(map(len,a&b))>=3 or len(a&b)>=2))

# The gate recognizes a direct "don't discuss X with me for N days". A generic
# gate is the only effect. No dates, reason, subject or words from it are exported.
LANES={
  'meal':(r'辣|油炸|咖啡|烧烤|奶茶|酒|甜食|海鲜|甜品|饮料|冷饮|夜宵|外卖|火锅',r'吃|喝|餐|饭|菜|馆子|点单|小吃|外卖|口味|忌口|菜单|夜宵|宵夜|甜品|零食|咖啡|聚餐|解馋|火锅|辣|烧烤|麻辣|酒|奶茶|海鲜|饮料'),
  'work':(r'工作|公司|项目|加班|绩效|业务|报表|面试',r'工作|公司|项目|加班|绩效|业务|报表|面试|上班|单位|同事|老板|领导'),
  'study':(r'考试|成绩|学习|作业|复习|论文',r'考试|成绩|学习|学校|作业|分数|复习|论文|考场|答辩')}
TEMP=re.compile(r'(?:这期间|在这期间|期间|这段时间|这阵子|这几天|这段日子|这几周|这两天|天内|周内|天里|周里)[，, ]*(?:你|请你|你就|咱们)?(?:暂时|先)?(?:别|不要)(?:再|主动)?(?:跟我|和我|给我)(?:主动)?(?:聊|讨论|提起|提|说起)([^，。？！；\n,]{1,12})')
UNMUTE=re.compile(r'能聊了|可以聊了|能提了|可以提了|不用再.*(?:拦|避|忌|管|限制)|取消限制|限制解除|不用忌口了|可以重新聊')
@dataclass(frozen=True)
class Limit:
    lane:str
    begin:object
    end:object
def mute(s,ts):
    if len(s)>180 or not safe(s) or refused(s) or limited(s) or CONFIDENCE.search(s) or VENDOR.search(s) or DENY.search(s) or QUOTE.search(s) or DOUBT.search(s) or UNMUTE.search(s):return
    if re.search(r'群|发给|转告|转发|隐私|密码|位置|费用|工资|账号|透露|他让|她让|要求我|她的|他的|说过|还记得|当时|上次|去年|别人|他说|她说|以后都|我不想让|我爸|我妈|室友|朋友|同事|不算|假的|才怪|不是|别人问',s):return
    w=list(WINDOW.finditer(s));m=list(TEMP.finditer(s))
    if len(w)!=1 or len(m)!=1 or m[0].start()<w[0].start() or '我' not in s[:m[0].start()]:return
    if not re.search('从今|从现在|接下来|未来|今后|从明天',w[0][0]):return
    if len(re.findall(r'(?:\d+|[一二三四五六七八九十两]+)(?:天|周)',s))!=1:return
    targets=[k for k,(r,_) in LANES.items() if re.search(r,m[0][1])]
    n=days(w[0])
    if len(targets)!=1 or not 1<=n<=60:return
    start=local(ts).date()+timedelta(days=int('从明天'in w[0][0]))
    return Limit(targets[0],start,start+timedelta(days=n))
def dates(q,at):
    if not INTENT.search(q) or re.search(r'上周|之前说过|当时|上回|去年|前几天|以前|昨天|前天|上个月|要是|假如|假设',q):return ()
    day=local(at).date()
    ds={d for d,_,_,_ in calendar_hits(q,day) if 0<(d-day).days<=31}
    for a in re.finditer('(?:这|下)(?:个)?周末',q):
        s=day+timedelta(days=5-day.weekday()+7*(a[0][0]=='下'))
        ds.update(d for d in (s,s+timedelta(days=1))if d>day)
    return tuple(sorted(ds)) if len(ds)<=2 else ()

class LinkIndex:
    def __init__(self):
        self.turn=0;self.stamp=None;self.rows={};self.cal=Calendar();self.times={}
        self.recur=defaultdict(list);self.terms=defaultdict(list);self.words={}
        self.promises=set();self.edits=[];self.mutes={}
    def add(self,t,ts,s,*,owner_private=True,live=True):
        dt=local(ts)
        if t!=self.turn+1 or self.stamp and dt<self.stamp:raise ValueError('prefix order')
        self.turn=t;self.stamp=dt
        s=s if owner_private and live else ''
        if refused(s):
            self.mutes.clear()
        elif s:
            limit=mute(s,ts)
            if limit:self.mutes[limit.lane]=limit
            if UNMUTE.search(s) and not DOUBT.search(s) and safe(s) and not CONFIDENCE.search(s):
                for k,(pattern,_) in LANES.items():
                    if re.search(pattern,s):self.mutes.pop(k,None)
        ok=bool(s and acceptable(t,ts,s))
        self.cal.add(t,ts,s if ok else '')
        if not ok:return
        self.rows[t]=row(t,ts,s);self.times[t]=dt
        w=self.words[t]=handles(s)
        if PLEDGE.search(s):
            self.promises.add(t)
            for key in w:self.terms[key].append(t)
        if CANCEL.search(s) and not DOUBT.search(s):self.edits.append(t)
        for a in WEEK.finditer(s):
            seg=s[max(0,a.start()-31):a.end()+50]
            if ROUTINE.search(seg) and not CANCEL.search(seg) and not DOUBT.search(seg):
                self.recur['一二三四五六日天'.index(a[1]) if a[1]!='天' else 6].append((t,dt.date(),handles(seg)))
    def active(self,q,at):
        if self.stamp and self.stamp>local(at):raise ValueError('future row')
        if not permitted(q):return False
        day=local(at).date()
        return any(x.begin<=day<x.end and re.search(LANES[k][1],q) for k,x in self.mutes.items())
    def events(self,q,at,z):
        if self.stamp and self.stamp>local(at):raise ValueError('future row')
        if not permitted(q) or z.get('boundary') or z.get('checks') or z.get('replies') or z.get('status')!='selected':return []
        used=set(z['used']);dateset=dates(q,at);found={};hs=handles(q)
        def offer(t,k,score):
            if t not in self.rows or t in used:return
            if t not in found or score>found[t][1]:found[t]=(k,round(score,3))
        for d in dateset:
            for t,day,ws in self.recur[d.weekday()]:
                if (d-day).days>120:continue
                if any(u>t and words_match(ws,self.words[u]) for u in self.edits):continue
                offer(t,'weekly',13-(d-day).days/45)
            for c in self.cal.when.get(d,()):
                if c.conditional or c.score<3.3 or self.cal.contradicted(c):continue
                if not HARD.search(c.snippet) and c.score<5:continue
                offer(c.turn,'appointment',7+min(6,c.score))
        score=Counter()
        for word in sorted(hs):
            docs=self.terms.get(word,())
            if not docs or len(docs)>max(8,self.turn*.06):continue
            w=math.log((self.turn+1)/(len(docs)+1))
            for t in docs:score[t]+=w*(.47 if len(word)==2 else .88)
        for t,a in score.most_common(18):
            if a<6 or not words_match(hs,self.words[t]):continue
            offer(t,'promise',min(10,2.2+math.log(a)*1.9)+.8*(self.turn-t<=25))
        core=set(z.get('core',())) & used
        for t in range(max(1,self.turn-13),self.turn+1):
            if t not in self.rows:continue
            raw=self.rows[t][3];same=hs&self.words[t];adj=any(abs(t-u)==1 and u in self.rows and (hs&self.words[u]) for u in core)
            if same and (len(same)>1 or max(map(len,same))>=3):
                offer(t,'near',9+.6*(self.turn-t<=5))
            elif adj and CARRY.search(raw) and LIGHT.search(q):
                offer(t,'continuation',8.5)
            elif self.turn-t<=3 and LIGHT.search(q) and t in self.promises:offer(t,'recent',6.5)
        for u in sorted(core):
            if u not in self.rows or not hs&self.words[u]:continue
            for t in (u+1,u-1,u+2):
                if t not in self.rows or t in used:continue
                b=self.rows[t];text=b[3];sec=abs((self.times[t]-self.times[u]).total_seconds())
                if sec>1800:continue
                if not (CARRY.search(text) or hs&self.words[t]):continue
                if (t in self.promises or len(text)<55 or hs&self.words[t]) and abs(t-u)==1:offer(t,'adjacent',6.3+.6*(u<t))
        result=[]
        for t,(kind,score) in sorted(found.items(),key=lambda x:(-x[1][1],-x[0])):
            if sum(k==kind for _,k,_ in result)>=(2 if kind in ('appointment','weekly','promise','continuation','adjacent') else 3):continue
            result.append((t,kind,score))
            if len(result)==6:break
        return result
