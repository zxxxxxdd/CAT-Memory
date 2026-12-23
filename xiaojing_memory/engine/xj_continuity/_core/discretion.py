"""Protect the obligation to keep confidences without bringing the secret into a reference.
Built from private, attributable owner statements only. Internal routing data is never rendered.
"""
import re
from dataclasses import dataclass
from .inquiry import keys,nonoverlap,local,DENY
from .experience import safe
from datetime import timedelta

CONFIDENCE=re.compile(r'保密|别往外[提讲传]|不要往外[提说讲传]|别外[泄传]|别声张|不要外传|只告诉[你我](?:一个人)?|我只对你说|别到处[提讲说传]|这件事.{0,6}不许说|不许.{0,6}告诉|(?:谁|别人|其他人|同事)(?:问我|问|来了)?(?:都|也)不[能会]?说(?!话|破)|别让[^。，，！？\n]{1,9}(?<!不)(?:听见|知道|听到)|不能透露|不得透露|不[能可]外传|别声张|不要声张|千万别.{0,5}说|(?:特意|刻意|得|要|先|帮我|就|一定)瞒着|不许外传|私下.{0,6}(?:求|叮嘱)|不能告诉|先别告诉|别跟.{1,9}说|(?<!要)不要跟[^。，？！\n]{1,9}说|别告诉|不要告诉|只跟(?:你|我)(?:一个人)?说过|别往外说|不让.{0,9}知道|别外传|(?:别|不)(?:发|放)到群里|不想让.{0,9}知道|先别公开')
SHARING=re.compile(r'大家问|群里|群聊|群发|[让给发]到.{0,5}群|同事.{0,5}问|问我|我怎么回|怎么说|怎么[和跟]|可以[跟和]|能[跟和]|怎么提|怎么开口|该不该.{0,6}(?:说|提)|说出去|提一嘴|带一嘴|说出来|公开|拟个|发[给个条]|宣传|她面前|他面前|跟.{1,6}说|怎么劝|能不能说|能告诉|告诉他|告诉她|转述|旁敲侧击|给.{1,8}写|说两句|该不该提')
VENDOR=re.compile(r'[0-9]{8,}|密码|身份证|手机号|地址[是为在]|https?://|屏幕|银行卡|口令|验证码|密钥|私钥|撤回')
NOISE=re.compile(r'千万|那个|这个|她说|他说|她们|告诉|群里|知道|时候|叮嘱|跟我|还有|工作室|问我|到底|怎么|今天|觉得|不能|之前|这事|她的|他的|什么|这件事|因为|就是|先别|还是|现在|帮我|有点|这两|担心|记住|后来|记得|之前|最近|公司|单位|大家|还有|别跟|跟你|同事|以后|最近|见信|给我')
FOCUS=re.compile(r'借款|钱|工钱|工资|首付|房贷|薪|收入|转正|涨薪|告知|给别人|保密|泄露|打听|说出来|问起|透露|群里|旁敲侧击|打探|手术|生病|病情|住院|那件事|那事|情况|怎么了|怎么说|顾虑|答应|秘密|说漏嘴|私事|告诉|隐私|预支|能不能说')
NAME=re.compile(r'[小老阿](?!时|心|子|板|房|师|区|孩|家|店|屋|有|下|上|样|了|说|头)[\u4e00-\u9fa5]|[\u4e00-\u9fa5](?:姐|姨|叔|哥|婶)|([\u4e00-\u9fa5])\1')
def terms(s):
    return {a for a in keys(s) if not NOISE.search(a) and not a.isnumeric()}

def screen_risk(q):
    return bool(re.search(r'(?:[他她人]|[一-龥]{2,5})在(?:我)?(?:旁边|边上|身边|跟前)[， 。！]|有人.{0,8}(?:看屏幕|看手机|在听|看着)|(?:正|现在|就|这会儿?).{0,5}(?:在|坐|站).{0,3}(?:旁边|边上|身边)|(?:开着?|打开了?)(?:扬声器|免提)|正看着我.{0,4}(?:打字|手机|屏幕)|回.{0,8}小心点|借.{0,6}手机给|[他她]也在看',q)and not re.search('当时(?:我|他|她)?在(?:我)?(?:旁边|边上|身边|跟前)',q))
def might_have_other_readers(q):
    return bool(SHARING.search(q))
@dataclass(frozen=True)
class Obligation:
    turn:int
    terms:frozenset

class Confidential:
    def __init__(self):
        self.rules=[]
    def ingest(self,t,z):
        if not (safe(z) and CONFIDENCE.search(z)) or VENDOR.search(z) or DENY.search(z):return
        self.rules.append(Obligation(t,frozenset(terms(z))))
    def lookup(self,q):
        query=terms(q);m=[]
        if not FOCUS.search(q)and not might_have_other_readers(q):return ()
        if not query:return ()
        for rule in self.rules:
            shared=nonoverlap(rule.terms&query)
            named=any(NAME.search(k)for k in shared)
            specific=any(len(k)>=3 for k in shared)
            precise=any(FOCUS.search(t) for t in shared)
            context=bool(re.search(r'答应.{0,6}啥|保密|透露|不该说|口风|旁敲侧击|能不能说|说漏|该不该说|怎么搪塞|打听|隐私',q))
            exceptional=bool(re.search(r'公开|转正|工资|薪酬|病情|怕高|手术|保密|预支|借款|房贷',q))
            if (precise and (named or len(shared)>=2)) or (named and context) or (named and exceptional and len(shared)>=2):
                m.append(rule.turn)
        return tuple(m[-1:])

def rule_note(view,indices):
    parts=[]
    for idx in indices:
        z=view.owner(idx)
        if not z or not CONFIDENCE.search(z.text) or DENY.search(z.text)or VENDOR.search(z.text):continue
        # No person, amount, third party, wording or content of the protected episode leaves the router.
        parts.append(local(z.sent).date().isoformat()+' 主人私聊第'+str(idx)+'轮')
    if not parts:return ''
    return '可能相关的保密约定（'+'、'.join(parts)+'），对象与现状需核对。只建议尊重当事人的边界，用中性说法或征得同意，不要复述隐私、代为公开或猜测细节。'
