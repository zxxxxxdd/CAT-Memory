"""Reader interface for per-conversation use, independent of public replay drivers.
Offline integration surface. Binds to a private owner session. Nothing here sends a message,
changes a personality, loads a corpus/evaluation or starts a model. Features are injected.
This interface accepts authorized *owner* records only. Never map a group to a private session.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import sys,hashlib,json,threading,math,types
from typing import Callable,Optional
from .inquiry import Archive,Message,Access,local
from .memory_index import Corpus,Card,eligible,archive_ok,uniq
from .retrieval import index_case,rerank_pairs,CAP,BUDGET
from .assembly import packet
from .terse import valid
from .origin import supplement,verify_dialogue
from .emit import binding
from .perspective import TRANSFER
from .reconsider import payload,clean_plan
from .followup import requery
from .combine import serve,pick

@dataclass(frozen=True)
class Retrieval:
    prompt:str
    used_turns:tuple
    meta:dict
@dataclass(frozen=True)
class Hooks:
    # All hooks are local and explicitly provided. No fallback to an unapproved API or shared cache.
    propose:Optional[Callable]=None           # (question) -> anchor,before,after
    first_pass:Optional[Callable]=None        # (question, now, visible_snapshot, plan) -> v3/link/model routing hints
    lookup:Optional[Callable]=None            # (question, plan, visible_snapshot) -> private pre-ranked ids
    relevance:Optional[Callable]=None         # (independent task,query,document triples) -> floats
    focus:Optional[Callable]=None             # (bounded evidence) -> core,also,look,angle
    revisit:Optional[Callable]=None           # (lookup handles, visible_snapshot) -> ordered lanes of ids
@dataclass(frozen=True)
class Visible:
    revision:str
    turns:tuple
    cards:tuple
@dataclass(frozen=True)
class Token:
    identity:object
    generation:int
    edge:int
    cards:int
    state:str
    serial:int
def blank(cause):
    return Retrieval('',(),dict(status=cause))
def checked_ids(seq,allowed,cap=1000):
    if not isinstance(seq,(tuple,list))or len(seq)>cap or any(type(n)!=int or n not in allowed for n in seq):
        raise ValueError('out of scope')
    return uniq(seq)
def empty():
    return dict(v3=dict(used=[],pool=[]),link={},model=dict(raw=[]))
def get_logits(hooks,c,q,case,previous=None):
    if hooks.relevance is None:return None
    d=dict(previous or {})
    todo=[t for t in case['work']if t not in d]
    if todo:
        scores=hooks.relevance(rerank_pairs(c,q,dict(work=todo)))
        if len(scores)!=len(todo):raise ValueError('shape')
        for t,v in zip(todo,scores):
            if not math.isfinite(float(v)):raise ValueError('bad rating')
            d[t]=float(v)
    return d
class OwnerReader:
    """Production callers would need a platform-authenticated authority callback and tombstone feed.
    A revision cannot be re-used after a withdrawal. Rewind only removes an evaluator-created tail.
    """
    def __init__(self,account,owner,session,assistant,authority,hooks=None,dialogue=False,arm='whole',variant='focus'):
        self.binding=(account,owner,session,assistant)
        self._authority=authority
        self._hooks=hooks or Hooks()
        self._dialogue=dialogue
        self._arm=arm;self._variant=variant
        if arm not in ('whole','context','all','nodream','raw','semantic','dream'):raise ValueError('arm')
        self._lock=threading.RLock();self._identity=object()
        self._serial=self._gen=0
        self._entries=[];self._cards=[];self._marks={}
        self._init()
    def _init(self):
        self._db=Archive(*self.binding);self._c=Corpus()
    def _access(self):
        a=self._authority()
        return a if self._db.allowed(a) else None
    def _row(self,record):
        t,ts,z,reply=record
        ok=self._db.add(Message(t,'private',self.binding[1],'user',z,ts,self.binding[2]))
        if not ok:raise ValueError('location')
        self._c.ingest(t,ts,z,reply)
    def _rebuild(self):
        self._init()
        for row in self._entries:self._row(row)
        for cd in self._cards:
            if not self._c.card(cd):raise ValueError('card invalid after rebuild')
        self._serial+=1
    def ingest(self,turn):
        with self._lock:
            a=self._access()
            if not a:return False
            if not isinstance(turn,dict)or not {'turn','time','user','assistant'}<=set(turn):raise ValueError('fields')
            t,ts,z,r=(turn[k]for k in ('turn','time','user','assistant'))
            for key,expected in {'kind':'private','sender':self.binding[1],'session':self.binding[2],
                                 'account':self.binding[0],'role':'user','assistant_id':self.binding[3]}.items():
                if turn.get(key,expected)!=expected:return False
            if turn.get('unavailable',False)is not False or turn.get('withdrawn',False)is not False:return False
            if type(t)!=int or t!=len(self._entries)+1 or not all(type(s)==str for s in (ts,z,r)):raise ValueError('chronology')
            if self._entries and local(ts)<local(self._entries[-1][1]):raise ValueError('chronology')
            record=t,ts,z,r
            try:
                self._row(record)
                if self._access()!=a:
                    self._rebuild();return False
            except Exception:
                self._rebuild();raise
            self._entries.append(record);self._serial+=1;return True
    def index_card(self,ids,terms,question):
        """Cards can only become visible now; retroactive publication at a claimed earlier time is impossible."""
        with self._lock:
            if not self._access()or not isinstance(ids,(list,tuple)):return False
            if len(ids)!=len(set(ids)) or not terms or not question:return False
            cd=Card(len(self._entries),tuple(ids),terms,question)
            if not self._c.card(cd):return False
            self._cards.append(cd);self._serial+=1
            return True
    def withdraw(self,t):
        with self._lock:
            if not self._access()or type(t)!=int or not 1<=t<=len(self._entries):return False
            _,ts,_,_=self._entries[t-1]
            self._entries[t-1]=(t,ts,'','')
            # A model may have used a turn without citing it. Invalidate all later generated keys.
            self._cards=[cd for cd in self._cards if cd.visible_at<t]
            self._gen+=1;self._marks.clear();self._rebuild()
            return True
    def mark(self):
        with self._lock:
            if not self._access():raise PermissionError('scope')
            self._serial+=1
            m=Token(self._identity,self._gen,len(self._entries),len(self._cards),self._db._version,self._serial)
            self._marks[m.serial]=m
            return m
    def rewind(self,m):
        with self._lock:
            if not self._access():raise PermissionError('scope')
            if not isinstance(m,Token)or m.generation!=self._gen or self._marks.get(m.serial)is not m:raise ValueError('stale checkpoint')
            del self._entries[m.edge:];del self._cards[m.cards:]
            self._marks={s:v for s,v in self._marks.items()if s<m.serial}
            self._rebuild()
            if self._db._version!=m.state:raise ValueError('rewind mismatch')
    def _reply(self,t):
        if 0<t<=len(self._entries):return self._entries[t-1]
    def retrieve(self,question,now,cutoff_turn,item_id=None):
        # item_id is intentionally ignored. No other questions, labels or cache of prior answers.
        try:
            return self._retrieve(question,now,cutoff_turn)
        except Exception:
            return blank('unavailable')
    def _retrieve(self,q,at,n):
        with self._lock:
            a=self._access()
            if a is None:return blank('denied')
            if type(n)!=int or n!=len(self._entries):return blank('cutoff')
            if not eligible(q) or TRANSFER.search(q):return blank('quiet')
            db=self._db;c=self._c;h=self._hooks
            view=db.read(a,at);serial=self._serial
            c.validate(at)
            v=Visible(view.version,tuple(c.rows[t]for t in sorted(c.ok)),tuple(c.cards))
            def live():
                return (self._access()==a and db is self._db and not db.incomplete and serial==self._serial and db._version==view.version)
            if not live():return blank('stale')
            hints=h.propose(q)if h.propose else {}
            if not live():return blank('stale')
            prior=empty()
            if h.first_pass:
                raw=h.first_pass(q,at,v,hints)
                prior['v3']['used']=checked_ids(raw['v3']['used'],c.ok,12)
                prior['v3']['pool']=checked_ids(raw['v3']['pool'],c.ok,120)
                prior['model']['raw']=checked_ids(raw['model']['raw'],c.ok,1000)
            if not live():return blank('stale')
            sem={}
            if h.lookup:
                found=h.lookup(q,hints,v)
                for k,ids in found.items():
                    if k not in ('cards','cardexp','sem','dialog','ctx','sv'):raise ValueError('lane')
                    sem[k]=checked_ids(ids,range(len(c.cards))if k in ('cards','cardexp')else c.ok)
            if not live():return blank('stale')
            case=dict(cut=n,revision=view.version,card_count=len(c.cards),**index_case(c,q,at,hints,prior,sem or None))
            arm=self._arm
            use=case['pools'].get(arm,[])
            if not use:return Retrieval('没记到足以核对的原话。' if q.strip().endswith(('？','?'))else '',(),dict(status='missing'))
            local_case={**case,'work':use}
            rr=get_logits(h,c,q,local_case)
            if not live():return blank('stale')
            if h.focus:
                query=payload(c,db,a,dict(question=q,now=at),case,arm,rr)
            else:query=None
            if query:
                data,seen=query
                raw=h.focus(json.loads(json.dumps(data,ensure_ascii=False)))
                if not live():return blank('stale')
                picks,issues=clean_plan(data,seen,raw)
                pl=dict(**picks,seen=seen)
                initial,cal,_,_=pick(c,q,at,case['paths'],use,arm,rr)
                secondary=h.revisit(tuple(pl['look']),v)if h.revisit and pl['look']else []
                if not live():return blank('stale')
                dense=[checked_ids(x,c.ok)for x in secondary]
                if len(dense)>2:raise ValueError('too many followups')
                refresh,more=requery(c,q,case,pl,initial,arm,dense)
                case2={**case,'pools':dict(pin=use,chase=refresh),'work':uniq(use+refresh),'expansion':more,'stage1':binding(case)}
                newrr=get_logits(h,c,q,case2,rr)
                if not live():return blank('stale')
                p,meta=serve(c,db,a,view,q,at,case2,case,arm,'chase',newrr,self._variant)
                pool=refresh
            else:
                p,meta=packet(c,db,a,view,at,q,case,arm,rr,compact=True);pool=use
                self._bench_pool=(tuple(use),meta.get("boundary",[]))
            if hasattr(self,'_finish_extended'):
                return self._finish_extended(c,db,a,view,v,q,at,case,rr,case2 if query else None,
                        newrr if query else rr,live,p,meta,pool)
            if self._dialogue:p,meta=supplement(p,meta,c,db,a,view,q,self._reply)
            if not live()or not verify_dialogue(c,db,a,view,p,meta,q,self._reply):return blank('stale')
            if not set(p.used_turns)<=set(pool)<=c.ok or len(p.system_reference)>BUDGET:raise ValueError('mapping')
            return Retrieval(p.system_reference,p.used_turns,dict(status=p.result,version=view.version,
                depth=2 if query else 1,candidates=len(pool),roles=len(meta.get('replies',[])),checked=tuple(meta.get('due',[]))))
