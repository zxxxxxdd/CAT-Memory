# -*- coding: utf-8 -*-
"""API-backed quick organizer (deepseek-v4.1-flash via local metering gateway).

Mirrors interface/memory.py:organize semantics and cache layout:
  cache/cards/<signature>.json       parsed cards object
  cache/associations/<signature>.json decoded association text
  cache/organize_log.jsonl           per-call transport timing/usage
Only the organizer transport differs; retrieval/decision code stays untouched.
"""
import os, sys, json, time, threading, urllib.request, urllib.error
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).resolve().parent
IFACE = ROOT.parent / 'xiaojing_memory' / 'engine'
sys.path.insert(0, str(IFACE))
import memory as mem
from memory import check, js, signature, local_path, cached, reader, entry, sha
import sleep_clean as sc
from xj_continuity.u4_source import Batcher, build, parse
from xj_continuity import u4_vectors as uv

GATEWAY = os.environ.get('XJ_ORGANIZE_GATEWAY', '')
MODEL = 'deepseek-v4.1-flash'
RUN_ID = 'XJ_QUICK_API_MAIN'
WORKERS = 6
LOG_PATH = None
LOG_LOCK = threading.Lock()
STATS = {'cards': 0, 'assoc': 0, 'cards_fail': 0, 'assoc_fail': 0, 'tokens_in': 0, 'tokens_out': 0,
         'list_cost': 0.0, 'allowance': 0.0, 'api_s': 0.0, 'cached_cards': 0, 'cached_assoc': 0}
START = None

def _log(row):
    if not LOG_PATH:
        return
    with LOG_LOCK:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(js(row) + '\n')

def _post(body, persona, tag, phase='organize'):
    if not GATEWAY:
        raise ValueError('set XJ_ORGANIZE_GATEWAY to your synthetic-test gateway')
    headers = {
        'Content-Type': 'application/json',
        'X-Bench-Run': RUN_ID,
        'X-Bench-System': f'xj-quick-api:{persona}:main',
        'X-Bench-Phase': phase,
        'X-Bench-Tag': tag,
    }
    data = json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    last = None
    for attempt in range(5):
        req = urllib.request.Request(GATEWAY, data=data, headers=headers)
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=200) as r:
                raw = r.read()
            z = json.loads(raw)
            return z, time.time() - t0
        except urllib.error.HTTPError as ex:
            bodytxt = ex.read().decode('utf-8', 'replace')[:500]
            last = f'HTTP {ex.code}: {bodytxt}'
            if ex.code in (429, 500, 502, 503, 504):
                time.sleep(1.5 * (attempt + 1))
                continue
            raise RuntimeError(last)
        except (urllib.error.URLError, TimeoutError, OSError) as ex:
            last = str(ex)
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError('gateway failed after retries: ' + str(last))

def _usage(z, kind):
    u = z.get('usage') or {}
    oc = u.get('opencode') or {}
    return {
        'in': int(u.get('prompt_tokens', 0) or 0),
        'out': int(u.get('completion_tokens', 0) or 0),
        'reasoning': int((u.get('completion_tokens_details') or {}).get('reasoning_tokens', 0) or 0),
        'billing_source': oc.get('billing_source'),
        'list_cost': float(oc.get('list_cost', 0) or 0),
        'allowance': float(oc.get('allowance', 0) or 0),
    }

def _account(u):
    STATS['tokens_in'] += u['in']; STATS['tokens_out'] += u['out']
    STATS['list_cost'] += u['list_cost']; STATS['allowance'] += u['allowance']

def _choice(z, tag, persona, limit):
    ch = z.get('choices') or []
    if not ch:
        raise ValueError('empty choices')
    a = ch[0]
    msg = a.get('message') or {}
    if msg.get('reasoning_content') or (a.get('finish_reason') != 'stop'):
        raise ValueError('unfinished generation ' + str(a.get('finish_reason')))
    txt = (msg.get('content') or '').strip()
    if not txt:
        raise ValueError('empty content')
    u = _usage(z, tag)
    if u['reasoning']:
        raise ValueError('unexpected reasoning tokens')
    if (z.get('usage') or {}).get('prompt_tokens', 0) + (z.get('usage') or {}).get('completion_tokens', 0) >= 6144:
        raise ValueError('context limit')
    return txt, u

def _unique(items):
    data = {}
    for k, v in items:
        if k in data:
            raise ValueError('duplicate key')
        data[k] = v
    return data

def ask_cards(block, persona, n):
    """Same logical request as memory.organize's make() for one block."""
    body = {
        'model': MODEL, 'temperature': 0, 'max_tokens': 540, 'stream': False,
        'thinking': {'type': 'disabled'},
        'response_format': sc.schema(None),
        'messages': [
            {'role': 'system', 'content': sc.SYSTEM},
            {'role': 'user', 'content': json.dumps(sc.parts(block), ensure_ascii=False, separators=(',', ':'))},
        ],
    }
    t0 = time.time()
    try:
        z, secs = _post(body, persona, 'cards')
        txt, u = _choice(z, 'cards', persona, 540)
        try:
            obj = json.loads(txt, object_pairs_hook=_unique)
        except ValueError as ex:
            raise ValueError('bad json ' + str(ex))
        _account(u)
        STATS['cards'] += 1
        _log({'kind': 'cards', 'persona': persona, 'n': n, 'secs': round(secs, 3), 'total_secs': round(time.time() - t0, 3),
              'usage': u, 'ok': True, 'obj': obj})
        return obj
    except ValueError as ex:
        # mirror local: unfinished/invalid cards -> {} (no cards for this block)
        STATS['cards_fail'] += 1
        _log({'kind': 'cards', 'persona': persona, 'n': n, 'secs': round(time.time() - t0, 3), 'ok': False, 'error': str(ex)})
        return {}

def ask_assoc(text, fmt, persona, n):
    body = {
        'model': MODEL, 'temperature': 0, 'max_tokens': 1080, 'stream': False,
        'thinking': {'type': 'disabled'},
        'response_format': fmt,
        'messages': [{'role': 'user', 'content': text}],
    }
    t0 = time.time()
    try:
        z, secs = _post(body, persona, 'assoc')
        txt, u = _choice(z, 'assoc', persona, 1080)
        _account(u)
        STATS['assoc'] += 1
        _log({'kind': 'assoc', 'persona': persona, 'n': n, 'secs': round(secs, 3), 'total_secs': round(time.time() - t0, 3),
              'usage': u, 'ok': True, 'chars': len(txt)})
        return txt
    except ValueError as ex:
        # mirror invoke.invoke callers: unfinished generation -> '' for associations
        STATS['assoc_fail'] += 1
        _log({'kind': 'assoc', 'persona': persona, 'n': n, 'secs': round(time.time() - t0, 3), 'ok': False, 'error': str(ex)})
        return ''

def organize(histories, cache, workers=None):
    global LOG_PATH, START
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    LOG_PATH = cache / 'organize_log.jsonl'
    START = time.time()
    workers = workers or WORKERS
    out = {}
    for p, h in histories.items():
        db = reader(p); cards = []; added = {}; raw = {}; batch = Batcher()
        blocks = {b[-1][0]: b for b in sc.blocks(h)}
        # Pre-compute the card objects for every block in parallel; cache hits load immediately.
        pre = {}
        todo = []
        for n, b in blocks.items():
            f = local_path(cache, 'cards', sc.signature(b))
            if f.exists():
                pre[n] = json.loads(f.read_bytes())
                STATS['cached_cards'] += 1
            else:
                todo.append((n, b, f))
        print(f'organize {p}: blocks={len(blocks)} todo_cards={len(todo)} workers={workers}', flush=True)
        def work(item):
            n, b, f = item
            def make():
                return ask_cards(b, p, n)
            obj = cached(f, make)
            return n, obj
        if todo:
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futs = [ex.submit(work, it) for it in todo]
                done = 0
                for fut in as_completed(futs):
                    n, obj = fut.result()
                    pre[n] = obj
                    done += 1
                    if done % 25 == 0 or done == len(todo):
                        print(f'cards {p}: {done}/{len(todo)} ok={STATS["cards"]} fail={STATS["cards_fail"]} '
                              f'in={STATS["tokens_in"]} out={STATS["tokens_out"]} elapsed={time.time()-START:.0f}s', flush=True)
        for n, a in enumerate(h, 1):
            check(db.ingest(entry(p, a)), 'bad index row')
            raw[n] = (a['逻辑时间'], a['用户消息'])
            if n not in blocks:
                continue
            b = blocks[n]
            for v in sc.parse(b, pre[n])[0]:
                if not db.index_card(v['ids'], v['k'], v['q']):
                    continue
                c = mem.xc.Card(v['k'], v['q'], tuple(v['ids']), n)
                cards.append(c)
                if not all(uv.legal(t, *raw[t]) for t in c.ids):
                    continue
                done = batch.add(n, c, len(cards) - 1, raw)
                if not done:
                    continue
                vis, it = done; pos, values = zip(*it); s, fmt = build(list(values))
                f2 = local_path(cache, 'associations', signature([s, fmt]))
                if f2.exists():
                    txt = json.loads(f2.read_bytes())
                    STATS['cached_assoc'] += 1
                else:
                    def second():
                        return ask_assoc(s, fmt, p, n)
                    txt = cached(f2, second)
                for ix, vs in parse(txt, len(pos)).items():
                    added[pos[ix]] = (vis, vs)
        out[p] = (cards, added)
        print(f'organize {p} done: cards={len(cards)} added={len(added)} status={json.dumps(STATS, ensure_ascii=False)}', flush=True)
    return out
