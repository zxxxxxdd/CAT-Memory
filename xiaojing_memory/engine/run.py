"""Command-line entry point. Offline by default, never grades or answers."""
from pathlib import Path
import sys,os,json,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
from memory import js,check,signature,local_path,cached,run_many,sha
def read(f):
    with Path(f).open(encoding='utf-8-sig')as fp:
        for s in fp:
            if s.strip():yield json.loads(s)
class Go:
    """Explicit optional decision client. Cache references by the exact typed request."""
    def __init__(self,folder,limit,online):
        self.folder=folder;self.limit=limit;self.online=online;self.count=0
        self.readonly=os.environ.get('XJ_GO_READONLY')=='1'
        self.mem={}
        if self.readonly:
            d=Path(folder)/'go'
            if d.exists():
                for f in sorted(d.glob('*.json')):
                    try:self.mem[f.stem]=json.loads(f.read_text(encoding='utf-8'))
                    except Exception:pass
    def __call__(self,pin,body):
        import go_backend as go
        check(signature(body)==pin and body['model']==go.MODEL,'bad request')
        path=local_path(self.folder,'go',pin)
        if not self.readonly and os.path.exists(path):
            ans=json.loads(Path(path).read_text(encoding='utf-8'))
            check(ans['request']==pin and go.valid(ans['answers'],body),'wrong cached decision')
            return ans
        if not self.online:
            raise ValueError('no exact decision in offline cache')
        if self.count >= self.limit:
            raise ValueError('decision request budget exhausted')
        if os.environ.get('BAILIAN_GO')=='1':
            import bailian_go
            key=os.environ.get('BAILIAN_API_KEY','').strip()
            check(key,'BAILIAN_API_KEY required when BAILIAN_GO=1')
            self.count+=1
            a=bailian_go.decide(pin,body,key)
            ans={'request':pin,'answers':a}
            check(ans['request']==pin and go.valid(ans['answers'],body),'invalid Bailian decision')
            if self.readonly:
                self.mem[pin]=ans;return ans
            Path(path).parent.mkdir(parents=True,exist_ok=True)
            tmp=Path(path).with_suffix('.tmp')
            tmp.write_text(json.dumps(ans,ensure_ascii=False),encoding='utf-8')
            os.replace(tmp,Path(path))
            return ans
        if os.environ.get('XJ_GO_ONLINE')=='1':
            key=os.environ.get('OPENCODE_GO_API_KEY')
            check(key,'set OPENCODE_GO_API_KEY for Go online mode')
            if self.count%20==0:go.usage(key)
            self.count+=1
            code,z=go.post(body,key)
            check(code==200,'Go HTTP '+str(code))
            u=z['usage'];check(u['cost']==0 and u['opencode']['billing_source']=='go','unexpected billing, stop')
            check(go.valid(z['answers'],body),'invalid Go response')
            ans={'request':pin,'answers':z['answers']}
            if self.readonly:
                self.mem[pin]=ans;return ans
            Path(path).parent.mkdir(parents=True,exist_ok=True)
            tmp=Path(path).with_suffix('.tmp')
            tmp.write_text(json.dumps(ans,ensure_ascii=False),encoding='utf-8')
            os.replace(tmp,Path(path))
            return ans
        if os.environ.get('XJ_ALLOW_HISTORICAL_FALLBACK') != '1':
            raise ValueError('select an authorized decision provider or explicitly opt in to the historical fallback')
        # Quota exhausted fallback: never call the online Go endpoint now. Return a
        # schema-valid "no pivot / unknown" decision so typed selection falls back
        # to the ordinary ACL-checked reader (status no_pivot → baseline reference).
        q=body['questions']; a={}
        for k,spec in q.items():
            if spec['type']=='noul':
                a[k]={'type':'noul','noul':0.0}
            else:
                crit=list(spec['criteria'])
                if '判断需要怎样使用旧事' in spec.get('instructions',''):
                    choice='unknown' if 'unknown' in crit else crit[0]
                else:
                    choice='none' if 'none' in crit else crit[0]
                n=len(crit)
                pr={c:1.0 if n==1 else (0.52 if c==choice else 0.48/(n-1)) for c in crit}
                a[k]={'type':'choice','choice':choice,'probabilities':pr}
        ans={'request':pin,'answers':a}
        check(go.valid(ans['answers'],body),'invalid fallback decision')
        if self.readonly:
            self.mem[pin]=ans
        return ans
def batch(path,out,mode='lite',decide=None,cache='.xj-cache',history_root=None):
    path=Path(path).resolve();root=Path(history_root).resolve() if history_root else path.parent
    items=list(read(path));check(items,'no questions')
    groups={};order={};refs={};files={}
    for n,x in enumerate(items):
        i=x['id'];p=x.get('persona',x.get('session','example'))
        check(isinstance(i,(str,int)) and not isinstance(i,bool)and str(i) and i not in order,'missing or duplicate id')
        check(isinstance(p,str)and p.strip(),'missing persona')
        order[i]=n
        if 'history'in x:
            check('history_file'not in x,'two histories')
            h=x['history'];check(type(h)is list,'invalid inline history')
            key=('inline',signature(h))
        else:
            relative=Path(x.get('history_file',p+'.jsonl'))
            f=(root/relative).resolve()
            check(not relative.is_absolute() and root in f.parents and f!=path and f.suffix.lower()=='.jsonl' and 'review-only' not in f.parts and f.name not in ('answer-key.jsonl','evidence.jsonl'),'unsafe history path')
            if f not in files:files[f]=(list(read(f)),sha(f.read_bytes()))
            h,d=files[f]
            if 'history_sha256'in x:check(x['history_sha256']==d,'history SHA mismatch')
            key=('file',f)
        if p in groups:check(refs[p]==key,'one persona must map to one history')
        else:groups[p]=(h,[]);refs[p]=key
        groups[p][1].append(x)
    dest=Path(out).resolve()
    check(dest!=path and dest not in files and not dest.exists(),'choose a new output path')
    answers=[None]*len(items)
    for count,(_,r)in enumerate(run_many(groups,mode,decide,cache),1):
        answers[order[r['id']]]=r
        if count%50==0:print('retrieved',count,'/',len(items),file=sys.stderr,flush=True)
    check(all(answers),'missing retrievals')
    dest.parent.mkdir(exist_ok=True,parents=True)
    with dest.open('x',encoding='utf8',newline='\n')as f:
        for r in answers:f.write(js(r)+'\n')
    print(js(dict(items=len(answers),mode=mode,nonempty=sum(bool(r['used_turns'])for r in answers),
        reviewed=sum(bool(r['requests'])for r in answers),adopted=sum(r['decision']=='ready'for r in answers),
        new_go_requests=getattr(decide,'count',0),file=str(dest))))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('exam');p.add_argument('out');p.add_argument('--history-root')
    p.add_argument('--mode',choices=['lite','bge','dense','quick'],default='lite')
    p.add_argument('--cache',default='.xj-cache')
    use=p.add_mutually_exclusive_group()
    use.add_argument('--go',action='store_true')
    use.add_argument('--replay-go',action='store_true')
    p.add_argument('--public-synthetic',action='store_true')
    p.add_argument('--max-requests',type=int,default=0)
    a=p.parse_args()
    if a.go and not(a.public_synthetic and a.max_requests>0):p.error('--go requires --public-synthetic and a positive --max-requests')
    backend=Go(a.cache,a.max_requests,a.go) if a.go or a.replay_go else None
    batch(a.exam,a.out,a.mode,backend,a.cache,a.history_root)
