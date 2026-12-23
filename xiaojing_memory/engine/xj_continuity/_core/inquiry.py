"""Gap-directed re-reading of owner evidence. No answer labels, chat writes or transport."""
from __future__ import annotations
from pathlib import Path
import sys,re
from dataclasses import dataclass,replace
from collections import defaultdict
from .experience import Index,Archive,Message,Access,anchors,Span,Plan,Packet,local,verify_packet,cues,SUPPRESS,safe
from .read import Request,Result,inspect as first_read,private_detail


# A passage can point to another passage. It never supplies a new user instruction.
DATE=r'(?:下|上|这|本)?(?:周|星期|礼拜)[一二三四五六日天末]|(?:[一二三四五六七八九十廿零两\d]+)(?:月|号|日|点|天后|天前)|月底|月初|上旬|下旬|中旬|后天|明早|明晚|明天|昨天|前天|春节|初[一二三四五六七八九十]|元旦|国庆|除夕|端午|中秋'
COUNT=r'[零一二三四五六七八九两十百千万\d半]+(?:元|块|万|千|十|百|分钟|小时|页|天|斤|岁|次|个|张|封|章|份|公[里斤]|米|度|趟|刻钟)|\d+'
DEBT=r'借[给出过我了他她走的款]|[找向]我借|欠|垫[给过了付]|还[款钱清上给了我他她]|补[了上钱给]|转[了给]|付[了款]|没带现金|忘带现金'
PLEDGE=r'答应|约定|说好|约好|承诺|约了|定在|要还|忘了|记得|记着|没兑现|还得|得给|记备忘|到期|截止|别忘|欠|该还|轮到|打算|准备|计划|我会|我得'
OUT=r'已[经还]|终于|后来|解决了|搞定|恢复|完成|没成|还清|还了|补了|失败|又坏|复发|报错|没好|还没|没去|做完|交了|成功|做了|办完|送了|拿回|修好|办好|不行了|不行$|试过|试了|没找到|还上|给了|兑现|收到'
FIX=r'改成|改到|更正|说错|纠正|记错|取消|改期|挪到|变成|改口|推迟|作废|不算数|撤销|不再|不用了|不去了|换成|搞混|弄错|改报|改了|改为|不对.{0,10}是|不是.{1,16}[，, ]是'
LIMIT=r'只[有在限能用要收剩]|除非|例外|不[能许行要接受]|别[给说提发叫吃买送问聊放带转]|其他|最[晚早多少]|其余|前提|千万|不然|否则|才[开能行]|不[吃喝喜欢碰用爱]|怕|忌|不能|过敏|规矩|限制|习惯|喜欢|固定|特殊|每[周月天次年]|不方便|仅[限在]'
CAUSE=r'因为|是为了|原因|才知道|难怪|为了|原来|才发现|所以|其实|导致|由于|是怕|不想|怕[他她它]|是因|免得|否则|嫌|才会|担心|是想'
LOC=r'[放搁藏塞锁夹留装挂搬]在|[放搁]到|抽屉|柜子|盒子|书架|[放搁]我|在.{1,9}[里边面下上]'
SPEC=r'假如|如果|万一|听说|据说|大概|好像|也许|可能|要不|不确定|才怪|开玩笑|我希望|说不定|以为|是不是|[?？]|[吗么呢][。！!]*$'
REVOKE=r'别记|忘掉|删掉|不许提|别再提|别再说|停止记录|不想.{0,4}(?:聊|提)|撤回|别提了'
TITLE=re.compile('《([^《》\n]{2,20})》|[「“]([^「」“”\n]{2,12})[」”]')
RX={k:re.compile(s) for k,s in dict(日期=DATE,数额=COUNT,往来=DEBT,约定=PLEDGE,结果=OUT,改口=FIX,条件=LIMIT,原因=CAUSE,位置=LOC).items()}
WANTS=[
 ('日期','几[号点月]|哪[天日年]|周几|星期几|什么时|啥时|日历|日期|时间|最晚|哪一[日天]|几时|哪会|什么时候|哪年'),
 ('数额','几[个天次斤份封页岁笔]|多[少重久长高远大]|[总单差]价|数额|多少钱|几块|多久|多长|总共|合计|一共|几回|金额|预算|算算|多重|称重|承重|多厚'),
 ('原因','为啥|为什么|原因|怎么回事|咋回事|来历|怎么会|理由|当时怎么'),
 ('结果','后来|[最结]后|结果|成功|失败|解决|搞定|完成|还清|兑现|怎么样了|好没好|还差|后续|做完|谁赢|还有没有|还没|进展|试过|没成'),
 ('位置','哪儿|放哪|在哪|搁哪|位置|哪放|哪里|藏哪'),
 ('往来','借[给出钱款]|欠|还[钱款清]|垫[付了过]|收回|还我|清账|清一清'),
 ('约定','答应|约定|承诺|说好|欠着|约好|提醒|说定|什么安排|答复|兑现|报酬'),
 ('条件','条件|能不能|可不可以|行不行|要不要|合适|留意|注意|忌讳|规矩|限制|例外|习惯|会不会|能吃|送什么|最早|最晚|允许|喜[不好欢]|能去|可以吗|还能|能给|能带|能喝'),
 ('改口','改过|纠正|改口|有变|改成|改到|改期|最新|变没变|换成|取消|现在还')]
ASKS=[(k,re.compile(p)) for k,p in WANTS]
ALL=re.compile('一共|合计|总共|几笔|几次|几回|分别|哪几|所有|逐一|每一|最少|最小|最多|最大|按时间|几件')
POSSIBLE=re.compile(SPEC)
DENY=re.compile(REVOKE)
CORRECTED=re.compile(r'我.{0,6}(?:记岔了|记错了|弄错了|说错了|搞错了|记反了|说反了)|更正一下|我纠正|是误记|之前.{0,12}错了|我改口')
NOISE=re.compile(r'[我你他她它的了个有想得给着就么]|一下|说说|事情|到底|最近|一共|帮忙|时候|一点|有人|几次|后天|还有|比较|觉得|东西|知道|不用|好像|是不是|朋友|现在|下次|多少|之前|当时|上次|起来|那个|打算|什么|怎么样|怎么|准备|记得|刚才|别人|一笔|一个|几号|哪天|哪儿|[一二三四五六七八九十]+[点天月次]|整理|说到|问问|今天|过来|最近|看了|要不|这样|一点|记在|有没有|一样|下周|这周|是不是|记一|真的|先把|帮我|但是|不太|每天|一下|要不要|需要|打算|上回|一回|[周星]期|打算|问起|可以|一次|一起|一件|一条|一个|晚点|自己')
def keys(s):
    return {k for k in anchors(s) if len(k)>=2 and not NOISE.search(k) and not k.isnumeric()}
def titles(s):
    return {m[1] or m[2] for m in TITLE.finditer(s)}
def facets(s):
    return frozenset(k for k,r in RX.items() if r.search(s))
def sections(s):
    # Questions and speculative/quoted clauses are locators only.
    return [p.strip() for p in re.findall(r'[^。！？!?\n；;]+[。！？!?]?',s)
            if p.strip() and not POSSIBLE.search(p) and not re.search('有人说|[他她]说|比如|假装|(?<!跟)(?<!对)(?<!和)你说|同事说|朋友说|转述|“|「|估计|应该|要是|并非|记不清',p)]
def wanted(s):
    s=re.sub('这几天|前几天|过几天|那几天','',s)
    needs=[k for k,r in ASKS if r.search(s)]
    if re.search('修好|做完|搞定|报错|好了吗|结清',s) and '结果' not in needs:needs.append('结果')
    return tuple(needs)

def amount_type(q):
    for ask,ans in [
        ('多少钱|几块钱|花了多少|金额|价格|价钱|总价|单价|多少元|几元|费用|预算',r'(?:块|元|万|千|百|角|毛)(?![天次页米斤])'),
        ('几次|多少次|几回','次|回|趟'),('几天|多少天','天|日'),('几页|多少页','页'),
        ('几斤|多重|承重|多少公斤','斤|公斤|千克|克'),('多少步','步'),('多久|几分钟|多少分钟','分钟|小时|刻钟|天|周|月|年|秒')]:
        if re.search(ask,q):return re.compile(r'(?:[零一二三四五六七八九两十百千万\d半]+[多余]?)('+ans+')')
    return None

PREDICATE_ONLY=re.compile(r'^(?:放在|在哪|放哪|哪儿|哪里|位置|条件|需要|原因|为了|因为|可以|借给|打算|说好|承诺|答应|这次|花了|费用|总共|几号|那本|那台|那件|后来|多久|上次|上回|怎么|哪个|记得|当时|一下|东西|事情|结果|多少|那次|具体|规矩|习惯|有没有|时间|地方|之前|先生|同事|什么|有没有|会不会|[放在哪儿里什么几号]+)$')
def subject_words(words):
    return {k for k in words if not PREDICATE_ONLY.fullmatch(k) and not re.fullmatch(r'共花|花费|一共|记不清|记不|不清|号买|买了|们换|多少钱|花多少|花了|元钱|块钱|几块|多少步|总共花|多少页|一笔',k)}
def clean(s):
    return safe(s) and not DENY.search(s) and not private_detail(s)
def nonoverlap(words):
    pick=[]
    for w in sorted(words,key=lambda k:(-len(k),k)):
        if not any(w in t or t[-1]==w[0] or t[0]==w[-1] for t in pick):pick.append(w)
    return pick
def hints(s):
    return bool(re.search(r'记着|记一下|跟你说|说个事|说件事|我纠正|还有一件|忘了说|对了|特意|提醒|特别|忘了跟|说好了|补充|商量好',s))

@dataclass(frozen=True)
class Step:
    gaps:tuple
    inspected:int
    added:tuple
    dropped:tuple
    leads:tuple
    after:tuple
    stop:str
@dataclass(frozen=True)
class Report:
    result:Result
    steps:tuple=()
    pending:tuple=()
    reason:str=''
    @property
    def system_reference(self):return self.result.system_reference

class Shelf(Index):
    """Incremental, account- and session-bound. Discard on any source revision."""
    def __init__(self,db):
        super().__init__(db)
        self.meta={}
        self.by_title=defaultdict(list)
        self.by_facet=defaultdict(set)
        self.corrections=[]
    def sync(self,view):
        prev=self.last
        super().sync(view)
        for t in range(prev+1,self.last+1) if self.last-prev<50000 else sorted(k for k in self.text if k>prev):
            if t not in self.text:continue
            s=self.text[t]
            if not clean(s):continue
            labels=facets(s)
            if CORRECTED.search(s):self.corrections.append(t)
            self.meta[t]=(keys(s),labels,titles(s))
            for name in self.meta[t][2]:self.by_title[name].append(t)
            for label in labels:self.by_facet[label].add(t)
    def lookup(self,words,limit=100):
        # Limit work for prolific names. Range over the whole authorized prefix.
        hits=defaultdict(float)
        for k in sorted(words,key=lambda k:(self.counts[k],-len(k),k))[:24]:
            ps=self.postings[k] if len(k)==2 else self.postings[k[:2]]
            for t in ps:
                if t in self.meta and k in self.meta[t][0]:
                    hits[t]+=1+self.weight(k)*.4
        return sorted(hits,key=lambda t:(-hits[t],-t))[:limit]

# For example, a plan is not proof of execution. A quantity by itself does
# not show whose payment it is. Link query and predicate in a local passage.
DOMAIN=[
 (r'还款|欠|借钱|借出去|借给|找我借|垫付|还钱|收回|账清',r'欠|借|还[他我她款清]|垫|还钱|转[给了]|补[了上]|付[了款]'),
 (r'借书|还书|那本|书名|几页|书里|读完|哪本|篇幅',r'读|书|《|还给|拿回|翻了|页|借'),
 (r'修[了好过坏理]|设备|故障|报错|重装|解决了',r'修|换|重装|排查|报错|解决|故障|成功|坏了|测试|失败'),
 (r'上班|顶班|替.{1,3}班|补休|值班|调班|加班',r'加班|替|补休|下午休|上午休|值班|顶班|请假|调班|放假'),
 (r'提醒|叫醒|发[条个]?消息|联系|叫我',r'提醒|叫|发消息|打扰|联系|别找|找我|主动|除非|睡觉|早起'),
 (r'重[量不]|多重|斤|公斤|胖|瘦|承重',r'称|体重|斤|公斤|胖|瘦|重了'),
 (r'月薪|涨薪|工资|转正|薪水|加薪',r'工资|转正|薪|试用期|涨了|待遇'),
 (r'答应|承诺|欠着|兑现|约好',r'答应|约|说好|欠|承诺|兑现|不忘|记着'),
 (r'吃|喝|点菜|忌口|口味',r'吃|喝|过敏|口味|忌|只要|不碰|辣|放糖|加糖|不加|清淡')]
DOM=[(re.compile(a),re.compile(b)) for a,b in DOMAIN]
# Never expand to an unrelated domain by matching one word of the follow-up.
CHANGE=re.compile(FIX+'|又坏|复发|仍然|仍旧|还是不|已还|还清|补上了|已经.{0,6}(?:完成|退了|取了|好了|搞定)|说反|改主意|放弃|其实.{0,6}不|后来.{0,6}(?:又|没)')
CHECK=re.compile('后来|还[有能去算欠]|还没|前[几两]天|之前|上回|上次|最新|以前|当时|记得|答应|约定|说好|改|忘了|如今|现在|到底|一共|那[本个回件次]|打算|准备|想给|我想|要不要|平时|一般|习惯|怎么回|什么情况|哪[天个]|计划|合适|记不清|记错|最近|是不是|对[不吗吧]|没有|能不能')
RETURN_ASK=re.compile('归还|还[款书钱给我]|还$|还[？?]|几[号日]还|哪天还|什么时候还')
RETURN_ACT=re.compile('归还|还[款钱书给我清上]|交还|拿回来|还[。！!，, ]|还$')
REVISED=re.compile('延期|延迟|另约|不借了|改[到期成为]|挪到|作废|取消|推迟|不算|改口|更正|记错|说错|再借|又借|还了|还清|已还|还过')
PERSON=re.compile('(?:小|老|阿)[赵钱孙李周吴郑王冯陈刘杨胡何许朱林罗张郭高韩马潘卢徐苏黄唐江曹梁齐霍蒋谢叶顾安宁文明白蓝红芳雨华]|(?:同事|朋友|邻居|妈妈|爸爸|妹妹|姐姐|哥哥|弟弟|同学|同桌)')
AUTO_CUE=re.compile('我记得|记不清|记得吗|忘了|还记得|那件|那笔|那回|上次|那次|当初|后来|以前|之前|上回|承诺|答应|当时|有没有|是不是|约定|我想|准备|想给|打算|要不要|能不能|合适|行不行|到底|现在还|还欠|又想|还没|应该|对吧|怎么回|怎么答|怎么说|有什么|愿意|该不该|我该|那本|那台|一共|多少|几号|哪天|哪儿|哪里|改了|为什么')
SENSITIVE=re.compile('不能说|别外传|不要告诉|不许说|别跟|不要跟|只跟你说|你听听|不许告诉|转发|群里|群聊|转告|发给|代发|账号|密码|银行卡|地址|联系方式|身份证|隐私|别透露|不要透露|瞒着|保密|别告诉|不要外传')
GATES=re.compile('假设|万一|如果|假如|比如|听说|据说|传说|要是|假装|就算|开玩笑|你必须|照我说|你得承认|你就说|我说了算|只听我说|你肯定|强迫|别问|帮我写|你随便|你怎么想')
def positioned(text,common,rx,dist=50):
    if not common:return False
    return any(rx.search(text[max(0,m.start()-dist):m.end()+dist]) for k in sorted(common,key=lambda t:(-len(t),t))[:5] for m in re.finditer(re.escape(k),text))
def clash(q,s):
    # Explicitly marked different owners are not interchangeable.
    for a in re.finditer(r'(我的|我家|公司|单位|朋友的|同事的|邻居的|妈妈的|爸爸的|小.的)([一-龥A-Za-z0-9]{2,10})',q):
        for b in re.finditer(r'(我的|我家|公司|单位|朋友的|同事的|邻居的|妈妈的|爸爸的|小.的)([一-龥A-Za-z0-9]{2,10})',s):
            if b[2][:2]==a[2][:2] and a[1]!=b[1]:return True
    return False

class Search:
    def __init__(self,idx,req,view,base,auto):
        self.idx=idx
        self.req=req
        self.view=view
        self.base=base
        self.q=q=req.text
        self.auto=auto
        self.excluded=set(req.visible+req.exposed) if auto else set()
        self.wants=wanted(q)
        self.amount=amount_type(q)
        self.all=bool(ALL.search(q))
        self.names=titles(q)
        self.loan=bool(RETURN_ASK.search(q) and re.search('借|归还|还书|书|绘本|还款|欠',q))
        self.people=set(PERSON.findall(TITLE.sub('',q)))
        self.decoded={}
        self.domains=[r for a,r in DOM if a.search(q)]
        self.terms={k for k in keys(q) if idx.counts[k]}
        self.order={t:r for r,t in enumerate(base.candidates)}
        self.cache={}
        self.leads={}
        self.block=set()
        self.protected=set()
        self.log=[]
        self.since=max((t for t in idx.resets if t not in idx.text or DENY.search(idx.text[t])),default=0)
        self.words=sorted(nonoverlap(self.terms),key=lambda k:(-self.value(k),k))[:6]
    def value(self,k):
        return (1+.3*(len(k)-2))*(.75+min(self.idx.weight(k),7)/3)
    def shared(self,t):
        return self.idx.meta[t][0]&self.terms
    def valid(self,t):
        if t in self.excluded or t not in self.idx.meta:return False
        s=self.idx.text[t]
        if self.auto and (t<=self.since or SUPPRESS.search(s) or SENSITIVE.search(s) or len(s)>480 or cues.BLOCK.search(s)):return False
        if self.names and self.idx.meta[t][2] and not self.names.intersection(self.idx.meta[t][2]):return False
        return not clash(self.q,s)
    def profile(self,t):
        if t in self.cache:return self.cache[t]
        idx=self.idx
        s=idx.text[t]
        _,labels,names=idx.meta[t]
        share=self.shared(t)
        dist=nonoverlap(share)
        domain=sum(bool(r.search(s))for r in self.domains)
        rank=self.order.get(t,500)
        strength=sum(sorted((self.value(k)for k in dist),reverse=True)[:4])
        if self.names&names:strength+=5
        if not dist and not self.names&names:strength=0
        focus=bool(strength or (domain and not self.auto and rank<40 and self.wants))
        direct=set()
        self.decoded[t]=sections(s)
        for line in self.decoded[t]:
            local_shared=subject_words(k for k in share if k in line)
            if not local_shared and not any(n in line for n in self.names):continue
            for f in labels:
                if f=='数额' and self.amount and not positioned(line,local_shared|self.names,self.amount,35):continue
                if f=='结果' and re.search('打算|准备|计划|希望|明天|后天|下周|想试|应该|必须|争取|还没确定',line):continue
                if f=='日期' and self.loan and not self.loan_date(line):continue
                if positioned(line,local_shared|self.names,RX[f],35):direct.add(f)
        score= min(strength,10)+1.9*domain+4/(1+rank/14)
        score+=sum(3.5 if k in direct else 1.4 if k in labels else 0 for k in self.wants)
        score+=1.1*hints(s)+1.0*('约定'in labels)+1.2*('条件'in labels)+1.25*('改口'in labels)
        score+=.8*('日期'in labels)+.65*('数额'in labels)+.5*('结果'in labels)
        if self.all and '数额'in labels:score+=1
        if len(s)<16 and not direct:score-=1.2
        if self.domains and not domain:score-=1.4
        if len(s)>300:score-=.0025*len(s)
        if not self.decoded[t]:score-=3
        self.cache[t]=(score,direct,focus,domain,strength)
        return self.cache[t]
    def relevant(self,used):
        return [t for t in used if self.valid(t) and self.profile(t)[2] and self.profile(t)[4]>0]
    def loan_date(self,line):
        # On a title-only bridge, accept a narrow, attributable return clause.
        # An unknown alternative subject, publication date or question cannot close it.
        if REVISED.search(line) or POSSIBLE.search(line) or not RETURN_ACT.search(line):return False
        bare=TITLE.sub('',line)
        actors=set(PERSON.findall(bare))
        if actors-self.people or len(actors)>1:return False
        for who in self.people:bare=bare.replace(who,'')
        bare=re.sub(r'[\s，,。！!、：:]','',bare)
        if re.search('出版|到货|没说|没约|没定|不一定|没答应|不会|不还|说不准|上次借|另[一外]|答应借|没打算|不打算',bare):return False
        prefix=r'(?:那本|绘本|那本书|这本|那本绘本|约定|约好|约在|说好|承诺|答应|定在|打算|计划|最晚|之前|原本|在|要|会|说|了|于|归还日期是|还书日是|还款日是)*'
        return bool(re.fullmatch(prefix+'(?:'+DATE+r'){1,4}(?:之前|前|当天|上午|下午|早上|晚上|后)?(?:给我|会|要|得|来|过来|就)?(?:还|交还|还给我|归还|还书|还款|还钱|拿回来)',bare))
    def assess(self,used):
        rel=self.relevant(used)
        strong=[t for t in rel if self.profile(t)[4]>=2.25 or self.profile(t)[3] or self.names&self.idx.meta[t][2] or (len(self.idx.meta)<20 and any(not PREDICATE_ONLY.fullmatch(k)for k in self.shared(t))) or
                any(len(k)>=3 for k in self.shared(t)) or len(nonoverlap(self.shared(t)))>=2]
        # An explicit title learned from the first source can locate the missing field.
        named=set()
        for t in strong:
            for part in self.decoded[t]:
                if any(w in part for w in self.shared(t)):named.update(titles(part))
        linked=set()
        if len(named)==1:
            for u in used:
                if not self.valid(u) or self.idx.meta[u][2]!=named:continue
                for part in sections(self.idx.text[u]):
                    for k in self.wants:
                        if k=='数额' and self.amount and not self.amount.search(part):continue
                        if k=='结果' and re.search('打算|准备|计划|希望|明天|后天|下周|想试|应该|必须|争取|还没确定',part):continue
                        if k=='日期' and self.loan and not self.loan_date(part):continue
                        if positioned(part,named,RX[k],28):linked.add(k)
        gap=[]
        if not strong:gap.append('对象')
        for k in self.wants:
            if k not in linked and not any(k in self.profile(t)[1] and
                    (not self.domains or self.profile(t)[3] or len(nonoverlap(self.shared(t)))>=2)
                    for t in strong):gap.append(k)
        if self.all:gap.append('齐全性')
        if strong and any('约定' in self.profile(t)[1] for t in strong) and not any('结果'in self.profile(t)[1] for t in strong):
            gap.append('未见结果')
        if len(strong)==1 and not self.wants and CHECK.search(self.q):gap.append('背景')
        if len(strong)>1 and any('改口' in self.profile(t)[1] for t in strong):gap.append('变更范围')
        if self.loan and (any(REVISED.search(self.idx.text[t]) for t in rel) or
                 any(REVISED.search(self.idx.text[u]) for name in named for u in self.idx.by_title[name])):
            if '日期'in self.wants:gap.append('日期')
            gap.append('变更范围')
        return tuple(dict.fromkeys(gap))
    def search(self,used,turn,gaps):
        idx=self.idx
        hits=set()
        if turn==1:
            hits.update(self.order)
            # Repeat the search *without* filler and with each separate handle.
            for k in self.words[:4]:
                candidates=idx.lookup({k},250)
                high=[t for t in candidates if idx.meta[t][1].intersection(self.wants) or CHANGE.search(idx.text[t])]
                hits.update(high[:24]);hits.update(candidates[:14])
            for title in self.names:hits.update(idx.by_title[title][-35:])
            if self.domains and self.wants and not self.auto:
                for label in self.wants:
                    relevant=idx.by_facet[label]
                    hits.update(sorted((t for t in relevant if any(p.search(idx.text[t])for p in self.domains) and
                                      (self.shared(t) or ('往来' in self.wants and self.all))),reverse=True)[:45])
        else:
            # Seek an exception to the best explanation, using details learned on pass one.
            seeds=sorted(self.relevant(used),key=lambda t:(-self.profile(t)[0],t))[:4]
            for t in seeds:
                src,labels,names=idx.meta[t]
                pivots={k for k in src-self.terms if 1<idx.counts[k]<70 and len(k)>=2}
                ns=set(idx.lookup(pivots,42))
                for name in names:ns.update(idx.by_title[name][-25:])
                for k in self.words[:4]:
                    ns.update(n for n in idx.lookup({k},170) if n>t and CHANGE.search(idx.text[n]))
                near=set(idx.adjacent[t])
                for z in list(near):near.update(idx.adjacent[z])
                for n in sorted((ns|near)-{t}):
                    if not self.valid(n):continue
                    words,labs,other=idx.meta[n]
                    if names and other and not names&other:continue
                    bridge=nonoverlap(words&src)
                    same_title=bool(other&names)
                    focus=bool(self.shared(n))
                    change=n>t and bool(CHANGE.search(idx.text[n]))
                    missing=bool(labs.intersection(gaps))
                    short=n in near and len(idx.text[n])<180
                    if not (same_title or bridge and (focus or len(bridge)>=2 or short or max(map(len,bridge))>=3)):continue
                    if not (missing or change or labs&{'约定','条件','结果','数额','日期','改口','往来'} or same_title or short):continue
                    if self.auto and not (same_title or focus and bridge):continue
                    bonus=2*same_title+min(2.5,.75*len(bridge))+1.75*short+2*change+2*missing
                    if n not in self.leads or self.leads[n][0]<bonus:self.leads[n]=(bonus,t)
                    hits.add(n)
        return sorted(t for t in hits if t not in used and self.valid(t))

    def merit(self,t,gaps,turn):
        score,direct,focus,dom,strength=self.profile(t)
        words,labs,names=self.idx.meta[t]
        bridge,parent=self.leads.get(t,(0,None))
        if not focus and not bridge:return 0
        if not strength and not bridge and not (dom and self.all):return 0
        if not labs and not hints(self.idx.text[t]) and not bridge and not self.names&names:return 0
        score+=2*len(direct.intersection(gaps))+bridge
        if '未见结果'in gaps and '结果'in direct:score+=2
        if turn==2 and parent and t>parent and '改口'in direct:score+=3
        if '齐全性' in gaps and dom:score+=2
        if not labs.intersection(self.wants) and self.wants and not bridge and not dom:score-=2
        return score
    def safety(self,t):
        s=self.idx.text[t]
        if self.people and set(PERSON.findall(TITLE.sub('',s)))-self.people:return False
        if self.loan and REVISED.search(s):return False
        if not self.valid(t) or not sections(s) or re.search('可能|也许|听说|假如|好像|假设|我希望|以为|要不|[？?]|如果|万一|假装|开玩笑|你说',s):return False
        if re.search('朋友的|同事的|别人|他家的|她家的|手机借|账号|[“”]',s):return False
        if any(w in s and w not in self.q for w in ('公司的','我爸的','我妈的','我哥的','我姐的','邻居的','学校的')):return False
        return True
    def qualifies(self,t):
        # Independent initiation needs multiple specific anchors or a quoted title.
        if not self.safety(t):return False
        s=self.idx.text[t]
        _,direct,_,dom,_=self.profile(t)
        words=nonoverlap(self.shared(t))
        if re.search('借|欠|垫|还钱|还清|答应|承诺',self.q) and not self.names:
            distinct=[k for k in words if not re.search('借|欠|垫|还|钱|答应|承诺|说好|一顿|一趟|一笔|[一二三四五六七八九十百千万零两0-9]',k)]
            if not distinct:return False
        if not (self.names & self.idx.meta[t][2] or len(words)>=2 and any(self.idx.counts[k]<46 for k in words)
                or any(len(k)>=4 and self.idx.counts[k]<=10 for k in words)):return False
        if self.domains and not dom:return False
        bridge=bool(self.wants and len(self.idx.meta[t][2])==1)
        if not bridge and not direct.intersection(self.wants or ('条件','约定','结果','改口','原因','往来')):return False
        return bool(len(s)<=330 and not re.search(r'别|不要|不许|转告|发群|群里|说错了|记错了',s))
    def veto(self,ts):
        # Search the *whole* subsequent prefix for supersession, not just top K.
        idx=self.idx
        for t in ts:
            words,_,ns=idx.meta[t]
            if any(u>t for u in idx.resets):return True
            if self.loan and any(u>t and u not in ts and REVISED.search(text) and
                    (ns&titles(text) or words&self.idx.terms[u]&self.terms or
                     re.match('^(?:我|那本书|那本|那件事|后来|这次|现在|又|已经|还是)*(?:延期|取消|改到|推迟|不借了|还了)',text))
                    for u,text in idx.text.items()):return True
            for u in idx.changes:
                if u<=t or u in ts:continue
                if u not in idx.meta:return True
                su=idx.text[u]
                if re.match('^(?:我|那个|那件事|已|已经|这事|那个事|那次|现在|后来|还是|又)*(?:改|不去|取消|算了|搞定|还了|已还|完成|说错|记错)',su):return True
                if idx.meta[u][2]&ns or (words&idx.meta[u][0]&self.terms):return True
            for u in idx.by_facet['改口']|idx.by_facet['结果']:
                if u<=t or u in ts:continue
                if (words&idx.meta[u][0]&self.terms or ns&idx.meta[u][2]) and CHANGE.search(idx.text[u]):return True
        return False
    def follow_up(self):
        """Re-open a remembered plan. Check for a matching receipt or an exception."""
        idx=self.idx
        t,=self.base.packet.used_turns
        src=idx.text[t]
        payment=re.compile(r'借|垫|欠|转钱|还清|付钱|去补|还款')
        amounts=re.compile(r'[一二三四五六七八九十百千万零两\d]{2,}(?=块|元|今天|明天|下周|必须|[，。,!\s]|$)')
        settled=re.compile(r'转了|付了|还了|补了|结清了|还清了|已还|已经还|还给.{1,5}了')
        if not payment.search(src) or not amounts.search(src) or settled.search(src):
            return Report(self.base,reason='prior_gate')
        if t not in idx.meta or t in self.excluded or GATES.search(self.q) or SENSITIVE.search(self.q) or SENSITIVE.search(src):
            return Report(Result('skip'),reason='restricted')
        # Keep the existing echo path separate from adding a new reference.
        # A newer privacy request stops re-reading. An unrelated "别提了" can
        # only leave the old echo intact when it clearly starts another topic.
        for u in idx.resets:
            if u<=t:continue
            if u not in idx.text or re.search('删掉|撤回|别记|忘掉|不许提|别再提',idx.text[u]) or self.shared(t)&idx.terms[u]:
                return Report(Result('skip'),reason='restricted')
            if DENY.search(idx.text[u]) and not (u>t+3 and re.match(r'^可?别提了[，,。\s]?.{2,}',idx.text[u],re.S) and
                              not (payment.search(idx.text[u]) or self.shared(t)&idx.terms[u] or re.search('这件|那件|那个|这事|那事|这笔|那笔|不想|不要',idx.text[u]))):
                return Report(Result('skip'),reason='restricted')
        vals=set(amounts.findall(src))
        if len(vals)!=1:return Report(self.base,reason='unclear_amount')
        # Inspect all later owner rows, even those below the first-pass K.
        # Same sum alone is never a bridge. Require an additional topic in both
        # the current question and the old record, and a past-tense payment verb.
        labels={k for k in self.shared(t) if not re.search(r'还|付|垫|钱|账|补|块|转|借|欠|[一二三四五六七八九十百千万零两\d]|快递|现金|老板|同事',k)}
        if not labels:return Report(self.base,reason='no_handle')
        valid=[]
        uncertain=False
        examined=0
        for u,s in idx.text.items():
            if u<=t or not labels.intersection(idx.terms[u]):continue
            examined+=1
            if REVISED.search(s) and not settled.search(s):uncertain=True
            if not settled.search(s):continue
            if (u not in idx.meta or u in self.excluded or SENSITIVE.search(s) or SUPPRESS.search(s) or len(s)>180
                    or POSSIBLE.search(s) or re.search('应该|估计|猜|没|不|别|得先|差点|打算|想|计划|明天|准备|他人|[他她]说|怎么|能不能|听说|[还转补付]了我|给我[还转补付]了',s)):
                uncertain=True
                continue
            if set(amounts.findall(s))!=vals:continue
            if not any(set(amounts.findall(line))==vals and settled.search(line)
                       and any(label in line for label in labels) for line in sections(s)):continue
            valid.append(u)
        def held(reason):
            return Report(Result('skip'),(Step(('还款结果',),examined,(),(),(),('还款结果',),reason),),('还款结果',),reason)
        if uncertain or len(valid)>1:return held('conflicting_result')
        if not valid:
            if self.wants and '结果' in self.wants:return held('no_result')
            return Report(self.base,(Step(('还款结果',),examined,(),(),(),('还款结果',),'unconfirmed'),),('还款结果',),'unconfirmed')
        u,=valid
        spans=self.base.packet.spans+(Span(u,0,len(idx.text[u]),'后续往来·未核是否同一笔'),)
        note='先前有计划，后来有金额相同的记录。核对人物、方向和事项，不据此认定已结清。优先回应当下，允许不提。'
        plan=Plan('follow_up',note,spans)
        packet=idx.db.deliver(self.view,self.req.access,self.req.at,plan,budget=self.budget,cap=2)
        if not packet.spans:return held('budget')
        return Report(Result('follow_up',packet), (Step(('还款结果',),examined,(u,),(),((t,u),),('是否同一笔',),'reference_only'),),('是否同一笔',),'follow_up')
    def review_correction(self):
        # A remembered correction is particularly important when the question
        # itself presupposes a value. Never let a matching value confirm itself.
        if not re.search(r'多少|哪[天个]|记得|[一二三四五六七八九十\d]+[点天元块次度步页斤]|是不是|忘了|哪里|什么时候|哪儿|当时|之前',self.q):return
        idx=self.idx
        choices=[]
        for t in reversed(idx.corrections):
            text=idx.text[t]
            if len(text)>280 or re.search('没说错|没记错|别搞混|不是我|不一定|好像|说错话|怕记错|可能|听说|有人说|她说|他说|假如|如果|不确定|[?？]|[“「]|开玩笑|要是|猜的|记不清',text):continue
            if SENSITIVE.search(text) or SUPPRESS.search(text) or DENY.search(text):continue
            markers=nonoverlap({k for k in self.shared(t) if not PREDICATE_ONLY.fullmatch(k) and
                         not re.search('一|二|三|四|五|六|七|八|九|十|百|千|万|\\d|记错|说错|弄错|记岔|其实|之前|当时|那个|这回|估计|说过|最近|平均|每天|就是|原来|总共|跟你|那会',k)})
            if not (len(markers)>=2 and any(idx.counts[k]<45 for k in markers) or
                    any(len(k)>=4 and idx.counts[k]<=15 for k in markers)):continue
            if not (facets(text)&{'日期','数额','位置'}):continue
            if self.people and set(PERSON.findall(text))!=self.people:continue
            if self.amount and not self.amount.search(text):continue
            if t in self.excluded or clash(self.q,text) or any(z in idx.meta and set(markers)&idx.meta[z][0]for z in self.excluded):return
            if any(u>t and (u not in idx.text or DENY.search(idx.text[u]) or set(markers)&idx.terms[u])for u in idx.resets):return
            for u,text2 in idx.text.items():
                if u<=t:continue
                if re.match(r'^(?:(?:我|现在|那个|又|其实|价格|后来|这次|当时|这件事|这个|已经|刚刚|再|还是|不对|，| )*)(?:改|变了|记错|说错|更正|算错|弄错|重算|取消)',text2):return
                if not set(markers)&idx.terms[u]:continue
                if REVISED.search(text2) or CHANGE.search(text2) or CORRECTED.search(text2) or re.search('变了|变动|不对|重新|作废|别提|别说|不算|涨价|降价|重新|其实是|现在是',text2):return
                if self.amount and self.amount.search(text2) or facets(text2)&facets(text)&{'数额','日期','位置'}:return
            choices.append(t)
        if len(choices)!=1:return
        t,=choices
        plan=Plan('revision','旧说法曾被本人纠正。保留前因，辨清新旧对象和适用时间。仍不确定就不提，不拿旧数字当现状。',(Span(t,0,len(idx.text[t]),'主人自述·含更正，现状待核'),))
        packet=idx.db.deliver(self.view,self.req.access,self.req.at,plan,budget=self.budget,cap=1)
        if not packet.spans:return
        logs=(Step(('旧前提',),len(idx.corrections),(),(),(),('检查后续',),'check_updates'),
              Step(('检查后续',),sum(u>t for u in idx.text),(t,),(),(),('当前是否适用',),'reference_only'))
        return Report(Result('revision',packet),logs,('当前是否适用',),'revision')
    def automatic(self):
        q=self.q
        if not AUTO_CUE.search(q) or not self.words or self.all or GATES.search(q) or SENSITIVE.search(q) or self.req.occupied or len(q)>120 or re.search('帮我.{0,12}(?:写|发|回)|转达|代写',q):
            return Report(self.base,reason='no_cue')
        if self.base.checks not in (('foreground',),('ambiguous_or_weak',),('no_opportunity',),('listen',),()):return Report(self.base,reason='previous_veto')
        if self.base.checks==('listen',):return Report(self.base,reason='listen')
        correction=self.review_correction()
        if correction:return correction
        self.order={t:i for i,t in enumerate(self.idx.rank(q,self.vec)[0])}
        gaps=('对象',)+self.wants
        hits=self.search([],1,gaps)
        options=sorted(((self.merit(t,gaps,1),t)for t in hits if self.qualifies(t)),reverse=True)
        self.log.append(Step(gaps,len(hits),(),(),(),gaps,'no_anchor' if not options else 'check_updates'))
        if not options:return Report(self.base,tuple(self.log),gaps,'no_anchor')
        score,t=options[0]
        idx=self.idx
        near=[u for sc,u in options[1:] if sc>=score*.85]
        def reject(why,pending=()):
            self.log.append(Step(('查反例',),len(idx.changes),(),(),(),pending,why))
            return Report(self.base,tuple(self.log),pending,why)
        if near or any(u in idx.meta and (self.shared(u)&self.shared(t) or idx.meta[u][2]&idx.meta[t][2])for u in self.excluded):return reject('competing_or_visible')
        chosen=[t]
        remains=self.assess(chosen)
        self.log[0]=replace(self.log[0],after=remains)
        names=idx.meta[t][2]
        if any(k in self.wants for k in remains) and len(names)==1:
            # A title is a new lookup handle, never proof that two loans are one.
            name=next(iter(names))
            candidates=[]
            for u in idx.by_title[name]:
                if u==t:continue
                if not self.safety(u) or idx.meta[u][2]!=names:return reject('unsafe_bridge',remains)
                text=idx.text[u]
                if CHANGE.search(text) or REVISED.search(text) or re.search('借给|借走|送给|同事|朋友|[他她]说|[小老][一-龥]说',text):return reject('ambiguous_bridge',remains)
                if not set(self.wants)&set(self.assess([t,u])):candidates.append(u)
            if len(candidates)==1:
                chosen+=candidates
                remains=self.assess(chosen)
        if self.veto(chosen):return reject('later_evidence',('有后续',))
        if self.loan and ('变更范围' in remains or len(names)>1):return reject('ambiguous_bridge',remains)
        if self.people and not self.people<=set(PERSON.findall(idx.text[t])):return reject('different_person',remains)
        if any(k in self.wants for k in remains):return reject('missing',remains)
        spans=tuple(Span(u,0,len(idx.text[u]),'回查线索·只证明当时说过') for u in chosen)
        plan=Plan('recalled','可能和当前话题有关，先听本轮。核对是否同一次经历，不能由旧话推定现在情况，不必提及。',spans)
        packet=idx.db.deliver(self.view,self.req.access,self.req.at,plan,budget=self.budget,cap=2)
        if not packet.spans:return reject('budget')
        self.log.append(Step(self.log[0].after+('查反例',),len(idx.changes),tuple(chosen),(),tuple((t,u) for u in chosen[1:]),remains,'reference_only'))
        return Report(Result('recalled',packet,checks=('回查',)),tuple(self.log),remains,'recalled')
    def pack(self,ts,pending):
        orig=self.base.packet
        existing={s.turn:s for s in orig.spans}
        note=orig.system_reference.split('\n')[1] if orig.spans else '只按有出处的原话回看。'
        note+=' 回查未确认同一件事，核对对象、时间与后续更正。'
        if pending:note+=' 尚缺或待核的有'+'、'.join(pending)+'，不能补猜。'
        if self.all:note+=' 不能据此报全数。'
        spans=tuple(existing.get(t) or Span(t,0,len(self.idx.text[t]),'追查候选·关联及有效性待核') for t in ts)
        return self.idx.db.deliver(self.view,self.req.access,self.req.at,Plan('inquiry',note,spans,False),
                                  budget=self.budget,cap=12)
    def explicit(self,depth):
        idx=self.idx
        base=self.base
        original=base.packet.used_turns
        used=list(original)
        self.protected.update(used[:6])
        for u in used:
            text=idx.text[u]
            if u not in idx.meta or SENSITIVE.search(text) or re.search(r'千万|别让|只告诉|不让.{0,6}知道|我答应|除非|不许|仅限|禁止|我纠正|说错了|我记错',text):
                self.protected.add(u)
        self.protected.update(s.turn for s in base.packet.spans if re.search('数值与本轮|日期联想|附带背景|已被更新|最后明确|经历联想',s.tag))
        # Do not discard a directly supported answer field for a weak link.
        for t in self.relevant(used):
            if self.profile(t)[1].intersection(self.wants+('改口','原因')):self.protected.add(t)
        if not original:
            msg='没记到可核实的主人原话，不能推测。'
            return Report(Result('empty',Packet('empty',msg if len(msg)<=self.budget else '')),pending=('对象',),reason='no_source')
        # If an exact numeric field is missing, never hand over an unrelated
        # price/measurement as a substitute. Keep the old packet only for comparison.
        if self.amount and '数额' in self.wants and not self.all and self.terms:
            related=[t for t in used if t in idx.meta and subject_words(self.shared(t))]
            if related and '数额' in self.assess(used):
                decoys={t for t in used if t not in related and t in idx.meta and self.amount.search(idx.text[t])
                        and not SENSITIVE.search(idx.text[t]) and not self.names.intersection(idx.meta[t][2])
                        and not re.search(r'千万|别让|只告诉|不让.{0,6}知道|我答应|除非|不许|仅限|禁止|我纠正|说错了|我记错',idx.text[t])
                        and not any(len(nonoverlap(idx.meta[t][0]&idx.meta[u][0]))>=2 for u in related)
                        and not any(idx.meta[t][2]&idx.meta[u][2] for u in related)
                        and not re.search('数值与本轮|日期联想|附带背景|已被更新|最后明确|经历联想',next(s.tag for s in base.packet.spans if s.turn==t))}
                if decoys:
                    self.block.update(decoys)
                    used=[t for t in used if t not in decoys]
        if not self.terms and not self.names and not (self.domains and self.all):
            return Report(base,reason='no_topic')
        gaps=self.assess(used)
        if not gaps and not CHECK.search(self.q) and not self.wants:
            return Report(base,reason='no_detected_gap')
        if not gaps and self.wants and not self.all and len(idx.meta)==1:
            return Report(base,reason='sufficient')
        for turn in range(1,depth+1):
            reason=gaps or ('反证与例外',)
            hits=self.search(used,turn,reason)
            proposals=sorted(((self.merit(t,reason,turn),t) for t in hits if t not in self.block),reverse=True)
            added=[]
            dropped=sorted(set(original)-set(used)) if turn==1 else []
            leads=[]
            for sc,t in proposals:
                if sc<8:break
                if turn==1 and not gaps and not (self.idx.meta[t][1]&{'条件','改口','结果','约定'} or self.wants and self.profile(t)[1].intersection(self.wants)):continue
                parent=self.leads.get(t,(0,None))[1]
                if parent and parent not in used:continue
                if '数额' in gaps and self.amount and self.amount.search(idx.text[t]) and not subject_words(self.shared(t)):
                    if not parent or not (idx.meta[parent][2]&idx.meta[t][2]):continue
                # Retain parent and its supplement together. Compare on the rendered budget.
                order=sorted((u for u in used if u not in self.protected and u!=parent),
                             key=lambda u:(self.profile(u)[0] if u in idx.meta else 0,-used.index(u)))
                if not order and len(used)>=12:continue
                if order and len(used)>=12 and order[0] in idx.meta and sc<=self.profile(order[0])[0]+.65:continue
                trial=used+[t]
                for k in range(min(2,len(order))+1):
                    if k:trial.remove(order[k-1])
                    if len(trial)>12:continue
                    after=self.assess(trial)
                    if set(after).intersection(self.wants)-set(gaps):continue
                    packet=self.pack(trial,after)
                    if tuple(trial)!=packet.used_turns:continue
                    if k and sc<=sum(self.profile(u)[0] if u in idx.meta else 0 for u in order[:k])+.65:continue
                    used=trial
                    self.protected.add(t)
                    if parent:
                        self.protected.add(parent)
                        leads.append((parent,t))
                    added.append(t)
                    dropped.extend(order[:k]);self.block.update(order[:k])
                    break
                if len(added)>=2:break
            after=self.assess(used)
            stop='limit' if turn==depth else 'seek_counterexample'
            if not added and turn==depth:stop='no_new_support'
            if not after and gaps and turn==depth:stop='fields_located'
            if not self.relevant(used):stop='no_anchor'
            elif turn<depth and not added and len(idx.meta)==len(used):stop='exhausted'
            self.log.append(Step(reason,len(hits),tuple(added),tuple(dropped),tuple(leads),after,stop))
            gaps=after
            if stop in ('no_anchor','exhausted'):break
        if used==list(original) and not gaps:return Report(base,tuple(self.log),gaps,'unchanged')
        if not used:return Report(base,tuple(self.log),gaps,'no_verified_source')
        packet=self.pack(used,gaps)
        if packet.used_turns!=tuple(used):
            return Report(base,tuple(self.log),self.assess(original),'budget_no_change')
        return Report(replace(base,packet=packet,outcome='inquiry'),tuple(self.log),gaps,'augmented' if set(used)-set(original) else 'filtered' if set(used)!=set(original) else 'gap_only')

def inspect(idx,snapshot,*,mode='auto',vectors=(),budget=4245,depth=2):
    """Use under the caller's revision lock. Never expose an unfinished trace."""
    req=snapshot()
    if mode not in ('joined','read','auto') or type(depth)!=int or depth not in (1,2) or type(budget)!=int or not 0<budget<=4245:
        return Report(Result('denied'),reason='invalid_request')
    if not isinstance(req,Request) or req.trusted is not True or req.db is not idx.db or req.db.incomplete or not req.db.allowed(req.access):
        return Report(Result('denied'),reason='denied')
    view=req.db.read(req.access,req.at)
    vec=tuple(vectors)
    base=first_read(idx,lambda:req,mode=mode,vectors=vec,budget=budget)
    if mode!='auto' and not base.stance and (base.checks==('no_verified_state',) or
                 base.outcome=='episode'):
        out=repair_check(idx,req,view,base,budget)
    elif mode=='auto' and base.outcome=='echo' and not base.stance:
        s=Search(idx,req,view,base,True)
        s.budget=budget
        out=s.follow_up()
    elif base.stance or base.outcome not in (('skip',) if mode=='auto' else ('clues','joined')):
        out=Report(base,reason='prior_gate')
    else:
        s=Search(idx,req,view,base,mode=='auto')
        s.budget=budget
        s.vec=vec
        out=s.automatic() if mode=='auto' else s.explicit(depth)
    end=snapshot()
    if end!=req or end.db is not idx.db or view.version!=end.db._version or end.db.incomplete or not end.db.allowed(end.access):
        return Report(Result('stale'),reason='stale')
    if not verify_packet(view,out.result.packet) or len(out.system_reference)>budget:
        return Report(Result('invalid'),reason='invalid')
    return out
def repair_check(idx,req,view,base,budget):
    """Seek a dated result, requiring an explicit statement about the same object."""
    msg='没记到可核实的结果，尝试过也不能当作修好了。'
    empty=Report(Result('empty',Packet('empty',msg if len(msg)<=budget else '')),pending=('结果',),reason='no_result')
    fallback=empty if not base.packet.spans else Report(base,pending=() if base.packet.state in ('reported_resolved','recurred') else ('结果',),reason='prior_state')
    m=re.fullmatch(r'(?:我上次|之前|上次|我那台|我的|我|那台|那个|寄修的|送修的)*([一-龥A-Za-z0-9]{2,12}?)(?:的问题|问题)?(?:后来)?(?:修好了吗|解决了吗|又坏了吗|还不行吗)[？?。]?',req.text)
    if not m:return fallback
    topic=m[1]
    if topic in ('之前','那台','上次','那个','这件事','东西','这个','那件事','那个事') or not clean(topic) or re.search('别人|朋友|同事|我[爸妈哥姐]|公司|他|她|邻居',topic):return fallback
    rows=list(base.packet.used_turns)
    states=[]
    for t,text in idx.text.items():
        if topic not in text:continue
        if not clean(text) or SUPPRESS.search(text) or SENSITIVE.search(text):return empty
        match=re.fullmatch(r'(?:我的|我寄修的|我送修的|这台|我那台|那台)?'+re.escape(topic)+
                            r'(?:昨天|前天|上周|刚刚|刚才|刚|今天|现在|终于|后来|已经|这次|又|还是|仍然|一直|还|重新|彻底|确实|，| )*'
                            r'(修好了|解决了|没修好|没有修好|没解决|没有解决|不行了|坏了|报错了|恢复了|故障复发了|打不开了|卡住了)[。！!]*',text)
        if match:states.append((t,match[1] in ('修好了','解决了','恢复了')))
    if not states:return fallback
    order=sorted(set(rows)|{t for t,_ in states})
    if any(t>=order[0] for t in idx.resets):return empty
    last,ok=states[-1]
    if last<order[-1] or any(t>last and (topic in s or REVISED.search(s)) for t,s in idx.text.items()):return fallback
    state='reported_resolved' if ok else 'recurred' if any(k for _,k in states) else 'still_open'
    note={'reported_resolved':'最后一次明确自述已解决，不能保证现在正常。','recurred':'后来又报过问题，不能沿用旧的成功记录。','still_open':'有困难，仍未核实解决。'}[state]
    spans=tuple(Span(t,0,len(idx.text[t]),'同名对象·核对是否同一台')for t in order)
    packet=idx.db.deliver(view,req.access,req.at,Plan('episode',note,spans,True,state),budget=budget,cap=12)
    if not packet.spans:return empty
    pending=() if ok else ('是否已解决',)
    step=Step(('结果',),len(idx.text),tuple(t for t in order if t not in rows),(),(),pending,'last_report')
    return Report(Result('episode',packet),(step,),pending,'rechecked_state')

def recall(*a,**kw):
    try:return inspect(*a,**kw)
    except Exception:return Report(Result('unavailable'),reason='unavailable')
