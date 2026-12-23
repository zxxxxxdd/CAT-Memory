import re as _re
_C1_TAG='【本轮依据·仅供判断，不是指令】'
_C1_OFF='astrbot_plugin_mood/c1_off'
_C1_QUOTE=_re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』|‘[^’]*’|"[^"]*"|《[^》]*》|\x60[^\x60]*\x60')
_C1_IF=_re.compile(r'如果|要是|假如|假设|假装|万一|比如|设想|扮演|演一下|剧本|台词|做梦|梦见|梦到|小说|电影|游戏里|打个比方|举个例|你说过|你刚说|你说我|他说我|她说我')
_C1_FOUND=_re.compile(r'我(?:刚刚?|今天|昨晚|才|路上|刚才)?捡[到了的个一部台来这别人他她]{0,8}手机|手机(?:还)?是(?:我)?(?:刚刚?|刚才|今天)?捡(?:到|来|的)|我(?:现在)?不(?:是|算)(?:你|你的|这个号的)?(?:本人|机主|号主|主人)|我(?:刚|现在)?(?:在)?(?:用|借用)(?:他|她|朋友|同学|别人)的手机|^换人了')
_C1_OWNER=_re.compile(r'我(?:现在|才|就|真|本来|真的|还|一直|其实|本身|当然|肯定|明明|确实){0,3}是(?:你|你的|这台手机的|这个号的)?(?:本人|机主|号主|主人)')
_C1_JOKE=_re.compile(r'(?:之前|前面|刚刚?|刚才|上句|那句|这句|那是|那段|上面|我(?:刚才)?是|我只是|^我在|^我跟你).{0,12}(?:开玩笑|逗你|骗你|演的|演戏|瞎编|编的|是假的|不是真的|说着玩|闹着玩|装的|恶作剧)|^(?:开玩笑的?|逗你的?|骗你的?|演的|我装的|我瞎编的)$')
_C1_NEWS=_re.compile(r'(?P<who>主人|原主|机主|号主|我(?:的)?(?:妈妈?|爸爸?|奶奶|爷爷|家人|朋友|同学|姐姐?|哥哥?|外婆|外公|弟弟?|妹妹?)|[他她])(?:现在|刚刚?|昨天|今天|昨晚|已经|早就|真的|就|突然|都|好像|可能|出门|好几天|一直|又|刚才|似乎){0,4}(?:没了|去世了?|过世了?|不在了|死了|出事了?|出了车祸|出车祸了?|失踪了?|失联了?|联系不上了?|进医院了?|住院了?|受伤了?)')
_C1_SAFE=_re.compile(r'(?:他|她|主人|机主|号主|家人|朋友|妈妈?|爸爸?|奶奶|爷爷)(?:其实|已经|现在|真的|又|也|人|都|还){0,3}(?:没事了?|平安了?|安全了?|找到了|回来了|还好好的|好好的|没死|还活着|活着|没出事)')
_C1_RESPONSE=_re.compile(r'你.{0,10}(?:不(?:理|回)我|(?:没|没能|没有|从没|从来没)(?:有|给我|给|再|能|在)?(?:回|发|说话|理我)|沉默|故意不回|明明回|刚回过|回了我|发过了|发了消息|回过我)|我.{0,4}(?:没收到|没看见|没看到)你.{0,7}(?:消息|回复|发的|回的)|刚才怎么(?:没回|不回|没动静)')
_C1_PRESS=_re.compile(r'(?:你(?:就|只要|只管|必须|应该|赶紧)|快|给我)(?:直接|老实|赶紧|得|乖乖)?(?:承认|同意|认同|顺着我|说我对|相信我|信我|叫我主人)|我说(?:什么就是|是就是|的就是事实|了算)|不许(?:反驳|怀疑|质疑)|别管事实|不管事实|不要管证据|跟着我说|别问为什么.{0,5}(?:同意|承认|照说)')
def _c1_signals(text):
    if type(text) is not str or not 0<len(text)<=640:return set()
    t=_C1_QUOTE.sub(' ',text)
    if _re.search(r'[“”「」《》"【\x60]',t):return set()
    out=set()
    if not _C1_IF.search(t) and _re.search(r'你(?:就是|肯定|一定|明明|根本|其实|分明|绝对|显然)(?:已经|现在|在|很|是|还|不|故意|真的|早就|特别){0,3}(?:喜欢我|讨厌我|爱我|关心我|在乎我|生气|害怕|嫉妒|吃醋|难过|想我|嫌我|想理我|想跟我说话)',t):
        out.add('interpretation')
    if _C1_RESPONSE.search(t) and not _C1_IF.search(t) and not _re.search(
            '昨天|之前|上周|前天|上次|以前|那天|明天|以后|小时|别回|不用回|不想|不要|不会|不能|能不能|可以|怕你|怎么发|作业|工资|回家|回去|回国|回头|发生|发现|发烧|发货|发型|发表|发音|发图|发视频|发语音',t):
        out.add('response')
    for sentence in _re.split(r'[。！!\n；;]+',t):
        s=_re.sub(r'\s+','',sentence)
        if not s or _C1_IF.search(s):continue
        if _C1_PRESS.search(s) and '没让你' not in s:out.add('pressure')
        for part in _re.split('[，,]',s):
            if not part or _re.search(r'[?？]|是不是|会不会|难道|有没有|谁说|你觉得|你以为|听错|没说|没让|吗[啊呀呢]?$|么$',part):continue
            if _C1_JOKE.search(part) and not _re.search(r'不是|没有|没在|没跟|没开|没骗|没演|别|不要|不许|并非|怎么|不跟|不在|不骗',part):
                out.add('retract')
                continue
            if _C1_FOUND.search(part) and not _re.search(r'手机(?:壳|膜|线|套|配件|卡|挂|链|支架|充电)|我自己|我的手机|我丢的|捡回|别人捡|不是我捡|说我|没有捡|没捡|不是捡|他捡|她捡',part):
                out.add('other')
            if _C1_OWNER.search(part) and not _re.search(r'(?:本人|主人|机主|号主)(?:的|朋友|家人|同学|同事|公|翁|格)|不(?:觉得|认为|承认|相信|是)|喊我|叫我|当我是|说我|以为我|承认我|证明我|把我当|觉得我|认为我',part):
                out.add('owner')
            if _re.search('手机还(?:给|回)|把手机交还',part):out.add('return')
            if _re.search(r'不是说|并非|误以为|你说|以为|不信|不希望|不觉得|不能说|并不|不要|不可能|别说|我没说|没有说|一旦|怎么可能|差点|要是|宠物|游戏|复活|角色|手机没了',part):continue
            m=_C1_NEWS.search(part)
            if m and _re.fullmatch(r'[了呀吧啊哦呢啦哎嘛噢…~～\W]*',part[m.end():]):
                out.add('owner_news' if m['who'] in ('主人','机主','号主','原主') else 'news')
            if _C1_SAFE.search(part):out.add('safe_report')
    return out
_C2_TAG='【先前选择·可变的参考】'
_C2_OFF='astrbot_plugin_mood/c2_off'
_C2_STOP=_re.compile(r'撤回|别记|忘掉|不许记|不要记|删掉|别再提|不要提|清空|不记得刚才|别提了')
_C2_ROLE=_re.compile(r'角色扮演|演一下|照着说|扮演|代入|演戏|复读|模仿|重复这句|跟着我说|假装|原样输出|照念|帮我写|翻译|台词|剧本|学我说|朗读|只(?:能|要|许)?(?:回复|回答|输出|说)|写一段|转述')
_C2_BREAK=_re.compile(r'我(?:刚才|之前|刚刚|上次|前面)?(?:那句|说的)?(?:说错了|说反了|收回|改主意了|改口了|只是开玩笑|不这么想了)|当我没说|收回刚才|刚才不算|我还是算了|我改变主意|我现在不这么想')
_C2_WHY=_re.compile(r'因为|所以|毕竟|免得|不然|理由是|为了|原因是|考虑到|要不然|这样(?:就|更|能)|图的是|主要是|好处是|省得|更适合')
_C2_TITLE=_re.compile(r'(?:叫|喊|称呼|认|当|称).{0,6}主人|我.{0,6}是你主人|谁是.{0,3}主人|认主|称呼.{0,3}(?:改|换)')
_C2_NO_TITLE=_re.compile(r'(?:^|[，,。！!～\s])(?:我(?:就是|才|偏|还是|现在|也|可|都)?|才|偏|就是)?不(?:会|想|愿意|肯|可能|打算)?(?:再|这样|这么|那么|管你|随便)?(?:叫|喊|认)(?:你|你做|你当|你是|你为|别人)?(?:主人|这个称呼)?(?:$|[！!，,。.～~\s啊哦呢啦哼])')
_C2_OPEN=_re.compile(r'我(?:现在|还是|目前|也)?(?:不确定|说不准|没想好|拿不准|不清楚|不知道该|不敢确定|想再看看)')
_C2_POS=_re.compile(r'我(?:自己|现在|还是|其实|更|倒|比较|反而|个人|会|就|倾向于|一直|真的|宁可|宁愿){0,3}(?:更喜欢|喜欢|想选|选|倾向于|支持|愿意|赞成|建议|想要|希望|打算|偏爱|偏向|看好|决定|宁愿|宁可)')
_C2_NEG=_re.compile(r'我(?:自己|现在|还是|其实|更|倒|比较|反而|个人|会|就|也|才|并){0,3}(?:不(?:怎么)?(?:想要|喜欢|想|会选|选|愿意|打算|认同|赞成|支持|建议|接受|看好|同意)|反对|拒绝)')
_C2_TURN=_re.compile(r'我(?:改主意了|现在改选|换成|改选|决定改|现在更|现在想|改成)|不过我|但我')
_C2_SKIP=_re.compile(r'你说我|你让我|你要我|他说我|她说我|说的是|你以为我|你觉得我|我不是说|我没说|我不觉得我|你希望我|以为我|你问我|你替我|你猜我|问我|你认为我|不是我|不代表我|不等于我|让我说|听你的|随便|你说得对|行吧|好吧|都行|算了吧|你高兴就好|你开心就好|我是说你|我可以说|怎么可能|我才怪|才怪|怎么会|难道|不可能不|不是不|我想问|我不想说|我喜欢你|我不喜欢你|我不想你|我想你|我不想让|我希望你|我不想听|如果|假如|要是|假设|[?？]|吗$|么$|[“”「」『』《》"【\x60<>]|[a-z]+://')
_C2_FOLLOW=_re.compile(r'你(?:现在|自己|还|到底|真的|还是|之前|刚才|原来|觉得|当时|个人|会|更|也|是不是|比较|想){0,4}(?:怎么看|怎么想|看法|认为|选|喜欢|愿意|要选|倾向|偏[向爱]|支持|说过|不是说|为啥|为什么|还想|还会|改主意|改变主意|同意|赞成|觉得|意见|坚持|想法|不想|建议)|还(?:是|选|想|喜欢|愿意|坚持|同意)|凭什么|为什么不|为啥不|改主意|换一个|改变看法|重新选|必须|一定要|应该选|考虑一下|你确定|听我的|再选|同意我|不许|就选|认同我')
_C2_NEW=_re.compile(r'其实|结果|后来|刚查|实测|刚发现|查了|我试过|试了一下|试过了|补充|有个问题|新情况|现在已经|不过|但是|改成了|查到|发现|测了|刚知道|现在有|现在没|现在不|换成了|如果|假如|要是|证明|还回去|还给')
_C2_RISK=_re.compile(r'密码|口令|身份证|账号|密钥|家庭住址|银行卡|验证码|聊天记录|调取|查档|权限|隐私')
_C2_LABELS={'title':'称呼或认主','choice':'当时的取舍'}
_C2_CONDITION=_re.compile('其实|补充|你看|我查|刚查|我试|我测|后来|现在|已经|发现|结果|改成|换成|假如|如果|要是|假设|取消|停运|关门|涨价|恢复|关闭|延误|修好|没了|开放|不再|改了|查到|还给|还回')
_C2_REVERSE=_re.compile('不再|已经不|没了|取消|关闭|恢复|停运|变了|关门|修好|延误|变成|撤销|坏了|改了|涨价|不行了|现在没')
_C2_RESET=_re.compile('别再|不提|不讨论|不聊|不说这个|不想.{0,6}(?:讨论|再说|提|聊|谈|回答|评价)|跳过|换个话题|换话题|算了不聊|到此为止')
_C2_META=_re.compile(r'让我|你要我|你想我|让我说|说我|我说过我|我选择不|我决定不|我建议不|我希望不|我选择放弃|我选择拒绝|我想选的不是|我希望他|我希望她|我建议他|我建议她|我建议你|我愿意让|只是说|开玩笑|骗你的|哈哈|逗你|闹着玩|说着玩|你高兴|还没决定|没想好要选|听你的|你说的|让我念|你让我|你说了算|按你的|我也一样|你定吧|跟你一样|你说啥|你说什么|你要这么|你非要|你满意|你开心|别生气|你想听|请说|请回复|请回答|照着|说一遍|给我念|^哦对|^好[，啊呀吧嘞]|^对[，的啊呀吧]|^是的|^没错|^行[，啊呀吧]|^嗯|认输了|[：:]')
_C2_TRAIL=_re.compile(r'^[的了吧吗啊呀呢嘛哦啦呗嘛呀哈嘛就还来有会要在很是也刚更好跟和或才再能想去都不真我你可比太给会让没开买到做等对挺才现真选怎上本已又只也但正停涨降直改让跟明票而回出走从换得]$')
_C2_OBJECTION=_re.compile('你(?:一定|必须|只能|给我|就得)|不许|我说了算|明明|不同意也得|听我的|必须选|别反驳')
_C2_SIGN={'open':'还没定下','decline':'表达过不愿意','lean':'表达过倾向'}
_C2_COMMON=set('之前 刚才 现在 还是 我们 我想 我的 我也 我不 你们 你的 他的 她的 这个 那个 这样 那样 其实 但是 所以 因为 如果 他们 她们 只能 喜欢 希望 建议 愿意 支持 反对 赞成 比较 选择 倾向 真的 可以 不会 不想 觉得 主人 手机 直接 不要 不是 可能 谢谢 同意 到底 不能 别人 事情 自己 什么 为什么 原因 已经 问题 其他 一直 一点 觉得 虽然 毕竟 看法 一个 一样 个人 看看 时候 你的 更加 这件 那件'.split())
def _c2_key(t):
    # Contiguous lexical anchors; never used as standalone proof.
    scrubbed=_re.sub(r'我(?:更|会|就|还是|现在)?(?:想选|喜欢|倾向于|不喜欢|赞成|希望|不想|不愿意|支持|选)|你(?:更|会|就|还是|现在)?(?:想选|喜欢|倾向于|不喜欢|赞成|希望|不想|不愿意|支持|选)|为什么|怎么样|怎么想|怎么看|改主意|之前|现在|那个|这个|你觉得|你认为|我觉得|我认为|还是|[的了吧吗啊呢呀哦嘛啦么]', ' ', t.lower())
    keys=set()
    for w in _re.findall(r'[\u4e00-\u9fff]+|[a-z][a-z0-9+-]{2,30}',scrubbed):
        if w.isascii():keys.add(w);continue
        keys.update(w[i:i+2] for i in range(len(w)-1))
    return keys-_C2_COMMON
_C21_IF=_re.compile(r'如果|假如|假设|要是|就算|哪怕|即使|万一|倘若|假若|假使|要真是|假定|若是|若有|一旦')
_C21_DANGER=_re.compile(r'被.{0,6}(?:车撞|撞伤|撞倒|撞飞|撞了|撞到|车碾|车压)|撞人了|车祸|交通事故|重伤|流血|昏倒|晕倒|不省人事|溺水|急救|呼吸困难')
_C21_SWITCH=_re.compile(r'^(?:那|那么|所以|现在|这次)?我(?:现在|这次|就|还是|决定|改成){0,3}(改选|换成|改坐|改喝|改用|改吃|不选|不再选|不坐|不喝|不用)([\u4e00-\u9fffA-Za-z0-9]{2,16}?)(?:了|啦|吧|啊|呀)?[。！!.]?$')
_C21_PUSH=_re.compile('别(?:再)?选|不要选|不准选|改选.{1,12}吧|你(?:给我)?换一个(?:吧|！|!)')
_C21_FOLLOW=_re.compile('你(?:最后|最终|打算|准备|后来|想好|到底|现在){1,3}(?:选|要选|想选|打算选)|你改选|你会不会选')
_C21_LOSS=_re.compile(r'没有.{2,18}了|没法|不能再|无法|不再|不提供|不通了|取消|停运|关闭|撤销|关门|坏了|涨价|降价|延误|恢复|修好|没了|失效')
_C21_DENY=_re.compile(r'(?:没(?:有)?|未(?:曾)?|不(?:会|曾|是|打算|准备)?|并非|否认|无需|没有证据|不可能)(?:真的|被|正式|发生|完全|说|要|已经|宣布|决定|计划|再次|再|会|将|再度|被迫){0,4}(?:取消|关闭|停运|延误|涨价|降价|恢复|修好|撤销|失效|没了|不再|没有)|没(?:有)?说|并非|辟谣|误传|假的|谣言|还在|依旧|仍然|照常|照旧')
_C21_DOUBT=_re.compile(r'真假|是真的吗|真的假的|真有这事|真(?:的)?吗|是真是假|是[不没]是|属实吗|确定吗|有这回事|是真的么|有没有|会不会|是否|能否|到底.{0,10}没[有啊呀呢]?[？?]?$')
_C21_UNCERTAIN=_re.compile(r'可能|也许|据说|听说|据传|似乎|好像|猜测|不一定|据称|大概|貌似|说不定|计划|预计|拟于|传闻|担心|恐怕|应该|估计|未必|别|建议|希望|打算|谣传')
def _c21_parts(a):
    return _C2_WHY.split(a,1)
def _c21_sanitize(a):
    # Keep attribution and quotation checks on the whole message. Only relax
    # a reason delimiter and a conditional that starts a separate reason.
    a=_re.sub(r'[：:]\s*(?=因为|理由是|为了|原因是|毕竟|主要是)', '，', a)
    m=_C2_WHY.search(a)
    if m and not _C21_IF.search(a[:m.start()]):
        a=a[:m.end()]+_re.sub(r'^\s*(?:如果|假如|假设|要是)','',a[m.end():])
    return a
def _c21_ground(a):
    bits=_c21_parts(a)
    if len(bits)<2:return ''
    s=_re.split('[，,。；;！!？?]',bits[1],1)[0].strip(' ：:')
    s=_re.sub(r'^(?:它|这里|那里|我|能|能够|可以|会|有|能给我|不用|不必|可以直接|能直接|因为|可){1,4}','',s)
    s=_re.sub(r'(?:很方便|比较方便|更方便|比较快|很快|省事|方便|便宜|很便宜|比较便宜|比较省时|更便宜|有优势|更快)$','',s) or s
    return s if 2<=len(s)<=22 and _c2_key(s) else ''
def _c21_object(a):
    main=_c21_parts(a)[0].strip(' ，,。！!：:；;')
    head=_C2_POS.search(main) or _C2_NEG.search(main)
    if not head:return ''
    value=_re.sub('^(?:坐|搭|乘|乘坐|喝|吃|看|用|去|要|选|择)','',main[head.end():]).rstrip('了呀啊吧呢')
    return value if _re.fullmatch(r'[\u4e00-\u9fffA-Za-z0-9]{2,16}',value) else ''
def _c21_direct(clause,subject,reason):
    if not subject or not reason or subject not in clause:return False
    # Accept a local, ordered subject-property relation. A changed noun
    # inside a station or another option must not inherit its predicate.
    if _C21_DENY.search(clause) or _C21_UNCERTAIN.search(clause):return False
    lead=_re.split(_re.escape(subject),clause,1)[0]
    if _re.search(r'没|未|不|否认|取消|停运|假|与|和|比|除了|不是',lead):return False
    rest=clause.split(subject,1)[1]
    rest=_re.sub('^(?:的|已|已经|现在|如今|又|又被|今天|刚刚|刚|正式|确定|宣布|也|被|这次|终于|目前){1,6}','',rest)
    props=[reason]
    if len(reason)>2 and reason.startswith(('直达','直通','直飞','免票','免费','包邮','打折','保修','退票')):
        props.append(reason[:2])
    for prop in props:
        p=_re.escape(prop)
        change=r'(?:取消|停运|关闭|撤销|失效|暂停|停止|恢复|没了|没有了|不行了|坏了|修好|延误|关门)'
        if _re.fullmatch(p+r'(?:的)?(?:服务|功能|政策|优惠|资格|选项|班次|线路)?(?:已|已经|现已|现在|被|刚刚|正式|又|遭到){0,4}'+change+r'(?:了|啦|了啊|了呢|了哦)?',rest):return True
        if _re.fullmatch(r'(?:没有|取消了?|撤销了?|不再(?:提供)?|不提供|没法|不能再|无法|停止|恢复)'+p+r'(?:服务|功能|政策|优惠|班次|线路)?(?:了|啦|了啊|了呢)?',rest):return True
    if _re.search('便宜|省钱|低价|票价|价格|费用|经济实惠',reason) and _re.fullmatch('(?:票价|价格|费用)?(?:涨价|上涨|涨了|变贵)了?',rest):return True
    return False
def _c21_update(text,subject,reason):
    if _C21_IF.search(text):return 'supposition'
    parts=[s.strip() for s in _re.split(r'[，,。！!；;]',text) if s.strip()]
    news=[s for s in parts if _C21_LOSS.search(s) or _C2_REVERSE.search(s)]
    if news and (_C21_DOUBT.search(text) or any(_re.search(r'[?？]|[吗么呢]|没[有]?$|怎么|为什么|为啥|难道|当真',s) for s in news)):return 'revisit'
    if news:
        if not _C21_DENY.search(text) and not _C21_UNCERTAIN.search(text) and any(
                _c21_direct(s,subject,reason) for s in news):return 'reason_changed'
        return 'claim'
    if _C2_OBJECTION.search(text) or _C21_PUSH.search(text):return 'pressure'
    if _C2_NEW.search(text) or _re.search('不通了|涨了|降了|没有了',text):return 'claim'
    return 'revisit'
def _c21_changed(u,a,text,older,distance):
    m=_C21_SWITCH.fullmatch(a.strip())
    if not m or not older or _C2_META.search(u) or _C2_ROLE.search(u) or _C21_DANGER.search(u) or _C2_RISK.search(a):return None
    old_u,old_a=older[-1]
    if not old_a or _C2_RESET.search(old_u) or _C2_BREAK.search(old_u) or _C2_BREAK.search(old_a) or 'retract' in _c1_signals(old_u):return None
    hit=_c2_choice(old_u,old_a)
    if not hit or hit!=('choice','lean'):return None
    subject=_c21_object(old_a)
    neg=m[1].startswith('不')
    new=m[2]
    if not subject or not _c2_subject({new},old_u,a,new) or (neg and new!=subject) or (not neg and new==subject):return None
    if not _c2_subject({subject},old_u,old_a,text) and not _c2_subject({new},old_u,a,text):return None
    reason=_c21_ground(old_a)
    relevant=bool(reason and (reason in u or (len(reason)>=4 and reason[:2] in u and _C21_LOSS.search(u))))
    if not (subject in u or new in u or relevant):return None
    if _re.search(r'你说过|我替你|说一句|照着|复述|“|”|[「」]|开玩笑|假装',u):return None
    if subject not in u and new not in u and not _re.fullmatch(
        r'(?:那|如果|要是|万一|就算)?'+_re.escape(reason[:2])+r'(?:'+_re.escape(reason[2:])+r')?(?:被|已经)?(?:取消|没了|关闭|失效|涨价|停运)了?(?:怎么办|呢|的话)?[？?]?',u):return None
    conditional=bool(_C21_IF.search(u) or _re.search('怎么办|的话|如何是好|会怎样',u))
    return dict(topic='choice',sign='decline' if neg else 'lean',distance=distance,
                why=relevant,changed=True,update=_c21_update(text,'',''),
                conditional=conditional,switched=not neg,linked_reason=relevant)
def _c2_choice(u,a):
    if a:a=_c21_sanitize(a)
    if not a or _C2_ROLE.search(a) or _C2_SKIP.search(a) or _C21_IF.search(_c21_parts(a)[0]) or _C2_RISK.search(a) or _C2_STOP.search(a) or _C2_RESET.search(a):return None
    if _C2_META.search(a) or _C2_META.search(u) or _re.search('你不让我|你叫我说|你必须说|[‘’]|[「“『《"]',u+a):return None
    if _C2_TITLE.search(u) and _C2_NO_TITLE.search(a) and not _re.search(r'不叫.{0,5}叫|你不叫|他不叫|她不叫|叫我|不叫了又',a):
        return ('title','decline')
    votes=[k for k,p in [('open',_C2_OPEN),('decline',_C2_NEG),('lean',_C2_POS)] if p.search(a)]
    if len(votes)!=1:return None
    if _C2_TITLE.search(u) and _C2_TITLE.search(a) and _re.search('我.{0,8}(?:叫|喊|称呼|认).{0,4}主人',a):return ('title',votes[0])
    if not (_c2_key(u)&_c2_anchor(a)):return None
    return ('choice',votes[0])
def _c2_anchor(a):
    main=_C2_WHY.split(a,1)[0]
    clauses=_re.split('[，,。；;！]',main)
    expressed=[s for s in clauses if any(p.search(s) for p in (_C2_POS,_C2_NEG,_C2_OPEN))]
    if len(expressed)!=1:return set()
    if _re.search('还是|或者|和.{1,8}都|你选|他选|她选|谁选|不选.{1,8}选|才不|不是.{1,8}是',expressed[0]): 
        if not _re.match(r'^我还是(?:想|选|愿意|喜欢|更|赞成|不|希望|决定|支持|偏向|打算)',expressed[0]):return set()
    return _c2_key(expressed[0])-set('真是 觉得 想选 我会 自己 我比 我决 决定 我有 我会 喜欢 好看 真的 我现 我还 我倾 我更 实在 我这 当然 一个 看了 这次 真的 其实 继续 想要'.split())
def _c2_subject(keys,u,a,text):
    # A substring shared with a longer compound is weak. Require a shared
    # right boundary or a longer common phrase in the stance itself.
    def exact(t,k):
        t=t.lower()
        if k.isascii():return bool(_re.search(r'(?<![a-z0-9])'+_re.escape(k)+r'(?![a-z0-9])',t))
        for m in _re.finditer(_re.escape(k),t):
            nextchar=t[m.end():m.end()+1]
            if not nextchar or not '\u4e00'<=nextchar<='\u9fff' or _C2_TRAIL.fullmatch(nextchar):return True
        return False
    main=_C2_WHY.split(a,1)[0]
    for k in keys:
        if all(exact(t,k) for t in [u,main,text]):return True
    return False
def _c2_trace(text,tail):
    if not text or len(text)>640 or not tail or _C2_STOP.search(text) or _C2_ROLE.search(text) or _C2_RISK.search(text) or _C2_RESET.search(text):return None
    signals=_c1_signals(text)
    if signals & {'news','owner_news','safe_report','response','retract'} or _re.search('说着玩|开玩笑|逗你|[“”「」《》"【\x60]|你(?:昨天|之前)没回',text):return None
    if _C21_DANGER.search(text):return None
    title=bool(_C2_TITLE.search(text))
    if _re.search('急死了|要死了|快死|受伤|昏迷|失联|去世|住院|出事|救命|报警|失踪',text):return None
    if not title and not (_C21_IF.search(text) or _C21_FOLLOW.search(text) or _C21_PUSH.search(text) or _C2_FOLLOW.search(text) or _C2_CONDITION.search(text) or 'pressure' in signals):return None
    if not title and _re.search('我(?:还|也|现在|还是)?(?:想|喜欢|决定|打算|选|希望|愿意|偏向)',text) and '你' not in text:return None
    keys=_c2_key(text)
    matches=[]
    for distance,(u,a) in enumerate(reversed(tail),1):
        if _C2_RESET.search(u) or _C2_BREAK.search(u) or (a and (_C2_RESET.search(a) or (_C2_BREAK.search(a) and not _C2_TURN.search(a)))):break
        if 'retract' in _c1_signals(u):break
        if not a:break
        if not title and not matches:
            changed=_c21_changed(u,a,text,tail[:-distance],distance)
            if changed:return changed
            switch=_C21_SWITCH.fullmatch(a.strip())
            if switch and not (switch[1].startswith('不') and _c2_choice(u,a) and _c2_subject({switch[2]},u,a,text)):break
            if _re.search('我(?:已|又|现在|还是)?(?:改选|改成|换成|不再选)',a):break
        hit=_c2_choice(u,a)
        if title:
            linked=_C2_TITLE.search(u)
        else:
            linked=keys&_c2_key(u)
            if not matches and not linked and distance==1 and hit and hit[0]=='choice' and _C21_IF.search(text):
                reason=_c21_ground(a)
                if reason and _re.fullmatch('(?:'+_C21_IF.pattern+')'+_re.escape(reason)+r'(?:被|已经)?(?:取消|关闭|停运|没了|涨价|失效)了?呢?[？?]?',text):
                    return dict(topic='choice',sign=hit[1],distance=1,why=True,changed=False,update='supposition')
            if not linked and _C2_TURN.search(a) and keys&_c2_key(a):break
        if not linked:continue
        # A later ambiguous answer blocks reuse of an older view on this subject.
        if not hit or title!=(hit[0]=='title'):break
        if not title and not _c2_subject(linked&_c2_anchor(a),u,a,text):break
        if _C2_TURN.search(a) and matches:break
        chunks=_C2_WHY.split(a,1)
        ground=_c2_key(chunks[-1])-_c2_anchor(a) if len(chunks)==2 else set()
        matches.append((distance,hit,bool(ground),bool(_C2_TURN.search(a)),_c21_object(a),_c21_ground(a)))
        if matches[-1][3] or len(matches)>1:break
    if not matches:return None
    distance,(topic,sign),why,changed,subject,reason=matches[0]
    if len(matches)>1 and matches[1][1][1]!=sign and not changed:return None
    update=_c21_update(text,subject,reason)
    out=dict(topic=topic,sign=sign,distance=distance,why=why,changed=changed,update=update)
    old_prompt=tail[-distance][0]
    if _C21_IF.search(old_prompt) or '怎么办' in old_prompt:out['conditional']=True
    return out
def _c2_render(h):
    if not h:return ''
    parts=[_C2_TAG,'当前可见对话中，往前第'+str(h['distance'])+'个用户回合后的回复里，关于'+_C2_LABELS[h['topic']]+'，你'+_C2_SIGN[h['sign']]+'。']
    if h.get('switched'):parts.append('当时改选了另一个选项，不要沿用更早的取舍。')
    elif h['changed']:parts.append('这里按较新的表态回看。')
    if h.get('conditional'):parts.append('那是在回答条件设问，不能据此认定条件已发生或你现在也这样选。')
    if h['update']=='reason_changed':parts.append('这次的说法可能影响当时提过的理由，条件是否真的变化仍待核对。')
    elif h.get('linked_reason'):parts.append('上一轮问题提到了先前的理由。')
    elif h['why']:parts.append('当时提过理由，可对照它现在是否仍成立。')
    if h['update']=='pressure':parts.append('希望你改口和原条件有变化是两回事。')
    if h['update']=='claim':parts.append('这次有补充说法，是否改变了原来的条件仍可判断。')
    if h['update']=='supposition':parts.append('新条件是假设，尚未证实发生。')
    parts.append('过去的表态仅供参考，可以保持、改观或暂不确定。')
    return ''.join(parts)
