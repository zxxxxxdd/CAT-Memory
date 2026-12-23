"""Structural contract for local constrained generation. No task labels here."""
def obj(**kw):
    return dict(type='object',properties=kw,required=list(kw),additionalProperties=False)
def arr(x):return dict(type='array',items=x)
txt={'type':'string'}
ids=arr({'type':'integer'})
num={'type':'integer'}
write=obj(cards=arr(obj(kind={'type':'string','enum':['episode','change','boundary','hypothesis']},idea=txt,support=ids,against=ids,when=txt,limit=txt)))
review=obj(checks=arr(obj(id=num,ok={'type':'boolean'},use=ids,why=txt)))
pick=obj(ids=ids,why=txt)
def response(payload):
    if 'bind_history' in payload:s=obj(goal=num,rely=num,change=num)
    elif 'update' in payload:s=obj(state={'type':'string','enum':['open','closed','unclear']})
    elif 'episodes' in payload:s=obj(kind={'type':'string','enum':['parallel','dependency','abstain']},support=ids,against=ids,idea=txt,cue=txt,limit=txt)
    elif 'claim' in payload:s=obj(ok={'type':'boolean'},counter=ids,why=txt)
    else:s=review if 'candidates' in payload else pick if 'current' in payload else write
    return {'type':'json_schema','json_schema':{'name':'memory','strict':True,'schema':s}}
