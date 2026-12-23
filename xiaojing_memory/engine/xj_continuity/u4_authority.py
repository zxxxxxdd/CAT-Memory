"""Reconstruct any new owner-only packet through the same archive contract. A failed
gate returns no reference. This module has no plugin, message-sending or QQ dependencies.
The calendar and assistant special cases are deliberately not re-issued by this path.
"""
import json,sys
from .u4_recall import eligible,private_read,local,refused,good_request
from .u4_reader import sha
from ._core.evidence import Archive,Message,Span,Access,Packet,Plan
from ._core.terse import MARK,deliver,valid
from ._core.memory_index import archive_ok
def opened(db,access,now,query):
    if not db.allowed(access) or db.incomplete:return
    if not eligible(query) or not private_read(query) or refused(query)or not good_request(query):return
    v=db.read(access,now)
    if v is None:return
    v.check()
    return v,sha(query.encode())
def confirm(db,access,now,current,receipt,text,signature):
    if not receipt or not db.allowed(access):return Packet('denied','')
    view,question_hash=receipt
    if not isinstance(current,str)or sha(current.encode())!=question_hash or sha(text.encode())!=signature:return Packet('changed','')
    if db.incomplete or db is not view.db or view.version!=db._version or local(now)!=view.at:return Packet('stale','')
    if not text.startswith(MARK+'\n')or len(text)>4245:return Packet('shape','')
    try:
        head,note,*lines=text.split('\n')
        if head!=MARK or not note or not 1<=len(lines)<=12:return Packet('shape','')
        plan=[]
        for line in lines:
            r=json.loads(line)
            if not isinstance(r,list)or len(r)not in (4,5)or type(r[0])is not int or not all(isinstance(a,str)for a in r[1:]):return Packet('malformed','')
            t=r[0];origin=view.owner(t)
            if not origin or origin.text!=r[3]or not archive_ok(origin.text):return Packet('source','')
            plan.append(Span(t,0,len(origin.text),r[4]if len(r)>4 else ''))
        candidate=deliver(db,view,access,now,Plan('selected',note,tuple(plan)),required=[v.turn for v in plan])
        if candidate.system_reference!=text or not valid(view,candidate):return Packet('source','')
        if not db.allowed(access):return Packet('denied','')
        view.check();return candidate
    except (ValueError,TypeError,KeyError,IndexError,OverflowError):return Packet('bad_reference','')
