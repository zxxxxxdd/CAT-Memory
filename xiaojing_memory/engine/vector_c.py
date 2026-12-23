# -*- coding: utf-8 -*-
"""Offline local BGE-small-zh vector index for the 809 C arm.

This mirrors the production ``vec.py`` (ONNX CPU, truncate/pad 128, mean pooling,
L2 normalisation, 512 dimensions), but points at the model files copied into
this offline handoff directory.  It never calls an embedding API and never reads
production state.
"""
import hashlib
import os
import threading

import numpy as np

_MODEL_DIR = os.environ.get("XJ_BGE", str(os.path.expanduser("~/.cache/xiaojing-memory/bge")))
MODEL = os.path.join(_MODEL_DIR, "model_quantized.onnx")
TOKENIZER = os.path.join(_MODEL_DIR, "tokenizer.json")
_MODEL_LOCK = threading.Lock()
_SESS = None
_TOK = None
_DIM = None


def available():
    return os.path.exists(MODEL) and os.path.exists(TOKENIZER)


def _load():
    global _SESS, _TOK
    if _SESS is not None:
        return
    import onnxruntime as ort
    from tokenizers import Tokenizer

    if not available():
        raise FileNotFoundError("offline BGE model not found: %s" % _MODEL_DIR)
    _SESS = ort.InferenceSession(MODEL, providers=["CPUExecutionProvider"])
    _TOK = Tokenizer.from_file(TOKENIZER)
    _TOK.enable_truncation(max_length=128)
    _TOK.enable_padding(length=128)


def model_info():
    if not available():
        return {"available": False}
    return {
        "available": True,
        "model": MODEL,
        "model_sha256": hashlib.sha256(open(MODEL, "rb").read()).hexdigest(),
        "tokenizer": TOKENIZER,
        "tokenizer_sha256": hashlib.sha256(open(TOKENIZER, "rb").read()).hexdigest(),
        "dimension": _dim(),
    }


def _dim():
    global _DIM
    if _DIM is None:
        v = embed_texts(["dimension probe"])
        _DIM = int(v.shape[1])
    return _DIM


def embed_texts(texts, batch_size=32):
    """Same pooling as production vec.py; returns float32 L2-normalised rows."""
    if not texts:
        return np.empty((0, _dim()), dtype=np.float32)
    with _MODEL_LOCK:
        _load()
        rows = []
        for start in range(0, len(texts), batch_size):
            batch = [str(t or "") for t in texts[start:start + batch_size]]
            encs = _TOK.encode_batch(batch)
            ids = np.array([e.ids for e in encs], dtype=np.int64)
            mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
            feed = {}
            for inp in _SESS.get_inputs():
                n = inp.name
                feed[n] = ids if n == "input_ids" else mask if n == "attention_mask" else np.zeros_like(ids)
            out = _SESS.run(None, feed)[0]
            m = mask[..., None].astype(np.float32)
            v = (out.astype(np.float32) * m).sum(axis=1) / np.clip(m.sum(axis=1), 1e-6, None)
            v /= np.clip(np.linalg.norm(v, axis=1, keepdims=True), 1e-9, None)
            rows.append(v.astype(np.float32))
        return np.vstack(rows)


