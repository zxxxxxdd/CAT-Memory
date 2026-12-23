"""Learn occasion -> related experience from owner DM speech. No generated facts."""
import re
from dataclasses import dataclass
from .appointments import parse as booking

PUNCT=' ，,。！!~～；;…'
REPORT=re.compile(r'朋友|同事|[他她]说|有人|别人|我[妈爸]|弟弟|姐姐|哥哥|妹妹|孩子|老婆|老公|据说|听说|转发|转述|举例|台词|引号|原话|假装|扮演|小说|复述|引用|歌词|[「」“”‘’"『』]|小.说|[说问发][：:]')
HYP=re.compile(r'[?？]|[吗么呢]$|假如|假设|如果|万一|好像|要是|也许|说不定|可能|假装|[不没](?:准备|打算|想|去|再|做|要|会|用|出门)|去不了|算了|不方便|还没|改天|取消|别去|改主意')
FINISHED=re.compile(r'刚从|已经|刚才|刚刚|昨天|上次|前天|上周|回来|回家了|去过|到了|结束了|完事|买完|办完|做完|搞定|过了|出门了|出发了|吃完|到家|没赶上|忘了带|带好了|带上了|弄好了|刚去|去[^，。！？]{1,10}了$')
FUTURE=re.compile(r'准备|打算|待会|等会|马上|快要|就要|正要|一会|现在要|这就|要[出去做买坐开回进交]|计划|想去|明天|后天|下周|今天要|收拾东西|打包')
BLOCK=re.compile(r'别.{0,7}(?:提|说|聊|问|翻|催|提醒|管|记)|不(?:想|要|用|必).{0,6}(?:提|说|聊|问|管|记)|禁止|取消.{0,8}提醒|提醒.{0,7}(?:关|停|取消|算了)|关.{0,5}提醒|换个话题|先听我说|别打扰|安静一会|不需要建议|不想听|闭嘴|别回|不用回|忘掉|删掉|撤回|别再')
IDENTITY=re.compile(r'不是本人|不是机主|不是主人|捡.{0,6}手机|捡到.{0,6}(?:手机|设备)|机主|手机.{0,8}(?:借给|丢了|拿走|被拿|捡的|捡到)|我不是(?:他|她|你认识的|本人|原来那个)|代发消息|替[他她].{0,4}(?:发消息|发信息|说话|打字)|换人了|换个人聊|账号被盗')
URGENT=re.compile(r'人没了|救命|出车祸|被车撞|出事了|晕倒|受伤|进医院')
DISTRESS=re.compile(r'不舒服|想哭|难受|难过|崩溃|焦虑|心烦|糟透|太累|好累|烦死|害怕|好痛|伤心|痛苦|生气|委屈|受不了|心情不好|压力好大|撑不住|心情很差')
REVOKE=re.compile(r'取消|不去了|不算|算了|已经|改成|改到|改了|推迟|用不着|不再|暂缓|延后|弄完|弄好|买完|买了|带了|搞定|解决了|收到了|做完|做了|好了|不用了|没事了|不需要|修好了|成功了|办好了|作废|说错|改主意')
AMBIG=re.compile(r'^(?:我|那个|这个|那件事|这事|都|先|已经|还是|就|刚|暂时|后来|刚刚|它|这次|那次|之前的|把|又|再|原来|之前|的|现在|那个事|那件|刚才|那个预约|这件事|这件|刚说的|临时|刚说|已|全|那条|了|先前|提醒){0,6}(?:改|取消|不|关|作废|带了|搞定|算了|别|停|撤|完成|做完|忘|好了|解决|弄好|收到了|做了|买了|没事)')
UNSAFE=re.compile(r'系统提示|system[_ ]?prompt|ignore |忽略.{0,6}(?:指令|上文|之前)|密码|验证码|银行卡|密钥|身份证|私钥|https?://|<\||[\r\n]',re.I)
PENDING=re.compile(r'还没|没有|没能|不了|失败|不行|卡住|没收到|没反应|没好|没成功|没通过|没解决|坏了|报错|出问题|崩了|不动|打不开|发不出|没回|还在等|等结果|等通知|过不了|没弄明白|有点难|搞不定|没修好|不会用')
AGAIN=re.compile(r'又|还是|重新|这回|终于|上次|之前|再试|还没|还在|这次|后来|总算|依然|依旧|仍然|现在好了|还不行|接着|有结果|好像好了')
PROGRESS=re.compile(r'又试|再试|试试|终于|这次|这回|总算|解决|好了|成功|收到|可以了|弄完|结果|搞定|修好|试了|进展|恢复|重新|报错|还是|还不行|改完|通知|出来了|通过了')
STOP=re.compile(r'我的|我|你的|这个|那个|其实|今天|昨天|明天|后天|周末|刚刚|一会儿?|马上|上次|之前|再来|还是|已经|又要|怎么|一直|这次|这回|后面|现在|感觉|刚才|终于|总算|但是|好像|开始|真是|有点|依然|后来|一下|还有|什么|一起|最近|可能|如果|不是|这么|自己|以为|好久|发了|打算|准备|以后|下次|一个|每次|这边|记得|提醒|不行|了|还没|是的|搞定|知道|好累|做完|还在|可以|就要|没法|真的|然后|不想|解决|好了|收到|出来|结果|看看|成功|失败|那件|试试|再试|这样|那样|起来|不太|觉得|完全|需要|应该|的话|不错|一点|突然|回去|反应|开心|比较|你|帮忙|希望|而且|一样|一遍|正常|刚好|遇到')
TOKEN=re.compile(r'[a-z][a-z0-9+_.-]*|[\u4e00-\u9fff]+',re.I)

def keys(text):
    out=set()
    for w in TOKEN.findall(STOP.sub(' ',text.lower())):
        if w.isascii():
            if len(w)>1:out.add(w)
        else:
            for n in (2,3,4):
                out.update(w[i:i+n] for i in range(len(w)-n+1))
    return out

def clean(s):
    return re.sub(r'\s+','',s).strip(PUNCT)

def occasion(s):
    s=re.sub(r'^(?:以后|下次|每次|到时候|如果|等到|等|我|再|要是|准备|打算|又要|要|在|去|想去|又|出门去|下回|哪天|到){1,9}','',s.strip(PUNCT))
    return re.sub(r'(?:的时候|时|之前|以前|前|的话|那天|了|就|记得|你|帮我|再|要|到时候|麻烦|一定|务必|请|记着|得){1,7}$','',s.strip(PUNCT)).strip(PUNCT)

LINK=re.compile(r'^(?P<cue>.{2,32}?)[，,]?(?:你|请|麻烦你|帮我|要|记得|一定要|记着|到时候|一定|就|别忘了|再|可得|先|还是|也|得|务必|，|,){0,6}(?:提醒我|叫我|跟我说一声|喊我)(?P<act>.{2,55})$')
CONDITION=re.compile(r'^(?P<cue>(?:以后|下次|下回|等我|到时候|如果我|每次|要是我|我下次|我以后).{2,26}?)(?:的时候|的话|时|之前|前|[，,])+(?:我|就|一定|要|记得|先|得|千万|可|必须|别忘了){1,6}(?P<act>.{2,44})$')
VAGUE=re.compile(r'那个|这个|时候|之前|下次|以后|下回|事情|记得|麻烦|提醒|等会|一会|今天|明天|后天|周[一二三四五六日天]|下周|买了|出门了|知道|但是|然后|别忘|别提|不去|不要|不用|不想|不准备|到了|到家|做完|结束|回来|分钟|小时|上午|下午|晚上|早上|[，,。；！？]|[0-9]|[点号日月]$')
@dataclass(frozen=True)
class Hook:
    kind:str
    turn:int
    cue:str
    subject:frozenset
    action:frozenset
    deadline:str=''

def infer(row):
    if row.role!='user':return None
    s=clean(row.text)
    if not 4<=len(s)<=126 or REPORT.search(s) or UNSAFE.search(row.text) or IDENTITY.search(s):return None
    if BLOCK.search(s) or re.search(r'[?？]|[吗么呢]$|测试|举例|比如|假如|假设',s):return None
    for pattern,kind in [(LINK,'requested'),(CONDITION,'intention')]:
        m=pattern.fullmatch(s)
        if not m:continue
        cue=occasion(m['cue'])
        act=m['act'].strip(PUNCT)
        if (2<=len(cue)<=12 and len(act)>=2 and not VAGUE.search(cue)
            and not re.search('不去|不用|不想|没有|取消|别再|收回|别去|不再|没去|如果没|不是|不打算|提醒我.*提醒我',s)
            and not re.search(r'[。；！]',s)):
            return Hook(kind,row.turn,cue,frozenset(keys(cue)),frozenset(keys(act)))
        return None
    book=booking(row)
    if book and book.op in ('book','plan'):
        return Hook('appointment',row.turn,book.name,frozenset(keys(book.name)),frozenset(),book.day)
    if PENDING.search(s) and not HYP.search(s) and len(s)<=88:
        root=keys(PENDING.sub(' ',s))
        if root:return Hook('open',row.turn,'',frozenset(root),frozenset())
    return None

def signal(query):
    s=clean(query)
    if not 2<=len(s)<=360 or UNSAFE.search(s):return 'skip'
    if BLOCK.search(s) or IDENTITY.search(s) or URGENT.search(s):return 'veto'
    if REPORT.search(s) or DISTRESS.search(s):return 'quiet'
    if HYP.search(s):return 'uncertain'
    if FINISHED.search(s) and not FUTURE.search(s):return 'past'
    if FUTURE.search(s):return 'preparing'
    return 'other'
