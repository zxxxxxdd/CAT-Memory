"""Local-only embedding and evidence ranking. No remote code, fallback, gradients or shared answer cache.
Model formats: https://huggingface.co/Qwen/Qwen3-Embedding-0.6B and https://huggingface.co/Qwen/Qwen3-Reranker-0.6B
"""
from pathlib import Path
import os
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',USE_TF='0',USE_FLAX='0')
import sys,hashlib,time,json
import numpy as np
R=Path.home()/".cache"/"xiaojing-memory"
def weights(variant):
    path=Path(os.environ.get('XJ_WEIGHTS',R/'weights'))/variant
    rev=json.loads((path/'revision.json').read_bytes())
    assert rev['repo']=='Qwen/Qwen3-'+{'rr':'Reranker','emb':'Embedding'}[variant]+'-0.6B'
    assert rev['sha']=={'rr':'e61197ed45024b0ed8a2d74b80b4d909f1255473','emb':'97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3'}[variant]
    assert set(rev['files'])=={'model.safetensors','tokenizer_config.json','tokenizer.json','config.json'}
    assert rev['files']['model.safetensors']['lfs']['sha256']=={'rr':'27cd75a405b9c1b46b59abfd88aaa209e6fed2a1972cde9b70e7659537c5e65b','emb':'0437e45c94563b09e13cb7a64478fc406947a93cb34a7e05870fc8dcd48e23fd'}[variant]
    for name,entry in rev['files'].items():
        assert name in ('model.safetensors','tokenizer_config.json','tokenizer.json','config.json')
        file=path/name
        if file.stat().st_size!=entry['size']:raise RuntimeError('size')
        if 'lfs'in entry:
            with file.open('rb')as f:
                if hashlib.file_digest(f,'sha256').hexdigest()!=entry['lfs']['sha256']:raise RuntimeError(name)
        else:
            body=file.read_bytes()
            assert hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest()==entry['blobId']
    return path
def clean(s):
    return str(s).replace('<|','＜|').replace('|>','|＞').replace('<think>','').replace('</think>','').strip()
def load(variant):
    import torch
    from transformers import AutoTokenizer,AutoModel
    torch.set_num_threads(4)
    if not torch.cuda.is_available():raise RuntimeError('CUDA required for full run')
    path=weights(variant)
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True,trust_remote_code=False,padding_side='right')
    model=AutoModel.from_pretrained(path,local_files_only=True,trust_remote_code=False,
        use_safetensors=True,dtype=torch.bfloat16,attn_implementation='sdpa').eval().to('cuda')
    assert model.config.model_type=='qwen3' and model.config.hidden_size==1024
    if variant=='rr':assert model.config.tie_word_embeddings
    return tok,model

def batches(lengths,token_budget):
    bucket=[];maxlen=0
    for i in sorted(range(len(lengths)),key=lengths.__getitem__):
        k=lengths[i]
        if bucket and (k*(len(bucket)+1)>token_budget or len(bucket)>=100):
            yield bucket;bucket=[]
        bucket.append(i)
    if bucket:yield bucket

class Small:
    def __init__(self,variant,budget=6200):
        import torch
        self.variant=variant
        self.tok,self.model=load(variant)
        self.device=self.model.device
        self.budget=budget
        if self.tok.pad_token_id is None:self.tok.pad_token_id=self.model.config.pad_token_id or self.model.config.eos_token_id
        self.nsteps=self.total=self.nrecords=self.padded=0
        if variant=='emb':
            # Official fast tokenizer appends <|endoftext|> for pooling.
            test=self.tok.encode('yes')
            assert test[-1]==self.model.config.eos_token_id and len(test)==2
        if variant=='rr':
            self.yes,self.no=self.tok.convert_tokens_to_ids(['yes','no'])
            assert self.yes!=self.no and self.tok.encode('yes')==[self.yes]and self.tok.encode('no')==[self.no]
            self.projection=self.model.get_input_embeddings().weight[[self.no,self.yes]].detach().float()
            self.head=self.tok.encode('<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the Instruct provided. Note that the answer can only be "yes" or "no".<|im_end|>\n<|im_start|>user\n',add_special_tokens=False)
            self.tail=self.tok.encode('<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n',add_special_tokens=False)
    def forward(self,seq):
        import torch
        with torch.inference_mode():
            out=np.empty((len(seq),1024)if self.variant=='emb'else(len(seq),),np.float32)
            lens=list(map(len,seq))
            if not all(lens):raise ValueError('empty token list')
            for b in batches(lens,self.budget):
                n=max(lens[i]for i in b)
                tokens=np.full((len(b),n),self.tok.pad_token_id,np.int64)
                for j,i in enumerate(b):tokens[j,:lens[i]]=seq[i]
                idx=torch.as_tensor(tokens,device=self.device)
                # Right pads never enter a real token's causal past, so no explicit 4D mask is needed.
                h=self.model(input_ids=idx,use_cache=False,return_dict=True).last_hidden_state
                last=h[torch.arange(len(b),device=self.device),[lens[i]-1 for i in b]].float()
                if self.variant=='emb':v=torch.nn.functional.normalize(last,p=2,dim=1)
                else:
                    logit=last@self.projection.T
                    v=logit[:,1]-logit[:,0]
                out[b]=v.cpu().numpy()
                self.nsteps+=1;self.padded+=n*len(b)
                del h
            self.total+=sum(lens);self.nrecords+=len(seq)
            if not np.isfinite(out).all():raise ValueError('nan')
            return out
    def embed(self,texts):
        assert self.variant=='emb'
        batch=self.tok([clean(t) or '空' for t in texts],padding=False,truncation=True,max_length=640)['input_ids']
        return self.forward(batch)
    def rank(self,pairs):
        assert self.variant=='rr'
        seq=self.tok([f'<Instruct>: {instr}\n<Query>: {clean(q)}\n<Document>: {clean(doc)}'for instr,q,doc in pairs],padding=False,truncation=True,max_length=640,add_special_tokens=False)['input_ids']
        return self.forward([self.head+s+self.tail for s in seq])
    def stats(self):
        return dict(variant=self.variant,steps=self.nsteps,examples=self.nrecords,tokens=self.total,padded=self.padded)
def smoke():
    for variant in (sys.argv[1:] or ('rr','emb')):
        import torch
        start=time.monotonic();m=Small(variant)
        task='查找能直接影响当前选择的旧事、条件或隐含约定。'
        q='给姐姐买个奶油蛋糕当礼物好不好？'
        doc=['我姐昨天说过敏，带牛奶的东西完全不能碰。','老家养了一只橘猫。','我姐姐乳制品过敏，不能吃含有奶油的蛋糕。','晚上八点开会。']
        if variant=='rr':
            pairs=[(task,q,t)for t in doc]
            vals=m.rank(pairs)
            single=m.rank([pairs[2]])[0]
            assert abs(single-vals[2])<.65 and vals[2]>vals[1]
            assert np.max(abs(vals-m.rank(pairs[::-1])[::-1]))<.7
        else:
            vec=m.embed(['Instruct: '+task+'\nQuery:'+q]+doc)
            vals=vec[1:]@vec[0]
            assert vals[2]>vals[1] and np.max(abs(np.linalg.norm(vec,axis=1)-1))<1e-4
        print(variant,vals.tolist(),m.stats(),round(time.monotonic()-start,2),flush=True)
        del m;torch.cuda.empty_cache()
if __name__=='__main__':smoke()
