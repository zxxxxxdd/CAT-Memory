from .u4_source import js
from ._core.terse import local
def today(at):
    d=local(at)
    return d.date().isoformat()+'周'+'一二三四五六日'[d.weekday()]+' '+d.strftime('%H:%M')
def line(a):
    return js(a).replace('\u2028','\\u2028').replace('\u2029','\\u2029')
def active_pool(old,mandatory,offers):
    assert set(mandatory)<=set(old)
    base=list(old);removed=[]
    for t in offers:
        if t in base:continue
        if len(base)>=120:
            u=next((k for k in reversed(base) if k not in mandatory and k not in offers),None)
            if u is None:raise ValueError('pool cannot be bounded')
            base.remove(u);removed.append(u)
        base.append(t)
    return base,removed
