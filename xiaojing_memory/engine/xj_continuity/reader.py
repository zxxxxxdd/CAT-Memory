"""Synchronous owner-private reader. No transport, storage, toolkit or online defaults.

The application supplies a *fresh* state() from its own trusted ingress, a previous
packet signed off by its normal reader, and local inference callbacks. No output
is authorization to send a message. Hand over a reference only via Pending.take().
"""
from __future__ import annotations
from dataclasses import dataclass,field
from typing import Callable
from threading import Lock
import json,math,time
from .u4_authority import Archive,Message,Access,Packet,opened,confirm,MARK
from .u4_recall import Timeline,policy,recall,SENSITIVE,narrow,local
from .u4_reader import schema,decode
from .u4_plan import frame,request
from .u4_revise import prepare_rows,check_frame,decode_check,check_schema,same_scope
from .u4_compose import protect,render
from .u4_source import js
from .u4_vectors import sha
from .u4_vectors import querytexts
from .retrace import row
from .ranking import TASK

class Stop(Exception):
    """Never include source content or credentials in reasons."""
def require(ok,why):
    if not ok:raise Stop(why)

@dataclass(frozen=True,repr=False)
class Current:
    archive: Archive
    access: Access
    instant: str  # timestamp of this inbound message, with UTC offset
    text: str
    request_id: str   # original opaque inbound ID, including platform/session/epoch
    revision: str     # must change on withdrawal, mute, thread swap, ACL change, even ABA
    allowed: bool=True   # e.g. provider permissions or user opt-out

class Gate:
    def __init__(self,state,timeout):
        require(__debug__,'optimized_python')
        require(math.isfinite(timeout) and timeout>0,'deadline')
        self.deadline=time.monotonic()+timeout
        self.state=state
        self.first=state()
        require(isinstance(self.first,Current),'ingress')
        now=self.first;db=now.archive
        require(isinstance(db,Archive) and isinstance(now.text,str) and 0<len(now.text)<=640,'ingress')
        require(isinstance(now.request_id,str)and now.request_id.strip()and isinstance(now.revision,str)and now.revision.strip(),'version')
        self.db=db
        self.version=db._version
        self.binding=db.binding
        self.check()
    def check(self):
        now=self.state()
        require(isinstance(now,Current) and now.archive is self.db and now.allowed is True and self.db.allowed(now.access),'denied')
        require(now==self.first and self.db.binding==self.binding and self.version==self.db._version and not self.db.incomplete,'changed')
        require(time.monotonic()<self.deadline,'expired')
        return now
    def call(self,fn,*args):
        require(callable(fn),'no_backend')
        self.check()
        result=fn(*args)
        self.check()
        return result

class History:
    """Append-only cursor per private archive. Discard entirely on deletion/rebuild.
    Never share a cursor across owners. All turn numbers are local contiguous IDs.
    """
    def __init__(self):
        self.archive=None
        self.live=Timeline()
        self.end=None
        self._lock=Lock()
        self.broken=False
    def sync(self,gate):
        now=gate.check();db=now.archive
        require(not self.broken and self.archive in (None,db),'wrong_history')
        self.archive=db
        require(not self.end or db._rows.get(self.end.turn) is self.end,'replaced')
        try:
            for i in range(self.live.index.turn+1,len(db._rows)+1):
                m=db._rows.get(i)
                require(m and m.turn==i and m.unavailable is False,'missing_turn')
                owner=m.role=='user'
                require(m.kind=='private'and m.session==db.binding[2] and
                        ((owner and m.author==db.binding[1]) or (m.role=='assistant'and m.author==db.binding[3])),'foreign')
                self.live.add(i,m.sent,m.text if owner else '',owner_private=owner,active=owner)
                self.end=m
            gate.check()
            return self.live
        except Exception:
            self.broken=True
            raise

@dataclass(frozen=True,repr=False)
class Prior:
    """Trusted baseline, supplied by the host, never by a text model or a user."""
    text:str
    fields:dict
    @classmethod
    def from_turns(cls,current,used,*,pool=None,core=None,angle='recall'):
        """Minimal adapter for ordinary complete user quotes only. For protected,
        assistant or due packets keep the existing reader in charge instead."""
        db=current.archive
        require(current.allowed is True and db.allowed(current.access) and not db.incomplete,'denied')
        view=db.read(current.access,current.instant)
        used=list(used);core=list(used[:1]if core is None else core)
        pool=list(used if pool is None else pool)
        require(1<=len(used)<=12 and set(core)<=set(used)<=set(pool) and len(pool)<=120,'bounds')
        body=[]
        for t in used:
            m=view.owner(t)
            require(type(t)is int and m and not m.unavailable,'missing_turn')
            body.append(js(row(t,m.sent,m.text)).replace('\u2028','\\u2028').replace('\u2029','\\u2029'))
        text='\n'.join([MARK,'本人说过的旧话，仅供核实。',*body])
        require(len(text)<=4245,'bounds')
        return cls(text,dict(status='selected',format='terse',angle=angle,used=used,full=used,core=core,
                             pool=pool,due=[],check=[],sha=sha(text.encode()),chars=len(text)))

@dataclass(frozen=True,repr=False)
class Backends:
    rank:Callable     # tuple of (instruction, question, dated raw quote) -> finite scores
    choose:Callable   # (prompt, json_schema, max_tokens) -> raw JSON string
    search:object=None  # optional exact-prefix local index from background.py

@dataclass(repr=False)
class Pending:
    reason:str
    _finish:Callable|None=field(default=None,repr=False)
    _lock:Lock=field(default_factory=Lock,repr=False)
    def take(self):
        """One use, revalidate after asynchronous latency and before inclusion."""
        with self._lock:
            op=self._finish;self._finish=None
        if not op:return Packet('skip','')
        try:
            packet=op()
            if packet.result=='selected'and packet.system_reference:return packet
        except Exception:pass
        return Packet('changed','')

class _Blank:
    def top(self,*args,**kwargs):return {}
def _baseline(prior,gate,proof):
    cur=gate.check()
    z=json.loads(js(prior.fields))
    s=prior.text
    ids=z.get('used',[]);pool=z.get('pool',[])
    require(isinstance(s,str)and len(s)==z['chars']<=4245 and sha(s.encode())==z['sha'],'digest')
    require(0<len(ids)<=12 and len(ids)==len(set(ids))and z.get('full',ids)==ids and len(pool)==len(set(pool))<=120,'bounds')
    require(set(ids)<=set(pool) and all(type(t)is int and 1<=t<=len(cur.archive._rows) for t in pool),'invalid_pool')
    require(policy(cur.text,cur.instant,z,owner_private=True)!='off','protected')
    z.setdefault('core',[]);z.setdefault('due',[])
    pk=confirm(gate.db,cur.access,cur.instant,cur.text,proof,s,z['sha'])
    require(pk.result=='selected' and list(pk.used_turns)==ids,'prior_source')
    return z,s,[json.loads(t)for t in s.split('\n')[2:]]

def _read(g,prior,models,history,variant):
    cur=g.check();db=g.db
    q,ts=cur.text,cur.instant
    proof=opened(db,cur.access,ts,q)
    require(proof,'scope')
    z,s,body=_baseline(prior,g,proof)
    live=history.sync(g)
    narrow_mode=narrow(q)
    mode=policy(q,ts,z,owner_private=True)
    require(not live.index.active(q,ts),'suppressed')
    require(all(t in live.valid for t in z['used']),'excluded_source')
    sensitive=mode in ('read','calendar')or narrow_mode
    require(not sensitive or not any(SENSITIVE.search(r[3])for r in body),'sensitive')
    table=_Blank();qs={sha(t.encode()):None for t in querytexts(q,{})}
    if mode=='private'and models.search is not None:
        table,qs=g.call(models.search.bind,g,q)
    v=recall(live,q,ts,z,table,qs,owner_private=True)
    require(v['route']==mode and mode not in ('off','none'),'protected')
    cand=[t for t,k in v['candidates']]
    require(cand,'no_lead')
    require(len(cand)==len(set(cand))<=60 and not set(cand)&set(z['used']),'candidate_bounds')
    require(mode!='read' or set(cand)<=set(z['pool']),'scope')
    focus=list(z['used'])
    require(all(t in live.valid and (not sensitive or not SENSITIVE.search(live.index.rows[t][3])) for t in cand+focus),'visibility')
    v.update(cut=live.index.turn,retained=focus)
    v=json.loads(js(v))
    got={t:live.index.rows[t]for t in focus+cand}
    jobs=tuple((TASK,q,'['+r[1][:16]+'] '+r[3]) for r in got.values())
    raw=g.call(models.rank,jobs)
    require(len(raw)==len(got),'ranking_size')
    rr={t:round(float(score),5) for t,score in zip(got,raw,strict=True)}
    require(all(math.isfinite(y) for y in rr.values()),'ranking_nan')
    sample=frame(q,ts,z,v,got,rr)
    require(sample,'skipped')
    prompt,addresses=sample
    fmt=schema();request(prompt,fmt)
    first=decode(g.call(models.choose,prompt,fmt,320),addresses)
    require(first and first['pivot'],'no_pivot')
    x=dict(question=q,now=ts,cutoff_turn=v['cut'])
    rows,info=prepare_rows(live,x,z,v,got,rr,dict(rows=addresses),first)
    require(all(same_scope(q,v,live,t) and (mode!='read'or t in z['pool']) for t in rows),'cross_scope')
    sample=check_frame(q,ts,rows,info)
    require(sample,'no_checks')
    prompt,choices=sample;fmt=check_schema();request(prompt,fmt)
    second=decode_check(g.call(models.choose,prompt,fmt,300),choices)
    require(second and second['anchor'],'no_anchor')
    new,meta,flags=render(q,ts,z,s,body,v,first,second,info,rr,got|rows,variant,owner_private=True)
    require(s!=new,'same')
    ids=tuple(meta['used']);sig=meta['sha']
    require(1<=len(ids)<=12 and protect(z)<=set(ids)<=set(meta['pool']) and len(meta['pool'])<=120,'over_budget')
    require(set(flags['add'])<=set(rows)&set(flags['claims']) and all(t in live.valid for t in ids),'ungrounded')
    def finish():
        state=g.check()
        approved=confirm(db,state.access,state.instant,state.text,proof,new,sig)
        require(approved.result=='selected'and approved.used_turns==ids,'release')
        g.check()
        return approved
    finish()
    return Pending('ready',finish)

def prepare(state,prior,backends,*,history=None,timeout=120,variant='full'):
    """No exception content, raw candidate or stale baseline is ever returned on failure.
    If skip, the host may independently run its own normal ACL-checked reader.
    """
    try:
        g=Gate(state,timeout)
        history=history if history is not None else History()
        require(isinstance(history,History)and history._lock.acquire(False),'busy')
        try:return _read(g,prior,backends,history,variant)
        finally:history._lock.release()
    except Stop as e:return Pending(str(e))
    except Exception:return Pending('backend_or_contract_error')
