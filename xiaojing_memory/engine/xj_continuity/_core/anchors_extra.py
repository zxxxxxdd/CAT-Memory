"""Context-sensitive joins. Addresses remain non-authoritative; an exchange must pass both ledgers."""
from __future__ import annotations
import re
from .memory_index import local,archive_ok,keys,uniq
from .interpret import (qrule,wanted,agree,exchange,CLOCK,CORRECTNOW,SPECIFIC_CLOCK,OPTIONS,
                      YES,screen_risk,choice,verify,add_pair,allowed)
from .proximity import habits,words,COMMON,facets,parts,DETAILS,MARKED
SETTING={
    'work': r'上班|早班|上工|值班|通勤|班前|打卡|出勤',
    'weekend': r'放假|周末|星期[六天日]|周[六日天]|休息日|假期|睡懒觉',
    'leave': r'出门|出发前|临走|离家|出发',
    'bed': r'睡觉|上床|熬夜|睡前|休息前|闭眼',
    'commute': r'下班|到家|回家|收工|班后',
    'wake': r'早上|叫醒|起床|早起|几点起|喊醒|醒了|明早|一早',
    'learn': r'上课|下课|培训|考试|学校',
    'meal': r'吃饭|饭点|吃药|药|用餐|早餐|空腹|饭[前后]|吃[东西了]|午饭',
    'clock': r'催我|提醒|不许催|叫醒|叫我.{0,4}起|喊醒|喊我一下',
    'name': r'称呼|外号|绰号|昵称|[叫喊]我.{1,6}(?:哥|姐|老师|叔|先生|同学)|名字|名儿|怎么称|咋称呼',
    'talk': r'主动找|联系|消息|来聊|找我聊|不聊天|别来找|打扰',
    'night': r'晚上|夜间|夜里|半夜|晚间|睡前|今晚|夜班',
}
def scenes(s):
    return {k for k,v in SETTING.items()if re.search(v,s)}
def conditions(q,request,answer):
    # Do not treat agreement about one activity as evidence about an unrelated one.
    ask=scenes(q);src=scenes(request+' '+answer)
    if 'name'in ask and 'name'not in src:return False
    if 'name'in src and 'name'not in ask and 'clock'in ask:return False
    for a,b in (('work','weekend'),('work','commute'),('work','bed'),('night','wake'),('weekend','work'),('wake','bed')):
        if a in ask and a not in src and b in src and b not in ask:return False
    specified=ask-{'clock','talk','leave','wake','night'}
    if specified and not (specified&src or ('clock' in ask and 'clock'in src and not src-{'clock','talk','leave','wake','night'})):return False
    if not (src&ask or words(q)&words(request+answer)):return False
    if re.search(r'不.{0,6}(?:用|叫|提醒)|口号|起名|朋友叫|那天你|你猜|我猜|他觉得|她觉得|上回你|你说过.{0,3}吗|你刚|我刚|玩笑|他说|她说|[“”「」]',request):return False
    if re.search(r'上次我|上回我|那天我|说的是|那天你|你刚才|你说你|你刚|[他她]觉得|那次|毕竟|你要是|要不|你看|你说你|从前|[吗呢]$',answer):return False
    return True
def follow(c,q,at,initial,ledger,protected=()):
    """A bounded extension of the candidate list with one eligible adjacent confirmation per question."""
    if not qrule(q) or wanted(q) or not ledger or not allowed(q):return None
    c.validate(at)
    candidates=[]
    for j,t in enumerate(initial[:9]):
        if t not in c.ok or t+1 not in c.ok:continue
        reply=exchange(c,q,t,ledger)
        if not reply or not conditions(q,c.rows[t].text,reply):continue
        if agree(c,t,c.ok)!=t+1:continue
        u=c.rows[t+1]
        if ledger(t+1)!=(t+1,u.sent,u.text,u.assistant):continue
        common=(words(q)&words(c.rows[t].text+reply))
        value=.65*(j<2)+1.7/(j+1)+min(1.6,len(common)*.25)+.82*len(scenes(q)&scenes(reply+c.rows[t].text))
        candidates.append((value,t))
    if not candidates:return None
    return max(candidates)[1]
def expand(c,q,at,initial,pool,ledger,protected=()):
    if len(pool)>120 or not set(initial)<=set(pool)<=c.ok:raise ValueError('outside prefix')
    t=follow(c,q,at,initial,ledger,protected)
    if not t:return list(pool),None
    u=t+1
    fixed=uniq(list(protected)+list(initial[:5])+[t,u])
    merged=uniq(list(pool)+[u])
    if len(merged)>120:
        candidates=[x for x in pool if x not in set(fixed)and x not in initial]
        if not candidates:return list(pool),None
        merged.remove(candidates[-1])
    if not set(fixed)<=set(merged)<=c.ok:raise ValueError('required source missing')
    return merged,t
