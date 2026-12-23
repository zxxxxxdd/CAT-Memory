# -*- coding: utf-8 -*-
"""Natural-use board bridge for the quick+Go configuration.

Adds a local, read-only fork mode on top of xj_natural.py:
  * quick cards/associations come from the full_quick_api cache (history-only organizer)
  * retrieval reuses interface/memory.py Memory in 'quick' mode with Qwen3-Embedding semantic
  * optional Go decision client is the same run.Go as main-board quick+Go
  * cards are visible only up to the history cutoff (tail turns are never card sources)
"""
import argparse
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from copy import copy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import xj_natural

SEM = {}
CARDS = {}
GO_CACHE = None
MAX_GO = 4000
SHOW_TAIL = False
LABEL = 'xj-quick-ref'
RUN = None


def _fork_quick(src, decide, sem):
    import memory
    out = memory.Memory(src.p, mode='quick', decide=decide, semantic=sem)
    out.raw = src.raw.copy()
    out.arc = xj_natural._index(src.arc)
    a, b = src.db, out.db
    b._entries, b._cards = a._entries.copy(), a._cards.copy()
    b._serial, b._gen = a._serial, a._gen
    b._db, b._rules = xj_natural._index(a._db), xj_natural._index(a._rules)
    b._c = xj_natural._index(a._c, ('cal', 'obligations', 'situations', 'full', 'window',
                                    'assist', 'lookup', 'parts'))
    if src.base is not None:
        x, y = src.base, out.base
        full = len(x.batch) // 16 * 16
        if full:
            x.vectors.extend(x.embed(x.batch[:full], 16))
            del x.batch[:full]
        y.batch = x.batch.copy()
        if src.raw and x.index.last < x.n:
            x.index.sync(x.db.read(x.a, src.raw[-1]['逻辑时间']))
        y.db = xj_natural._index(x.db)
        y.index = xj_natural._index(x.index, ('full', 'chunks'))
        y.index.db = y.db
        y.assist = xj_natural._index(x.assist)
        y.vectors, y.ids, y.n = x.vectors.copy(), x.ids.copy(), x.n
    return out


class NaturalQuick:
    """One prefix per persona; each probe forks quick Memory prefix, never writes back."""
    def __init__(self, persona, sem, cards, go, show_tail=False):
        import memory
        self.persona = persona
        self.sem = copy(sem)  # immutable vector data shared, per-probe cutoffs not shared
        self.cards = cards
        self.go = go
        self.show_tail = show_tail
        self.name = 'xj-quick' + ('-dialogue' if show_tail else '-ref')
        self.prefix = memory.Memory(persona, mode='quick', decide=None, semantic=self.sem)
        self.branch = None
        self.tail = []
        self.cutoff = 0
        self._ci = 0

    def mark(self):
        return len(self.prefix.raw) + len(self.tail)

    def begin_tail(self):
        if self.branch is not None:
            raise RuntimeError('nested probe')
        self.cutoff = self.mark()
        self.sem.card_cut = self.cutoff
        self.branch = _fork_quick(self.prefix, self.go, self.sem)

    def ingest(self, turn):
        if type(turn.get('turn')) is not int or turn['turn'] != self.mark() + 1:
            raise ValueError('non-contiguous turn')
        if self.branch is None:
            self.prefix.ingest(turn)
            n = len(self.prefix.raw)
            while self._ci < len(self.cards) and self.cards[self._ci].visible_at <= n:
                c = self.cards[self._ci]
                if not self.prefix.db.index_card(c.ids, c.k, c.q):
                    raise RuntimeError('card binding failed at ' + str(n))
                self._ci += 1
        else:
            self.branch.ingest(turn)
            self.tail.append(dict(turn))

    def rewind(self, token):
        if token != len(self.prefix.raw):
            raise ValueError('wrong prefix')
        self.branch = None
        self.tail = []
        self.sem.card_cut = None

    def retrieve(self, question, now, cutoff_turn, item_id=None):
        if self.branch is None or cutoff_turn != self.mark():
            raise ValueError('missing begin_tail or incorrect cutoff')
        self.sem.card_cut = self.cutoff
        r = self.branch.recall(question, now)
        used = list(r['used_turns'])
        if r['cutoff_turn'] != cutoff_turn or any(not 1 <= t <= cutoff_turn for t in used):
            raise RuntimeError('out-of-prefix evidence')
        text = r['reference']
        meta = {k: r[k] for k in ('mode', 'status', 'decision', 'cutoff_turn')}
        meta.update(show_tail=self.show_tail, tail_count=len(self.tail), memory_turns=used.copy(),
                    go_requests=list(r.get('requests', [])))
        if self.show_tail and self.tail:
            from bench22.systems import fmt_base
            text = '\n\n'.join(([text] if text else []) + ['【当前的对话】'] +
                               [fmt_base(t, now) for t in self.tail])
            used = list(dict.fromkeys(used + [t['turn'] for t in self.tail]))
        return SimpleNamespace(prompt=text, used_turns=used, meta=meta)


def _arg(rest, name, default=None):
    if name in rest:
        i = rest.index(name)
        if i + 1 < len(rest):
            return rest[i + 1]
    return default


def prepare(interface, harness, cache, release, naturaldir, split, sample):
    import memory
    from small_models import Small
    sys.path.insert(0,str(HERE))
    import api_organize
    natural = xj_natural.load(interface, harness)
    # The organizer and Semantic expect the raw release rows (Chinese keys), exactly like
    # the main board interface. natural.load_histories converts to natural harness rows.
    hist = {}
    for p in ('M01', 'M02'):
        hp = Path(release) / 'histories' / f'{p}.jsonl'
        hist[p] = [__import__('json').loads(line) for line in hp.open(encoding='utf-8') if line.strip()]
    probes, key = natural.load_natural(naturaldir, split, sample)
    maxcut = {}
    for pr in probes:
        p = pr['persona']
        maxcut[p] = max(maxcut.get(p, 0), int(pr['cutoff_turn']))
    # Organizer cards must come from the same closed blocks as the full quick cache.
    # The full cache was prepared through the exam max cutoff (M01 7040 / M02 5413),
    # which is >= natural max cutoff; use that same history length so block signatures match.
    import json as _json
    exam_max = {}
    with open(Path(release) / 'exam-inputs.jsonl', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                r = _json.loads(line)
                p = r['persona']
                exam_max[p] = max(exam_max.get(p, 0), int(r['cutoff_turn']))
    full_len = {p: max(maxcut.get(p, 0), exam_max.get(p, 0)) for p in sorted(maxcut)}
    histories = {p: hist[p][:full_len[p]] for p in sorted(maxcut)}
    print('natural quick maxcut', maxcut, 'organizer history len', full_len, flush=True)
    out = api_organize.organize(histories, cache, workers=8)
    emb = Small('emb', budget=2700)
    for p in sorted(maxcut):
        cards, added = out[p]
        # Keep all cached cards; card_cut (history cutoff) bounds what a tail branch may see.
        cards2 = list(cards)
        added2 = dict(added)
        rows = []
        for pr in probes:
            if pr['persona'] != p:
                continue
            turns = [pr['probe']] if pr['tier'] == 'A' else pr['script']
            for k, t in enumerate(turns):
                rows.append({'question': t['user'], 'now': t['time'], 'cutoff_turn': pr['cutoff_turn'],
                             'id': f"{pr['id']}#{k}", 'persona': p})
        h = histories[p]
        qs = list(memory.queries(rows, memory.normalize(h, p), p))
        print('building semantic', p, 'h', len(h), 'cards', len(cards2), 'queries', len(qs), flush=True)
        sem = memory.Semantic(p, h, qs, cards2, added2, (lambda e=emb: e), cache)
        SEM[p] = sem
        CARDS[p] = cards2
    return probes, key, maxcut


def main():
    global GO_CACHE, MAX_GO, SHOW_TAIL, LABEL
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument('--interface', default=str(HERE.parent/'xiaojing_memory'/'engine'))
    ap.add_argument('--harness', required=True)
    ap.add_argument('--cache', required=True)
    ap.add_argument('--go-cache', required=True)
    ap.add_argument('--go-max', type=int, required=True)
    ap.add_argument('--show-tail', action='store_true')
    ap.add_argument('--release', required=True)
    ap.add_argument('--natural-dir', required=True)
    ap.add_argument('--split', default='sealed')
    ap.add_argument('--sample', type=int, default=0)
    ap.add_argument('--public-synthetic', action='store_true')
    opt, rest = ap.parse_known_args()
    if not opt.public_synthetic or not 0 < opt.go_max:
        ap.error('external run requires --public-synthetic and positive --go-max')
    GO_CACHE = opt.go_cache
    MAX_GO = opt.go_max
    SHOW_TAIL = opt.show_tail
    if any(x.startswith('--sys') for x in rest):
        ap.error('--system is assigned by the bridge')
    if 'run' not in rest:
        ap.error('this bridge only wraps the run subcommand; use bench22.natural for judge/confirm/summarize')
    natural = xj_natural.load(opt.interface, opt.harness)
    probes, key, maxcut = prepare(opt.interface, opt.harness, opt.cache, opt.release, opt.natural_dir, opt.split, opt.sample)
    LABEL = 'xj-quick' + ('-dialogue' if SHOW_TAIL else '-ref')

    def factory(gw):
        prefix, persona, suffix = gw.system.rsplit(':', 2)
        if prefix != LABEL or not persona or not suffix.startswith('natural-'):
            raise ValueError('unexpected gateway identity')
        from run import Go
        import run as runmod
        go = Go(GO_CACHE, MAX_GO, True)
        return NaturalQuick(persona, SEM[persona], CARDS[persona], go, SHOW_TAIL)

    natural.REGISTRY[LABEL] = factory
    forwarded = rest + ['--release', opt.release, '--natural', opt.natural_dir, '--split', opt.split]
    if opt.sample:
        forwarded += ['--sample', str(opt.sample)]
    sys.argv[1:] = forwarded + ['--system', LABEL]
    natural.main()


if __name__ == '__main__':
    main()
