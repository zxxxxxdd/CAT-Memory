import time
SEED=114
def invoke(llm,text,limit=700,fmt=None):
    body=dict(model='xj-local',temperature=0,seed=SEED,stream=False,max_tokens=limit,
              messages=[dict(role='user',content=text)])
    if fmt is not None:body['response_format']=fmt
    start=time.monotonic()
    r=llm.request('/v1/chat/completions',body,timeout=220)
    ans=r['choices'][0];u=r['usage'];msg=ans['message']
    t=msg['content'].strip()
    if msg.get('reasoning_content')or any(e in t for e in ('<think>','</think>')):raise RuntimeError('unexpected reasoning')
    if not t or ans['finish_reason']!='stop':raise ValueError('unfinished generation '+str(ans['finish_reason']))
    if u['prompt_tokens']+u['completion_tokens']>=6144:raise ValueError('context limit')
    return dict(text=t,inp=u['prompt_tokens'],out=u['completion_tokens'],seconds=round(time.monotonic()-start,3),finish=ans['finish_reason'])
