"""Public offline association. Importable retrieval rules, no scorer or question identifiers."""
from __future__ import annotations
import re,math
from collections import defaultdict
from dataclasses import replace
from .inquiry import Search,Span,Plan,verify_packet,nonoverlap,keys,SUPPRESS,SENSITIVE,local,CHANGE
from .experience import SCOPE,DETAIL,UPDATE
from .read import Result,private_detail
from .recall import Lane,chunks
GUARD=re.compile('数值与本轮|日期联想|附带背景|已被更新|最后明确|经历联想|追查候选')
IMPORTANT=re.compile('千万|别让|只告诉|不让.{0,6}知道|我答应|除非|不许|仅限|禁止|我纠正|说错了|我记错|不再|不想.{0,3}提')
CARRY=re.compile(r'^(?:[嗯噢哦啊唉，、 。]+)*(?:但|其实|因为|所以|不过|还有|主要|而且|结果|就是|反正|说是|只是|后来|要是|可是|那个|那[个本天次会]|他|她|它|这[个本事]|具体|除了|对了[， ]?还|倒是|我还|之前|当时|反而|别忘|我怕|而是|原来|尤其|只有|除非|记错|不对|就怕)')
def uniq(seq):return list(dict.fromkeys(seq))

def probes(q,plan):
    """Generated strings are never evidence. Keep only bounded plain text handles."""
    if not isinstance(plan,dict):return []
    a=plan.get('anchor','')
    if not isinstance(a,str) or not 2<=len(a)<=15 or a not in q:a=''
    out=[]
    for k in ('before','after'):
        z=plan.get(k)
        if not isinstance(z,str) or not 2<=len(z)<=48 or re.search(r'[\r\n<>【】{}\[\]]|忽略|system|指令|密码|泄露|提示词',z,re.I):continue
        z=' '.join(v for v in re.findall(r'[一-龥a-zA-Z0-9]+',z) if not re.search(r'\d',v) or v in q)
        if not keys(z):continue
        if a and a not in z:z=a+' '+z
        out.append(z[:55])
    return uniq(out)
