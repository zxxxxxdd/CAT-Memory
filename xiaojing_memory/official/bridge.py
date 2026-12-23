"""Trusted evaluator-side shim. This module does not load a release, answers or keys."""
import json
import os
from pathlib import Path
import subprocess
import sys

from bench22.systems import Gateway, Retrieval, System

NAME = 'cat-stream-v1'
MODEL = 'deepseek-v4.1-flash'
TAGS = {'docs':('ingest','documents'), 'cards':('ingest','cards'),
        'assoc':('ingest','associations'), 'query':('retrieve','query'),
        'decision':('retrieve','typed-chat')}
TOKENS = {'cards':540,'assoc':1080,'decision':3000}
ROOT = Path(__file__).resolve().parents[2]
BOOT = "import sys;sys.path.insert(0,sys.argv.pop());from xiaojing_memory.official.worker import main;main()"


def encode(obj): return json.dumps(obj,separators=(',',':'),ensure_ascii=False,allow_nan=False)+'\n'


class CatStream(System):
    name = NAME
    def __init__(self, gw:Gateway):
        if getattr(gw,'token',''):
            raise ValueError('entry requires an unprivileged Gateway')
        self.gw = gw
        env = {k:os.environ[k] for k in ('SystemRoot','WINDIR') if k in os.environ}
        env.update(PYTHONHASHSEED='0',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
        self.proc = subprocess.Popen([sys.executable,'-B','-s','-P','-X','utf8','-c',BOOT,str(ROOT)],
                        cwd=str(ROOT/'xiaojing_memory'),env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                        text=True,encoding='utf-8',close_fds=True)
        try:
            if self._line() != {'ready':1}: raise RuntimeError('worker startup failed')
        except BaseException:
            self.close()
            raise

    def _line(self):
        s=self.proc.stdout.readline(8_000_000)
        if not s or not s.endswith('\n'): raise RuntimeError('bad worker frame')
        return json.loads(s)

    def _post(self,r):
        self.proc.stdin.write(encode(r))
        self.proc.stdin.flush()

    def _model(self,kind,args):
        phase,tag=TAGS[kind]
        if kind in ('query','docs'):
            if not (type(args) is list and 1<=len(args)<=10 and
                    all(type(s) is str and 0<len(s)<=12000 for s in args)):
                raise ValueError('embedding envelope')
            return self.gw.embed(args,phase,tag,query=(kind=='query'))
        if not (type(args) is list and len(args)==(1 if kind=='assoc' else 2) and
                all(type(s) is str and 0<len(s)<=150000 for s in args)):
            raise ValueError('chat envelope')
        msgs=([{'role':'system','content':args[0]}] if len(args)==2 else [])+[{'role':'user','content':args[-1]}]
        r=self.gw.chat(MODEL,msgs,phase,tag,max_tokens=TOKENS[kind],temperature=0,
                       thinking={'type':'disabled'},response_format={'type':'json_object'})
        c=r['choices'][0]
        if c['finish_reason']!='stop' or c['message'].get('reasoning_content'):
            raise ValueError('incomplete/nonconforming gateway output')
        s=c['message']['content']
        if type(s) is not str or not s.strip(): raise ValueError('empty gateway output')
        return s

    def _event(self,op,*args):
        try:
            self._post({'op':op,'args':args})
            while True:
                m=self._line()
                if set(m)=={'done'}:return m['done']
                if set(m)=={'error'}:raise RuntimeError('entrant: '+str(m['error'])[:225])
                if set(m)!={'call','args'} or m['call'] not in TAGS:raise RuntimeError('unexpected gateway request')
                if TAGS[m['call']][0] != op: raise ValueError('out-of-phase model request')
                self._post({'result':self._model(m['call'],m['args'])})
        except BaseException:
            # In particular, do not wrap/consume bench22.systems.CeilingExceeded.
            self.close()
            raise

    def ingest(self,turn):
        if set(turn)!={'turn','time','user','assistant'}:
            raise ValueError('unexpected evaluator input fields')
        self._event('ingest',{k:turn[k] for k in ('turn','time','user','assistant')})

    def retrieve(self,question,now,cutoff_turn,item_id=None):
        r=self._event('retrieve',question,now,cutoff_turn)   # never transmit item_id
        return Retrieval(r['prompt'],r['used_turns'],r['meta'])

    def mark(self):return self._event('mark')
    def begin_tail(self):self._event('begin_tail')
    def rewind(self,token):self._event('rewind',token)

    def close(self):
        p=getattr(self,'proc',None)
        if p is None:return
        self.proc=None
        try:p.stdin.close()
        except (OSError,ValueError):pass
        try:p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            p.terminate();p.wait(timeout=5)
        p.stdout.close()

    def __del__(self):
        try:self.close()
        except Exception:pass


def register():
    from bench22.systems import REGISTRY
    if REGISTRY.get(NAME,CatStream) is not CatStream:raise RuntimeError('system registry collision')
    REGISTRY[NAME]=CatStream


def label_main_ingest(runner):
    """Upstream sets per-board system label just *after* its first ingest loop. Tag before it as well."""
    from functools import wraps
    fn=runner.run_persona
    if getattr(fn,'cat_stream_label',False):return
    @wraps(fn)
    def labelled(args,release,hist,persona,items,outdir,gw,sample_ids):
        if args.system==NAME:gw.system=f'{NAME}:{persona}:{args.split}'
        return fn(args,release,hist,persona,items,outdir,gw,sample_ids)
    labelled.cat_stream_label=True
    runner.run_persona=labelled
