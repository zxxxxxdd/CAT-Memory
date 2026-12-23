"""Independent query paths and source-preserving evidence selection. No ID, answer or label as input.
The only other language model outputs used in this module are retrieval hints and numeric scores."""
from __future__ import annotations
import re,math,statistics
from collections import defaultdict
from dataclasses import dataclass
from .memory_index import (eligible,situation,keys,archive_ok,clean,SENSITIVE,SECONDARY,local,rrf,uniq,
    rankmap,neat,signals,EXPLICIT,MENTION,CHIT,AGG,TIMEQUERY,nonoverlap,link_strength,Calendar,top)
from .when import UNCERTAIN,HARD,calendar_hits,CLOSE
from .route import probes,CARRY
from .experience import Span,Plan,verify_packet
from .evidence import Packet
DATES=re.compile(r'星期|周[一二三四五六日天]|[年月日号]|早晚|后天|明天|前天|昨天|初[一二三四五六七八九十]')
MONETARY=re.compile(r'借|欠|垫|转账|报账|记账|费用|账单|钱|薪|工资|多少|块|百|十|万|租|月供|费用|付款|金额|报销|[1-9][0-9]')
FORMER=re.compile(r'第一次|最先|最初|当初|一开始|起先|刚开始|头一[次回]|最早|原先|起初')
BROAD=re.compile('好像|要不要|想给|打算|合适|你看|我想|怎么办|行吗|行不行|我该|值得|不太|没回|提醒|说什么|该不该|怎么说|怎么开口|选择|是不是|点什么|吃什么')
CONFIRM=re.compile(r'答应|约定|记错|当时|说好|决定|到底|记得|是不是|改成|过吗|什么来着|对不对|对吧|记不清|上次|好像|那次')
PREF=re.compile(r'只[有能吃喝用在]|习惯|从来|喜欢|不要|别老|不喜欢|不吃|不喝|害怕|过敏|不碰|拒绝|只限|一般|平时|常常|通常|现在|改变|改了|以后')
CORRECT=re.compile(r'改成|改到|改为|更正|纠正|以前.{0,8}现在|之前.{0,6}不对|不再|记错|搞错|说错|改口|重新|取消|以后|不是.{0,12}是|不算|后来|最后|作废')
FIRST=re.compile(r'我们|咱们|上次|那回|那个|之前|那次|以前|什么|时候|哪[个里天]|记得|那笔|一共|有没有|几[点个号日月]|发过|说过|提醒|答应|约|设定|当时|忘了|后来|过吗')
NEW_YEAR=re.compile(r'明年|月|周|星期|号|时间|日期|生日|到期|提醒|年前|后天|天后|什么时候|历|晚|过年')
ROUTE_LIMIT=120
CAP=12
BUDGET=4245
def qfeatures(q):
    return dict(ask=bool(EXPLICIT.search(q)),wide=bool(AGG.search(q)),once=bool(FORMER.search(q)),
                time=bool(TIMEQUERY.search(q)),everyday=bool(situation(q)),money=bool(MONETARY.search(q)),pref=bool(PREF.search(q)),
                tentative=bool(BROAD.search(q)),assertion=bool(CONFIRM.search(q)))
def prepare_queries(q,plan):
    original=neat(q)
    return [original]+probes(original,plan)
def unique_take(rows,n):
    return uniq(rows)[:n]

def make_paths(c,q,at,plan,baseline,semantic=None,with_cards=True):
    """Build independent raw lanes. Eligibility precedes every archive lookup."""
    c.validate(at)
    if not eligible(q):return {}
    orig,extra,ck=c.lexical(q,plan)
    old=baseline['v3']
    link=baseline['link']
    mod=baseline['model']
    def ok(rows):return [t for t in rows if t in c.ok]
    paths=dict(base=ok(old['used']),prior=ok(old['pool']),r1=ok(mod['raw'][:100]),lex=orig,exp=extra)
    if semantic:
        paths.update({k:ok(v)for k,v in semantic.items() if k not in ('cards','cardexp')})
    if with_cards:
        if semantic:
            ck=rrf([(ck,1.),(semantic.get('cards',[]),1.15),(semantic.get('cardexp',[]),.58)])[0]
        ck=[ci for ci in ck if ci<len(c.cards) and c.cards[ci].visible_at<=len(c.rows)]
        paths['ci']=ck[:55]
        paths['card']=uniq(t for ci in ck[:30]for t in c.cards[ci].ids)
    paths.update(c.situations.propose(c,q,at))
    due=c.day(q,at)
    paths['due']=[e.turn for score,e in due[:6] if score>=1.5]
    paths['due_info']=[(e.turn,round(score,2),e.word,e.conditional)for score,e in due[:6]if score>=1.5]
    supporters=[c.supplement(q,d) for d in due[:3]]
    paths['support']=uniq(t for j in range(10) for values in supporters for t in values[j:j+1])
    paths['fresh']=ok(range(len(c.rows),max(0,len(c.rows)-17),-1))
    paths['planned_days']=[]
    days=set(dt for dt,*_ in calendar_hits(q,local(at).date()))
    for dt in sorted(days):
        paths['planned_days'].extend(e.turn for e in sorted(c.cal.when.get(dt,()),key=lambda e:-e.score) if e.turn in c.ok)
    return paths

WEIGHTS={'base':.88,'prior':.68,'r1':.75,'lex':1.4,'exp':.8,'sem':1.25,'ctx':1.10,'sv':.6,
         'dialog':.85,'card':1.,'planned_days':.55,'series':.90,'pending':.61,'routine':.7}
def order(c,paths,q,arm='all'):
    skip=set()
    if arm=='raw':skip={'card','due','support','planned_days','exp','sv','r1'}
    if arm=='semantic':skip={'card','due','support','planned_days'}
    if arm=='dream':skip={'due','support','planned_days'}
    if arm=='nodream':skip={'card'}
    if arm=='onlytime':skip={'card','exp','r1','sv','sem','ctx','dialog'}
    if arm not in ('context','whole'):skip.update(('series','routine','pending'))
    if arm in ('context','whole') and c.density()>.75 and not paths.get('counted'):skip.update(('routine','series'))
    if arm=='context':skip.add('card')
    lanes=[(paths[k],weight*(1-.82*c.density() if k in ('pending','series','routine') else 1.)) for k,weight in WEIGHTS.items() if k in paths and k not in skip]
    rank,w=rrf(lanes,15)
    eligible_q=situation(q)
    proposed=[]
    # Reserve places in the working pool only. The final packet is selected independently.
    for name,n in [('base',12),('sem',13),('ctx',9),('dialog',8),('card',14),('lex',12),('exp',7),
                   ('sv',6),('fresh',12),('due',5),('support',12 if eligible_q else 2),('planned_days',4),('series',14 if paths.get('counted')else 6),('pending',4),('routine',5)]:
        if name not in skip:proposed.extend(paths.get(name,[])[:n])
    seeds=uniq(rank[:10]+(paths.get('due',[])[:3]if 'due'not in skip else []))
    nb=uniq(t for s in seeds for t in c.nearby(s,2))
    related=[]
    if 'card' not in skip:
        for t in seeds:
            for ci in sorted(c.byturn.get(t,())):
                related.extend(c.cards[ci].ids)
    # Keep candidate allocation bounded even across long histories.
    allp=uniq(proposed+related[:14]+nb[:13]+rank+nb)
    return allp[:ROUTE_LIMIT],w

def index_case(c,q,at,plan,base,semantic=None):
    if not eligible(q):return {'paths':{},'pools':{},'work':[]}
    paths=make_paths(c,q,at,plan,base,semantic)
    pools={}
    for arm in ['raw','semantic','nodream','dream','all','context','whole']:
        u,_=order(c,paths,q,arm)
        assert len(u)<=ROUTE_LIMIT and set(u)<=c.ok
        pools[arm]=u
    # Individual experimental arms only consume their own 120. Score the overlap once.
    work=uniq(u for pool in pools.values()for u in pool)
    return dict(paths=paths,pools=pools,work=work)

def rank_text(c,t):
    return c.doc(t)
TASK='Find prior messages relevant to the current personal conversation. A record should materially inform the reply, including a prior promise, constraint, preference, change, reason or outcome concerning the subject, even if implicit.'
def rerank_pairs(c,q,case):
    return [(TASK,q,rank_text(c,t))for t in case['work']]
