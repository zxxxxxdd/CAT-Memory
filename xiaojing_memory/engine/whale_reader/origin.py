"""Optional same-turn dialogue view, only for questions asking what the assistant said or wrote.
Read second party only when a verified same-turn response is available. No clubbing the two speakers.
Separate public pair corpus by construction; never presume the sender of a legacy summary.
"""
import re,json,hashlib
from dataclasses import replace
from datetime import timedelta
from .memory_index import local,eligible,archive_ok,keys
from .assembly import overlap,meaningful,SPECIFIC,DECIDED
from .discretion import CONFIDENCE,screen_risk
from .terse import MARK,valid
from .retrieval import CAP,BUDGET

ADD='末项如有“当时助手”只证明助手说过什么，不证明主人做过、同意或事情属实。创作里的设定和现实要分开。'
ASK_WRITER=re.compile(r'你(?:当时|原先|原来|上次|之前|顺嘴|曾经|好像|那天|到底|自己|最后|后来|一直|那会儿?)?(?:还|有|说要|说过要)?(?:答应|承诺|提议|猜|跟我说|回的|劝我|建议|提醒了|让[我他她]|(?:帮我|给我)?写的|说过|给过|交齐|说的|欠我|写了|写过|说要|给我提)|你.{0,7}(?:和我约|记得提醒|补给我的|劝过我|提醒了我|怎么回的)|之前.{0,15}你.{0,6}(?:编|写|讲|补)|(?:我让你|之前让你).{0,9}(?:写|讲|起名|编)|按(?:照)?之前.{0,6}写|你还欠|我有没有跟你说过|你别又瞎猜')
CREATIVE=re.compile(r'(?:接着|继续|上回|上次|之前|咱(?:俩|们)?).{0,12}(?:编|讲的|写的|创作|故事|小说|设定|情节)|设定|编[的到过了个]|故事里|续写|续上|[那这]段.{0,6}(?:写完|续上|续写|编到|记得)|(?:写到|讲到|编到)哪')
WRITES=re.compile(r'写好|给你写|答应|交给|发过|我帮|我替|给你补|文案|先给你|写给|接着|故事|设定|还欠|说过|记下|提醒|承诺|我会|约定|我猜|我以为|那我就')
def wanted(q):
    return bool(eligible(q) and not screen_risk(q) and not CONFIDENCE.search(q) and (ASK_WRITER.search(q) or CREATIVE.search(q)))
def speaker_record(turn,reply):
    return {'当时助手':reply}
def verified_reply(c,ledger,t):
    # Must match independent, same-turn source fields. Never infer speaker from vocabulary.
    if not ledger or t not in c.ok:return ''
    record=ledger(t)
    if not record or not isinstance(record,tuple) or len(record)!=4:return ''
    row=c.rows[t]
    if record!=(t,row.sent,row.text,row.assistant):return ''
    answer=row.assistant
    if not answer or not archive_ok(answer) or CONFIDENCE.search(answer):return ''
    return answer
def classify(c,t,q,answer,index,core):
    focus=meaningful(keys(q))
    text=c.rows[t].text
    a=overlap(c,focus,meaningful(keys(answer)))
    b=overlap(c,focus,c.tok[t])
    quality=2.*(t in core)+min(2.,.37*a)+min(2.,.35*b)+1.7*bool(WRITES.search(answer))
    quality+=.7*bool(SPECIFIC.search(answer))+.25*bool(DECIDED.search(text))
    quality+=.64*bool(CREATIVE.search(q)and (CREATIVE.search(text) or a>2.))
    quality+=1.45/(1+index*.5)
    return quality
def decode(line):
    a=json.loads(line)
    if not isinstance(a,list)or len(a)not in (4,5,6):raise ValueError('line')
    return a
def rebuild(a):
    return json.dumps(a,ensure_ascii=False,separators=(',',':')).replace('\u2028','\\u2028').replace('\u2029','\\u2029')
def verify_dialogue(c,db,a,view,p,meta,q,ledger):
    if not db.allowed(a)or view is None or view.db is not db or db.incomplete or view.version!=db._version:return False
    if not meta.get('replies'):return valid(view,p)
    if not wanted(q) or len(p.system_reference)>BUDGET or len(p.spans)>CAP:return False
    lines=p.system_reference.split('\n')
    if len(lines)!=2+len(p.used_turns)or lines[0]!=MARK+ADD:return False
    restored=[MARK,lines[1]];replies=[]
    for line,t in zip(lines[2:],p.used_turns):
        z=decode(line)
        if isinstance(z[-1],dict):
            reply=verified_reply(c,ledger,t)
            if not reply or z[-1]!=speaker_record(t,reply):return False
            replies.append(t);z.pop()
        restored.append(rebuild(z))
    reverted=replace(p,system_reference='\n'.join(restored))
    return replies==meta['replies']and valid(view,reverted)and len(replies)<=5 and set(replies)<=set(p.used_turns)
def supplement(p,meta,c,db,a,view,q,ledger):
    if not wanted(q) or not p.spans or not ledger or not db.allowed(a) or not view or view.db is not db:return p,meta
    if not valid(view,p):raise ValueError('bad owner quotes')
    rows=p.system_reference.split('\n')
    if rows[0]!=MARK:return p,meta
    # No previously selected utterance is cut to make room for another speaker.
    core=set(meta.get('core',p.used_turns[:3]))
    proposals=[]
    for j,t in enumerate(p.used_turns):
        answer=verified_reply(c,ledger,t)
        if not answer:continue
        value=classify(c,t,q,answer,j,core)
        if value>=3.9 or (j<2 and value>=3.0):
            proposals.append((value,j,t,answer))
    enriched=set()
    room=BUDGET-len(p.system_reference)-len(ADD)
    for v,j,t,reply in sorted(proposals,key=lambda z:(-z[0],z[1])):
        candidate=rebuild([*decode(rows[j+2]),speaker_record(t,reply)])
        cost=len(candidate)-len(rows[j+2])
        if cost>room:continue
        room-=cost;rows[j+2]=candidate;enriched.add(t)
        if len(enriched)>=5:break
    if not enriched:return p,meta
    rows[0]+=ADD
    p2=replace(p,system_reference='\n'.join(rows))
    m2=dict(meta,replies=[t for t in p.used_turns if t in enriched])
    if not verify_dialogue(c,db,a,view,p2,m2,q,ledger):raise ValueError('unverified reply')
    return p2,m2
