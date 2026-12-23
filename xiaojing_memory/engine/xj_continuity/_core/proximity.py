"""Find earlier occasions, obligations and constraints suggested by a present intention.

Independent of the passage ranker. A lead is an address in the prefix, never a claim.
All aliases, families and overlaps here are only proposed associations. In particular, an
actor match does not establish that two notices concern the same event or identity.
"""
from __future__ import annotations
import re,math
from collections import Counter,defaultdict
from dataclasses import dataclass
from datetime import timedelta
from .memory_index import keys,local,uniq,archive_ok,nonoverlap
from .assembly import meaningful,info
from .discretion import screen_risk
from .perspective import allowed
from .when import calendar_hits,link_strength
from .interpret import qrule,exchange,agree,RETRO,ASK_WIDE,dates_of
from .retrieval import CAP
# General categories are used only for recall. They never get printed in a reply.
FAMILIES={
'father':r'父亲|我爸|爸爸|老爸|家父|我爹|老爹|爹地|爸妈|老两口|老爷子|父母',
'mother':r'母亲|我妈|妈妈|老妈|我娘|妈咪|爸妈|老两口|父母',
'family':r'爸|妈|父母|我爹|爷爷|奶奶|姥姥|外婆|侄[女子]|亲戚|家里|全家|老家|家人|姑[妈姑]|女儿|儿子|孩子|闺女|老爷子|小两口|两口子|爱人|岳[父母]|婆婆',
'meal':r'吃|饭|食堂|外卖|减肥|宵夜|饮食|食物|早餐|午餐|晚餐|下厨|伙食|零食|餐厅|带[餐饭]|饿|馋|下馆子',
'hydrate':r'茶|咖啡|饮料|饮水|喝|渴|奶昔|口水|杯',
'sleep':r'睡|困得|犯困|困死|好困|真困|失眠|惊醒|打盹|熬夜|早起|吵醒|没精神|精神差|睡眠|起床|赖床|眼皮|晚安|夜里|入梦|通宵|躺下|闹钟|夜间',
'noise':r'噪音|耳塞|吵|隔音|声[音响]|动静|听力|安静|鼾|施工',
'weight':r'斤|[一二三四五六七八九十0-9]两|变重|称重|体重|秤|胖|瘦|营养|身材|肥|沉了|沉甸甸|沉得|超重|长肉|节食|喂食',
'pet':r'宠物|猫|狗|喵|猫粮|兽医|驱虫|铲屎|绝育|疫苗|罐头|遛[狗猫]|掉毛|爪子|铲[掉了]|毛孩|喂食|扒拉|兽医|饲养',
'health':r'手术|复查|挂号|住院|疼|痛|过敏|疹|发红|受伤|骨折|身体|医疗|消毒|滴眼|医生|看病|健康|医院|去世|皮肤|恢复|痒|忌口|感染|体检|不舒服|防护|用药|药店|喉咙',
'strain':r'疲惫|运动|锻炼|健身|跑[步了]|夜跑|马拉松|疼|腿|膝|酸|眼睛|腰|胸口|肩|嗓子|过敏|消炎|疲劳|胳膊|手腕|光线|粉尘|灰|口罩|袖[子口]',
'money':r'现金|余额|薪|工资|花了|账|费用|钱|开销|手头|周转|房贷|生活费|储蓄|退款|报销|清账|转账|垫|数字|一共|预算|存款|收支|工资|[元块]\b|[千百十万]块|一人.{0,3}\d+|付款|财务',
'debt':r'问我借|借|还[我款钱他她给了清书]|转给|欠|还没[还给]|还[了过]|推迟|垫|转账|到账|支付|人情|还债|利息|拖着|还班|结清|赊|归还|还回|请.{0,5}吃|请客|补偿|报酬',
'gift':r'礼物|礼品|惊喜|请客|谢礼|人情|送[他她给了份个你我]|生日|红包|过节|过年|伴手|庆祝|见面礼|纪念|做客|回礼|挑个|挑一|包[个多]|手信|买[点些]|祝福',
'purchase':r'东西|购物|买|下单|商店|折扣|打折|几包|便利店|[商超]市|花钱|到付|不够|特价|套餐|顺手|网购|快递|到货|取件',
'job':r'同事|员工|老板|入职|办公室|上班|工作|工资|薪水|薪酬|考勤|试用|转正|辞职|跳槽|留用|转行|离职|涨薪|招人|招工',
'worktime':r'下班|上班|休假|加班|班次|班表|补休|调休|代班|早班|白班|值班|替班|倒班|请假|轮班|节假日|夜班|顶班|换班|关机|放假|歇着|停工|返工|考勤',
'school':r'学生|考试|上课|教室|试卷|备考|期末|成绩|学校|教[师室]|课程|作业|老师|班级|上学|放学|培训|学车|科目|补习|讲题|试题',
'book':r'《[^》\n]{1,22}》|书|几本|还没看完|翻完|重读|读[到过着完书后]|借阅|资料|封面|看完|啃到|几页|第.{0,4}页|章节|图书馆|作者|读者|出版|小说',
'craft':r'折纸|手工|折[个只了好]|纸[盒板条片张卡]|拼[图装]|积木|玩具|模型|制作|动手|手艺|搭[个了]|涂色|剪[纸刀]|画[幅个了]|画画|硬币',
'repair':r'修好|修理|修了|修过|修[一这那个东西]|修的|修[复补]|修.{0,6}坏|工具|维修|换[好]|零件|坏了|拆|闹毛病|不好使|有毛病|不灵|故障|工匠|手艺|工人|师傅|车床|技工|[电木钳焊]工|螺丝|机油|轴承',
'play':r'玩|周末|打球|球场|踢球|运动|逛|放学|公园|放假|休息日|游玩|出门|旅行|闲着|约[他她个了我]|去哪|有空|一整天|有时间',
'wish':r'想要|喜欢|最爱|一直想|心愿|愿望|感兴趣|羡慕|盼|惦记|偏爱|期待|念叨|舍不得|想和|想去|想跟|爱吃|眼馋|好玩|想听|记挂|兴趣|爱好|开心',
'social':r'看望|关系|发[个条句了]|消息|微信|怎么问|打听|开口|打电话|约[她他我了]|没回|打扰|联系|聊|劝|问问|说点|回话|要不要问|想问|怎么说|怎么回|他问|她问|问我|写信|问候|分享|转述|探望|在躲|疏远|解释|道歉|不说话|没理',
'promise':r'说好|答应|许诺|保证|约好|约了|讲好|承诺|说定|约定|约在|定好|别忘|提醒|叮嘱|记得|规矩|打过勾|一定要|必须|别再|说过要|约个|改期|兑现|要给|到期|得带|记一下|雷打不动',
'open':r'未完|没完|没给|拖着|拖到|拖了|搁了|改天|下次|欠|耽误|还没|没来得及|有空|没定|没顾上|没做到|没回|没还|下回|没完成|先欠|没时间|留到|等着|失约|没兑现|再找|忘记|忘了|没了结|没跟|没敢|没去成|迟迟|悬着|还差',
'change':r'更正|说错|记错|写错|不是.{0,12}是|改[过为成了]|以前.{0,12}现在|后来|重新|以后|换了|变成|不再|放弃|算错|少算|多算|变了|取消|作废|忘[了掉]|其实|之前.{0,9}错',
'result':r'终于|试过|从那以后|多亏|管用|效果|结果|后来|居然|弄完了|解决|搞定|有用|成功|失败|到手|办完|换完|做完|忙完|结清|不行了|还好了|意外|没想到|差点|幸亏|后悔|出事|才发现|教训',
'contact':r'你.{0,8}(?:来找|聊|催|发给我|喊我|找我|叫我|提醒我)|别.{0,8}(?:找我|打扰|叫我|催|发|提)|叫醒|打扰|提醒|喊醒|不要.{0,8}联系|免打扰|主动找|不主动|发消息|主动聊|消息免|安静|不许.{0,6}聊',
'limit':r'除非|只有|可以.{0,10}但|要是|如果|不然|禁止|规定|规矩|不准|不能|别再|不想|每次|不要|不能再|不用|就行|尽量|必须|无论|都别|千万|不许|别|只有|从不|平时|最多|最少|才可以',
'creative':r'设定|故事|小说|写作|编[出个的了]|虚构|主角|情节|角色|原型|日记|回忆录|文章|素材|灵感|剧本|台词|文案|稿子|草稿|续写|结局|点子'}
RX={k:re.compile(v)for k,v in FAMILIES.items()}
# Earlier situations that can constrain this one. Direction matters.
ASSOC={
 'gift':('wish','promise','open','craft','family','debt'),
 'play':('wish','promise','open','craft','school','family'),
 'creative':('repair','result','family'),
 'meal':('debt','money','weight','health','limit','wish','worktime'),
 'weight':('meal','pet','health','change','strain'),
 'pet':('weight','meal','health','purchase','result','open'),
 'health':('strain','meal','result','pet','sleep','worktime'),
 'strain':('health','result','sleep','worktime'),
 'purchase':('open','debt','money','wish','meal','weight','pet'),
 'sleep':('noise','worktime','health','contact','limit'),
 'noise':('sleep','health'),
 'worktime':('promise','open','debt','change','contact'),
 'debt':('money','open','result','promise','book','worktime'),
 'book':('wish','debt','open','promise','result','creative'),
 'social':('open','debt','health','promise','school','wish','job','worktime'),
 'school':('promise','social','open','gift','craft'),
 'family':('gift','open','repair','promise','health'),
 'money':('debt','job','open','result','limit'),
 'job':('worktime','money','result','change'),
 'contact':('limit','worktime','promise','sleep'),
 'repair':('family','open','result'),
 'open':('repair','promise','debt'),
 'promise':('open','change','debt','limit'),
 'limit':('change','promise','contact')}
DETAILS=re.compile(r'《[^》]{1,32}》|[0-9一二三四五六七八九十几两百千]+(?:[元岁次盒封斤层份页年盒个项公里块]|小时|分钟|百|千|万)|\d+[:：.]\d+|[一二三四五六七八九十两\d]+[点日号]|第.{1,4}[次回本]')
MARKED=re.compile(r'别忘|记一下|说好|说定|答应|记住|千万|再也|提[醒过]|叮嘱|当回事|后来才|从来没|保证|一定|欠|原来是|搞错|改口|纠正|碰上|原先|之后就|本来|记错|当时|多亏|先不|决定|最怕|最喜欢|一直想|一直没')
RELATIVES=('father','mother')
PERSON=re.compile(r'(?:小|老|阿)[一-龥]|[一-龥](?:姐|姨|叔|哥|婶|伯|工|总|爷)|([一-龥])\1')
COMMON=re.compile(r'^(?:老[板师爸妈爷家子头是人了实不公婆毛]|小[心事伙时点问的区说学生孩孩子东店东西一片哥礼吃学提个玩部不规本兴惊事房钱东物孩机段会屋姐]|[我你他她哥大姐]姐|[大我小]哥|同事|打工|下工|开工|用工|做工|钳工|员工|加班|工具|职工|加工|阿姨|哥哥|妈妈|爸爸|爷爷|弟弟|奶奶|看看|今天|昨天|明天|其实|小时|以后|问问|最近|感觉|怎么|帮忙|没事|有点|之前|晚上|中午|早上|自己|这样|什么|应该|哪天|事情|开口|几次|一下|一个|到底|好好|真真|慢慢|特别|慢点|见信|下班|可以|难受|时候|来着|那天|这次|早起|起床|休息|起来|一次|一会|一下|有事|每天|晚安|早安|早啊|顺手|要不|下次|看看|天天|一起|刚才|不行|知道|上次|工作|周末|周六|周日|周五|有空|觉得|发现|好像|觉得|不是|没有|有点|最近|今年|还是|冷了|哥哥|想想|家里|想给|现在|说说|想起|聊聊|这周|东西|问我|安排|下午|等等|明晚|那会)$')
NUMBER=re.compile(r'^[零一二三四五六七八九十两百千万\d]+$')
CW=re.compile(r'周[六日天末]|星期[六日天]|礼拜[六日天]|休息日|周[一二三四五]|工作日|周中|上班|下班|睡前|午休|早上|早晨|明早|早起|晚上|中午|下午|夜班|早班|夜里|清晨')
BYDAY=re.compile(r'排[一下期班]|行程|有没有空|有事|有空|安排|有约|放不放|这[一两]天|周[六日天末]|赶不赶|出门|什么日子|该.{0,4}提醒|那天|哪天|周几|[几\d]号|打算|约我|要不要去|要不要回|来不来|空着|冲突|撞[上了]|要去|什么事|计划|日程')
PAST_CONTEXT=re.compile(r'说过|之前|我记得|原来|当年|讲过|上一次|最近|现在还|第一次|那次|提过|到底')
CHAIN=re.compile(r'后来|之前|先是|上次|又|跟着|还欠|没去|一拖|接着|那天|这么|那次|那件|那本|那张|这本|这[个件次]|算了|果然|还没|又没|没还|补[了上]|旧的|得给|不太|现在|才知道|才发现|之前|上回|记错|改[成过了]|上次|不再|欠|没兑现|没做|又说|确认|原先|剩下|才开')
def facets(s):
    return frozenset(k for k,f in RX.items()if f.search(s))
def words(s):
    return frozenset(z for z in meaningful(keys(s)) if not COMMON.fullmatch(z) and not NUMBER.fullmatch(z))
def names(s):
    return frozenset(z[0] for z in PERSON.finditer(s) if not COMMON.fullmatch(z[0])and not NUMBER.fullmatch(z[0]))
def parts(s):
    # A long letter can mention several independent matters. Match within a sentence or a short context.
    if len(s)<=108:return [s]
    segments=[z.strip()for z in re.split(r'(?<=[。！；？!?])|\n+',s)if z.strip()]
    out=[];buf=''
    for z in segments:
        if len(buf)+len(z)>104 or re.match(r'对了|另外|说起来|还有件|差点忘了|顺便|换个话题',z):
            if buf:out.append(buf)
            buf=''
        buf+=z
    if buf:out.append(buf)
    return out or [s]
def habits(s):
    tags=set()
    for m in CW.finditer(s):
        t=m[0]
        if t in ('休息日','周末')or '六'in t or '日'in t and t!='工作日' or '天'in t:tags.add('休息')
        elif re.search('工作日|周[一二三四五]|周中',t):tags.add('平日')
        elif re.search('早|清晨',t):tags.add('早')
        else:tags.add(t)
    return frozenset(tags)
def extract_dates(q,at):
    now=local(at).date()
    if not BYDAY.search(q):return set()
    dates={d for d,w,off,typ in calendar_hits(q,now)}
    for _,d,_ in dates_of(q,at):
        if now<=d:dates.add(d)
    if '周末'in q:
        a=now+timedelta(days=((5-now.weekday())%7))
        if now.weekday()==6 and '下周末'not in q:a=now-timedelta(days=1)
        if '下周末'in q:a=now+timedelta(days=12-now.weekday())
        dates.update((a,a+timedelta(days=1)))
    return dates
@dataclass(frozen=True)
class Trace:
    t:int
    tags:frozenset
    words:frozenset
    actors:frozenset
    times:frozenset
    strength:float
    source:str
def trace(t,body,source='text',carrier=''):
    tags=facets(body)
    value=.78*bool(DETAILS.search(body))+1.18*bool(MARKED.search(body))+.54*bool(CHAIN.search(body))
    value+=.9*('open'in tags)+.58*('change'in tags)+.37*('promise'in tags)+.33*('result'in tags)
    return Trace(t,tags,words(body),names(body)|names(carrier),habits(body),round(value,3),source)

def chron(c,at,due,targets):
    res=defaultdict(float)
    today=local(at).date()
    days=set(targets)
    if due:days.add(today)
    for day in sorted(days):
        for e in c.cal.when.get(day,()):
            if e.turn not in c.ok or c.cal.contradicted(e):continue
            value=max(.45,min(3.4,e.score*.53))
            if e.distance<=1:value*=.82
            if e.conditional:value*=.79
            if '生日'in e.snippet or '约定'in e.snippet or '答应'in e.snippet:value+=.48
            if day==today and e.turn in due:value+=1.
            res[e.turn]=max(res[e.turn],value)
    return res
def connected(t,paths,prior):
    """Are independent retrieval channels supporting this hint?"""
    def gain(lane):
        return 1/(1+lane.index(t)*.065) if t in lane else 0.
    return .61*gain(prior)+.47*gain(paths.get('sem',()))+.52*gain(paths.get('dialog',()))+.58*gain(paths.get('card',()))+.5*gain(paths.get('support',()))
class EpisodeSearch:
    """Incremental source index. Discard on any non-append change within or before the current prefix."""
    def __init__(self):
        self.rows=0;self.end=0;self.count=0;self.tiles=[]
        self.topic=defaultdict(list);self.phrase=defaultdict(list);self.actor=defaultdict(list)
        self.memory=defaultdict(list);self.stem=defaultdict(set);self.dates=defaultdict(set)
        self.slot=defaultdict(set);self.seen={};self.checked={}
        self._archive=None
    def add(self,tr):
        n=self.count;self.count+=1
        self.memory[tr.t].append(n)
        self.tiles.append(tr)
        for f in tr.tags:self.topic[f].append(n)
        for k in tr.words:self.phrase[k].append(n)
        for k in tr.actors:self.actor[k].append(n)
        for k in tr.times:self.slot[k].add(n)
    def advance(self,c):
        if self._archive is not None and self._archive is not c:raise ValueError('foreign archive')
        if self.rows>len(c.rows) or self.end>len(c.cards):raise ValueError('rewind requires rebuild')
        if self.rows and self.seen.get(self.rows) is not c.rows[self.rows]:raise ValueError('invalidated prefix')
        self._archive=c
        for t in range(self.rows+1,len(c.rows)+1):
            self.seen[t]=c.rows[t];self.rows=t
            if t not in c.ok:continue
            z=c.rows[t]
            phrases=parts(z.text)
            carrier=''
            if len(z.text)<62 and t-1 in c.ok and t-1 in c.nearby(t,1):
                carrier=c.rows[t-1].text[-44:]
            for msg in phrases:
                self.add(trace(t,msg,'text',carrier))
            if len(z.text)<77 and z.assistant:
                self.add(trace(t,z.text+' / '+z.assistant[:130],'echo'))
        for j in range(self.end,len(c.cards)):
            card=c.cards[j]
            if not set(card.ids)<=c.ok or card.visible_at>self.rows:raise ValueError('unknown card')
            self.checked[j]=card
            # Directory titles only. No generated interpretation enters the quotations.
            for t in card.ids:
                self.add(trace(t,card.k+' '+card.q,'index'))
                for u in card.ids:
                    if u!=t:self.stem[t].add(u)
            self.end=j+1
        return self
    def confirm(self,c):
        if self._archive is not c or self.rows!=len(c.rows) or self.end!=len(c.cards):raise ValueError('scope')
        # The public store is append-only. Enforce consistency even for mutated test stores.
        if not all(self.seen[t]is y for t,y in c.rows.items())or not all(self.checked[j]is v for j,v in enumerate(c.cards)):
            raise ValueError('non-append archive')
    def gather(self,c,q,at,paths,prior,details,dream=(),limit=48):
        if not allowed(q) or not paths:return {}
        c.validate(at); self.confirm(c)
        ask=trace(0,q)
        echo=trace(0,' '.join(z for z in dream if isinstance(z,str)and len(z)<=72 and archive_ok(z)))
        hint=set(ask.tags)
        tags=(echo.tags-hint)
        relatives=set(RELATIVES)&hint
        extra={f for k in hint for f in ASSOC.get(k,())}-hint
        direct=ask.words;pending=details.get('core',[])[:5];second=details.get('also',[])[:6]
        if not set(prior+pending+second+list(details['used']))<=c.ok:raise ValueError('out-of-range roots')
        roots=uniq(pending+details['used'][:4]+second[:3])
        if len(roots)>10:roots=roots[:10]
        speak=chron(c,at,details.get('due',()),extract_dates(q,at))
        people=set(ask.actors)
        for z in direct:
            if len(z)==2 and z in self.actor and 1<len(self.actor[z])<max(4,self.count*.12):people.add(z)
        # Downweight globally frequent settings and generic people. Long, rare keys get weight.
        def specificity(k):return min(6.9,math.log((self.count+6)/(1+len(self.phrase.get(k,())))))
        direct_terms={k for k in direct if specificity(k)>2.8}
        extension={k for k in echo.words-direct_terms if specificity(k)>3.15}
        def family_weight(f):
            return min(2.4,max(.46,.54*math.log((self.count+12)/(4+len(self.topic.get(f,()))))))
        topic={x:family_weight(x)for x in hint|tags|extra}
        term_cost={z:min(3.85,.58*specificity(z))+.35*(len(z)>2)for z in direct_terms|extension}
        # Neighbors and an event's distinctive terms, not all records with an actor in common.
        jump=defaultdict(float);event=defaultdict(float)
        identity=defaultdict(int)
        related=set()
        for j,t in enumerate(roots):
            z=c.rows[t].text
            base=1/(1+j*.22)
            for s in self.stem.get(t,()):
                jump[s]=max(jump[s],2.15*base)
            for s in c.nearby(t,4):
                raw=c.rows[s].text
                basis=.52+.46*bool(DETAILS.search(raw))+.78*bool(CHAIN.search(raw))
                if len(raw)>8 and len(z)>8:basis+=.22
                if abs(t-s)==1:basis+=.48
                jump[s]=max(jump[s],basis*base)
            for i in self.memory.get(t,()):
                tr=self.tiles[i]
                if tr.source=='echo':continue
                if len(z)>125 and not (tr.tags & hint or tr.actors & people or tr.words&direct_terms):continue
                terms=tr.words-direct-echo.words-people
                for key in terms:
                    n=len(self.phrase[key])
                    if 2<=n<=max(7,.017*self.count)and(len(key)>2 or n<=max(6,.002*self.count)):
                        if re.search(r'后来|之前|还有|然后|又是|时候|天[早晚]|两天|说[过的]|开始|现在|自己|已经|还是|有[个点]|一个|这个|一点|怎么|可能|一下|晚上|不知|差点|不想',key):continue
                        value=base*(1+.34*(len(key)>2)+.26*(tr.source=='index')+.35*(key in tr.actors))
                        event[key]=max(event[key],value)
                for k in tr.actors:
                    if k not in people and len(self.actor[k])<=.06*self.count:identity[k]+=1
        # Prefer independent reoccurrences of the same relation.
        matched=set(sorted(event,key=lambda k:(-event[k]*specificity(k),k))[:58])
        for k in matched:related.update(self.phrase[k])
        pos=set(related)
        for k in direct_terms|extension:pos.update(self.phrase.get(k,()))
        for a in people:pos.update(self.actor.get(a,()))
        for k in hint|tags|extra:pos.update(self.topic.get(k,()))
        for t in set(jump)|set(speak):pos.update(self.memory.get(t,()))
        today=local(at).date();scores=defaultdict(float);by=defaultdict(dict);paths_t=defaultdict(set)
        actor=defaultdict(float);opportunity=defaultdict(float);consequence=defaultdict(float);multi=defaultdict(float);support=defaultdict(float)
        summary=ASK_WIDE.search(q)or details.get('angle')=='series'
        timefocus='contact'in hint or 'limit'in hint or qrule(q)
        wish=bool(hint&{'gift','wish','play','purchase','social','book','family','promise','open','debt'})
        for j in sorted(pos):
            tr=self.tiles[j];t=tr.t
            found=tr.tags&hint
            subject=people&tr.actors
            people0=bool(subject);kin=len(relatives&tr.tags)
            common=tr.words&direct_terms
            indirect=tr.words&extension
            relative=tr.words&matched
            anchored=bool(common or kin or people0)
            if not (anchored or found or relative or jump.get(t) or speak.get(t)or indirect or
                    (tr.tags&(tags|extra)and tr.strength>=1.55)):continue
            a0=sum(sorted((topic[f]for f in found),reverse=True)[:3])
            add0=sum(sorted((topic[f]for f in tr.tags&extra),reverse=True)[:3])
            add1=sum(sorted((topic[f]for f in tr.tags&tags),reverse=True)[:2])
            q0=sum(sorted((term_cost[k]for k in nonoverlap(common)),reverse=True)[:3])
            q1=sum(sorted((term_cost[k]for k in nonoverlap(indirect)),reverse=True)[:2])
            k0=sum(sorted((event[k]*max(1.2,specificity(k)*.38)for k in nonoverlap(relative)),reverse=True)[:3])
            slots=len(ask.times&tr.times)
            actor0=2.75*people0+.8*max(0,len(subject)-1)+1.66*kin
            rel=a0*1.34+.75*add0+.48*add1+.84*q0+.56*q1+actor0
            if not rel and not k0 and not jump.get(t) and not speak.get(t):continue
            tie=1.06*k0+1.35*jump.get(t,0)
            value=tr.strength
            if tr.source=='index':value*=.83
            if tr.source=='echo':value*=.60
            alive=.41*(today==local(c.rows[t].sent).date())
            if tr.source=='echo':rel*=.86;tie*=.82
            # A named person with an open commitment is important even if the question is about something new.
            pending_key=bool(tr.tags&{'open','promise','debt','wish','change'})
            if people0 and pending_key and wish:rel+=1.25
            if timefocus and 'contact'in tr.tags and 'limit'in tr.tags:rel+=1.15+slots
            if timefocus and 'limit'in tr.tags and slots:rel+=.9
            priority=rel+.88*value+.66*tie+.58*slots+alive+(1.95 if speak.get(t)else 0)
            w=.82 if tr.source=='index' else .90 if tr.source=='echo'else 1.
            by[t][tr.source]=max(by[t].get(tr.source,0.),priority)
            if people0 or kin:
                actor[t]=max(actor[t],.50*rel+1.24*value+1.6*pending_key+.6*tie+.6*slots+.49*add0+(.55 if tr.source=='text' else 0))
            strength=(.65*rel+.6*add0+value+.38*tie+.41*slots)
            if found or common or people0 or kin:
                consequence[t]=max(consequence[t],w*(strength+1.68*('result'in tr.tags)+1.1*('change'in tr.tags)+.7*('health'in tr.tags)))
            if (pending_key or 'contact'in tr.tags)and(found or common or slots or people0 or kin):
                opportunity[t]=max(opportunity[t],w*(.38*rel+1.25*value+1.13*slots+1.8*('open'in tr.tags)+.98*('limit'in tr.tags)+.8*('promise'in tr.tags)+actor0*.4))
            if tie>0:
                support[t]=max(support[t],w*(tie+.42*rel+1.02*value+.35*a0))
            if summary and found and anchored:multi[t]=max(multi[t],w*(rel+.85*q1+1.2*value+.6*tie))
            if value>1.6:paths_t[t].add('marked')
            if common:paths_t[t].add('overlap')
            if relative:paths_t[t].add('sibling')
            if people0 or kin:paths_t[t].add('actor')
        for t,channels in by.items():
            rr=sorted(channels.values(),reverse=True)
            close=connected(t,paths,prior)
            scores[t]=rr[0]+.15*sum(rr[1:])+.27*min(1.8,info(c,t))+.48*close
            if t in speak:scores[t]+=speak[t]
        assert set(scores)<=c.ok
        def top(l,n):return sorted(l,key=lambda t:(-round(l[t],5),-t))[:n]
        lanes={k:top(v,limit) for k,v in [('context',scores),('actor',actor),('consequence',consequence),('unfinished',opportunity),('related',support),('multiple',multi),('day',speak)]if v}
        order=uniq(t for i in range(limit)for k in ('day','context','multiple','related','actor','unfinished','consequence') if i<len(lanes.get(k,())) for t in (lanes[k][i],))
        return dict(picks=order[:limit],routes=lanes,signals={str(t):sorted(paths_t[t])for t in order[:limit]})
