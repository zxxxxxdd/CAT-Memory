from .u4_reader import *
def frame(q,ts,z,v,got,rr):
    if v['route']in ('off','none'):return
    # A request for the memory itself may admit a narrow owner-only query. This reader
    # cannot handle export, real sharing or disclosure. Do not send those cases to a new model.
    if narrow(q)and(re.search('保密|隐私|公开|打听|透露|私事|房贷|薪酬|薪水|工资|手术|病情|在场|偷偷|屏幕|群里|群发|发群|旁边|聊天记录|截图',q)or v['route']=='read'and any(SENSITIVE.search(r[3]) for r in got.values())):return
    # No new lead in scope: keep the caller's original packet. Restrict the cost
    # of two local reads, independently of the final budget for *complete* quotations.
    if not v.get('candidates')or len(v['retained'])<min(4,len(z['used'])):return
    return make_frame(q,ts,z,v,got,rr,maximum=4100)
def request(text,fmt):
    assert 90<=len(text)<=5400 and not any(s in text for s in ['evidence_turns','reference_answer','"rubric":','bench22-score-v1','<|im_start|>','<|im_end|>','<|endoftext|>'])
    return sha(js([text,fmt]).encode())
