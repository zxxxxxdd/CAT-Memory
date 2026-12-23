import os,sys,hashlib
def sha(b):return hashlib.sha256(b).hexdigest()
import numpy as np
from pathlib import Path
import route_full as route
def encoder():
    os.environ['TOKENIZERS_PARALLELISM']='false'
    import vector_c as c
    import onnxruntime as ort
    from tokenizers import Tokenizer
    assert sha(Path(c.MODEL).read_bytes())=='15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc'
    assert sha(Path(c.TOKENIZER).read_bytes())=='48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26'
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=4
    opts.inter_op_num_threads=1
    c._SESS=ort.InferenceSession(c.MODEL,opts,providers=['CPUExecutionProvider'])
    tok=c._TOK=Tokenizer.from_file(c.TOKENIZER)
    tok.enable_truncation(max_length=128)
    tok.enable_padding(length=128)
    return c.embed_texts
def pieces(text):
    text=text.strip()
    if len(text)<=115:return [text]
    return [text[k:k+115] for k in range(0,len(text),92) if k==0 or k+23<len(text)]
class Semantic:
    def __init__(self,embed,vectors,ids):self.embed=embed;self.h=vectors;self.ids=ids
    def search(self,n,terms):
        if not terms:return []
        last=int(self.ids.searchsorted(n,side='right'))
        assert self.ids[last-1]==n
        scores=self.embed(terms)@self.h[:last].T
        assert np.isfinite(scores).all()
        return [route.uniq(int(self.ids[i]) for i in np.argsort(-row,kind='stable')[:500] if row[i]>.35)[:120] for row in scores]

