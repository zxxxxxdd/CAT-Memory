"""Ephemeral local-only llama.cpp runner. No cloud fallback. Run synthetic inputs only."""
from pathlib import Path
import os,subprocess,secrets,time,http.client,json,socket
from contextlib import contextmanager
from schema import response

BIN=os.environ.get('XJ_LLAMA_SERVER')
MODEL=os.environ.get('XJ_GGUF')
def unique(items):
    data={}
    for k,v in items:
        if k in data:raise ValueError('duplicate key')
        data[k]=v
    return data

class Local:
    def __init__(self,port,key):
        self.port=port
        self.key=key
        self.stats=[]
    def request(self,endpoint,payload=None,timeout=160):
        last = None
        for attempt in range(4):
            conn=http.client.HTTPConnection('127.0.0.1',self.port,timeout=timeout)
            try:
                data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode()
                conn.request('GET' if data is None else 'POST',endpoint,data,{'Content-Type':'application/json','Authorization':'Bearer '+self.key})
                r=conn.getresponse()
                body=r.read(128000)
                if r.status==500:
                    last=body[:200]
                    time.sleep(0.6)
                    continue
                if r.status!=200:raise RuntimeError('local model status '+str(r.status))
                return json.loads(body)
            finally:
                conn.close()
        raise RuntimeError('local model status 500 after retries: '+repr(last))
    def ask(self,system,payload,limit=850):
        t=time.monotonic()
        r=self.request('/v1/chat/completions',dict(
            model='xj-local',temperature=0,seed=114,stream=False,max_tokens=limit,
            response_format=response(payload),
            messages=[dict(role='system',content=system),dict(role='user',content=json.dumps(payload,ensure_ascii=False,separators=(',',':')))]))
        answer=r['choices'][0]
        self.stats.append(dict(seconds=round(time.monotonic()-t,2),tokens=r['usage']['completion_tokens'],
                               prompt=r['usage']['prompt_tokens'],finish=answer['finish_reason']))
        print('local generation',len(self.stats),self.stats[-1],flush=True)
        if answer['finish_reason']!='stop':raise ValueError('unfinished output')
        return json.loads(answer['message']['content'],object_pairs_hook=unique)

@contextmanager
def launch():
    if not (BIN and MODEL and Path(BIN).is_file() and Path(MODEL).is_file()):
        raise ValueError("set XJ_LLAMA_SERVER and XJ_GGUF to local files for the optional local organizer")
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    key=secrets.token_hex(24)
    args=[str(BIN),'-m',str(MODEL),'-ngl','99','--cpu-moe','--moe-cache-mib','2880',
          '--moe-cache-cpu-share','0.04','--load-mode','dio','--lazy-mode','on','--kv-unified',
          '-c','6144','-np','1','-fa','on','-ctk','q8_0','-ctv','q8_0','-t','10','-ub','512','-b','1024',
          '--host','127.0.0.1','--port',str(port),'--no-webui','--reasoning','off','--alias','xj-local',
          '--api-key',key,'--no-warmup']
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('LLAMA_ARG','HF_TOKEN','HTTP_PROXY','HTTPS_PROXY','ALL_PROXY'))}
    env.update(HF_HUB_OFFLINE='1',NO_PROXY='127.0.0.1')
    start=time.monotonic()
    with open('runtime.log','wb') as log:
        p=subprocess.Popen(args,cwd=Path(BIN).parent,env=env,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),stdin=subprocess.DEVNULL,stdout=log,stderr=log)
        try:
            client=Local(port,key)
            while time.monotonic()-start<110:
                if p.poll()!=None:raise RuntimeError('local process exited '+str(p.returncode))
                try:
                    if client.request('/health',timeout=3).get('status')=='ok':break
                except (OSError,RuntimeError):pass
                time.sleep(.6)
            else:raise TimeoutError('model load')
            print('local ready',round(time.monotonic()-start,1),flush=True)
            yield client
        finally:
            if p.poll() is None:
                p.terminate()
                try:p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(10)
            print('local stopped',p.pid,flush=True)

