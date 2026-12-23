"""Dataset-independent Xiaojing retrieval for synthetic benchmarks. No answer or grading access."""
import sys,os,json,hashlib,threading,argparse,tempfile,contextlib
from pathlib import Path
from bisect import bisect_right
from collections import defaultdict,Counter
from functools import lru_cache
from datetime import datetime,timedelta,timezone
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from whale_reader import SessionReader,ReadHooks,Access,Options
from whale_reader.terse import MARK
from whale_reader.inquiry import Archive,Message,Request,Shelf,inspect,verify_packet
from whale_reader.recall import Lane,chunks
import xj_continuity as xc
from xj_continuity import typed
from xj_continuity import u4_vectors as uv
from xj_continuity.u4_source import Batcher,build,parse
if not __debug__:raise RuntimeError('Do not disable Python assertions')
def js(o):return json.dumps(o,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def sha(b):return hashlib.sha256(b).hexdigest()
def signature(o):return sha(js(o).encode())
def check(v,m):
    if not v:raise ValueError(m)
def stamp(value):
    t=datetime.fromisoformat(value.replace('Z','+00:00'))
    check(t.utcoffset() is not None,'timestamp must include timezone')
    return t.astimezone(timezone(timedelta(hours=8))).isoformat()
def scope(a):
    for k,v in [('kind','private'),('chat_type','private'),('role','user'),('verified',True),('withdrawn',False),('unavailable',False)]:
        if k in a:check(a[k]==v and type(a[k])is type(v),'invalid scope: '+k)
    check(not any(a.get(k) for k in ('group_id','group','is_group','deleted')),'private benchmark only')
def who(a,default):
    for field in ('persona','session','session_id'):
        if field in a:check(a[field]==default,'mixed sessions')
    return default
def normalize(h,p):
    clean=[]
    for n,a in enumerate(h,1):
        scope(a);who(a,p)
        i=a.get('turn',a.get('轮次',n))
        check(type(i)is int and i==n,'turn numbers must start at 1, contiguous')
        t=stamp(a.get('time',a.get('逻辑时间')))
        u=a.get('user',a.get('用户消息'));b=a.get('assistant',a.get('助手回复',''))
        check(isinstance(u,str)and u.strip()and isinstance(b,str),'bad message')
        if clean:check(clean[-1]['逻辑时间']<=t,'history out of order')
        clean.append({'轮次':i,'逻辑时间':t,'用户消息':u,'助手回复':b})
    return clean
def queries(qs,h,p):
    ts=[a['逻辑时间']for a in h]
    for j,x in enumerate(qs):
        scope(x);who(x,p)
        q=x['question'];at=stamp(x['now']);n=x.get('cutoff_turn',bisect_right(ts,at))
        check(type(n)is int and 0<=n<=len(h) and (not n or ts[n-1]<=at),'invalid or future cutoff')
        check(type(q)is str and q.strip(),'empty question')
        yield (n,at,j,q,x.get('id',str(j+1)))
def entry(p,a):
    return dict(account='public',sender='user',session=p,assistant_id='bot',kind='private',role='user',verified=True,
                turn=a['轮次'],time=a['逻辑时间'],user=a['用户消息'],assistant=a['助手回复'])
def reader(p,hooks=None):
    token=Access('public','user',p)
    return SessionReader('public','user',p,'bot',lambda:token,hooks=hooks,dialogue=True,options=Options(constraints=True,scope=True))
def local_path(folder,stage,k):
    return Path(folder)/stage/(k+'.json')
def save(f,v):
    f.parent.mkdir(parents=True,exist_ok=True)
    tmp=f.with_name(f.name+'.'+str(os.getpid())+'.tmp')
    tmp.write_text(js(v),encoding='utf8');os.replace(tmp,f)
def cached(f,fn):
    if f.exists():return json.loads(f.read_bytes())
    result=fn();save(f,result);return result
def organize(histories,cache):
    """Existing closed-block card and association generation. No exam question is used."""
    import sleep_clean as sc,local_model as lm,invoke
    out={}
    with contextlib.ExitStack()as stack:
        run=[]
        def server():
            if not run:
                folder=Path(cache).resolve()/'llama';folder.mkdir(exist_ok=True,parents=True)
                cwd=Path.cwd()
                try:
                    os.chdir(folder)
                    run.append(stack.enter_context(lm.launch()))
                finally:os.chdir(cwd)
            return run[0]
        for p,h in histories.items():
            db=reader(p);cards=[];added={};raw={};batch=Batcher()
            blocks={b[-1][0]:b for b in sc.blocks(h)}
            for n,a in enumerate(h,1):
                check(db.ingest(entry(p,a)),'bad index row')
                raw[n]=(a['逻辑时间'],a['用户消息'])
                if n not in blocks:continue
                b=blocks[n]
                def make():
                    lm.response=sc.schema
                    try:return server().ask(sc.SYSTEM,sc.parts(b),limit=540)
                    except ValueError:return {}
                obj=cached(local_path(cache,'cards',sc.signature(b)),make)
                for v in sc.parse(b,obj)[0]:
                    if not db.index_card(v['ids'],v['k'],v['q']):continue
                    c=xc.Card(v['k'],v['q'],tuple(v['ids']),n);cards.append(c)
                    if not all(uv.legal(t,*raw[t])for t in c.ids):continue
                    done=batch.add(n,c,len(cards)-1,raw)
                    if not done:continue
                    vis,it=done;pos,values=zip(*it);s,fmt=build(list(values))
                    def second():
                        try:return invoke.invoke(server(),s,1080,fmt)['text']
                        except ValueError as ex:
                            if 'unfinished generation' not in str(ex):raise
                            return ''
                    txt=cached(local_path(cache,'associations',signature([s,fmt])),second)
                    for ix,vs in parse(txt,len(pos)).items():added[pos[ix]]=(vis,vs)
            out[p]=(cards,added)
    return out
@lru_cache(maxsize=1)
def encoder():
    import native_bge
    return native_bge.encoder()
class BGE:
    def __init__(self,p):
        import native_bge,route_full
        self.route=route_full;self.bg=native_bge;self.embed=encoder()
        self.db=Archive('public','user',p,'bot');self.a=Access(*self.db.binding[:3])
        self.index=Shelf(self.db);self.assist=Lane();self.vectors=[];self.ids=[];self.batch=[];self.n=0;self._tail=None
    def add(self,p,a):
        n=a['轮次'];self.n=n
        check(self.db.add(Message(n,'private','user','user',a['用户消息'],a['逻辑时间'],p)),'base archive')
        s=a['助手回复']
        for i,j in chunks(s):self.assist.add(n,s,i,j)
        self._tail=None
        for t in self.bg.pieces(a['用户消息']):
            self.batch.append(t);self.ids.append(n)
            if len(self.batch)==16:
                self.vectors.extend(self.embed(self.batch,16));self.batch.clear()
    def prepare_prefix(self):
        # Reusable only until the next ingest; never seal a partial document group on a query.
        if self.batch and self._tail is None:self._tail=list(self.embed(self.batch,16))
    def view(self):
        import numpy as np
        tail=self._tail if self._tail is not None else (list(self.embed(self.batch,16)) if self.batch else [])
        return np.asarray(self.vectors+tail)
    def first(self,q,at,v,plan):
        import numpy as np
        mat=self.view();ids=np.asarray(self.ids)
        sc=mat@self.embed([q])[0]
        vec=self.route.uniq(int(ids[i])for i in np.argsort(-sc,kind='stable')[:500]if sc[i]>.35)[:120]
        req=Request(self.db,self.a,at,q,trusted=True)
        z=inspect(self.index,lambda:req,mode='joined',vectors=vec).result
        assert verify_packet(self.db.read(self.a,at),z.packet)
        raw=z.candidates
        if z.outcome in ('inquiry','clues')and z.packet.spans and not z.stance:
            probes=self.route.probes(q,plan)
            dense=self.bg.Semantic(self.embed,mat,ids).search(self.n,probes)
            routes,_,_=self.route.search_routes(self.index,req,z,vec,self.assist,probes,dense)
            raw=routes['model']['raw']
        allowed={r.t for r in v.turns}
        def take(a):return [t for t in a if t in allowed]
        return dict(v3=dict(used=take(z.packet.used_turns),pool=take(z.candidates)),model=dict(raw=take(list(raw)[:100])))
class Semantic:
    """Use visibility before ranking in every vector channel."""
    def __init__(self,p,h,qs,cards,added,model,cache):
        import dense,numpy as np
        self.p=p;self.dense=dense;db=reader(p);i=0
        for n,a in enumerate(h,1):
            assert db.ingest(entry(p,a))
            while i<len(cards)and cards[i].visible_at==n:
                c=cards[i];assert db.index_card(c.ids,c.k,c.q);i+=1
        raw={a['轮次']:(a['逻辑时间'],a['用户消息'])for a in h}
        doc=list(dense.rawrecords(db._c))
        txt,mp,_=uv.maps(uv.documentation(raw,cards,added))
        qtxt={sha(t.encode()):t for _,_,_,q,_ in qs for t in dense.querytexts(q,{})}
        # Document inference groups are fixed by their first authorized visibility.
        # A later query, unrelated question, or longer history cannot become a batchmate.
        from stable_vectors import document_matrix, question_vectors
        groups=defaultdict(dict)
        for _,_,turn,text in doc:groups[turn][sha(text.encode())]=text
        for _,turn,_,token,*_ in mp:groups[turn][token]=txt[token]
        a,loc=document_matrix(groups,model,cache)
        self.m=object.__new__(dense.Matrix);self.m.q=question_vectors(qtxt,model);self.m.doc={}
        for kind in sorted({v[0]for v in doc}):
            entries=[v for v in doc if v[0]==kind]
            self.m.doc[kind]=(np.array([v[1]for v in entries]),np.array([v[2]for v in entries]),
                              np.array([a[loc[sha(v[3].encode())]] for v in entries],dtype='f'))
        self.tb=uv.Table(mp,a,loc)
    def bind(self,g,q):
        g.check();assert g.db.binding[2]==self.p and g.first.text==q
        cap=getattr(self,'card_cut',None)
        table=self.tb if cap is None else _PrefixTable(self.tb,cap)
        return table,{sha(t.encode()):self.m.q[sha(t.encode())].astype('f')for t in uv.querytexts(q,{})}
    def lookup(self,q,plan,v):
        cap=getattr(self,'card_cut',None)
        # Probe-tail turns have local IDs that can coincide with future main-history IDs.
        return self.m.query(self.cut if cap is None else min(self.cut,cap),q,plan,len(v.cards),cap)

class _PrefixTable:
    def __init__(self,table,cap):self.table=table;self.cap=cap
    def top(self,cut,qv,keep=80):return self.table.top(min(cut,self.cap),qv,keep)
class Memory:
    """One synthetic conversation. Retrieval does not append questions or answers."""
    def __init__(self,session='example',mode='lite',decide=None,semantic=None):
        self.p=session;self.mode=mode;self.decide=decide;self.sem=semantic
        self.base=BGE(session)if mode in ('bge','quick','dense')else None
        hooks=ReadHooks(first_pass=self.base.first if self.base else None,lookup=semantic.lookup if semantic else None)
        self.db=reader(session,hooks);self.raw=[]
        self.arc=xc.Archive('public','user',session,'bot');self.cursor=xc.History()
    def ingest(self,a):
        n=len(self.raw)+1
        scope(a);who(a,self.p)
        check(a.get('turn',a.get('轮次',n))==n,'non-contiguous history')
        b=normalize([dict(a,turn=1)],self.p)[0];b['轮次']=n
        check(self.db.ingest(entry(self.p,b)),'rejected turn '+str(n))
        if self.base:self.base.add(self.p,b)
        check(self.arc.add(xc.Message(n,'private','user','user',b['用户消息'],b['逻辑时间'],self.p)),'U4 input')
        self.raw.append(b)
    def recall(self,question,now):
        now=stamp(now);n=len(self.raw)
        check(isinstance(question,str)and question.strip(),'question required')
        check(not n or self.raw[-1]['逻辑时间']<=now,'query earlier than indexed data')
        if self.sem:self.sem.cut=n
        self.db._bench_pool=((),[])
        r=self.db._retrieve(question,now,n)if n else None
        state=r.meta['status']if r else 'empty'
        if state in ('unavailable','stale','cutoff','denied'):raise RuntimeError(state)
        used=list(r.used_turns)if r else [];txt=r.prompt if r else ''
        status='off';calls=[]
        if used and self.decide:
            pool,bound=self.db._bench_pool
            z=dict(status=state,format='terse'if txt.startswith(MARK)else 'guard',sha=sha(txt.encode()),chars=len(txt),used=used,full=used,pool=list(pool),
                core=[],replies=list(r.meta.get('quoted',())),due=list(r.meta.get('checked',())),checks=list(r.meta.get('checks',())),
                support=list(r.meta.get('support',())),confirmed_pairs=list(r.meta.get('confirmed',())),boundary=bound)
            cur=xc.Current(self.arc,xc.Access(*self.arc.binding[:3]),now,question,signature([now,n,question]),str(n))
            errors=[]
            def select(pin,b):
                calls.append(pin)
                try:return self.decide(pin,b)
                except Exception as ex:errors.append(ex);raise
            pending=typed.prepare_decisions(lambda:cur,xc.Prior(txt,z),typed.Decisions(select,self.sem),history=self.cursor)
            if errors:raise errors[0]
            status=pending.reason
            if status in ('backend_or_contract_error','changed','expired','release','prior_source','busy','bad_shape','reply_id','reply_keys','address','score','probabilities'):
                raise RuntimeError('decision rejected: '+status)
            if status=='ready':
                packet=pending.take()
                check(packet.result=='selected','release failed')
                txt=packet.system_reference;used=list(packet.used_turns)
        assert len(used)<=12 and len(txt)<=4245 and all(0<t<=n for t in used)
        return dict(reference=txt,used_turns=used,status=state,decision=status,requests=calls,mode=self.mode,cutoff_turn=n,
                    prompt=txt+f'\n\n【现在】{now}\n用户：{question}')
def run_many(data,mode='lite',decide=None,cache='.xj-cache'):
    """data maps arbitrary synthetic persona IDs to (history, exam rows)."""
    check(mode in ('lite','bge','dense','quick'),'unknown mode')
    prepared={}
    for p,(h,qs) in data.items():
        seq=normalize(h,p);tasks=sorted(queries(qs,seq,p))
        if tasks:prepared[p]=(seq[:tasks[-1][0]],tasks)
    dirs=organize({p:h for p,(h,_)in prepared.items()},cache)if mode=='quick'else {}
    models=[]
    def model():
        if not models:
            from small_models import Small
            models.append(Small('emb',budget=2700))
        return models[0]
    for p,(h,qs)in prepared.items():
        cs,added=dirs.get(p,([],{}))
        sm=Semantic(p,h,qs,cs,added,model,cache) if mode in ('dense','quick')and h else None
        inst=Memory(p,mode,decide,sm);ci=0
        for n,t,j,q,ident in qs:
            while len(inst.raw)<n:
                inst.ingest(h[len(inst.raw)])
                while ci<len(cs) and cs[ci].visible_at==len(inst.raw):
                    c=cs[ci];check(inst.db.index_card(c.ids,c.k,c.q),'card binding');ci+=1
            if inst.base:inst.base.prepare_prefix()
            yield j,dict(id=ident,persona=p,question=q,now=t,**inst.recall(q,t))
def recall(history,question,now,cutoff_turn=None,*,session='example',mode='lite',decide=None,cache='.xj-cache'):
    item=dict(question=question,now=now)
    if cutoff_turn is not None:item['cutoff_turn']=cutoff_turn
    return next(run_many({session:(history,[item])},mode,decide,cache))[1]
