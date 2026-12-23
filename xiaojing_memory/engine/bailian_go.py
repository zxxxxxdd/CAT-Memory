"""Bailian DeepSeek-V4.1-Flash fallback for typed decisions whose Go receipt is missing.

Prompted with the exact state/questions of the typed request. The model returns compact
choices / noul scores; the adapter expands choice choices into a valid probability map
(chosen 0.55, remaining 0.45 split across other criteria) accepted by the existing
typed selection contract.
"""
import json, os, time, urllib.request, urllib.error, hashlib
from pathlib import Path

URL = 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions'
MODEL = 'deepseek-v4.1-flash'
ROOT = Path(os.environ.get('XJ_RUN_DIR', '.xj-cache'))
LOG = ROOT / 'bailian_decisions'
LOG.mkdir(parents=True,exist_ok=True)

SYSTEM = ('你是记忆检索的判定器。输入是一个 JSON：state 为当前问题与候选原话；questions 为若干题。'
          '每题要么 type=choice（给出 criteria 可选键，选一个最合适的键），要么 type=noul（0~1 的小数，表示该原话是否相关且重要）。'
          '请严格按题意、依据 state 回答。只输出一个 JSON 对象：{"answers":{...}}。'
          'answers 的键与 questions 完全一致；choice 题写 {"type":"choice","choice":"<键>"}；'
          'noul 题写 {"type":"noul","noul":0.37}。不要输出概率、解释或 Markdown 代码块。')

def _expand(ans, q):
    out = {}
    for k, spec in q.items():
        a = ans.get(k)
        if not isinstance(a, dict):
            raise ValueError('missing ' + str(k))
        if spec['type'] == 'noul':
            v = a.get('noul', 0.0)
            if not isinstance(v, (int, float)): raise ValueError('noul')
            out[k] = {'type': 'noul', 'noul': max(0.0, min(1.0, float(v)))}
        else:
            crit = list(spec['criteria'])
            ch = a.get('choice')
            if ch not in crit: raise ValueError('choice ' + str(ch))
            n = len(crit)
            if n == 1:
                pr = {crit[0]: 1.0}
            else:
                pr = {c: (0.55 if c == ch else 0.45 / (n - 1)) for c in crit}
            out[k] = {'type': 'choice', 'choice': ch, 'probabilities': pr}
    return out

def _call(body, key, max_tokens=2400):
    payload = {
        'model': MODEL,
        'messages': [{'role': 'system', 'content': SYSTEM},
                     {'role': 'user', 'content': json.dumps(body, ensure_ascii=False)}],
        'temperature': 0, 'max_tokens': max_tokens,
        'response_format': {'type': 'json_object'},
        'enable_thinking': False,
    }
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(URL, data=data, method='POST', headers={
        'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode('utf-8'))

def _parse(text):
    t = text.strip()
    if t.startswith('```'):
        t = t.strip('`')
        if t.startswith('json'): t = t[4:].strip()
    s, e = t.find('{'), t.rfind('}')
    if s < 0 or e < s: raise ValueError('no json')
    obj = json.loads(t[s:e + 1])
    return obj.get('answers', obj)

def decide(pin, body, key):
    q = body['questions']
    last = None
    for attempt in range(3):
        try:
            resp = _call(body, key, max_tokens=2400 if len(q) > 30 else 1400)
            ch = resp['choices'][0]
            txt = ch['message'].get('content') or ''
            if ch.get('finish_reason') != 'stop':
                raise ValueError('finish=' + str(ch.get('finish_reason')))
            ans = _expand(_parse(txt), q)
            u = resp.get('usage') or {}
            rec = {'ts': time.strftime('%Y-%m-%d %H:%M:%S'), 'pin': pin, 'attempt': attempt,
                   'in': u.get('prompt_tokens', 0), 'out': u.get('completion_tokens', 0),
                   'finish': ch.get('finish_reason'), 'ok': True}
            with open(LOG / 'usage.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            return ans
        except Exception as ex:
            last = repr(ex)[:300]
            rec = {'ts': time.strftime('%Y-%m-%d %H:%M:%S'), 'pin': pin, 'attempt': attempt,
                   'ok': False, 'error': last}
            with open(LOG / 'usage.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            if attempt < 2: time.sleep(2)
    raise RuntimeError('Bailian decision failed for ' + pin + ': ' + str(last))
