"""Explicit holiday / lunar date anchors, China civil dates. Never create an annual recurrence."""
from datetime import date,timedelta
import re
from pathlib import Path
from collections import defaultdict
months=defaultdict(list)
for line in Path(__file__).with_name('lunar.csv').read_text('ascii').splitlines():
    y,m,leap,d,n=line.split(',')
    months[int(m),int(leap)].append((date.fromisoformat(d),int(n)))
CN='零一二三四五六七八九'
def num(s):
    s=s.replace('初','').replace('两','二').replace('正','一').replace('冬','十一').replace('腊','十二').replace('廿','二十')
    if s.isdecimal():return int(s)
    if len(s)==1 and s in CN:return CN.index(s)
    if s.count('十')==1:
        a,b=s.split('十')
        if len(a)<2 and len(b)<2 and a in CN and b in CN:return 10*CN.index(a or '一')+CN.index(b or '零')
    return 0
N=r'[一二三四五六七八九十两廿0-9]{1,3}'
HOLIDAY=re.compile(rf'(?P<base>春节|除夕|元旦|中秋节|端午节|国庆节|劳动节|清明节|元宵节|(?:大年|正月)初{N}|(?:农历|阴历)(?:闰)?(?:正|冬|腊|{N})月初?{N}[日号]?|(?:正|腊|冬)月初?{N}[日号]?)(?:(?P<side>前|后)第?(?P<off>{N})天)?')
def occasion(s,at):
    matches=list(HOLIDAY.finditer(s))
    if len(matches)!=1 or re.search(r'去年|前年|上个|每年|之前的|刚过|已经过|上次|过去的|往年|前几年|那年|[0-9]{4}年|上个月|明天|后天|下周|下个月|不是|并非|不去|原来|当时|假如|要是|如果|[？?]',s):return
    m=matches[0];b=m['base']
    if b=='清明节' or s[m.end():].startswith(('前','后')):return
    off=num(m['off']) if m['off'] else 0
    if off>60 or (m['off'] and off<=0):return
    shift=timedelta(days=-off if m['side']=='前' else off)
    solar={'元旦':(1,1),'国庆节':(10,1),'劳动节':(5,1)}
    if b in solar:
        stream=[date(y,*solar[b])for y in (at.year,at.year+1)]
    else:
        if b in ('春节','除夕','元宵节','中秋节','端午节'):
            month,day={'春节':(1,1),'除夕':(1,1),'元宵节':(1,15),'中秋节':(8,15),'端午节':(5,5)}[b]
            if b=='除夕':shift-=timedelta(days=1)
        elif b.startswith(('大年','正月初')):
            month,day=1,num(b[2:])
        else:
            lunar=re.sub('农历|阴历|闰|号|日','',b)
            a,z=lunar.split('月')
            month,day=num(a),num(z)
        stream=[d+timedelta(days=day-1) for d,n in months.get((month,int('闰'in b)),()) if 1<=day<=n]
    for t in stream:
        if t<at and (at-t).days>60:continue
        when=t+shift
        if at<when<=at+timedelta(days=120):
            yield when,m[0]
            break
