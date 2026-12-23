"""Public hermetic reproduction; real bench22 entry points/gateway/ledger, synthetic upstream only."""
import argparse
import collections
import contextlib
import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
UPSTREAM_COMMIT='bf16944da69146644d87984f2772f1256a974354'
PINS={'systems.py':'49488ace66f50273ce3e64249c968fce0489f79d755ea558aac551e683091de6','gateway.py':'755f722557bfc93089f12ec1edcf063fe163456bf86674ea48c08a24f377714c','runner.py':'5b47d61ca59756ed22bb541b8b61b8b8e3718b97d51eee9642829d9175faee18','natural.py':'6e9d3642dd11096f7be1be7322bcbf6549272f7bb0798177d662ce13e2b8cd65'}
T0=datetime.datetime(2031,3,1,9,tzinfo=datetime.timezone(datetime.timedelta(hours=8)))
def ts(i):return (T0+datetime.timedelta(minutes=i)).isoformat()
def dig(b):return hashlib.sha256(b).hexdigest()
def show(z):return json.dumps(z,ensure_ascii=False,sort_keys=True)
def snap(dir):
    return {str(f.relative_to(dir)):dig(f.read_bytes()) for f in Path(dir).rglob('*') if f.is_file() and '.git' not in f.parts}
def data():
    names='窑盘 木轮 线轴 陶铃 纸鸢 桨叶 耳罩 竹钩 花架 油灯 器盒 拉链 鞋套 草绳 剪纸 彩泥'.split()
    out=[]
    for i in range(1,70):
        obj=names[(i-1)%len(names)]
        out.append(dict(turn=i,time=ts(i),user=f'我想把{obj}留在工作台旁边。上回我忘了拿{obj}，又跑了一趟。今天我给它画的标记是曲线{i}号。',assistant='好，东西先放工作台旁边。'))
    return out
def vec(s):
    # Synthetic test double, not a trained model; sparse trigram feature hash.
    a=[0]*2560
    for i in range(len(s) or 1):
        a[int.from_bytes(hashlib.blake2b(s[i:i+2].encode(),digest_size=4).digest(),'little')%2560]+=1
    return a
def fake_post(url,b,provider,*a,**kw):
    if 'input' in b:
        vs=b['input']['texts']
        return {'output':{'embeddings':[{'text_index':i,'embedding':vec(s)} for i,s in enumerate(vs)]},'usage':{'total_tokens':sum(len(s) for s in vs)}}
    ms=b['messages']; req=ms[-1]['content']
    if len(ms)==2 and '检索目录' in ms[0]['content']:
        obj=json.loads(req)
        content={'cards':[{'i':[int(i)],'k':'工作台'+i,'q':'准备开工要带什么'+i} for i in list(obj)[:6]]}
    elif '从未来往回找记忆' in req:
        import re
        n=int(re.search(r'共(\d+)行',req)[1])
        content={'h':[f'{i}#重新开工需要取物|查看昨天留下的标志' for i in range(1,n+1)]}
    elif len(ms)==2 and '各键等于题名' in ms[0]['content']:
        spec=json.loads(req)['questions'];content={}
        for k,z in spec.items():
            if z['type']=='noul':content[k]=.71
            elif k=='kind':content[k]='history'
            else:content[k]=list(z['criteria'])[0]
    else:
        content='仅供模拟的答复，不构成成绩。'
    st=content if isinstance(content,str) else json.dumps(content,ensure_ascii=False)
    return {'choices':[{'message':{'content':st},'finish_reason':'stop'}],'usage':{'prompt_tokens':len(req),'completion_tokens':len(st)}}

def run(h,evidence=None):
    for k,v in PINS.items():assert dig((h/'bench22'/k).read_bytes())==v,k
    sys.path.insert(0,str(h))
    import urllib.request, socket, ipaddress
    urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))
    def only_loopback(ev,args):
        if ev=='socket.connect' and not ipaddress.ip_address(args[1][0]).is_loopback:raise PermissionError('offline fixture')
    sys.addaudithook(only_loopback)
    from bench22 import runner,natural,gateway as g
    from bench22.systems import Gateway,CeilingExceeded
    from xiaojing_memory.official.bridge import CatStream,NAME,register,label_main_ingest
    from xiaojing_memory.official.core import Blocks,Entrant
    import sleep_clean as sc
    register();label_main_ingest(runner)
    history=data();q='上回我把陶铃放在哪里了，画了什么标记？'
    qa=['帮我想想之前哪些东西放在工作台上，有什么区别？','下次又准备去做东西，看看我有什么需要注意的？',q]
    iset=[dict(id=f'synthetic-{k}',persona='DEMO',kind='main',cutoff_turn=c,now=ts(c+1),question=qa[k%3])
          for k,c in enumerate([8,28,67])]
    with tempfile.TemporaryDirectory() as path,contextlib.ExitStack() as ex:
        p=Path(path); ledger=p/'ledger.jsonl'
        S=g.State
        S.ledger=g.Ledger(str(ledger));S.cache=g.Cache(str(p/'only-organizer.sqlite'));ex.callback(S.cache.db.close)
        S.entry_cost={};S.eval_token='synthetic-host-only';S.cap_usd=1000;S.run_ceiling_cny=50
        os.environ['BENCH22_EVAL_TOKEN']='synthetic-host-only'   # this is a standalone test process
        ex.enter_context(mock.patch.object(g,'_post',side_effect=fake_post))
        ex.enter_context(mock.patch.object(g,'UPSTREAM',''))
        ex.enter_context(mock.patch.object(g,'_local_post',side_effect=AssertionError('unused route')))
        hserv=g.ThreadingHTTPServer(('127.0.0.1',0),g.H);hserv.daemon_threads=True
        threading.Thread(target=hserv.serve_forever,daemon=True).start();ex.callback(hserv.server_close);ex.callback(hserv.shutdown)
        url='http://127.0.0.1:'+str(hserv.server_address[1])+'/v1'
        def gw(run,tag='DEMO',priv=False):return Gateway(url,run,f'{NAME}:{tag}:dev',evaluator=priv)
        def new(run):
            a=CatStream(gw(run));ex.callback(a.close);return a
        def rows():return [json.loads(l) for l in ledger.read_text('utf8').splitlines()]
        def result(r):return [r.prompt,r.used_turns,r.meta]
        before=snap(ROOT)
        # Outer evidence dir and official accounting are intentionally OUTSIDE the entrant's tree.
        t=time.perf_counter()
        blocked=Blocks()
        nrows=[{'轮次':i,'用户消息':r['user'],'逻辑时间':r['time']} for i,r in enumerate(history,1)]
        expected=list(sc.blocks(nrows))
        actual=[y for r in nrows if (y:=blocked.add((r['轮次'],r['逻辑时间'],r['用户消息'])))]
        assert expected==actual and len(actual)>=3
        main=p/'main';main.mkdir()
        args=SimpleNamespace(system=NAME,split='dev',run='demo-main',gateway=url,sentinel_n=3,seed=15,leaky=False)
        main_gw=Gateway(url,'demo-main',NAME)
        assert not runner.run_persona(args,None,{'DEMO':history},'DEMO',iset,str(main),main_gw,None)
        out=[json.loads(l) for l in (main/'contexts.jsonl').read_text('utf8').splitlines()]
        assert len(out)==len(iset) and all(not v['leak_turns_after_cutoff'] for v in out)
        assert any(v['used_turns'] for v in out)
        assert all(r['system']==NAME+':DEMO:dev' for r in rows())
        mr=rows();count=collections.Counter(r['tag'] for r in mr)
        assert count['cards']>=3 and count['associations']>=1 and count['typed-chat']>=1, count
        mm=out[-1]['meta'];assert mm['cards']>=14 and mm['associated_cards']>=1 and set(('near','far'))<=set(mm['indexed_channels'])
        assert any(v['meta']['decision']=='ready' and v['meta']['decision_calls']==2 for v in out)
        sargs=SimpleNamespace(**{**vars(args),'run':'demo-sentinel'})
        sentinel=runner.run_sentinel(sargs,iset,{'DEMO':history},str(main),None)
        assert sentinel['n_points']==3 and sentinel['n_leaks']==0
        ref=new('natural'); clock=ts(95)
        for r in history[:24]:ref.ingest(r)
        base=result(ref.retrieve(q,clock,24,item_id='NEVER-TRANSMIT-THIS-ID'))
        alt=result(ref.retrieve(qa[1],clock,24))
        assert base==result(ref.retrieve(q,clock,24))
        captured=[]
        def answer(row,async_ok):
            row['answer']='脚垫放在收纳架';captured.append(dict(row))
        marker='海盐尾羽'
        probe={'id':'N-SYN-TEMP','persona':'DEMO','cutoff_turn':24,'tier':'B',
               'tail':[dict(time=ts(25),user='我把'+marker+'放在收纳架。',assistant='好，放在收纳架。')],
               'script':[dict(user=marker+'放哪了？',time=ts(26)),dict(user='刚刚问的是哪件东西？',time=ts(27))]}
        natural.run_item(ref,None,24,probe,None,answer,NAME)
        assert len(captured)==2 and all(not c['leak_turns_after_visible'] for c in captured)
        assert any(marker in c['prompt'] for c in captured),'tail positive control'
        probeA={'id':'N-SYN-EMPTY','persona':'DEMO','cutoff_turn':24,'tier':'A','tail':[],
                'probe':dict(user=q,time=clock)}
        natural.run_item(ref,None,24,probeA,None,answer,NAME)
        assert marker not in captured[-1]['prompt'] and captured[-1]['prompt']==base[0]
        assert ref.mark()==24 and alt==result(ref.retrieve(qa[1],clock,24))
        # Invoke the published CLI, not a surrogate adapter. All fixtures/dumps belong to the evaluator.
        import subprocess,runpy
        fixture=p/'release';fixture.mkdir(); natdir=fixture/'synth';natdir.mkdir()
        def dump(path,rows):
            path.write_text(''.join(show(x)+'\n' for x in rows),'utf8')
        (fixture/'manifest.json').write_text(show({'personas':{'M01':{'history_file':'turns.jsonl'},'M02':{'history_file':'empty.jsonl'}}}),'utf8')
        dump(fixture/'turns.jsonl',[{'轮次':r['turn'],'逻辑时间':r['time'],'用户消息':r['user'],'助手回复':r['assistant']} for r in history])
        dump(fixture/'empty.jsonl',[])
        dump(fixture/'exam-inputs.jsonl',[dict(r,split='dev',persona='M01') for r in iset])
        (fixture/'review-only').mkdir()
        dump(fixture/'review-only'/'answer-key.jsonl',[{'id':iset[0]['id'],'rubric':{'required':['EVALUATOR-ONLY-SYNTHETIC']}}])
        dump(natdir/'natural-probes.jsonl',[dict(probe,split='dev',persona='M01'),dict(probeA,split='dev',persona='M01')])
        dump(natdir/'natural-key.jsonl',[{'id':v['id'],'class':'X'} for v in (probe,probeA)])
        outer=p/'outer';outer.mkdir()
        with mock.patch.object(runner,'ROOT',str(outer)),mock.patch.object(natural,'ROOT',str(outer)):
            for cmd in (['main','--sentinel','--sentinel-n','2'],['natural','run','--natural',str(natdir),'--workers','1']):
                av=['cat-bench22',*cmd,'--release',str(fixture),'--system',NAME,'--run','cli','--split','dev','--gateway',url]
                with mock.patch.object(sys,'argv',av):
                    runpy.run_module('xiaojing_memory.official',run_name='__main__')
        cli_rows=[json.loads(l) for l in next(outer.rglob('turns.jsonl')).read_text('utf8').splitlines()]
        # Upstream natural summary reads a *different reporting path*. Mirror an immutable ledger
        # snapshot at the evaluator side; do not create a second live gateway, cap or ledger.
        import shutil
        view=outer/'runs'/'bench22'/'natural'/'spend-ledger.jsonl'
        view.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ledger,view)
        assert dig(view.read_bytes())==dig(ledger.read_bytes())
        with mock.patch.object(natural,'ROOT',str(outer)):
            natural_C=natural.system_cost('cli',NAME,'dev',cli_rows)
        assert natural_C['ingest']>0 and natural_C['retrieve']>0
        clisent=json.loads(next(outer.rglob('sentinel-enforced.json')).read_text('utf8'))
        assert len(cli_rows)==3 and clisent['n_points']==2 and clisent['n_leaks']==0
        assert all(not x['leak_turns_after_visible'] for x in cli_rows)
        assert not any('EVALUATOR-ONLY-SYNTHETIC' in x['prompt'] for x in cli_rows)
        # Denial controls run in a separate disposable worker-policy process, never against private files.
        guard_src="import sys,socket,os;from pathlib import Path;sys.path.insert(0,sys.argv[1]);from xiaojing_memory.official.worker import policy;sys.addaudithook(policy)\nfor task in [lambda:open(sys.argv[2]).read(),lambda:open(sys.argv[3],'w'),lambda:socket.socket(),lambda:os.listdir(Path(sys.argv[2]).parent)]:\n try:task()\n except PermissionError:continue\n raise AssertionError('capability unexpectedly allowed')"
        gtest=subprocess.run([sys.executable,'-B','-X','utf8','-c',guard_src,str(ROOT),str(fixture/'manifest.json'),str(fixture/'created.txt')],capture_output=True)
        if gtest.returncode:raise RuntimeError(gtest.stderr.decode('utf8','replace'))
        assert not (fixture/'created.txt').exists()
        # Validate actual child wiring: no question ID, gold or key in RPC event payloads;
        # only the evaluator sends the latter two to its own processing code.
        seen=[]
        call=ref._post
        def record(pkt):
            if 'op' in pkt:seen.append(pkt)
            return call(pkt)
        ref._post=record
        assert base==result(ref.retrieve(q,clock,24,item_id='NEVER-TRANSMIT-THIS-ID'))
        assert seen==[{'op':'retrieve','args':(q,clock,24)}]
        assert ref.proc.args==[sys.executable,'-B','-s','-P','-X','utf8','-c',ref.proc.args[-2],str(ROOT)]
        # Bad responses / timeouts must not turn into a cached no-op or a valid answer.
        import io,urllib.error,urllib.request
        limited=gw('mock-429')
        def rate(*args,**kw):
            raise urllib.error.HTTPError(url,429,'Synthetic limit',{},io.BytesIO(b'SYNTHETIC_429'))
        rate_entry=CatStream(limited)
        with mock.patch.object(urllib.request,'urlopen',side_effect=rate) as attempts,mock.patch('time.sleep',return_value=None):
            try:rate_entry.ingest(history[0])
            except RuntimeError as ex429:assert '429' in str(ex429)
            else:raise AssertionError('429 turned into success')
            assert attempts.call_count==6 and rate_entry.proc is None
        badgw=gw('failure')
        def broken(*args,**kw):raise TimeoutError('synthetic provider timeout')
        badgw.embed=broken
        bad=CatStream(badgw)
        try:bad.ingest(history[0])
        except TimeoutError:pass
        else:raise AssertionError('lost provider exception')
        assert bad.proc is None
        bad=new('bad-shape');bad.gw.embed=lambda *a,**k:[[float('inf')]]
        try:bad.ingest(history[0])
        except (RuntimeError,ValueError):pass
        else:raise AssertionError('invalid vector accepted')
        assert bad.proc is None
        cold=new('cold')
        for r in history[:24]:cold.ingest(r)
        assert alt==result(cold.retrieve(qa[1],clock,24)) and base==result(cold.retrieve(q,clock,24))
        old=history[0].copy();old['user']='我把纸偶交给岚舟，请他收在南边的蓝柜。'
        future=history[1].copy();future['user']='我改了主意。纸偶交给素理，收在北边的紫柜。'
        tw=new('twin');tw.ingest(old)
        earlier=tw.retrieve('纸偶现在由谁收着？',ts(2),1)
        tw.ingest(future);later=tw.retrieve('纸偶现在由谁收着？',ts(3),2)
        assert '紫柜' not in earlier.prompt and '蓝柜' in earlier.prompt and '紫柜' in later.prompt
        tw.rewind(1);assert earlier.prompt==tw.retrieve('纸偶现在由谁收着？',ts(2),1).prompt
        for bad in [2,False]:
            chk=new('invalid')
            try:chk.retrieve(q,clock,bad)
            except RuntimeError:pass
            else:raise AssertionError('cutoff accepted')
        try:CatStream(gw('reject',priv=True))
        except ValueError:pass
        else:raise AssertionError('privileged Gateway accepted')
        # Real organizer ledger/403 client: every part is counted before a further call.
        budget='ceiling-demo'
        e=gw(budget,priv=True)
        e.chat('deepseek-v4.1-flash',[{'role':'user','content':'合成评测答题'}],'answer','synthetic-answer')
        e.chat('deepseek-v4.1-flash',[{'role':'user','content':'合成评测判分'}],'judge','synthetic-judge')
        b=new(budget);b.ingest(history[0])
        prior=[r for r in rows() if r['run']==budget]
        assert {'answer','judge','ingest'}=={r['phase'] for r in prior}
        assert all(r['entry']==(r['phase']=='ingest') for r in prior)
        c=sum(r['cost_cny'] for r in prior)
        assert c>0
        # Start just short of ceiling, allow a legitimate billed call to cross it, next is refused.
        S.run_ceiling_cny=c+0.00000002
        try:b.retrieve(q,ts(2),1)
        except CeilingExceeded: pass
        try:b.retrieve(q,ts(2),1) if b.proc else gw(budget).embed([q],'retrieve')
        except CeilingExceeded: pass
        else:raise AssertionError('missing real 403')
        assert b.proc is None,'actual entry must terminate when real Gateway raises CeilingExceeded'
        S.run_ceiling_cny=50
        assert all(r['phase'] in ('answer','judge','ingest','retrieve') for r in rows())
        assert all(r['model'] in ('qwen3.7-text-embedding','deepseek-v4.1-flash') for r in rows())
        assert 'NEVER-TRANSMIT-THIS-ID' not in ledger.read_text('utf8')
        if evidence:
            import shutil
            evidence=evidence.resolve()
            if evidence==ROOT or evidence.is_relative_to(ROOT):raise ValueError('keep evaluator evidence outside source')
            evidence.mkdir(parents=True,exist_ok=False)
            for src,name in [(main/'contexts.jsonl','synthetic-main-contexts.jsonl'),(main/'sentinel-enforced.json','main-sentinel.json'),(next(outer.rglob('sentinel-enforced.json')),'cli-sentinel.json'),(next(outer.rglob('turns.jsonl')),'natural-cli.jsonl'),(ledger,'synthetic-organizer-ledger.jsonl')]:
                shutil.copyfile(src,evidence/name)
        after=snap(ROOT);assert before==after,'entrant tree changed'
        return {'fixture':'synthetic only; no real model or fee','official_natural_reporting_view_C':natural_C,'harness_commit':UPSTREAM_COMMIT,
                'harness_files':PINS,'main_cutoffs':[x['cutoff_turn'] for x in out],
                'main_uses':[x['used_turns'] for x in out], 'main_result_meta':[x['meta'] for x in out],
                'source_prompt_hashes':[x['prompt_sha256'] for x in out],
                'closed_at':[b[-1][0] for b in actual], 'main_gateway_tags':dict(count),
                'system_cache_hits_billed':sum(1 for r in rows() if r['cached'] and r['cost_cny']>0),
                'gateway_rows':len(rows()),'per_model':dict(collections.Counter(r['model'] for r in rows())),
                'ceiling_test_phases':sorted(r['phase'] for r in prior),'ceiling_propagation':'pass',
                'cli_main_sentinels':clisent['n_points'],'cli_natural_answered_turns':len(cli_rows),'policy_denial_controls':4,
                'bad_gateway_error_controls':3, 'natural_tail_seen_then_restored':True,'time_twin_early_then_late':True,
                'order_and_fresh_process':True,'official_canaries':sentinel['n_points'],'leaks':sentinel['n_leaks'],
                'unchanged_source_tree_files':len(before),'wall_seconds':round(time.perf_counter()-t,3)}
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--harness',type=Path,required=True)
    ap.add_argument('--evidence',type=Path,help='optional NEW external evaluator evidence directory')
    opt=ap.parse_args();print('RESULT '+show(run(opt.harness.resolve(),opt.evidence)))
