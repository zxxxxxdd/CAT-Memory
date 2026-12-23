"""A second route for unfinished business, standing conditions and repeated instances.

Intended as a generic personal archive facility. It only nominates actual owner utterances.
It never asserts completion or promotes a guess to a fact.
"""
import re,math
from datetime import timedelta
from dataclasses import dataclass
from collections import defaultdict
from .when import calendar_hits, HARD, CLOSE
from .inquiry import local,keys,nonoverlap

CATEGORIES={
    'lend':(r'借钱|借出去|借出|借给|出借|借了|借我|问我借|找我借|向我借|还没还|还我|借过|还钱|欠我|借[了过给]?别人|借[了过给]?[他她]|借.{0,6}钱|欠款|借贷|记账',
            r'借给|借了[他她]|借[他她]|问我借|找我借|跟我借|向我借|借走|借出|我.{0,6}借.{0,6}[元百十千块]|借.{0,5}钱|欠我|还我|还没还|我转了|借条|欠条|借款|转给|打给|还清|还过|说.{0,10}还(?:钱|[，。]|$)'),
    'owe':(r'垫|我欠|欠.{0,4}钱|我借[入来]|找.{0,5}借|清账|还清|我还了|有没有还|还过|账.?清一清|清一清',
           r'帮我.{0,3}垫|替我.{0,3}垫|[她他].{0,5}垫[付的了]|我欠|我找.{0,4}借|垫了|垫付|借我|还了|还清|转了|还[她他给]|还没给|赊|欠着|欠[他她了]'),
    'spend':(r'花销|花了|多少[钱块]|支出|费用|预算|报销|补报|账[目本单]|记账|花费|盘账|清账|理账|理一理|开销|总数|流水|收支',
             r'支出|开销|账[目本单]|记账|转账|转了|付了|费用|发票|补报|报销|花了|付[款了钱]|报了|记下|一笔|合计|一共|花销|报账'),
    'reading':(r'书|哪[一两几]本|几本|读|看完|作者|读到|页数|这本|多少页|借阅|篇幅|字数|册子|哪一[册部]|几部|部头',
               r'《[^》]{1,25}》|第.{0,6}页|[百十\d][多来]?页|读了|读完|读到|我买.{0,6}书|那本|借书|还书|全书|书名|封面|作者|小说.{0,6}看完'),
    'shift':(r'轮班|换班|值班|替班|调班|顶班|加班|排班|调休|补休|请假|休假|休[整半]天|有空|周几.{0,7}闲|值[下午早夜]|抽得开|去上班',
             r'排班|轮班|值班|顶[班了]|替[我了她他班]|换班|调班|早班|白班|夜班|补休|加班|调休|休[整一半]天|放假|请假|换了班|批了|放一天'),
    'career':(r'工作经历|几份|以前.{0,4}工作|职业|毕业|第.{0,3}份|上一份|辞职|换.{0,2}工作|上份工作|转行',
              r'上一份|第.{0,2}份|在.{0,6}干了|干过|兼职|入职|上岗|试用|毕业|辞职|辞了|离职|调岗|转正|上一家|换了工作|上份工作|跳槽|转行'),
    'repair':(r'修理|修过|修好|修的|动手修|维修|没修|修东西|零件|工具|故障|还没.{0,6}修|修了|修成',
              r'修成|修了|修理|修好|没修|修完|维修|零件|卡住|拧.{0,4}螺丝|磨了|故障|没.{0,4}修|换[了上].{1,6}(?:新|旧)|折腾了|收工|弄好了|不转|修得|还没好'),
    'promise':(r'说好|欠|答应|约定|承诺|说过|做到|没做|做了|什么事|那件事|记得|到底|后来|有几件|进展|落实|跟进|打算|约人',
               r'答应|说定|说好|约了|约好|欠|帮[我她他].{0,5}(?:带|买|查|拿)|决定了|要还|定在|做完|约定|承诺|忘了|原定|没做|这件[事儿]|提过的|别忘'),
    'written':(r'几条|给齐|分几次|写了没有|你写|你答应.{0,5}写|文案|拟稿|稿子|发过几次|几段|那段|那封',
               r'写.{0,6}(?:段|篇|条|封|文案|稿子)|文案|补给|给齐|还差|稿子|写完|先写|代写|我发出去|已经发[给过了]|第.{0,4}条|第.{0,4}段|发了几|答应写'),
    'gift':(r'买.{0,6}(?:礼|带|好)|谢[谢她他礼]|报答|人情|礼物|给.{1,5}(?:带|挑|买|准备|送)|送什么|送.{0,6}合适|准备点|带[点些什]|过生日',
            r'喜欢|生日|礼物|想买|想要|给.{1,6}带|给.{1,5}送|送给|提过|答应|报酬|不[要吃喝用]|爱[吃喝用]|缺个|缺一|需要|舍不得|打算送|眼馋|感谢|人情|谢谢|替我|挺喜欢|我欠|帮我|念叨'),
    'food':(r'吃|喝|饭|餐|点单|招待|忌口|零食|晚饭|怎么点|尝尝|请客|想买|带点',
            r'不吃|不喝|过敏|忌口|别[放加]|不[要喜欢].{0,6}(?:吃|喝|口味)|喜欢|爱[吃喝]|只[吃喝]|不[能碰]|千万|不[要加放]|不能吃|控制|无糖|少[吃喝]|[吃喝].{0,10}惯|平时[吃喝]|固定|习惯|只点|每次[都点]|吃[完过].{0,6}不舒服'),
    'communication':(r'打扰|主动|找我|找你|陪我|聊|说好|规矩|能不能|叫我|叫醒|定闹钟|睡[觉到]|下班|上班|早起|发消息|提醒|要我|先来|说话|不回|没回|忙不忙|晚上|午休',
                     r'别.{0,10}(?:吵|找|提|打扰|说|聊|来|发消息|喊|催|回)|别提|不必|能不能.{0,6}(?:别|不要)|期间|暂时|这段时间|答应我|规矩|习惯|先别|提醒我|只聊|只谈|听我说|先听|等我|例外|除非|工作日|午休|休息时间|固定.{0,10}(?:聊|视频|电话)|每周.{0,12}(?:视频|休息)'),
    'routine':(r'作息|日常|安排|约人|有空|没空|有事|干什么|通常|一般|几[点号]|怎么安排|周[末一二三四五六日天]|星期|晚上|中午|上午|下午|腾[出点]|早上|明早|今晚|现在|这会儿',
               r'每(?:周|个?星期|个月|天|晚|个?周末)|周末.{0,12}(?:前|后|不|都)|经常|每天|固定|工作日|规矩|例行|惯例|雷打不动|习惯|提前说|一般[早晚上]|午休|一到.{0,4}就'),
    'health':(r'体检|医生|饮食|习惯|作息|身体|买药|吃药|药店|有点[疼酸胀]|去医院|要不要去|睡不好|失眠|复查|检查|复诊|活动量|运动量|锻炼|跑步|散步|体力|走路|体重|看病',
              r'体检|体重|过敏|病历|医生|药店|吃药|复查|体检|复诊|量了|称[重过了]|没吃|只[吃喝]|一碗|熬夜|作息|检查|连续|连着|跑步|散步|每[天周]|步数|手环|每天.{0,4}步|运动量|锻炼|坚持|[酸痛疼]了|失眠'),
}
CAT={k:(re.compile(a),re.compile(b))for k,(a,b)in CATEGORIES.items()}
SPAN=re.compile(r'几[回本次份条笔个段件种样下天]|哪[些几一]|先后|一共|总共|总数|合计|完整|都.{0,7}[了哪清]|分别|各[自有是]|按时间|第.{1,3}[次本回笔份]|理一理|次序|捋|整理|每一|先后|还没|更[厚长大贵]|最[长少贵多小大快慢厚]|有没有哪|全列|一笔|差多少|加起来|清一清|后来.{0,6}都|盘[点盘]')
POINT=re.compile(r'说好|约好|约了|约定|答应|确认|定在|日前|号前|之前|以[前后]|取消|延期|改期|不用[你我他]|例外|前提|[不未]还|转[了给]|不[去行许做]|提醒|别忘|说错了|记错|答复|改为|记下来|已经|只[有能]|全书|读到|每[天周月]|第.{0,5}(?:回|份|次|个)|换班|修好|没修|归还|只[能许]|过敏|欠|借|我[不只]|纠正|别再|除非|一定得|千万|以后|限时|后来|决定|说完|给齐|控制')
VALUE=re.compile(r'《[^》\n]{1,30}》|[\d零一二三四五六七八九十百千万两]+[元块钱万千页封次天笔斤米度点时套趟百十年号周月]|下周|周[一二三四五六末日天]|[每这上]个?月|小时|具体|第一|几天|有个约定')
STANDING=re.compile(r'周末|周[一二三四五六日天]|每天|每月|固定|中午|午休|十点|打扰|这段时间|早上|半[个小]时|工作[日期]|白天|晚上|夜里|上班|下班|节假日|假期|休息|睡[觉到]|不找|点前|点后|关机')
COND=re.compile(r'别.{0,12}(?:发|打扰|聊|说|提|叫|催)|只[能聊谈]|不要|不许|除非|如果|要是|才[能去]|约定|我想|我会|必须|保证|只有|记得|答应|不然|不找|不会|条件|不想|规则|我[不想要]|定好|会去|不去|习惯|每|固定')
MINI=re.compile(r'上班|下班|周末|星期|周[一二三四五六日天]|今天|现在|明天|明早|午饭|中午|下午|上午|今晚|晚上|这会|早上|早起|有空|聊|叫我|来找|打扰|发消息|规矩|提醒|睡|有安排|有事|几点|忙吗')
NOISE=re.compile(r'之后|可以|时候|特别|已经|今天|明天|现在|昨天|周末|上次|这个|那个|以后|最近|之前|中午|明早|你说|那个|当时|工作室|还有|回去|下午|晚上|感觉|这两|这几|一点|一下|平时|打算|早上|起来|那天|时候|时间|所以|后来|原来|好像|可能|估计|有没有|的话|想到|我想|你看|就是|怎么|有人|什么|问我|事情|办法|上回|这么|知道|回头|不知|有点|前几|能不能|有个|应该|到底|一遍|其实|一次|这周|那个|小事|几天|突然|问你')
PENDING=re.compile(r'还没|没.{0,3}还|我欠|欠我|忘了|忘记|等我|等他|说好|记得|下周|明天|这周|下次|到时候|带来|答应|没来得及|没完成|改成|约了|约定|我得|我负责|还给|我借|说定|没定|先.{0,6}等|用完|想还|别忘|没做|打算|后天|落下|拖着')
COUNTED={'lend','owe','spend','reading','repair','career','shift','written'}
FAMILY=re.compile(r'借|还|钱|书|册|维修|修|工作|费用|账|文案|阅读|读|调休|补休|替班')
WEEKDAY='一二三四五六日'
def matchday(z,dt):
    wd=dt.weekday()
    name=WEEKDAY[wd]
    return bool((wd>=5 and '周末'in z) or (wd<=4 and '工作日'in z) or re.search(r'(?:周|星期|礼拜)'+('[日天]'if name=='日'else name),z))
def nontrivial(a):
    return {k for k in a if not NOISE.search(k) and len(k)>=2}
def hits(keys_a,keys_b,df,n):
    z=nonoverlap(keys_a&keys_b)
    if not z:return 0
    top=sorted((min(7,math.log((n+3)/(df[t]+1)))for t in z),reverse=True)
    return round(.8*top[0]+.35*sum(top[1:4]),2)

@dataclass(frozen=True)
class Pos:
    t:int
    keys:frozenset
    emphasis:float
    marked:bool
    pending:bool

class Index:
    def __init__(self):
        self.groups=defaultdict(list)
        self.routines=[]
        self.recent=[]
    def add(self,t,raw,k):
        score=min(2.5,.68*len(POINT.findall(raw))) + .48*min(3,len(VALUE.findall(raw)))
        score-=.35*(len(raw)>340)
        pair=bool(STANDING.search(raw)and COND.search(raw))
        pending=bool(PENDING.search(raw))
        z=Pos(t,frozenset(nontrivial(k)),score,pair,pending)
        for name,(_,pattern)in CAT.items():
            if pattern.search(raw):self.groups[name].append(z)
        if pair:self.routines.append(z)
        if pending:self.recent.append(z)

    def propose(self,c,q,now):
        active=[k for k,(rx,_)in CAT.items()if rx.search(q)]
        count=bool(SPAN.search(q)and set(active)&COUNTED and FAMILY.search(q))
        if count:active=[a for a in active if a in COUNTED]
        query=nontrivial(keys(q))
        scores=defaultdict(float);n=max(1,len(c.ok));dt=local(now)
        for name in active:
            numbered=name in COUNTED
            for z in self.groups.get(name,()):
                overlap=hits(query,z.keys,c.df,n)
                if not count and overlap<2.3 and name not in ('communication','routine'):continue
                v=.7*z.emphasis+overlap+1.05*z.pending
                if name in ('communication','routine') and z.marked:v+=1.7
                if count and numbered:
                    v+=1.5
                    if name in ('reading','lend','owe','repair') and c.narrow.get(z.t):v+=1.5
                scores[z.t]=max(scores[z.t],v)
        routine={}
        if MINI.search(q):
            dates=[day for day,*_ in calendar_hits(q,dt.date())]
            if not dates:dates=[dt.date()]
            for z in self.routines:
                txt=c.rows[z.t].text
                wd=any(matchday(txt,w)for w in dates)
                overlap=hits(query,z.keys,c.df,n)
                sch=bool(re.search('每周|每个星期|周末|每[天晚]|固定|别.{0,10}(?:聊|说|找|提|打扰)|不要.{0,9}(?:聊|说|找|提|打扰)|只[谈聊]|规则|午休|除非|例外|不[聊天找]|别给我',txt))
                if not sch:continue
                if not wd and overlap<2.2 and not re.search(r'午休|上班|下班|发消息|打扰|来找|有安排|放空|闲聊|规矩|起个话头',q):continue
                routine[z.t]=2.*wd+overlap+.61*z.emphasis+.6*z.pending+1.*sch
        pend={}
        if re.search(r'准备|顺路|顺手|买|带|有事|别忘|该|挂念|想|合适|什么时候|说|那事|下班|出门|时间|送|周末|下周|明天|还没|忘|最近|找人|答应|这个月|有空|见|碰|遇到',q):
            for z in reversed(self.recent):
                age=(dt-local(c.rows[z.t].sent)).total_seconds()/86400
                if age>40:break
                overlap=hits(query,z.keys,c.df,n)
                if age>4 and overlap<2.1:continue
                v=1.48*math.exp(-age/4)+overlap+.79*z.emphasis
                if z.t in scores:v+=1.2
                if v>=2.3:pend[z.t]=v
        def top(s,n):return sorted(s,key=lambda t:(-s[t],-t))[:n]
        return dict(series=top(scores,60),routine=top(routine,20),pending=top(pend,20),counted=count)
