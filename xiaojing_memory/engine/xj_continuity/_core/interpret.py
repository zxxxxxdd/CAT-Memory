"""Read calendar references in original quotations and guard role, speaker and tense.
This layer makes no commitments. It has no timetable scheduler or persistent state.
"""
from __future__ import annotations
import re,json
from dataclasses import replace
from datetime import date,timedelta
from .memory_index import local,archive_ok,uniq,keys,eligible
from .origin import (supplement,wanted,verified_reply,verify_dialogue,classify,ADD,MARK,decode,rebuild,speaker_record)
from .assembly import (calendar_tag,meaningful,overlap,Plan,Span,Packet,SPECIFIC,CONFIRM,CORRECT,FORMER,WANT_DATE)
from .retrieval import CAP,BUDGET
from .terse import deliver,valid,PLAIN
from .discretion import rule_note,CONFIDENCE,screen_risk,might_have_other_readers
from .perspective import allowed
from .combine import stamp

# Civil-time anchors remain independent of the memory-day convention.
WEEK='一二三四五六日'
REL={'大前天':-3,'大后天':3,'前天':-2,'前晚':-2,'昨天':-1,'昨日':-1,'昨晚':-1,'昨儿':-1,'今早':0,'今天':0,
     '今晚':0,'今日':0,'明天':1,'明儿':1,'明早':1,'明晚':1,'后天':2}
OFF={'上上':-2,'上':-1,'下':1,'下下':2,'本':0,'这':0}
EXACT=re.compile(
 r'(?P<week>(?P<prefix>上上|下下|上|下|这|本)(?:个)?(?:星期|周|礼拜)(?P<dow>[一二三四五六日天]))|'
 r'(?P<month>(?P<dir>上上|下下|上|这|本|下)个?月(?P<day>[0-9一二三四五六七八九十廿]{1,3})[日号])|'
 r'(?P<ago>(?<![\d一二三四五六七八九十百千万零两])(?P<old>[0-9一二三四五六七八九十]{1,3})天(?:之|以)?前)|'
 r'(?P<relative>'+'|'.join(REL)+r')')
RETRO=re.compile(r'哪天|哪一[天日]|哪[一几]?[年月]|是哪|几[月号日周天]|星期几|周几|礼拜几|日期|几时|什么时候|日历|最近.{0,10}一次|当天|时间|日子|过了多久|多久了|先后|时间线|具体.{0,4}天|多少天|记账|承诺|几次')
PAST=re.compile(r'去年|前一[年天]|那一?[天年]|那时候|当[时年天]|那会儿|上一次|上次|本来|随口一说|那阵|大约|大概|要是|假设|如果|早就|那个时候|差不多|好像|可能|似乎|那时|他当时说|回忆里|梦见|昨天说的|打个比方|小说里|故事里|记错成|误以为')
NEGATIVE=re.compile(r'过|再过|没到|每个|过去|以后|之前|那是|那[次回]|那是我|当时|前[后边]|别到')
NAMES=re.compile(r'简称|外号|昵称|名字|叫法|称呼|叫我|喊我|叫你|喊你')
CLOCK=re.compile(r'提醒|来找我|主动.{0,5}(?:消息|联系)|喊我|催我|打扰我|叫我|叫醒我|找我聊|别吵|跟我聊|给我发(?:条|个|消息)')
RECALL_ACTION=re.compile(r'(?:你|咱俩|咱们).{0,14}(?:提醒我|来找我|打扰我|叫我|喊我|主动找|催我|叫醒|给我发|怎么(?:叫|喊|称呼)|找我聊)|(?:现在|之前|关于|原来|说好|约好).{0,6}(?:提醒|规矩|称呼|喊我|叫我)|提醒我的方式')
SPECIFIC_CLOCK=re.compile(r'半小时|分钟|[一二三四五六七八九十\d]+点|提醒.{0,5}次|只.{0,3}一次|不再|不打扰|休息日|[周星]期?[一二三四五六日末]|放假|假期|叫你|喊你|称呼|出门前|上班前|下班后|工作日|不主动|催')
YES=re.compile(r'(?:好(?:的|啊|嘞|呀|哒)?|同意|没错|确实|对(?:的|呀|啊|了就是这个)?|嗯+|可以|行(?:啊|呀)?|就这样(?:吧|定了)?|按这个来|没问题|知道了|是的|明白了)[~～。！.!\s]*')
OPTIONS=re.compile(r'还是.{0,20}[吗呢？?]|要么|或者|选哪|二选一|还是.{0,6}也|一是|二是|打个比方|举例|[？?]|假如|要不然|[“”「」]|你猜|[他她]说|发给他|可能|如果|开玩笑')
ASK_WIDE=re.compile(r'一起|一共|总共|合计|借出去的|[共总]有|几[次本份件笔天回封段]|全[都部]|哪些|先后|每一|各[自是]|分别|谁还|谁欠|盘点|对账|理[理一]|手头.{0,8}账|完整|都.{0,6}了谁')
VERIFYNOW=re.compile(r'记得|没错|是吧|对吧|是不是|那笔|我以为|我记成|照[这那]|好像|来着|多少|记混|算一算|还[款钱]|[一二三四五六七八九十百千万\d]{1,}[万百千]')
CORRECTNOW=re.compile(r'说错|纠正|改口|我更正|更正一下|记错|说反|搞反|作废|改成|推翻|全错|重来|先不算|原来.{0,16}现在|之前.{0,16}不对')
NEWCLAIM=re.compile(r'刚刚|刚才|今天刚|才收到|这次改|改成|刚[刚才又]?说|刚表示|新消息|更新一下|更正一下|我刚|重新|从现在开始|我改主意|这次要|后来又')
NUM=re.compile(r'(?:[零〇一二三四五六七八九十两百千万\d]+(?:[.,点]\d+)?)(?:[元块名条岁次封斤箱袋页公里分个]|小时|公斤|万元|分钟|百|千|万)')
def cn(s):
    if s.isdigit():return int(s)
    if s.startswith('廿'):s=s.replace('廿','二十',1)
    if len(s)>3 or not re.fullmatch('[一二三四五六七八九十]+',s):return 0
    if '十' not in s:return '〇一二三四五六七八九'.index(s) if len(s)==1 else 0
    if s.count('十')!=1:return 0
    a,b=s.split('十')
    if len(a)>1 or len(b)>1:return 0
    return 10*(cn(a)if a else 1)+(cn(b)if b else 0)
def dates_of(text,source):
    """Only explicit relative tokens. No nearest-week guessing or arbitrary time for an unqualified weekday."""
    ref=local(source).date()
    for m in EXACT.finditer(text):
        left=re.split(r'[。！？!?；;\n]',text[:m.start()])[-1]
        right=text[m.end():m.end()+10]
        if PAST.search(left[-22:]) or re.search('(?:说|讲|写|发|问|提到|告诉我)[的过了]?[，,:： ]?$',left[-9:]):continue
        if re.search(r'["“「‘]|年[初末]|毫无疑问是',left) or re.search(r'大[前后]$|[上下个每]$|农历|阴历|前天|每个|以前|过了$',left[-5:]):continue
        if re.match(r'前后|左右|那时|[一二三四五六七八九十]+[年个月]|[\d号楼栋室]|后的第|交替|(?:说|写|讲|提到|告诉|问)(?:过|的|了|[：:])',right):continue
        try:
            if m['week']:
                wd=WEEK.index(m['dow'].replace('天','日'))
                dest=ref+timedelta(days=7*OFF[m['prefix']]+wd-ref.weekday())
            elif m['month']:
                y,m0=divmod(12*ref.year+ref.month-1+OFF[m['dir']],12)
                dest=date(y,m0+1,cn(m['day']))
            elif m['ago']:
                days=cn(m['old'])
                if not 1<=days<=100:continue
                dest=ref-timedelta(days=days)
            else:
                if re.match(r'(?:的)?(?:昨天|明天|后天|前天)',right) or re.search(r'(?:昨天|明天|后天|前天)的?$',left):continue
                dest=ref+timedelta(days=REL[m['relative']])
        except (ValueError,OverflowError):continue
        yield m[0],dest,m.start()
def asof(c,t,q):
    if not RETRO.search(q):return []
    z=c.rows[t]
    hits=list(dates_of(z.text,z.sent))
    if not hits:return []
    qs=meaningful(keys(q))
    def weight(e):
        seg=z.text[max(0,e[2]-25):e[2]+52]
        return overlap(c,qs,meaningful(keys(seg)))+.9*bool(EXACT.fullmatch(e[0])['week'])
    return uniq(a+'→'+d.isoformat()+'周'+WEEK[d.weekday()] for a,d,_ in sorted(hits,key=weight,reverse=True))[:2]
def qrule(q):
    a=re.sub(r'\s+','',q)
    return bool(allowed(q)and RECALL_ACTION.search(a) and not screen_risk(a) and not might_have_other_readers(re.sub('怎么提醒我','',a)) and not CONFIDENCE.search(a)
           and not re.search('给[他她们]|问我|转发|帮我告诉|给别人|叫我说|叫我去',a))
def permission(q):
    return bool(allowed(q)and (wanted(q)or qrule(q)))
def agree(c,t,available):
    if t not in c.ok or t+1 not in available or t+1 not in c.ok:return None
    first,second=c.rows[t],c.rows[t+1]
    if not 0<=(local(second.sent)-local(first.sent)).total_seconds()<=300:return None
    if not YES.fullmatch(second.text.strip()) or OPTIONS.search(first.assistant) or re.search(r'还是(?:早|晚|星期|周|下|明|中午|晚上|[一二三四五六七八九十0-9])|也能|任选',first.assistant):return None
    return t+1
def exchange(c,q,t,ledger):
    # Only an exact, authenticated paired assistant message about an existing arrangement in dialogue.
    if not qrule(q) or not ledger:return ''
    r=verified_reply(c,ledger,t)
    if not r or len(r)>180 or not SPECIFIC_CLOCK.search(r):return ''
    raw=c.rows[t].text
    if not CLOCK.search(raw) or not (CLOCK.search(r)or re.search('提一次|催|叫你|找你|喊你',r)):return ''
    same_action=any(re.search(z,q) and re.search(z,raw+r) for z in (r'提醒|催我|叫醒|喊醒',r'称呼|怎么叫|喊我|喊你',r'找我|找你|打扰|主动.{0,5}消息'))
    if not (set(keys(raw+r))&set(keys(q)) or same_action) or re.search('说来听听|我猜|打个比方|可能|如果|假设|要不|他让|她让|他说|她说|[？?]',r):return ''
    return r
def choice(c,q,at,used,candidates,ledger,due):
    """One short agreement can replace a low priority tail. If either end is missing, no agreement is inferred."""
    if not qrule(q) or wanted(q) or not ledger:return list(used),{}
    pool=set(candidates)
    for t in used[:7]:
        r=exchange(c,q,t,ledger)
        if not r:continue
        a=agree(c,t,pool)
        if a is None:continue
        x=c.rows[a]
        if ledger(a)!=(a,x.sent,x.text,x.assistant):continue
        revised=uniq(list(due)+list(used[:3])+[t,a]+list(used))
        return revised[:CAP],{t:a}
    return list(used),{}
def style(q,at,due,privacy,state='none',compact=False,dialogue=False):
    short=re.sub(r'\s+','',q)
    notes=['现在'+stamp(at)+'。以下按相关度排列。先想这句话和以前哪段经历有关，用有把握的细节直接回答。']
    if privacy:notes.append(privacy)
    if not qrule(q) and might_have_other_readers(short):
        notes.append('给其他人看的话先顾及当事人的边界，答应不说的内容不要复述或暗示，分别给本人建议和对外说法。')
    if due:
        notes.append('有日期可能落在今天。先接眼前的话，再提醒今天确认到期、没取消的要事，具体到人、时间、要做和要带的东西。别把其他日期催成今天。')
    if not due and RETRO.search(short):
        notes.append('区分发言当天和所说的事发生那天。按原话所在的公历日核算相对时间，明确日期和星期。')
    if dialogue:
        notes.append('分清这边当时的提议、对方紧跟着的回应及后续变化。不能据此断言实际发出或已完成。')
    if NUM.search(short) or VERIFYNOW.search(short) or state=='premise' or state=='conflict':
        notes.append('核对当前话里的前提、数字和对象。旧事若记岔，先点明具体差异，再根据正确细节作答，勿虚构另一笔来兼容。' if not NEWCLAIM.search(short) else '分清刚得到的新消息和原有的旧记录。')
    if ASK_WIDE.search(short) or state=='series':
        notes.append('逐项核对名称、日期、具体数额和结果，列清再算。同一件的复述不能重复计。')
    if FORMER.search(short):notes.append('问最初就交代当初和后来的变化。')
    if state in ('story','revision') or re.search('设定|故事|编的|后来|更正|改了|状态|说定',short):
        notes.append('核对后来改口，先交代最新有效版本，再说最初与变化。虚构设定与现实分开。')
    if state=='condition' or qrule(q):notes.append('说清约定的适用条件、具体时段和例外。分清临时要求与平时。')
    if state=='promise':notes.append('查清谁答应谁、怎么约的，截止时间和最后实际办到了哪一步。')
    if not compact:notes.append('遇到现在的打算、建议或决定，主动带出过去那件事的具体人、原因、关键数字或后来结果，并说这次怎么做。避免只讲常识，也别堆无关旧事。')
    notes.append('原话能确认的别含糊，没记到的部分如实说。别把猜测和计划说成结果。用日常口吻，不提编号。')
    return ''.join(notes)

def evidence_tags(c,t,q,tag,exceptions):
    extra=[]
    if t not in exceptions and not '→'in tag:
        dated=asof(c,t,q)
        if dated:extra.append('按发言日推算 '+ '，'.join(dated)+'，现状未核')
    raw=c.rows[t].text
    if CORRECTNOW.search(raw)and (VERIFYNOW.search(q)or ASK_WIDE.search(q) or FORMER.search(q)):
        if '更新' not in tag:extra.append('可能有改口，先核对对象')
    if not extra:return tag
    return '，'.join(([tag]if tag!=PLAIN else [])+extra)

def verify(c,db,a,view,p,meta,q,ledger):
    """Verify the two sources and the adjacent acknowledgement. The latter is not proof of execution."""
    if not db.allowed(a) or not view or view.db is not db or db.incomplete or view.version!=db._version:return False
    if not set(meta.get('due',()))<=set(p.used_turns):return False
    if not meta.get('confirmed_pairs'):return verify_dialogue(c,db,a,view,p,meta,q,ledger)
    if not qrule(q) or wanted(q) or not ledger or len(p.spans)>CAP or len(p.system_reference)>BUDGET:return False
    if len(meta['confirmed_pairs'])!=1 or not meta.get('replies') or len(meta['replies'])!=1:return False
    t=meta['replies'][0]
    if meta['confirmed_pairs']!=[[t,t+1]] or t not in p.used_turns:return False
    if agree(c,t,set(p.used_turns))!=t+1:return False
    r=exchange(c,q,t,ledger);z=c.rows[t+1]
    if not r or ledger(t+1)!=(t+1,z.sent,z.text,z.assistant):return False
    lines=p.system_reference.split('\n')
    if len(lines)!=2+len(p.used_turns) or lines[0]!=MARK+ADD:return False
    j=2+p.used_turns.index(t)
    fields=decode(lines[j])
    if fields.pop()!=speaker_record(t,r):return False
    for u in (t,t+1):
        x=view.owner(u)
        if not x or c.rows[u].sent!=x.sent or c.rows[u].text!=x.text:return False
    lines[0]=MARK;lines[j]=rebuild(fields)
    return valid(view,replace(p,system_reference='\n'.join(lines)))

def add_pair(c,db,a,view,q,p,meta,ledger,pair):
    if not pair:return p,meta
    t,u=next(iter(pair.items()))
    if not {t,u}<=set(p.used_turns):return p,meta
    reply=exchange(c,q,t,ledger)
    if not reply:return p,meta
    parts=p.system_reference.split('\n')
    j=2+p.used_turns.index(t)
    parts[0]+=ADD
    parts[j]=rebuild([*decode(parts[j]),speaker_record(t,reply)])
    candidate=replace(p,system_reference='\n'.join(parts))
    newmeta=dict(meta,replies=[t],confirmed_pairs=[[t,u]])
    if not verify(c,db,a,view,candidate,newmeta,q,ledger):return p,meta
    return candidate,newmeta

def polish(c,db,a,view,q,at,p,meta,pool,ledger,mode='read'):
    """Reinterpret the very same complete turns. Never import a new claim from a model.
    read=explain only, brief=focused phrasing, dates=older note with corrected dates.
    """
    if not db.allowed(a):return Packet('denied',''),{}
    if not view or view.db is not db or db.incomplete or view.version!=db._version or view.at!=local(at):return Packet('stale',''),{}
    if not allowed(q):return Packet('quiet',''),{}
    if not p.spans:return p,meta
    if mode not in ('read','brief','dates','point'):raise ValueError('mode')
    if not valid(view,p) or not set(p.used_turns)<=set(pool):raise ValueError('input quotations')
    c.validate(at)
    used=list(p.used_turns);tags={s.turn:s.tag for s in p.spans}
    due=meta.get('due',[])
    if not set(due)<=set(used):raise ValueError('missing deadline')
    # Only one short reply can move into the final references; if it cannot be
    # independently verified, fall back to the exact original selection.
    revised,pair=choice(c,q,at,used,pool,ledger,due)
    privacy=rule_note(view,c.obligations.lookup(q))
    old_note=p.system_reference.split('\n')[1]
    variants=[(revised,pair),(used,{})] if pair else [(used,{})]
    for ids,links in variants:
        spans=[]
        for t in ids:
            msg=view.owner(t)
            if not msg or t not in c.ok or c.rows[t].text!=msg.text or msg.sent!=c.rows[t].sent or not archive_ok(msg.text):
                raise ValueError('quotation mismatch')
            tag=evidence_tags(c,t,q,tags.get(t,PLAIN),set(due))
            spans.append(Span(t,0,len(msg.text),tag))
        for compact in ([True] if mode in ('point','brief','dates') else [False,True]):
            dialog=bool(links or wanted(q))
            note=style(q,at,due,privacy,meta.get('angle','none'),compact,dialog) if mode!='dates' else old_note
            if mode=='point':
                # Put salience cues on fields, never supply a candidate answer.
                signposts=uniq([u for u in meta.get('core',()) if u in ids and u not in due])[:3]
                if signposts:note+='优先对照第'+'、'.join(map(str,signposts))+'轮原话，再看有无漏项或后续改口。线索可能无关。'
                if not VERIFYNOW.search(q) and not ASK_WIDE.search(q):
                    note+='当对方聊眼前的事，想想哪段经历会改变这次的做法，说出那件事和影响。'
            pkt=deliver(db,view,a,at,Plan('selected',note,tuple(spans),True),BUDGET,CAP,required=ids)
            if not pkt.spans:continue
            m=dict(meta,reader=mode)
            if links:
                pkt,m=add_pair(c,db,a,view,q,pkt,m,ledger,links)
                if not m.get('confirmed_pairs'):continue
            elif wanted(q):
                pkt,m=supplement(pkt,m,c,db,a,view,q,ledger)
            if not verify(c,db,a,view,pkt,m,q,ledger):raise ValueError('unverified read')
            return pkt,m
    return supplement(p,meta,c,db,a,view,q,ledger)
