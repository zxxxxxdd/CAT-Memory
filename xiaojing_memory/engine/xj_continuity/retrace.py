"""Visibility and raw row representation shared by both readers."""
import re,json
from ._core.constraints import refused,protected,limited,time_rule,private_read as prior_permission
from ._core.experience import SUPPRESS,safe
from ._core.memory_index import archive_ok
from ._core.terse import fmt,local
def private_read(q):
    plain=''.join(c for c in q if c.isalnum())
    if re.search('(?:有人|别人|朋友|同事|他|她|旁人|其他人|旁边|身边).{0,12}(?:看|听|盯|拿着).{0,10}(?:屏幕|手机|聊天|对话|私聊|私事)|(?:投屏|直播|公放|屏幕共享|共享屏幕|捡到.{0,8}手机|我不是本人)',plain):return False
    return prior_permission(q)
def acceptable(t,ts,s):
    return bool(s and len(s)<=1500 and archive_ok(s) and safe(s) and not (refused(s)or limited(s)or protected(s)or time_rule(t,local(ts),s)or SUPPRESS.search(s)))
def row(t,ts,s):return tuple(json.loads(fmt(t,local(ts),s,'')))
