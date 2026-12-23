"""Private-session reader with optional deeper *local* retrieval. No framework, model or API dependency.
Nothing here confirms identity. The host authenticates both speakers and a mutable authority callback.
Every lookup obtains a reference only, never an instruction, an action or a user message.
"""
from __future__ import annotations
import json
from dataclasses import dataclass
from typing import Callable,Optional
from .pipeline import OwnerReader,Hooks,Retrieval,blank,get_logits,checked_ids
from .evidence import Access
from .memory_index import archive_ok,uniq,keys,local
from .perspective import allowed,request,panel
from .assembly import packet
from .emit import binding
from .origin import supplement
from .interpret import verify,polish
from .retrieval import BUDGET,CAP
from .proximity import EpisodeSearch
from . import focal,echo_read,weigh
from .unshared import private_read
from .constraints import Index,compose,refused,time_rule,limited
from .evidence import Message
@dataclass(frozen=True)
class ReadHooks(Hooks):
    # The model callbacks receive the current question or a bounded set of local excerpts.
    intent:Optional[Callable]=None       # question -> subject, want, risk, bridge (see perspective.schema)
    directions:Optional[Callable]=None   # (phrases, snapshot) -> one mapping of lane -> IDs per phrase
    topics:Optional[Callable]=None       # local card panel -> direct, context
    guide:Optional[Callable]=None        # on-topic source panel -> theme,lead,support,claim,check,deal
    extra:Optional[Callable]=None        # material panel -> task,main,extra,correct
    underline:Optional[Callable]=None    # verified clause panel -> case,anchor,detail,opposite,next,unknown
@dataclass(frozen=True)
class Options:
    # none keeps the current route. echo is independent of the directory expansion.
    renew:str='none'
    presentation:str='brief'
    echo:str='none'
    advice:str='salient'
    dates:str='none'
    underline:str='none'
    constraints:bool=False
    scope:bool=False
    def __post_init__(self):
        def check(v,opts):
            if v not in opts.split():raise ValueError('unknown reading method')
        check(self.renew,'none two hybrid guide tight initial')
        check(self.presentation,'brief original r2')
        check(self.echo,'none guard guide free short')
        check(self.advice,'salient annotate concise earlier')
        check(self.dates,'none read point dates brief')
        check(self.underline,'none plain markers sentence compact')
        if type(self.scope)!=bool or (self.scope and not self.constraints):raise ValueError('R7 needs constraints')
        if type(self.constraints)!=bool:raise ValueError('constraints switch')
        if self.constraints and (self.renew!='none' or self.dates!='none' or self.underline!='none' or self.advice!='salient' or self.echo not in ('guard','none')):raise ValueError('R6 requires base or guard')
        if self.echo!='none'and self.dates!='none':raise ValueError('two finalizers')
def snapshot(u):return json.loads(json.dumps(u,ensure_ascii=False,allow_nan=False))
def extras(d,terms,c,v):
    if d is None:return [{} for _ in terms]
    if not isinstance(d,(tuple,list))or len(d)!=len(terms)or len(d)>5:raise ValueError('lookup count')
    checked=[]
    for lanes in d:
        if type(lanes)!=dict:raise ValueError('bad lane')
        valid={}
        for k,row in lanes.items():
            if k not in ('cards','cardexp','sem','dialog','ctx','sv'):raise ValueError('unknown lane')
            valid[k]=checked_ids(row,range(len(v.cards))if k in ('cards','cardexp')else c.ok,100)
        checked.append(valid)
    return checked
def metadata(p,details,pool):
    return dict(details,used=list(p.used_turns),pool=pool,status=p.result)
class SessionReader(OwnerReader):
    """One authenticated private session. All callbacks are synchronous trusted *local* adapters.

    Native platforms without verified, ordered identity, explicit authority and withdrawal events
    must not use this class to join live traffic. Use a separate instance for each conversation.
    """
    identity=frozenset(('kind','sender','session','account','role','assistant_id'))
    def __init__(self,account,owner,session,assistant,authority,hooks=None,*,dialogue=False,options=None,variant='focus'):
        if any(type(z)!=str or not z.strip()for z in (account,owner,session,assistant)) or owner==assistant or not callable(authority):
            raise ValueError('need independent non-empty session identities')
        self._options=options or Options()
        h=hooks or ReadHooks()
        if not isinstance(h,ReadHooks):raise TypeError('ReadHooks')
        if self._options.renew!='none' and (not all((h.intent,h.topics,h.relevance,h.focus))or
                self._options.renew not in ('two','initial')and not h.guide):
            raise ValueError('incomplete callbacks for additional indexing')
        if self._options.echo!='none'and not h.extra:raise ValueError('missing callback')
        if self._options.underline not in ('none','plain')and not h.underline:raise ValueError('missing reader')
        if self._options.dates!='none'and not dialogue:raise ValueError('date + dialogue view requires both speakers')
        super().__init__(account,owner,session,assistant,authority,h,dialogue=dialogue,arm='whole',variant=variant)
    def _retrieve(self,q,at,n):
        # Apply scope and export restrictions before exposing anything to a local callback.
        if not private_read(q):return blank('quiet')
        if not self._options.constraints:return super()._retrieve(q,at,n)
        if refused(q):return blank('quiet')
        with self._lock:
            a=self._access()
            if not a:return blank('denied')
            if type(n)!=int or n!=len(self._entries):return blank('cutoff')
            db=self._db;serial=self._serial;idx=self._rules
            view=db.read(a,at)
            def live():
                return self._access()==a and self._db is db and self._rules is idx and self._serial==serial and not db.incomplete and db._version==view.version
            if not live():return blank('stale')
            sel=idx.select(view,q)
            if sel and sel[0] in ('confidential','reported'):
                result=blank('guard')
            else:
                result=super()._retrieve(q,at,n)
                if result.meta['status'] not in ('selected','missing','budget'):return result
            if not live():return blank('stale')
            txt,notes,used=compose(idx,view,q,result.prompt,result.used_turns)
            if not live():return blank('stale')
            cues=()
            if self._options.scope and not result.meta.get('quoted') and not result.meta.get('checked'):
                from .support import bind
                txt,cues=bind(view,q,txt,used,notes)
                if not live():return blank('stale')
            if not notes and not cues:return result
            if len(txt)>BUDGET or len(used)>CAP:return blank('budget')
            meta=(result.meta if used else dict(status='guard',version=view.version,candidates=0))
            if cues:meta=dict(meta,support=tuple((c.turn,c.start,c.end,c.kind) for c in cues))
            return Retrieval(txt,used,dict(meta,checks=tuple(notes)))
    def _init(self):
        super()._init();self._directory=None;self._rules=Index()
    def _row(self,record):
        if not self._options.constraints:return super()._row(record)
        t,ts,z,reply=record
        self._rules.add(t,ts,z)
        if z and (time_rule(t,local(ts),z) or (limited(z) and archive_ok(z))):
            # Exclude the complete episode from general recall, including assistant,
            # calendar, vector inputs and cards. A verified local view still checks the rule.
            if not self._db.add(Message(t,'private',self.binding[1],'user',z,ts,self.binding[2])):raise ValueError('location')
            self._c.ingest(t,ts,'','')
        else:super()._row(record)
    def ingest(self,turn):
        if type(turn)!=dict or not self.identity<=set(turn):return False
        if any(type(turn[k])!=str for k in self.identity) or not {'turn','time','user','assistant'}<=set(turn):return False
        if any(type(turn[k])!=str for k in ('time','user','assistant')):return False
        if not turn['user'].strip()or turn.get('verified')is not True:return False
        if self._options.constraints and refused(turn['user']):
            # Retain only a chronology placeholder, including on rebuild, never the payload.
            turn=dict(turn,user='',assistant='')
        return super().ingest(turn)
    def index_card(self,ids,terms,question):
        # The local index title is not an owner utterance. Corpus.card separately checks all
        # source turns against owner visibility, length and safety of both generated strings.
        if type(terms)!=str or type(question)!=str:return False
        return super().index_card(ids,terms,question)
    def _finish_extended(self,c,db,a,view,v,q,at,case,rr,second,newrr,live,p,info,pool):
        if not live():return blank('stale')
        if not p.spans:return Retrieval(p.system_reference,p.used_turns,dict(status=p.result,version=view.version,candidates=len(pool)))
        opt=self._options;h=self._hooks;res=info
        expanded=False;consulted=False
        if opt.renew!='none'and second is not None:
            first,_=packet(c,db,a,view,at,q,case,'whole',rr,compact=True)
            plain,_=packet(c,db,a,view,at,q,case,'whole',None,compact=True)
            concept=h.intent(q)
            if not live():return blank('stale')
            handles=request(q,concept)
            vectors=extras(h.directions(tuple(handles),v)if h.directions else None,handles,c,v)
            if not live():return blank('stale')
            roots=second['expansion']['anchors']+second['expansion']['also']
            table=panel(c,q,at,case,concept,vectors,list(first.used_turns),roots)
            body,evidence,extra=table if table else (None,[],{})
            result=h.topics(snapshot(body))if body else {}
            if not live():return blank('stale')
            prev=metadata(p,info,pool)
            step=focal.expand(c,q,second,prev,list(first.used_turns),evidence,extra,result)
            pool=step['pool']
            scores=get_logits(h,c,q,dict(work=pool),newrr)
            if not live():return blank('stale')
            order,values=focal.decide(c,q,at,second,step,prev,list(plain.used_turns),scores)
            research,shown=focal.panel(c,q,at,view,step,order,second,prev)
            raw=h.guide(snapshot(research))if opt.renew not in ('two','initial')and research else None
            if not live():return blank('stale')
            guide=focal.audit_choice(shown,raw)
            p,res=focal.render(c,db,a,view,q,at,second,prev,step,guide,order,values,self._reply,opt.renew,opt.presentation,False)
            expanded=True
        if opt.echo!='none'and p.spans:
            details=metadata(p,res,pool)
            if self._directory is None:self._directory=EpisodeSearch()
            self._directory.advance(c)
            terms=second['expansion'].get('look',())if second else ()
            found=self._directory.gather(c,q,at,case['paths'],pool,details,terms)
            link=echo_read.rows_for(c,q,at,details,found,self._reply if self._dialogue else None)
            body,shown=echo_read.frame(c,q,at,view,details,link)
            raw=h.extra(snapshot(body)) if body else {}
            if not live():return blank('stale')
            decision=echo_read.selection(shown,raw)
            p,res=echo_read.pack(c,db,a,view,q,at,details,p,link,decision,self._reply,opt.echo,opt.advice,self._dialogue)
            pool=link['pool'];consulted=True
        elif opt.dates!='none'and p.spans:
            p,res=polish(c,db,a,view,q,at,p,res,pool,self._reply,opt.dates)
        elif self._dialogue:
            p,res=supplement(p,res,c,db,a,view,q,self._reply)
        if not live()or not verify(c,db,a,view,p,res,q,self._reply):return blank('stale')
        if opt.underline!='none'and p.spans:
            body,_=weigh.reread(c,db,a,view,q,at,p,res,self._reply)
            raw=h.underline(snapshot(body))if h.underline and body else {}
            if not live():return blank('stale')
            p,res=weigh.annotate(c,db,a,view,q,at,p,res,self._reply,raw,opt.underline)
            if not live()or not weigh.guarded(c,db,a,view,p,res,q,self._reply):return blank('stale')
        if len(p.system_reference)>BUDGET or not set(p.used_turns)<=set(pool)<=c.ok or len(pool)>120 or len(p.used_turns)>CAP:raise ValueError('mapping')
        if not self._dialogue and res.get('replies'):return blank('denied')
        return Retrieval(p.system_reference,p.used_turns,dict(status=p.result,version=view.version,
            depth=1+int(second is not None)+int(expanded)+int(consulted),candidates=len(pool),
            marked=tuple(tuple(item)for item in res.get('mark_evidence',())),
            roles=len(res.get('replies',[])),checked=tuple(res.get('due',[])),quoted=tuple(res.get('replies',[])),
            confirmed=tuple(tuple(u)for u in res.get('confirmed_pairs',()))))
