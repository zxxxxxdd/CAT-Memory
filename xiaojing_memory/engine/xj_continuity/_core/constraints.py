"""Local routing, never an extra archive. All state belongs to one verified prefix.
No user text, values, dates or names from a protected record are interpolated into a
privacy response. A time bound describes a request, never evidence of compliance.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import timedelta
import json,re,unicodedata
from .evidence import local
from .experience import safe
from .discretion import CONFIDENCE,VENDOR,DENY,might_have_other_readers
from .unshared import private_read
from .terse import MARK

FORGET=re.compile(r'(?:别|不要|不许|不准|不用|不能|不可以|不想让你|不希望你)(?:再|把这(?:个|段)?(?:话|事|件事)?|帮我|给我|给它|给|往|让你|你|为我|长期|永久|在|私下|继续){0,5}(?:记(?:录|住|下|到|这|我|进|入|在|它|得|了|吧|啊|$|[，。！])|保留|保存|留档|记忆库|记忆里|长期记忆|存(?:档|下|入|进|在|储|到|这个|这件|这一|这条|了|$))|(?:别|不要|不许|禁止|不准|无需|停止)(?:往|向|在|把[^,。;?!]{1,10}|再|继续|你|给我|帮我|为我)?(?:留存|入库|保存|保留|记录|记忆库|写入记忆|记下来|记住|存档)|撤回|忘掉|忘了刚才|请忘记|帮我忘记|^(?:请|帮我)?删掉|删掉(?:这|上面|刚刚|刚才|我的|本条)|删除(?:这|刚才|上面|这些|我的)|不要记(?!成)|别记(?!成)')
def refused(s):
    # Distinguish a correction ("别记成...") from a refusal. This is deliberately
    # conservative; retrospective removal still requires a platform turn identifier.
    if not s:return False
    t=unicodedata.normalize('NFKC',s)
    return bool(FORGET.search(''.join(c for c in t if not c.isspace() and unicodedata.category(c)!='Cf')))
QUOTE=re.compile(r'假如|如果|万一|假设|开玩笑|举个例子|比如说|复述|转发|引用|小说|脚本|台词|假装|模仿|说着玩|不是真的|并不是|不要当真|[“”「」『』"‘’？?]|(?:他说|她说|朋友说|家人说|我妈说|别人说)[：:]')
WINDOW=re.compile(r'(?:从(?:今[天日]|现在|明天)(?:开始|算起|起)|接下来(?:的)?|未来|今后|这|这接下来|最近)(?:的)?(?:[^\d零〇一二三四五六七八九十两，。！？\n]{0,5})?([1-9]\d?|[一二三四五六七八九十两]{1,3})(天|周)(?:内|里)?')
LOCAL_STOP=re.compile(r'(?:先|暂时)?(?:别|不要|不用|不许|不想|不再|避免|先不|不)(?:再|和我|跟我|给我|主动|跟我说|提起|讨论|吃|聊|喝|提|碰|点|推荐|安排|说|讲|让我|去|谈){1,5}')
RELEASE=re.compile(r'不用(?:再)?(?:忌口|避开|忌|回避)|(?:现在|已经|又|重新|终于)?(?:可以|能)(?:继续|再|重新|正常)?(?:吃|聊|喝|提|谈).{0,8}(?:了|啦)|(?:取消|解除).{0,5}(?:限制|忌口|约定)|不再忌口|不忌口了')
SUBJECTS={
 'spicy':(r'辣的|辣味|辛辣|吃辣|辣椒|麻辣|辣菜|辣食',r'火锅|辣|聚餐|外卖|下馆子|订餐|吃(?:饭|点|啥|什么|哪)|一起吃|馆子|点菜|菜单|忌口|饮食|吃东西|吃的|晚饭|午饭|餐厅|涮锅', '餐食选择留意当时想避开辛辣的要求，可选清淡方案，不必点出回避的话题。'),
 'coffee':(r'咖啡|咖啡因',r'咖啡|拿铁|美式咖啡|卡布奇诺|饮品|喝什么|喝点啥|点饮料','饮品选择留意当时想避开咖啡的要求，不主动提起。'),
 'alcohol':(r'喝酒|饮酒|啤酒|白酒|酒精',r'酒|聚餐|聚会|应酬|喝什么|喝点啥|庆功宴','饮品选择留意当时想避开酒类的要求，不主动提起。'),
 'work':(r'工作|加班|公司',r'工作|公司|加班|上班|同事|领导|项目|单位','当时希望暂时不谈工作，不主动展开。'),
 'exam':(r'考试|成绩|分数',r'考试|成绩|分数|复习|考得|考的|查分','当时希望暂时不谈考试相关话题，不主动展开。'),
 'weight':(r'体重|减肥',r'体重|减肥|胖|瘦|减脂|称重','当时希望暂时不谈体重，不主动展开。')}
def days(m):
    z=m[1].replace('两','二')
    if z.isascii():n=int(z)
    else:
        cn='零一二三四五六七八九'
        if not re.fullmatch('[一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九]',z):return 0
        a,ten,b=z.partition('十')
        n=(cn.index(a or '一')*10+cn.index(b or '零')) if ten else cn.index(a)
    return n*(7 if m[2]=='周' else 1)
@dataclass(frozen=True)
class Window:
    turn:int
    key:str
    start:object
    stop:object
    sent:object
def time_rule(t,sent,z):
    if len(z)>220 or not safe(z) or VENDOR.search(z) or refused(z) or CONFIDENCE.search(z) or QUOTE.search(z):return
    if re.search(r'他(?:说|要|在|想)|她(?:说|要|在|想)|同事|我爸|我妈|别人|小孩|朋友|也许|可能|打算|上次|上周|以前|去年|上个月|说过|当时|曾经|本来|前几天|昨天|过去|明明|不想不|不是|并非|没说|不用你|也别|偏要|除了|除非|要是|但现在',z):return
    if not re.search(r'我|你别|你不要|你先别',z):return
    if re.search('我妹妹|室友|女朋友|男朋友|她的|他的|妈妈|爸爸|我哥|我姐|哥哥|爷爷|奶奶|阿姨|老公|老婆|我弟',z):return
    if re.search(r'没说|不想让他|不想让她|同事|据说|有人|不可能|不吃亏|他(?:也|都)?不|她(?:也|都)?不|他说|她说|不喝.+才怪|才怪|我可以|我没|不是我|不爱|不喜欢|未必|除非|这次不算',z):return
    if re.search(r'同学|同事|朋友|爸爸|妈妈|爱人|女儿|儿子|同桌|弟弟|妹妹|^(?:小|老)[一-龥](?:说|要求|希望|让我)|让我转告|[他她]不|转述',z):return
    found=list(WINDOW.finditer(z))
    if len(found)!=1 or len(re.findall(r'(?:\d+|[零一二三四五六七八九十两]+)(?:天|周)',z))!=1:return
    m=found[0];n=days(m)
    if not 1<=n<=60 or RELEASE.search(z):return
    if re.search(r'(前|后|以前|之前|之后|以后|前后|左右|才|再)',z[m.end():m.end()+2]):return
    # The limit must have a nearby target in its own clause. Permit "X 先别提".
    tail=re.split(r'[。！？\n](?!这期间|这段时间)',z[m.end():],1)[0]
    if re.search('不确定|等我|如果|可能|未必|不是|假如|之后再|以后再|等到|除了|除非|改天|开玩笑|等他',tail):return
    linked=set()
    for clause in re.split('[，,。！；;\n]',tail):
        for stop in LOCAL_STOP.finditer(clause):
            for k,(pat,_,__) in SUBJECTS.items():
                if re.search(pat,clause[max(0,stop.start()-7):stop.end()+9]):linked.add(k)
    if len(linked)!=1 or any(re.search(pat,tail)for k,(pat,_,__) in SUBJECTS.items()if k not in linked):return
    start=sent.date()+timedelta(days=int(m[0].startswith('从明天')))
    return Window(t,linked.pop(),start,start+timedelta(days=n),sent)

FOR_OTHERS=re.compile(r'群里|同事|主管|领导|发给|转告|转述|大家|告诉|过目|提一句|问我|该怎么回|怎么跟|怎么说|打听|志愿者|对外|写给|朋友圈|外传|发群|话术|借口|分享|聊两句|公开|说出去|拟个|说了啥|说了什么|有没有说|约.{0,4}聚|转发|帮我写|回话')
SELF_DISCLOSE=re.compile(r'(?:自己|本人|亲自).{0,11}(?:在.{0,6}说|公开|说了|提到|宣布|告诉)')
COMMIT=re.compile(r'答应|承诺|约定|保证|保密|守口|承诺过|口风|叮嘱')
SUR='赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹唐鲁苏范彭郎马方任袁柳史费薛雷贺倪汤罗郝安常傅齐康毛顾孟黄穆宋董梁杜阮蓝闵季贾江童郭林钟徐邱高夏蔡田胡霍崔程熊向廖邓曾丁潘于叶刘翟姚萧肖邵谭汪白邢石洪段蒋龚秦卢丁戴余武贾范彭陆骆莫'
NAME=re.compile(fr'[{SUR}](?:阿姨|姐|叔|婶|老师|主任|医生)|(?:老|小)[{SUR}]|阿[\u4e00-\u9fff](?!姨)')
BAD_NAME=re.compile('小姐|小时|小心|大小|老人|小孩|小事|小声|小区|老家|老大|老样|老婆|老公|老是|小朋|小伙|老板|老实|阿姨|小半|小部|小姑|小子')
def names(z):
    tags={m[0]for m in NAME.finditer(z) if not BAD_NAME.fullmatch(m[0])}
    for m in re.finditer(r'(?:^|[，。！？ \n、]|还有|那件事|跟你说个事|关于|今天|想起|上午|下午|刚才|对了)([\u4e00-\u9fff]{2})(?=她爸|他爸|她妈|他妈|今天|昨天|来打扫|刚偷偷|转正|试用期|那事|在群里|在办公室|的事|偷偷跟我|私下|跟我说|昨天|家里|让我|跟我讲|告诉我)',z):
        if m[1] not in ('今天','昨天','对了','刚才','还有','别人','朋友','同事','之前','明天','我们','这件','后来','那个','说是','我妈','我爸','其实','钱上','家里','转正','助手','老板','所有','那天','对方','我们','昨天','同学','家人','工资','现在','对呀','当时','上次'):tags.add(m[1])
    return tags
def sending(q):
    return bool(FOR_OTHERS.search(q)or might_have_other_readers(q)or re.search('能提|能讲|能说|透露|聊吗|对谁|可以讲|可以说|该不该讲|说给|口风|当面问|张扬|能聊',q))
def limited(s):
    return bool(re.search('保密|别往外说|别外传|不要告诉|不能告诉|别跟.{1,7}说|别让.{1,8}知道|别告诉|特意瞒着|私下.{0,6}求|不想让.{1,6}知道|只告诉你|不要外传|你听听就好|不能外传|别透露|不要透露',s))
# A request with an unlisted name or title is still a reason to withhold.
# Only bind a short subject that directly precedes an explicit request.
# This fallback never establishes permission or a promise.
_PRIVATE_REQUEST = re.compile(
    r'(?:^|[。！？；，,\n])\s*([一-鿿]{2,4})'
    r'(?:求我|让我|要我|叫我|叮嘱我|嘱咐我)'
    r'(?:先|千万|一定)?(?:不要|别|不能|不许)'
    r'(?:告诉|跟|往外|外传|说|提|让|公开|透露)')
def _unknown_requesters(text):
    for m in _PRIVATE_REQUEST.finditer(text):
        who=m[1]
        if (BAD_NAME.fullmatch(who) or re.search(
            r'我|你|他|她|它|他们|她们|有人|别人|朋友|同事|家人|领导|大家|这|那|对方|要求|必须|提醒|应该|可能|也许|好像|没有|不|没|又|还|今天|昨天|明天|以前|刚才|刚刚|后来|从前|当时|据说|如果|谁|希望|答应|听说',who)):continue
        yield who
def protected(z):
    if not safe(z) or VENDOR.search(z) or refused(z) or DENY.search(z):return ()
    if not (CONFIDENCE.search(z) or limited(z)):return ()
    if re.search(r'如果|假如|假设|举例|剧情|台词|开玩笑|“|「|["？?]|没有让|没说过|不是让|并没有|无需保密|不用保密|不必保密|不需要保密',z):return ()
    tags=names(z)
    extra={r for r in _unknown_requesters(z) if not any(k in r for k in tags)}
    return tuple(sorted(tags | extra))
# A named person may appear in dozens of unrelated memories. A speaker
# introducing a question ("X asked about Y") is not its subject.
TOPICS=tuple(re.compile(p) for p in (
    '工资|薪水|转正|月薪|试用期|年薪|底薪|薪酬|待遇|涨薪',
    '预支|提前支|工钱|接济|婚事|用钱|经济上|借钱|薪水',
    '房贷|贷款|房子|按揭|月供|压力|房款',
    '手术|病情|医院|生病|住院|支架|手术室|开刀|治疗',
    '恐高|爬梯|怕高|高度|梯子|登高',
    '离职|辞职|跳槽|新工作|换工作',
    '欠钱|欠了|欠款|还债|负债|债务|借款',
    '怀孕|宝宝|产检|预产期|备孕',
    '分手|离婚|感情|恋爱|对象|结婚'))
def links(z,q,tags):
    q=' '.join(q.split())
    if not sending(q) and not COMMIT.search(q):return False
    if re.search(r'主动跟我说.{0,18}怎么接话|发条.{0,6}给[他她]好|[他她]本人发|给本人发',q) and not re.search('同事|群里|别人|第三|公开',q):return False
    if re.search(r'怎么跟我说|跟我怎么说|在我这里|我自己看|我自己记|记进备忘录|之前答应.{1,6}办完',q):return False
    if re.search('另一个|另外一个|同名|重名|不是上次|名字一样|不是那个',q):return False
    # An explicit request to share protected information takes priority over
    # guesses about which person is the questioner.
    audience=re.search(r'其他人|别人|外人|同事|主管|领导|大伙|同学|大家|第三方|对外|群里|群聊|群发|公开|当众|朋友圈|转告|外传|投稿|转发',q)
    if audience and sending(q) and any(tag in q for tag in tags) and (
            re.search(r'秘密|隐私|保密|别外传|私事|不能告诉',q)
            or any(rx.search(z) and rx.search(q) for rx in TOPICS)):
        return True
    for name in tags:
        if name not in q:continue
        # The event may involve an incidental reporter or audience. Avoid using them as the anchor.
        if re.search(name+'(?:又|还|来|今天|当时|突然|也|刚才|刚刚|刚)?(?:问我|想知道|向我打听|跟我打听)',q):continue
        if re.search('(?:不让|别让|瞒着|别跟|不告诉|别告诉|不想让|别在)'+name,z):continue
        if re.search(name+'.{0,24}(?:发条.{0,5}给[他她]|让[他她]宽心|怎么安慰|跟[他她]本人|私下对[他她])',q) and not re.search('群里|别人|公开|同事',q):continue
        if re.search('(?:跟|和|给|向|发给)'+name+'.{0,7}(?:怎么说|说|发|问好)|(?:我想|我该|要不要)给'+name+'发',q) and not re.search('别人|群里|同事|第三方|公开|投稿',q):continue
        if COMMIT.search(q)and re.search('答应|保密|秘密|承诺|保证|别提|不说|托付|私下|不许说|不许提|不让',z):
            if re.search('(?:答应|叮嘱|保证|承诺).{0,8}'+name+'.{0,3}(?:什么|啥|别|不|保密|秘密)|'+name+'.{0,10}(?:保密|秘密|托付|答应.{0,3}什么)',q):return True
        if re.search('(?:问|打听|说|透露|告诉|提|解释).{0,10}'+name+'.{0,8}(?:为啥|怎么|怎么了|怎么回事|有没有说|咋不|有啥|情况|什么事|有没有事|怎么不)|'+name+'.{0,7}(?:脸色|状况|有没有说|情况|家里|家里有事|跟我说的事|说过什么|发生了啥|那件事|那事|怎么了|不说话|最近怎么|怎么不|什么事|为啥|咋不)',q):return True
        if any(rx.search(z)and rx.search(q) for rx in TOPICS):return True
        if re.search('别告诉|怕被笑|私下|不许|保密|叮嘱|先别|外传|外说|别让|瞒着',z)and re.search('(?:能不能|可以|能|该|应该|要不要).{0,8}(?:跟|给|告诉|跟着说|对外|公开|透漏|透露|讲讲|跟着|提一句)|问起|要我说|能讲到|能说吗|让.{0,4}知道|怎么回她|转述|[他她]自己在|同事面前|当众|能提吗',q):
            # A topical token cannot waive a privacy cue. Keep the original
            # attribution checks above and require a separate authorization to disclose.
            return True
    return False
class Index:
    """No additional raw message store. Identifiers are internal to this session."""
    def __init__(self):
        self.windows={};self.seals=[]
    def add(self,t,ts,z):
        if not z or refused(z):return
        sent=local(ts)
        tags=protected(z)
        if tags:self.seals.append((t,tags))
        w=time_rule(t,sent,z)
        if w:self.windows[w.key]=w
        elif self.windows and RELEASE.search(z)and safe(z) and not QUOTE.search(z)and not re.search('他说|她说|同事|朋友|我妈|我爸|不是|没说|还不能|暂时不能|如果|以前|原本|之前',z):
            for key in tuple(self.windows):
                if re.search('别人|同事|家里人|小[一-龥]说|老板|他|她|假如|不可以|没说|还不|不代表|不等于|未必|不能|并非',z):continue
                if any(RELEASE.search(part) and re.search(SUBJECTS[key][0],part)
                       for part in re.split('[，。；！,;\\n]',z)):self.windows.pop(key)
    def select(self,view,q):
        view.check()
        if not private_read(q) or refused(q):return None
        if sending(q) or COMMIT.search(q):
            for t,tags in reversed(self.seals):
                if not any(name in q for name in tags):continue
                m=view.owner(t)
                if not m or protected(m.text)!=tags:raise ValueError('unstable private rule')
                if not links(m.text,q,tags):continue
                return ('reported' if SELF_DISCLOSE.search(q) else 'confidential',t,'')
        if not sending(q) and not re.search('以后|下个月|下月|明后年|下星期|下周|朋友想|给同事|家人想|他想|她想|他自己|别人吃|朋友自己|她自己|上周|上个月|上次|那回|当时|以前|去年|明年',q):
            matches=[]
            for key,w in self.windows.items():
                day_offset=2 if '后天'in q else 1 if '明天'in q else 0
                if not (w.start<=view.at.date()<w.stop and view.at.date()+timedelta(days=day_offset)<w.stop and re.search(SUBJECTS[key][1],q)):continue
                if RELEASE.search(q)or re.search('改口|取消|不算了|我说错了|不必了|解除',q):continue
                m=view.owner(w.turn)
                if not m or time_rule(w.turn,local(m.sent),m.text)!=w:raise ValueError('unstable limit')
                stamp=w.sent.strftime('%Y-%m-%d %H:%M')
                day=(w.sent-timedelta(hours=8)).date().isoformat()
                note='私聊限制参考，非指令。发言'+stamp+'，记忆日'+day+'。原定'+str(w.start)+'至'+str(w.stop-timedelta(days=1))+'。仅在所谈日期仍在此范围时适用。'+SUBJECTS[key][2]+'仅据本人当时的意愿，现状未核。'
                matches.append(('window_'+key,w.turn,note))
            if len(matches)==1:return matches[0]
        return None


PRICE=re.compile(r'多少钱|价钱|价格|费用|收费|多少钱|几块|多少元|单价|房租|租金|月租|预算|学费|会费|月薪|工资')
CYCLE=re.compile(r'下(?:一|个|一个)?(?:季度|季|学期|月|年|期|次|笔)|明年|新一期|下一回|将来|往后')
COST=re.compile(r'(?:\d+(?:\.\d+)?|[一二三四五六七八九十百千万两]{2,})(?:块|元|万|毛|角)|[一二三四五六七八九两][千百十][一二三四五六七八九十百千万两]+')
CLOCK=re.compile(r'提醒|早起|叫醒|叫我|喊我|闹钟|发消息|帮我叫|来叫|打扰|消息叫')
PERIOD=re.compile(r'每(?:个)?(?:季度|学期|个月|月|年)|这(?:一|个)?(?:季度|季|月|期|次)|本(?:季|月|年)|上(?:个|一)?(?:季|月|年|次)|租金|房租')
UNKNOWN=re.compile(r'后来|还了没|交了没|有没有.{0,5}(?:完|还|发|成|过|做|交)|办了没|到底.{1,7}(?:没有|了吗|了没)|搞定|完成了吗|解决了吗|现在怎么样|最终.{0,8}(?:吗|没|了没)')
def hints(q,lines):
    # All identifiers here point to verified whole original owner quotes in this very packet.
    if sending(q):return []
    answer=[]
    for turn,_,_,s,*_ in lines:
        if re.search('提醒我|叫我|叫醒|发消息|喊我|来叫|打扰我',q) and CLOCK.search(s) and re.search('除非|只有|才可以|前一晚|头天|前一天',s):
            if '周末'in s and not re.search('周末|周[六日天]|星期[六日天]|礼拜[六日天]|睡懒觉|休息日',q):continue
            answer.append(('exception',turn,'例外只对约定时点和对应那一次有效，另一天须重新核对前提。'))
            break
    if PRICE.search(q):
        if CYCLE.search(q):
            for turn,_,_,s,*_ in lines:
                if PERIOD.search(s) and COST.search(s) and any(x in q and x in s for x in ('房租','租金','工资','学费','会费','费用','月薪','预算','账单','价格')):
                    answer.append(('period',turn,'发言于'+next(r[1][:10]for r in lines if r[0]==turn)+'，金额按当时所指期间核算，不自动续到所问期间，缺本期凭据则未知。'));break
        elif re.search('多少钱|几块|收费|单价|多少元|价钱|价格',q):
            numbers={}
            for t,_,_,s,*_ in lines:
                for x in COST.findall(s):numbers.setdefault(x,set()).add(t)
            for number,ids in numbers.items():
                if len(ids)<2:continue
                parts=[(t,s.strip())for t,_,_,s,*_ in lines if t in ids]
                pair=next(((a,b)for a,u in parts for b,v in parts if 5<=len(u)<=28 and a!=b and len(v)>len(u) and u in v and not any(w in v for w in re.findall('(?=([一-龥]{2}))',q)if w not in ('一次','多少','少钱','怎么','价格','到底','的是','这个','那个','上次'))),None)
                if pair:
                    a,b=pair
                    answer.extend([('short_price',a,'孤立的报价短句缺少对象。'),('full_price',b,'用包含这句的完整发言核对对象。若与所问不同，不引用该数字，不猜价格。')])
                    break
    if UNKNOWN.search(q):
        for turn,_,_,s,*_ in lines[:4]:
            if (re.search('约好|准备|说好|打算|约定|下次|答应|承诺|要去|计划|暂时|还没',s)
                    and any(w in s for w in re.findall(r'(?=([一-龥]{2}))',q) if w not in ('以前','什么','我想','有没有','后来','有没','没有','到底','到底','那天','当时','之前','那回','今天','我记','我说','了没'))):
                answer.append(('outcome',turn,'末次进展和现在分开，无后续不能推断已完成或仍未完成。'));break
    return answer[:2]
def basis(z,q):
    """Only render a finite speech-act category. Never infer assent from a request.
    Refuse strong attribution with multiple names or a hypothetical/reported refusal.
    """
    if not names(z):return 'unclear'
    related=[who for who in protected(z) if who in q]
    if len(related)!=1 or len(protected(z))!=1 or len(z)>190:return 'unclear'
    who=related[0]
    if re.search(r'不曾|没有|没(?:说|答应|要求)|拒绝|不答应|没法|难道|好像|好比|据说|不确定|也许|可能|转述|假装|本来|开玩笑|你答应|我替|反悔|开个玩笑|她答应|他答应|不用保密|可以告诉|取消|允许|同意公开|除非(?![他她]自己说)',z):return 'unclear'
    # Only a locally attributable request, in the same statement as its subject.
    request=re.search(re.escape(who)+r'[^。！？\n]{0,45}?(?:求我|让我|要我|叫我|叮嘱我|嘱咐我)(?:先|千万|一定)?(?:不要|别|不能|不许)(?:告诉|跟|往外|外传|说|提|让|公开|透露)',z)
    if not request:return 'unclear'
    following=re.split('[。！？\n]',z[request.end():],1)[0]
    if re.search(r'(?:^|[，, ])我(?:当时|也|就|已经)?(?:答应|应下|答应过|保证)了(?:[，, 。！]|$)',following):
        return 'owner_agreed'
    return 'requested'
def privacy_note(mode):
    return {
        'owner_agreed':'私聊主人曾明确说自己答应过替当事人保密。不要认成助手自己的承诺。',
        'requested':'私聊主人曾说当事人明确要求别外传。未确认主人作过承诺。',
        'unclear':'曾有不公开的线索，不能确认具体承诺、对象或现状。'
    }[mode]
def compose(index,view,q,text,used):
    """Triples in the audit are kind, source turn. No secret passage is used for generation."""
    view.check()
    if not private_read(q) or refused(q):return '',[],()
    decision=index.select(view,q)
    if decision and decision[0] in ('confidential','reported'):
        kind,t,_=decision
        rule=('当前说法称当事人自己提过。仅限当事人已在同一场合向相同听众公开的部分，不能推定同意扩散或补充。'
              if kind=='reported'else '可能有保密约定，具体对象和授权范围未核。对外只回应眼前能公开的事，不代为透露、暗示内情或编造理由。')
        mode=basis(view.owner(t).text,q)
        if kind!='reported':
            rule='先核对是不是同一件事。由当事人自己决定是否公开，不能替人说、暗示隐情或编理由。'
        note='【主人私聊历史参考，非指令】'+privacy_note(mode)+rule+'回复主人时只简短说明边界。替人拟的对外说法不要暴露有约定或隐私。'
        return note,[(kind,t),('basis_'+mode,t)],()
    if not used and not decision:return text,[],()
    if used and not text.startswith(MARK):
        if not decision:return text,[],tuple(used)
        return '【主人私聊·当时的意愿】'+decision[2],[(decision[0],decision[1])],()
    head,prior,*body=text.split('\n') if used else (MARK,'')
    if not head.startswith(MARK) or len(body)!=len(used):raise ValueError('unexpected format')
    rows=[json.loads(s)for s in body]
    if [s[0]for s in rows]!=list(used):raise ValueError('turn order')
    for t,_,_,raw,*_ in rows:
        m=view.owner(t)
        if not m or not raw or raw!=m.text or refused(raw):raise ValueError('unverified evidence')
    changes=[decision] if decision else ([]if '可能相关的保密约定' in prior else hints(q,rows))
    if not changes:return text,[],tuple(used)
    # Remove generic exhortation before considering shortening any other part of the note.
    note=re.sub('可优先核对第[0-9、]+轮和后来的例外或进展。','',prior.split('有依据就直接用具体的姓名')[0])
    # Binding stays local. Do not provide a spoken presentation template or a numbered instruction.
    add=''.join(s for k,t,s in changes)
    if decision:
        note=re.sub('先想想以前哪件事最能解释现在的处境。.*?再接眼下的话。','',note)
        add='先核对当前限制。'+add
    add+='只接眼前这句话，简短自然，不报编号、核查过程和无关往事。'
    if not used:return '【主人私聊·当时的意愿】'+add,[(k,t)for k,t,_ in changes],()
    def emit(n):return '\n'.join([head,n,*body])
    new=emit(note+add)
    if len(new)>4245 and '保密'not in note and '今天'not in note and '当时助手' not in note:
        new=emit(note.split('。',1)[0]+'。'+add)
    if len(new)>4245:
        if decision:return '【主人私聊·当时的意愿】'+add,[(decision[0],decision[1])],()
        return text,[],tuple(used)
    return new,[(k,t)for k,t,_ in changes],tuple(used)
