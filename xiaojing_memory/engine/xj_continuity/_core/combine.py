"""Evidence selection at the end of a bounded follow-up. Does not parse labels/questions elsewhere.
One pass nominates sources. One more can look for supporting context or disconfirm the leading idea.
Every quote has to re-resolve through the authorized archive before it can be used.
"""
import sys,json,math,re,time,os
from pathlib import Path
from collections import defaultdict
from .reconsider import stamp
from .followup import (AGG,CARRY,COUNT,SPECIFIC,STATUS,VERIFY,archive_ok,eligible,info,keys,local,meaningful,overlap,rankmap,tick,uniq)
from .assembly import (candidates,pick,confidence,calendar_tag,note_for,DIRECT)

from .assembly import Span,Plan,Packet,SHORT
from .retrieval import CAP,BUDGET
from .discretion import rule_note,might_have_other_readers
from .terse import deliver,valid
from .emit import binding
from dataclasses import replace
from .origin import supplement,verify_dialogue
from datetime import timedelta

# These are validation dimensions, never assertions about an event or person.
NOTES={
    'series':'按人、物和日期逐笔梳理，复述只算一次。列清每项的数和来由，再按要求给合计或先后。区分已做、未做和没有回音。',
    'analogy':'先想哪段往事最能解释对方为什么现在这么说。若有具体关联，像熟人一样主动点出那次经历和结果，再给贴合当下的反应，别只给通用建议。',
    'promise':'找出先前答应的具体内容、对象、截止时间和后续。约好、做到、对方确认是三件事，有约没结果就明说，别替人下结论。',
    'revision':'按时间核对最初怎么说、后来更正或进展、最后能确定哪一步。若不同说法互相冲突又没有明确更正，点明两边和日期，不能自行选定其一。',
    'condition':'先核对当时的限制、期限和例外现在是否仍适用。具体说出适用条件，不能把例外变成常规，也不能把临时要求延长。',
    'premise':'先核对用户刚说的细节。若与此前明确记录相符，直接说清关键事实。若有出入，先纠正具体项，再据正确版本回答，别沿用不符的版本做计算或提议，也别虚构另一件事圆场。',
    'boundary':'考虑对方之前要求的分寸和保密承诺。区分对本人说和准备转给别人的话。别让转述泄露私事，没必要时不要提及秘密的内容。',
    'story':'辨清这是当时一起设想的内容还是现实经历。按当时定下的人和细节回答，别把创作当真人真事，也别补写未知的情节。',
    'simple':'结合能核实的具体经过和细节回应。只回答被问到的各部分。',
    'none':'有直接证据才用，别为呼应而硬套旧事。'}
LAST='原话能确定的直接说，缺的部分直说没记到。新的猜测、提议或现在问法里的前提不能当历史。别虚构动机、过程和结果。自然简洁地接话，不展示检索过程或轮号。'
def angle_notes(q,at,focus,due,selected,view,statement=''):
    when=local(at)
    angle=focus['angle']if focus else 'none'
    count=bool(AGG.search(q) or COUNT.search(q))
    verify=bool(VERIFY.search(q) or SPECIFIC.search(q))
    note=['现在是'+stamp(at)+'。参考按相关度列出，先核对同一个人、同一件事。解读“明天、下周”等用各自发言当天，不用记忆日。']
    if due:
        note.append('有日期可能正好落在今天。核对原话、是否有改期和条件。若今天有确切约定或到期的事，先接眼前这句话，再顺口提到具体人物、事情、时间和要紧细节。几件独立的要事别混在一起。不提前催其他日子的事，不推断做完没有。')
    if count or angle=='series':
        note.append(NOTES['series'])
    if verify or angle=='premise':
        note.append(NOTES['premise'])
    if angle in ('condition','promise','revision','boundary','story','analogy'):
        note.append(NOTES[angle])
    elif not count and not verify and not due:
        note.append(NOTES['analogy'])
    if re.search('最早|当初|第一次|最初|一开始|原本|原来',q):
        note.append('问哪一次就找哪一次。最早看到的记录未必就是第一次，区分当时和后来。')
    if re.search('什么时候|几[月号日]|哪天|多少天|农历|阳历|阴历|日期|哪一天|几天|星期几|周几|当时',q):
        note.append('说清原来的说法和能算清的具体日期，发言日与事情发生日可能不同。')
    if might_have_other_readers(q) and angle!='boundary':
        note.append(NOTES['boundary'])
    if statement:note.append(statement)
    note.append(LAST)
    return ''.join(note)
def rating(c,t,rawscore,toppos,rr,recalled,lookrank,extra,boost,kp,seen,similarity,growth):
    value=.61*rawscore+1.45*tick(toppos,6)
    if rr is not None:value+=.7*tick(rr,5)
    if t in recalled:value+=recalled[t]
    if t in seen and t not in recalled:value-=.47
    if not math.isfinite(value):raise ValueError('nonfinite')
    if kp:value+=min(2.05,kp*.33)*boost
    if lookrank:
        value+=(2.14*tick(lookrank,5)+.4)*boost
    if growth and similarity>=3.6:value+=min(.6,.095*similarity)
    return value

def choose(c,q,at,case,orig,src_arm,kind,rr=None,variant='focus'):
    """pin and chase differ only in the refreshed search. Both rerank within 120 candidates."""
    d=case['expansion']
    pool=case['pools'][kind]
    base=orig['pools'][src_arm]
    if not set(pool)<=c.ok or len(pool)>120 or len(pool)!=len(set(pool)):raise ValueError('pool')
    if not set(d['anchors']+d['also'])<=set(d['considered'])<=set(base):raise ValueError('plan')
    assert case['stage1']==binding(orig)
    assert set(base)==set(d['original'])
    assert case['cut']==orig['cut']==len(c.rows)and case['revision']==orig['revision']
    assert all(1<=t<=case['cut'] for t in case['work'])
    paths=case['paths']
    assert paths==orig['paths']
    val,cal,detail,supp=candidates(c,q,at,paths,base,src_arm,rr)
    first,_,_,reason=pick(c,q,at,paths,base,src_arm,rr)
    toppos=rankmap(first)
    due={t:(word,cond) for _,t,word,cond in cal}
    seen=set(d['considered'])
    assert seen<=set(pool)and set(due)<=set(pool)
    weight={t:(7.9-j*.41) for j,t in enumerate(d['anchors'])}
    weight.update({t:(4.9-j*.4) for j,t in enumerate(d['also'])})
    if variant=='soft':weight={t:v*.58 for t,v in weight.items()}
    if variant=='pin_only':weight={t:v*1.25 for t,v in weight.items()}
    boost=.0 if variant=='pin_only'else (1.35 if variant=='bridge'else 1.)
    rawkeys=meaningful(keys(q))
    rrank=rankmap(sorted(pool,key=lambda t:(-rr[t],-t))) if rr else {}
    qrank=rankmap(d['extra'])if kind=='chase'else {}
    docfreq=defaultdict(int)
    for lane in d['direct']+d['dense']:
        for t in lane[:10]:docfreq[t]+=1
    costs={};z={};sets={};raw={}
    for t in pool:
        text=c.rows[t].text
        costs[t]=len(json.dumps(text,ensure_ascii=False))+44
        raw[t]=re.sub(r'[\W_]+','',text)
        sets[t]=meaningful(c.tok[t])
        sim=overlap(c,rawkeys,sets[t])
        baseval=val.get(t)
        if baseval is None:
            baseval=info(c,t)*.89+min(1.4,sim*.14)
            if rr:
                relevance=confidence(float(rr[t])+1.5)
                baseval+=(3.05+1.8*relevance)*tick(rrank[t],6)+1.65*relevance
            if SHORT.fullmatch(text.strip()):baseval-=1.35
        strength=d['strength'].get(str(t),0.)
        v=rating(c,t,baseval,toppos.get(t),rrank.get(t),weight,qrank.get(t),d,boost,strength,seen,sim,t not in val)
        if t in due:v+=5.6
        if t in supp:v+=min(1.,supp[t]*.25)
        if t in reason:v+=.36*reason[t][1]
        if t in qrank:
            v+=min(1.1,docfreq[t]*.3)
            if t not in val:v+=.65*boost
            if STATUS.search(text):v+=.47*boost
        if d['angle'] in ('revision','premise','promise','series','condition') and (sim>=3.6 or strength>2):
            v+=.53*bool(STATUS.search(text))+.44*bool(SPECIFIC.search(text))
        if d['angle']=='series' and t in paths.get('series',[])[:12]:v+=1.2
        z[t]=v
    leaders=uniq(d['anchors']+list(due)+first[:2])[:6]
    links=defaultdict(float)
    for j,t in enumerate(leaders):
        if t not in pool:continue
        cluster=set(u for ci in sorted(c.byturn.get(t,())) for u in c.cards[ci].ids)
        nearby=set(c.nearby(t))
        for u in pool:
            if t==u:continue
            shared=overlap(c,sets[t]-rawkeys,sets[u])
            bridge=(u in cluster)+.44*(u in nearby)+.49*(u in nearby and CARRY.search(c.rows[max(t,u)].text) is not None)
            if shared>4.5:bridge+=min(.88,(shared-3.2)*.12)
            links[u]=max(links[u],(1.14-.093*j)*bridge)
    numbers=defaultdict(list)
    selected=[]
    # Cost only breaks close contests toward the end, core evidence is never truncated.
    for j in range(min(25,len(pool))):
        def objective(t):
            costpenalty=.0014*max(0,costs[t]-270) if j>=4 else 0.
            duplicate=4.7 if raw[t]in numbers else 0.
            return z[t]+links[t]*boost-costpenalty-duplicate
        t=max((t for t in pool if t not in selected),key=lambda t:(round(objective(t),7),t))
        selected.append(t);numbers[raw[t]].append(t)
    return selected,due,dict(order=first,score={t:round(z[t],4)for t in selected},top=selected,angle=d['angle'],
                         core=d['anchors'],also=d['also'],look_n=len(d['look']),seen_n=len(d['considered']),
                         new=sum(t not in base for t in pool))

def serve(c,db,a,view,q,at,case,orig,src_arm,kind,rr=None,variant='focus',note_style='angle'):
    if not db.allowed(a):return Packet('denied',''),{}
    if not view or view.db is not db or view.version!=db._version or db.incomplete or view.at!=local(at):return Packet('stale',''),{}
    c.validate(at)
    assert case['revision']==view.version and len(c.rows)==case['cut'] and len(c.cards)==case['card_count']
    if not eligible(q)or not case['paths']:return Packet('quiet',''),{}
    if not case['pools'][kind]:return Packet('missing','没记到足以核对的原话。'),{}
    ids,due,meta=choose(c,q,at,case,orig,src_arm,kind,rr,variant)
    bounds=c.obligations.lookup(q)
    statement=rule_note(view,bounds)
    if statement:meta['boundary']=list(bounds)
    if note_style=='angle':
        note=angle_notes(q,at,case['expansion'],due,ids,view,statement)
    else:
        note=note_for(q,at,list(due),ids,c.rows)+statement
    spans=[]
    for t in ids:
        msg=view.owner(t)
        if not msg or t not in c.ok or msg.text!=c.rows[t].text or msg.sent!=c.rows[t].sent or not archive_ok(msg.text):raise ValueError('source')
        spans.append(Span(t,0,len(msg.text),calendar_tag(c,t,q,at,due)))
    p=deliver(db,view,a,at,Plan('selected',note,tuple(spans),False),BUDGET,CAP,required=due)
    if not valid(view,p):raise ValueError('invalid source packet')
    if not set(p.used_turns)<=set(case['pools'][kind])or not set(due)<=set(p.used_turns):raise ValueError('scope')
    return p,dict(meta,due=list(due),format='terse')
