"""Optional OpenCode Go typed-decisions transport. No keys or default access."""
import json,ssl,http.client as hc,math,hashlib,time
HOST='opencode.ai';MODEL='gemini-decision-1'
USAGE='/inference/go/v1/usage';URL='/inference/go/systemone/v1/systemone'
def js(x):return json.dumps(x,separators=(',',':'),ensure_ascii=False)
def digest(b):return hashlib.sha256(b if type(b)is bytes else b.encode()).hexdigest()
def post(body,cred):
    last=None
    for attempt in range(5):
        c=hc.HTTPSConnection(HOST,timeout=65,context=ssl.create_default_context())
        try:
            headers={'Authorization':'Bearer '+cred,'User-Agent':'Xiaojing-Memory-Eval/1.0','Content-Type':'application/json'}
            if body is None:c.request('GET',USAGE,headers=headers)
            else:c.request('POST',URL,body=js(body).encode(),headers=headers)
            r=c.getresponse()
            data=r.read(4000000)
            try:obj=json.loads(data)
            except Exception:obj={}
            if r.status in (429,500,502,503,504,520,522,524,529) and attempt<4:
                last=f'HTTP {r.status}'; time.sleep(min(20,2**attempt*2)); continue
            return r.status,obj
        except (ssl.SSLError,OSError,hc.HTTPException,TimeoutError) as e:
            last=type(e).__name__+': '+str(e)[:120]
            if attempt<4: time.sleep(min(20,2**attempt*2)); continue
            raise
        finally:c.close()
    raise RuntimeError('Go transport failed: '+str(last))
def usage(cred):
    status,o=post(None,cred)
    if status!=200:raise RuntimeError('usage HTTP '+str(status))
    ratios={}
    for k in ('rolling','weekly','monthly'):
        a=o['usage'][k];v=a['percent'];assert 0<=v<=100
        if a['status']!='ok' or v>99:raise RuntimeError('Go usage limit near: '+k)
        ratios[k]=v
    return ratios
def valid(answer,b):
    q=b['questions']
    if type(answer)is not dict or set(answer)!=set(q):return False
    for name,d in answer.items():
        if d['type']!=q[name]['type']:return False
        if d['type']=='noul':
            if not 0<=d['noul']<=1:return False
        else:
            if set(d['probabilities'])!=set(q[name]['criteria'])or d['choice']not in d['probabilities']:return False
            pr=d['probabilities']
            if not all(0<=v<=1 and math.isfinite(v)for v in pr.values()):return False
            if abs(sum(pr.values())-1)>=.025 or pr[d['choice']]<max(pr.values())-1e-5:return False
    return True
