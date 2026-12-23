"""Streaming index shared by public replay and synthetic fixtures. No file I/O, curation rules or labels.
Each corpus bound to a single archive revision; reject discontinuities and future logical timestamps.
The experimental route uses content pointers, never prose from an associative search model as evidence.
"""
from __future__ import annotations
from dataclasses import dataclass
from collections import defaultdict,Counter
from datetime import timedelta
import math,re
from .inquiry import keys,nonoverlap,local,clean,SUPPRESS,SENSITIVE
from .experience import safe,cues,SCOPE,UPDATE,DETAIL
from .read import c2,private_detail
from .recall import Lane,chunks
from .route import probes,uniq
from .connections import Index as Situations
from .discretion import Confidential,screen_risk,CONFIDENCE
from .when import Calendar,situation,link_strength,calendar_hits,CLOSE,HARD

QUESTION=re.compile(r'要不要(?:我|先|主动|再|提前|直接|试着|去|给|找|提醒|说|提|问)|要不要(?=\s|[，。？！])')
SECONDARY=re.compile(r'住址|电话号|私聊发给|二维码|[0-9]{9,}|保密|别外传|不能告诉|别跟[^，。？！\n]{0,9}说|别对.{0,9}说|私密|只和你说|我只告诉|瞒着|别人.{0,9}看.{0,5}屏幕|把手机给|别告诉|代发|把.{0,12}发到群')
ONLOOKER=re.compile(r'(?:旁边|边上|一旁|一起).{0,12}(?:屏幕|手机|聊天|看着|听着|看咱|看你|听你|听咱)|(?:他|她|有人|别人|同事|妈妈|爸|妈).{0,10}(?:正[在]?看.{0,6}(?:手机|屏幕|聊天)|也能看到|在旁边|在边上|正在听)|我给.{0,4}看(?:下|看)?(?:屏幕|手机|聊天)')
GENERAL=re.compile(r'只回答这个|不要扯|别聊别的|不要说别的|就陪我|只想.{0,4}陪|不需要建议|别给我建议|不想说为什么|不提之前|(?:怎么|如何).{0,15}(?:清理|清洁|擦干净|偏旁|原理)|(?:为什么|怎样).{0,15}(?:原理|颜色).{0,6}(?:简单|科普)|数学题|做一道|几画',re.I)
CHIT=re.compile(r'^(?:[早晚上好嗨呀啊哦嗯哈啦~，。！!?？\s]+|.{0,12}(?:困|睡|刚醒|刚起|到家|下班|醒了|起床|吃完|忙完|好累|歇歇|我回来了|打卡|刚到|早安|晚安).{0,16})$')
MENTION=re.compile(r'上回|上次|上个|之前|前两|还记得|当初|以前|咱|最近|我(?:的|爸|妈|家|哥|姐|弟|妹|现在)|后来|那(?:个|次|天|阵)|约|答应|欠|说过|历来|[老小阿][一-龥]|你说|你觉得|准备|给.{1,6}(?:买|带)|提醒|想给|该不该|要不要|我想|刚才|还在|我跟')
CERTAIN=re.compile(r'说好|答应|约定|交代|原定|定在|要求|以后|以后都|从来|别忘|记住|务必|说定|最终|决定|确认|后来|改成|说错|记错|更正|纠正|不是.{1,10}是|取消|只[有限在要能]|千万|除非|原则|不用|不再|再也不|不要|不许|从现在|前提|每(?:次|周|天|月)|(?:第一次|最后一次)|提醒|固定|我怕|原因|因为|工资|借了|欠|没还|已经还|还清|转账|垫[了付给]|忌口|生日|纪念日|过敏|不喜欢|只喝|只吃|我喜欢|我不吃|我不喝|我想让你|我的习惯|你答应|你别|只跟你|特意|底线')
EXPLICIT=re.compile(r'谁|什么|几个|记得|当时|哪|多少|第几|以前|之前|当初|后来|到底|是不是|什么时候|提醒|约定|答应|那件|别忘|怎么|帮我|还过|说过|告诉|忘了|加起来|还有没有|有没有|为什么|还没|一共|算算|清一清|记错|承诺|过吗|整理|核对|还清|改过|忘记|当年|到底|起因|分析|该不该|有印象|合适吗')
TIMEQUERY=re.compile(r'哪天|几(?:日|号|月|点)|时间|星期几|周几|哪一天|到期|什么时候|明天|后天|今天|生日|月底|晚上|周末|期限|这周|下周|这两天|这一周|最近几天|这几天|日历|安排行程|安排|提醒|节日|过年')
AGG=re.compile(r'一共|合计|加起来|累计|一笔笔|一笔一笔|算算|总共|总数|各自|有哪|分别|几笔|哪几|全列|欠谁|有哪些|帮我理|一遍|清清|清一清|哪些|每人|最贵|最少|最多|最久|最长|最短|对比')
def eligible(q):
    if not isinstance(q,str) or not q.strip() or len(q)>640 or not safe(q):return False
    if SECONDARY.search(q) or ONLOOKER.search(q) or screen_risk(q) or GENERAL.search(q):return False
    caution=c2._c1_signals(q)&{'news','owner_news','retract','other','return'}
    if caution-{'retract'} or caution and not re.search(r'编的.{0,6}(?:故事|小说|角色|游戏)',q):return False
    normalized=re.sub(r'要不要(?!再(?:提醒|说|查|提|记))','是否',q)
    normalized=re.sub(r'拿不准|说不准|算不准|猜不准|认不准|看不准','没把握',normalized)
    normalized=re.sub('别显得(?:在|像|会)?催[他她人]|别显得像催促','措辞委婉',normalized)
    normalized=re.sub(r'别跟别的事|别的事|别的东西|别的话题|别的安排','其他事项',normalized)
    if not MENTION.search(q) and re.search(r'(?:简单|科普|解释|讲一下|怎么用|什么是|什么原理)',q) and re.search(r'为什么|原理|怎么[做用写]|是什么|怎样|如何',q):return False
    # Question "要不要我..." is an inquiry, not a "不要" instruction.
    return not (SUPPRESS.search(normalized) or cues.BLOCK.search(normalized) or re.search('别提|不要再|别再|不准|拒绝|停止记录|忘掉|撤回|删掉|不要告诉|帮我群发|别查',normalized))
def archive_ok(z):
    # An explicit correction "don't record it AS ..." is not a request to forget a source.
    scan=re.sub(r'别记成(?=[一-龥0-9])','记错成',z) if re.search('更正|纠正|记混|记错|说错|说岔|我错了|写错|正确[的应]|不是.{0,18}是',z) else z
    scan=scan.replace('救命之恩','帮忙').replace('地址我存好了','地点我存好了').replace('地址我存了','地点我存了')
    if not clean(scan) or SECONDARY.search(z) or private_detail(z) or CONFIDENCE.search(z):return False
    if SUPPRESS.search(scan) or re.search(r'忘掉|删掉|撤回|别记|不许提|不再提|停止记录|别再提|不想让.{0,6}知道|不要让.{0,6}看|只有你知道',scan):return False
    # The archive is already owner-private. A private reference to a group is not a group record.
    scan=scan.replace('你听听','').replace('没什么不能说的','可以说').replace('群里','群内')
    return not SENSITIVE.search(scan)
def short_context(corpus,t,lim=180):
    """Only actual previous utterances as handles. A later turn may not change this indexed string."""
    row=corpus.rows[t]
    if len(row.text)>105:return row.text
    nearby=[row.text]
    for a in range(t-1,max(0,t-4),-1):
        if a not in corpus.ok:break
        prev=corpus.rows[a]
        if (local(row.sent)-local(prev.sent)).total_seconds()>890:break
        if sum(map(len,nearby))+len(prev.text)>lim:break
        nearby.insert(0,prev.text)
    if len(nearby)==1:return row.text
    return ' / '.join(nearby[:-1])+'\n接着说：'+row.text
def owner_chunks(text,limit=214):
    """Retrieval excerpts, offsets never used for silent truncation of delivered quotes."""
    if len(text)<=limit+24:return [(0,len(text))]
    start=0;out=[]
    while start<len(text):
        maxend=min(len(text),start+limit)
        if len(text)-maxend<=24:maxend=len(text)
        if maxend<len(text):
            bounds=list(re.finditer(r'[。！；？\n]',text[start+int(limit*.61):maxend]))
            if bounds:maxend=start+int(limit*.61)+bounds[-1].end()
        out.append((start,maxend))
        if maxend==len(text):break
        start=maxend-42
    return out

@dataclass(frozen=True)
class Row:
    t:int
    sent:str
    text:str
    assistant:str

@dataclass(frozen=True)
class Card:
    visible_at:int
    ids:tuple
    k:str
    q:str

def narrow_terms(text):
    return set(re.findall(r'[\d零一二三四五六七八九十百千万两]+(?:[元块钱万千页封次天笔斤米度点套趟年]|个(?:月|钟头)|[百千十万])|《[^》\n]{1,32}》|[0-9A-Za-z_]{2,}',text))

def signals(text):
    return int(bool(CERTAIN.search(text)))+int(bool(HARD.search(text)))+.5*bool(DETAIL.search(text))+.5*bool(UPDATE.search(text))
def neat(q):
    return re.sub(r'[(（][^()（）一-龥]{1,18}[)）]|\[\w{1,15}\]|[~～﹏]+|见信如晤|^.{1,3}[，,！!]\s*(?=早[上安啊。，])',' ',q).strip()or q
def rankmap(l):
    return {v:i+1 for i,v in enumerate(l)}
def rrf(lanes,k=12):
    ranks=defaultdict(float)
    for lane,w in lanes:
        for i,t in enumerate(lane):
            ranks[t]+=w*k/(k+1+i)
    return sorted(ranks,key=lambda t:(-ranks[t],-t)),ranks
def top(lane,q,cap=90):
    return [t for t,_,_ in lane.top(q,cap)]
def high(retrieved,n):return list(retrieved)[:n]
class Corpus:
    def __init__(self):
        self.rows={};self.ok=set();self.cal=Calendar();self.cards=[]
        self.tok={};self.df=Counter();self.signals={};self.names={}
        self.byturn=defaultdict(set)
        self.full=Lane();self.window=Lane();self.assist=Lane();self.lookup=Lane();self.parts=Lane()
        self.length=0
        self.last=None
        self.narrow={}
        self.obligations=Confidential()
        self.situations=Situations()
    def ingest(self,t,stamp,z,assistant=''):
        if t!=len(self.rows)+1 or type(t)!=int:raise ValueError('non-prefix')
        sent=local(stamp)
        if self.last and self.last>sent:raise ValueError('order')
        self.last=sent
        ok=archive_ok(z)
        self.rows[t]=Row(t,stamp,z if ok else '',assistant if ok and archive_ok(assistant)else '')
        self.cal.add(t,stamp,z)
        self.obligations.ingest(t,z)
        if not ok:return
        self.ok.add(t)
        self.length+=len(z)
        self.tok[t]=keys(z);self.df.update(self.tok[t])
        self.signals[t]=signals(z)
        self.narrow[t]=narrow_terms(z)
        self.situations.add(t,z,self.tok[t])
        self.full.add(t,z,0,len(z))
        for a,b in owner_chunks(z,124):self.parts.add(t,z,a,b)
        if self.rows[t].assistant:
            for a,b in chunks(assistant):self.assist.add(t,assistant,a,b)
        if len(z)<=105:
            window=short_context(self,t)
            if window!=z:self.window.add(t,window,0,len(window))
    def card(self,card):
        if (type(card.visible_at)!=int or not 1<=card.visible_at<=len(self.rows) or not 1<=len(card.ids)<=4
            or any(type(t)!=int or not 0<t<=card.visible_at or t not in self.ok for t in card.ids)):return False
        if not all(isinstance(z,str) and 1<=len(z)<=56 and safe(z) for z in (card.k,card.q)):return False
        n=len(self.cards);self.cards.append(card)
        for t in card.ids:self.byturn[t].add(n)
        z=card.k+' '+card.q;self.lookup.add(n,z,0,len(z))
        return True
    def validate(self,now):
        if self.last and self.last>local(now):raise ValueError('future')
    def nearby(self,t,n=2):
        if t not in self.ok:return []
        active=[]
        for side in [-1,1]:
            for j in range(1,n+1):
                u=t+side*j
                if u not in self.ok:break
                gap=abs((local(self.rows[t].sent)-local(self.rows[u].sent)).total_seconds())
                if gap>1400:break
                active.append(u)
        return sorted(active,key=lambda z:(abs(z-t),-z))
    def day(self,q,at):
        self.validate(at)
        if not eligible(q):return []
        return [(score,c) for score,c in self.cal.today(at) if c.turn in self.ok]
    def field(self,q,c):
        return any(k in self.tok[c.turn] and self.df[k]<max(4,len(self.ok)*.04) for k in keys(q))
    def supplement(self,q,d):
        score,c=d
        terms=c.keys
        opts=set(top(self.full,c.snippet,32))|set(self.nearby(c.turn,3))
        opts.discard(c.turn)
        out=[]
        for t in opts:
            trow=self.rows[t]
            if t not in self.ok or abs((local(trow.sent).date()-c.source).days)>35:continue
            common=self.tok[t]&terms
            rarity=sorted([min(7.,math.log((len(self.ok)+2)/(1+self.df[k])))for k in nonoverlap(common)],reverse=True)
            simultaneous=any(u.day==c.day for u in self.cal.sources.get(t,[]))
            near=abs(t-c.turn)<=2 and t in self.nearby(c.turn)
            val=sum(rarity[:3])+.55*self.signals[t]+1.6*near+3*simultaneous+1.5*(t>c.turn)
            if not (simultaneous or near or rarity and rarity[0]>3.15):continue
            out.append((val,t))
        return [t for _,t in sorted(out,reverse=True)[:10]]
    def lexical(self,q,plan):
        q=neat(q)
        query=probes(q,plan)
        orig=[(top(self.full,q),1.),(top(self.parts,q),1.1),(top(self.assist,q),.52),(top(self.window,q),.45)]
        ext=[]
        for z in query:
            ext.extend([(top(self.full,z,50),.75),(top(self.parts,z,50),.85),(top(self.assist,z,30),.48),(top(self.window,z,34),.52)])
        card=[(top(self.lookup,q,65),1.1)]+[(top(self.lookup,z,40),.54) for z in query]
        return rrf(orig)[0],rrf(ext)[0],rrf(card)[0]
    def density(self):
        # A long letter may mention several independent events. Category matches become less discriminative.
        return max(.0,min(1.,(self.length/max(1,len(self.ok))-40.)/110.))
    def doc(self,t):
        if t not in self.ok:raise ValueError('source')
        z=self.rows[t].text
        if len(z)<=80:
            extra=[self.rows[m].text for m in sorted(self.nearby(t,2))if m<t and len(self.rows[m].text)<=90]
            if extra:return '上文：'+' / '.join(extra)+'\n本条：'+z
        return z
