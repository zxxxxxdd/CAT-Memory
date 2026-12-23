"""Bench22 N bridge for the 2026-12-22 Memory release, synthetic histories only."""
import argparse
import hashlib
import sys
import threading
from collections import defaultdict
from copy import copy
from pathlib import Path
from types import SimpleNamespace

_LOCK = threading.Lock()
_PIN = 'ae9a025d0a2ffe04b396871912ef77ce3ca032c3e7f5599f088f052507a06c58'


def load(interface, harness):
    """Pass the directories containing memory.py and bench22/ respectively."""
    interface, harness = Path(interface).resolve(), Path(harness).resolve()
    sys.path[:0] = [str(interface), str(harness)]
    import memory
    from bench22 import natural
    if (Path(memory.__file__).resolve() != interface / 'memory.py' or
            Path(natural.__file__).resolve() != harness / 'bench22' / 'natural.py'):
        raise RuntimeError('conflicting modules already imported, use a fresh process')
    return natural


class _Lists(defaultdict):
    # In the pinned index writers, mutations of postings use d[key].append/add.
    # Copy only buckets accessed in this branch. Missing buckets are private.
    def __init__(self, src):
        super().__init__(src.default_factory, src)
        self.local = set()

    def __getitem__(self, key):
        value = super().__getitem__(key)
        if key not in self.local:
            self[key] = value = value.copy()
            self.local.add(key)
        return value


def _index(src, children=()):
    obj = copy(src)
    for key, value in vars(src).items():
        if key in children:
            setattr(obj, key, _index(value))
        elif isinstance(value, defaultdict):
            setattr(obj, key, _Lists(value))
        elif isinstance(value, (dict, set, list)):
            setattr(obj, key, value.copy())
    return obj


def _fork(src, replay):
    import memory
    # Fresh reader hooks must bind to the branch's own BGE object.
    out = memory.Memory(src.p, mode=src.mode)
    if replay:
        for row in src.raw:
            out.ingest(row)
        return out
    out.raw = src.raw.copy()
    out.arc = _index(src.arc)
    a, b = src.db, out.db
    b._entries, b._cards = a._entries.copy(), a._cards.copy()
    b._serial, b._gen = a._serial, a._gen
    b._db, b._rules = _index(a._db), _index(a._rules)
    b._c = _index(a._c, ('cal', 'obligations', 'situations', 'full', 'window',
                        'assist', 'lookup', 'parts'))
    if src.base is not None:
        x, y = src.base, out.base
        # Dynamic ONNX quantization depends on batch composition. Cache complete
        # batches only, leaving the last partial batch to be joined with the tail.
        full = len(x.batch) // 16 * 16
        if full:
            x.vectors.extend(x.embed(x.batch[:full], 16))
            del x.batch[:full]
        y.batch = x.batch.copy()
        if src.raw and x.index.last < x.n:
            x.index.sync(x.db.read(x.a, src.raw[-1]['逻辑时间']))
        y.db = _index(x.db)
        y.index = _index(x.index, ('full', 'chunks'))
        y.index.db = y.db
        y.assist = _index(x.assist)
        y.vectors, y.ids, y.n = x.vectors.copy(), x.ids.copy(), x.n
    return out


class NaturalMemory:
    """One instance per persona. A probe forks the prefix, never writes back."""
    def __init__(self, persona, mode='bge', show_tail=False, replay=False):
        import memory
        if mode not in ('lite', 'bge'):
            raise ValueError('only lite and bge supported')
        if not replay and hashlib.sha256(Path(memory.__file__).read_bytes()).hexdigest() != _PIN:
            raise RuntimeError('unknown memory.py, use replay=True or verify the interface')
        self.persona, self.mode = persona, mode
        self.show_tail, self.replay = show_tail, replay
        self.name = name(mode, show_tail)
        with _LOCK:
            self.prefix = memory.Memory(persona, mode=mode)
        self.branch = None
        self.tail = []

    def mark(self):
        return len(self.prefix.raw) + len(self.tail)

    def begin_tail(self):
        if self.branch is not None:
            raise RuntimeError('nested probe')
        self.branch = _fork(self.prefix, self.replay)

    def ingest(self, turn):
        if type(turn.get('turn')) is not int or turn['turn'] != self.mark() + 1:
            raise ValueError('non-contiguous turn')
        if self.branch is None:
            self.prefix.ingest(turn)
        else:
            self.branch.ingest(turn)
            self.tail.append(dict(turn))

    def rewind(self, token):
        if token != len(self.prefix.raw):
            raise ValueError('wrong prefix')
        self.branch, self.tail = None, []

    def retrieve(self, question, now, cutoff_turn, item_id=None):
        if self.branch is None or cutoff_turn != self.mark():
            raise ValueError('missing begin_tail or incorrect cutoff')
        r = self.branch.recall(question, now)
        used = list(r['used_turns'])
        if r['cutoff_turn'] != cutoff_turn or any(not 1 <= t <= cutoff_turn for t in used):
            raise RuntimeError('out-of-prefix evidence')
        text = r['reference']  # natural.answer_prompt supplies time, user and CHAT_NOTE.
        meta = {k: r[k] for k in ('mode', 'status', 'decision', 'cutoff_turn')}
        meta.update(show_tail=self.show_tail, tail_count=len(self.tail), memory_turns=used.copy())
        if self.show_tail and self.tail:
            from bench22.systems import fmt_base
            text = '\n\n'.join(([text] if text else []) + ['【当前的对话】'] +
                               [fmt_base(t, now) for t in self.tail])
            used = list(dict.fromkeys(used + [t['turn'] for t in self.tail]))
        return SimpleNamespace(prompt=text, used_turns=used, meta=meta)


def run_probe(natural, system, probe, answer_fn):
    """For custom gateways. answer_fn(row, async_ok) must set row['answer'] for B."""
    start = system.mark()
    if system.branch is not None or probe['persona'] != system.persona or probe['cutoff_turn'] != start:
        raise ValueError('wrong persona, cutoff or unfinished probe')
    if probe['tier'] not in ('A', 'B'):
        raise ValueError('unknown tier')
    try:
        natural.run_item(system, None, start, probe, None, answer_fn, system.name)
    finally:
        if system.branch is not None:
            system.rewind(start)


def name(mode, show_tail):
    return 'xj-' + mode + ('-dialogue' if show_tail else '-ref')


def register(natural, mode='bge', show_tail=False, replay=False):
    label = name(mode, show_tail)

    def factory(gw):
        prefix, persona, suffix = gw.system.rsplit(':', 2)
        if prefix != label or not persona or not suffix.startswith('natural-'):
            raise ValueError('unexpected gateway identity')
        return NaturalMemory(persona, mode, show_tail, replay)
    natural.REGISTRY[label] = factory
    return label


def main():
    ap = argparse.ArgumentParser(allow_abbrev=False, description='Append bench22.natural arguments, omitting --system.')
    ap.add_argument('--interface', required=True)
    ap.add_argument('--harness', required=True)
    ap.add_argument('--mode', choices=['lite', 'bge'], default='bge')
    ap.add_argument('--show-tail', action='store_true')
    ap.add_argument('--replay', action='store_true')
    opt, rest = ap.parse_known_args()
    if any(x.startswith('--sys') for x in rest):
        ap.error('--system is assigned by the bridge')
    natural = load(opt.interface, opt.harness)
    label = register(natural, opt.mode, opt.show_tail, opt.replay)
    sys.argv[1:] = rest + ['--system', label]
    natural.main()


if __name__ == '__main__':
    main()

