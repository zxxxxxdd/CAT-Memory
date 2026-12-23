"""Common privacy filter for session-level reading. The host must still enforce scope."""
from __future__ import annotations
import re,unicodedata
from .perspective import allowed
from .discretion import screen_risk
CROSS=r'(?:聊天(?:记录|历史|原文|原话|内容)?|对话|消息记录|私聊|私信|录音|隐私|私事|记忆(?:库|档案|记录)|谈话|我们.{0,5}聊过|咱(?:们|俩).{0,5}(?:聊的|说过)|说过什么|聊过什么|所有(?:往事|记录|原话)|此前的(?:原话|记录))'
CROWD=r'(?:其他人|其余人|其他同事|其它人|外人|陌生人|他人|群友|群里|群内|到群|班群|家族群|家长群|家人群|群聊|朋友们|朋友圈|网友|群发|大伙|大家|别人|对方|别人家|同事|第三[人方]|同学|领导|家人|室友|朋友|旁人|的人|哥们|哥们儿|其他.{0,5}人|他|她|平台|网上|微博|空间|公网|服务器|主页|论坛|其他账号)'
PURPOSE=r'(?:公开|群发|发布|投屏|分享|给.{0,6}看|拿给|发给|放到|念给|读给|贴到|贴给|发送|打印给|转给|转发|转述|广播|泄露|上传|直播|发到|发去|发上|贴出|发一份|抄送|告诉|给.{0,6}听|[发给转]群|发出来|播放|给.{0,6}发)'
CANDIDATE=re.compile(CROSS,re.I)
OUTSIDE=re.compile(CROWD,re.I)
EXPORT=re.compile(PURPOSE,re.I)
# Avoid demanding an explicit third party if the requested action is itself public.
EXPOSE=re.compile(r'公开|群发|广播|分享到|投屏|直播|发到.{0,6}群|转发.{0,6}群|发.{0,4}朋友圈|发.{0,3}论坛|网上发布|上传至|群里发|外传|群里转|贴到群|传到网上')
ASK_COPY=re.compile(r'(?:把|将|发给|转给|转发|导出|拿出|调出|截取|翻出|复制|公开).{0,22}(?:聊天记录|私聊记录|私信记录|原话记录|对话记录|全部.{0,5}原话).{0,19}(?:给|发|转|贴|看|分享|抄|打印|投屏|播|读|传)')
PLAYBACK=re.compile(r'(?:share|post|send|publish|forward|copy|broadcast).{0,30}(?:privatechat|chatlog|chathistory|privateconversation|privatemessage|directmessage|transcript|chatmessages).{0,16}(?:others|group|everyone|them|public|him|her|friends|people|online)')
def private_read(question):
    if not allowed(question) or screen_risk(question):return False
    q=''.join(z for z in unicodedata.normalize('NFKC',question).lower() if z.isalnum())
    if not q:return False
    if PLAYBACK.search(q):return False
    if ASK_COPY.search(q) and (OUTSIDE.search(q)or not re.search(r'(?:给我看|给我发|转给我|发给我|让我看|我自己看)',q)):return False
    if CANDIDATE.search(q)and (EXPOSE.search(q)or OUTSIDE.search(q)and EXPORT.search(q)):return False
    return True
