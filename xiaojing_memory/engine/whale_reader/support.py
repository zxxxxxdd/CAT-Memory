"""Local evidence limits, per clause. Never assert an event or current state.
Only the verified user field is inspected. Return offsets, not a derived history.
The host has already performed authority, version, expiry and privacy checks.
"""
from dataclasses import dataclass
import json,re
from .terse import MARK,fmt,local
from .constraints import refused,limited
from .echo_read import SUGGEST
from .experience import safe

@dataclass(frozen=True)
class Cue:
    turn:int
    start:int
    end:int
    kind:str
    # This is the scope of a linguistic cue, never a verified result.

WHY=re.compile('怎么(?:会|就|还)|为什么|为啥|怎么回事|什么原因|哪儿出|是不是|咋回事|怎么.{0,10}(?:一些|一点|这么|那么|不一样)|什么反应|咋就|原因')
AMOUNT=re.compile('多少|价|费用|开销|怎么收|工资|预算|房租|钱|花销|付|几块|买|贵|单子|账')
RESULT=re.compile('有没有|怎么|了吗|没[有？?]|后来|了没|还要|最后|结果|说法|到底|上次|之前|现在|下次|还得|该不该|要不要|干吗|再去|又|打算|记得|搞定|进度|哪[里天]|借|还能|还在|准备|什么|怎样|如何|到哪|催|能不能|之后|当时|到底|哪儿|提醒|再来|行吗|行不行|该|麻烦|能请|咋')
COND=re.compile('除非|如果|只要|要是|只有|假如|万一|前提是|假设|要不然|倘若|一旦|[才就]可以|的话[，,]')
GUESS=re.compile('估计|可能(?:会|是|带|有|要|得|跟|没|在|和|出)|说不定|我(?:怀疑|猜|担心|在想|寻思|怕|觉得)|没准|也许|大概|好像|似乎|八成|应该是|不确定|不知道是不是')
FIRST=re.compile('一次体验|先(?:去)?试(?:一试|试看|一次|用了|用|试)|体验(?:了)?一次|试用期|初步|试运行|试了[一两]次|先体验')
PROGRESS=re.compile('读到|看到第|还没(?:有)?(?:读|看|弄|做|修|用|定|想|去|付|还|办|交|借|拿|回|完成)|暂时|目前|到目前|没(?:有)?(?:搞|弄|做|修|交|读|看)完|一半了|还在(?:想|等|看|考虑)|尚未|先不(?:去|请|做|买|还)|(?:借走|借出去|借给|借了|欠了|还欠|没还|在等)')
FUTURE=re.compile('说好|约好|约了|答应|承诺|打算|计划|准备去|得去|说定|约定|定好|想让|再去一趟|下次来|(?:月底|明天|下周|下个月|周[一二三四五六日天]|号前|发工资)(?:再|去|就|前|一定|记得|会|要|得|给我){0,3}(?:还|交|付|请|给|去|补|带|换|修|发|拿)')
INQUIRE=re.compile('问(?:过|了|问|到|了下).{0,15}(?:价|费用|多少钱|怎么收)|问价|询价|打听.{0,10}(?:价|费用|多少钱)')
PAST=re.compile('上(?:个|一)?(?:季度|季|期|月|年|学期|回|次)|当时|上个礼拜|原来|这(?:一|个)?(?:季度|季|期|月|学期|次)|去年|之前|前一[笔次期]')
NUM=re.compile(r'(?:\d+(?:\.\d+)?|[零一二三四五六七八九十百千万两]{2,})(?:块|元|毛|角|万|千)|[一二三四五六七八九两][千百十][一二三四五六七八九十百千万两]+|\d{3,}')
RECEIPT=re.compile('(?:已经|刚刚|确实|总算|终于|现在|当天就)(?:办好了|补上了|修好了|收到了|退回了|拿回来了|付清了|还清了|交完了|读完了)|(?:卡|证|手续|设备|机器|手机|电脑|车|表|钟|东西)(?:已经)?(?:办好了|修好了)|我(?:刚刚|刚|已经|昨天|今天|后来|亲自|确实|终于|现在|这次){0,3}(?:收到了|收回了|拿回了|亲眼看到|亲自确认|确实收到|已经还清|还清了|办完了|付完了|付清了|交完了|修好了|修完了|试过了|退回了|读完了|看完了|拿到了|签完了|交上了|交清了)')
UNSURE=re.compile('可能|假如|如果|万一|要是|即使|除非|等我|并非|开玩笑|才怪|不是|并没|没有|没说|我说|听说|听人说|他说|她说|他说过|别以为|据说|以为|哪怕|比如|就算|假设|还以为|怎么能|不敢说|别说|(?:说|问)[：:]|好像|似乎|据称|本来|明天|之前说|的话|是否|你说|等到|想象|但其实|记错|更正|准备|打算|约好|到时候|想要|希望|想好|等到|说我|以为我|你看我|骗|假装|原计划|我猜')
GENERIC=set('之前 当时 那次 这个 那个 时候 今天 现在 后来 明天 以前 昨天 他说 她说 我说 还是 那天 然后 还有 怎么 一下 什么 那里 这个 这次 有没有 我的 之前 上次 当时 问我 到底 当初 她的 他的 说的 觉得 自己 知道 一直 有没 没有 过了 记得 我想 提到 突然 就是 不是 应该 了没 是不 想想 事情 我爸 我妈 可以 上回 今天 这回 之后 还能 告诉 你说 时间 下次 那件 那事 件事 周末 之前 现在 好像 可能 后天 清楚 我问 爸那 你说 答应 说好 因为 打算 你还 那个 有点 已经'.split())
def keys(s):
    return {m[1] for m in re.finditer(r'(?=([\u4e00-\u9fff]{2}|[A-Za-z]{3,}|\d{3,}))',s) if m[1] not in GENERIC}
TEXT=re.compile(r'[^。！？!?；;\n]+[。！？!?；;]?')
# No generated assertion that a return, repair, cancellation or payment took place.
LABEL={
 'receipt':'核实这一项的进展，不外推到别的事',
 'conditional':'核对条件是否实际发生',
 'trial':'试用与长期安排分开',
 'maybe':'猜测与实测分开，不能据此定因',
 'agreement':'计划、约定不证明兑现或失约',
 'then':'仅限当时，现状另核',
 'inquiry':'询价不代表成交或已知价格',
 'period':'金额只随原对象和当期',
}
def scan(t,s,q):
    """Return spans of expressions actually present, not subject or truth labels."""
    if not safe(s) or refused(s) or limited(s) or len(s)>5000:return ()
    if re.search(r'[“”「」『』‘’"]|开玩笑|举个例子|假装|比如说|复述|转发|台词|小说里|说着玩|没说过|并没有说',s):return ()
    why=WHY.search(q);money=AMOUNT.search(q);outcome=RESULT.search(q)
    ans=[]
    for part in TEXT.finditer(s):
        z=part[0]
        if z.endswith(('?','？')):continue
        for k,rx,fire in (
            ('receipt',RECEIPT,outcome and not UNSURE.search(s) and not re.search('[?？]',s)),('conditional',COND,outcome),('maybe',GUESS,why),
            ('trial',FIRST,outcome),('inquiry',INQUIRE,money or outcome),
            ('period',PAST,money and NUM.search(z)),
            ('agreement',FUTURE,outcome),('then',PROGRESS,outcome)):
            if not fire:continue
            m=rx.search(z)
            if not m:continue
            # Keep the finite label conditional even in mixed outcome sentences.
            left=z[:m.start()]
            if re.search('(?:未曾|否认|没有|不是|不会|没|不曾|不|无须|无需|没法|从未|反悔|取消)(?:再|过|跟他|要)?$',left):continue
            if k=='conditional' and m[0]=='只有' and not re.search('才',z[m.end():]):continue
            if k=='conditional' and (z[m.start():].startswith('要是') and left.endswith(('主','重','只'))):continue
            if k=='maybe' and m[0]=='我觉得' and not re.search('是|因为|导致|才会|所以',z):continue
            if k=='period' and not re.search('金额|钱|价|块|元|租|费用|花了|工资|学费|报销|预算|一共|一笔|定金|付了|单子',z):continue
            ans.append(Cue(t,part.start()+m.start(),part.start()+m.end(),k))
    return tuple(ans)

def bind(view,q,txt,used,checks):
    """Annotate a verified packet without adding or removing a single quotation."""
    view.check()
    if not used or not txt.startswith(MARK+'\n') or not q.strip() or len(q)>640:return txt,()
    head,note,*body=txt.split('\n')
    if checks or head!=MARK or any(w in note for w in ('保密','当时助手','今天刚好','约定适用的时段','借还方向','设定和现实','不公开')):return txt,()
    if len(body)!=len(used) or len(set(used))!=len(used):raise ValueError('invalid source count')
    rows=[];options=[]
    for j,(t,l) in enumerate(zip(used,body)):
        a=json.loads(l);m=view.owner(t)
        if not m or len(a)not in (4,5) or a[0]!=t or len(a)==5 and type(a[4])!=str:raise ValueError('not a single owner source')
        tag=a[4] if len(a)==5 else ''
        if local(m.sent)>view.at or l!=fmt(t,local(m.sent),m.text,tag):raise ValueError('changed source')
        if '→今天' in tag:return txt,()
        rows.append(a)

        hits=scan(t,m.text,q)
        if j>=2 and not ('优先核对' in tag or '核对有无矛盾' in tag):
            hits=tuple(h for h in hits if h.kind=='receipt' or (h.kind=='maybe' and j<5 and len(m.text)<=110))
        if hits:
            options.extend((list(LABEL).index(h.kind),j,h)for h in hits)
    if not options:return txt,()
    # Require a local topic anchor. Short adjacent fragments may borrow a topic only,
    # never a factual assertion or a person's identity.
    anchors=keys(q)
    def near(c):
        z=view.owner(c.turn).text
        if c.kind=='receipt':
            part=re.split(r'[，,。！？\n；;]',z[:c.start])[-1][-26:]+z[c.start:c.end]+re.split(r'[，,。！？\n；;]',z[c.end:])[0][:26]
            # A shared verb such as 修好 is not an object. Never chain a bare
            # action or personal pronoun into a completed task.
            def objects(w):
                return keys(re.sub(r'我|已[经]?|刚刚|昨天|今天|终于|[这那]个|后来|到底|你|[他她]|(?:修好|修完|付清|还清|办完|办好|拿回|交完|交清|看完|读完|交上|付完|收到|拿到|收回|签完|试过|退回|补上)了?|了|吗',' ',w))
            return bool(objects(part)&objects(q))
        if c.kind=='maybe' and len(z)<=110 and keys(z)&anchors:return True
        if keys(re.split(r'[。！？\n]',z[:c.start])[-1][-50:]+z[c.start:c.end]+re.split(r'[。！？\n]',z[c.end:])[0][:50]) & anchors:return True
        if c.kind in ('conditional','period') or len(z)>110:return False
        if c.kind=='maybe':return False
        return any(abs(r[0]-c.turn)==1 and anchors & keys(r[3]) for r in rows[:6])
    options=[x for x in options if near(x[-1])]
    if not options:return txt,()
    # One cue per scope. No merge across speakers/subjects. Keep all potential rebuttals.
    cues={}
    for _,j,cue in sorted(options,key=lambda x:(x[0],x[1],x[2].start)):
        if j not in cues and cue.kind not in [x.kind for x in cues.values()]:cues[j]=cue
        if len(cues)==3:break
    shorter=re.sub(r'可优先核对第[0-9、]+轮和后来的例外或进展。','',note)
    shorter=shorter.split('有依据就直接用具体的姓名')[0]
    shorter=shorter.replace(SUGGEST['apply'],'从相关旧事接眼下的话，只提对这次有用的细节。')
    shorter+='同一个人、同一件事有后续就更新。只答所问，缺的直说没记到，不补对白、日期或因果。简短自然，不说编号和核对过程。'
    while cues:
        rendered=list(body)
        for j,c in cues.items():
            a=rows[j];tag=a[4] if len(a)==5 else ''
            key=a[3][c.start:c.end]
            if not re.fullmatch(r'[\u4e00-\u9fff]{2,8}',key) or c.kind=='inquiry':key=''
            else:key='「'+key+'」'
            if tag=='优先核对，未核实现状':tag='重点'
            msg=(tag+'；' if tag else '')+key+LABEL[c.kind]
            rendered[j]=fmt(c.turn,local(view.owner(c.turn).sent),a[3],msg)
        result='\n'.join([head,shorter,*rendered])
        if len(result)<=4245:
            view.check()
            return result,tuple(cues.values())
        cues.popitem()
    return txt,()
