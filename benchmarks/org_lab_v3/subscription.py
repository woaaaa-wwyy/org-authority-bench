from astra import *
from views import write,folder,load
def targets(k):
    return {'A':['S2','S4'],'B':['M2','M3'],'C':['F2','F4']}[k[0]]
def calc(k,g):
    proposals={};asks=[]
    for w in g:
        x=load('worker',worker_prompt(k,w))['answer']
        start,opts=modules(k)[w][1:3] if w in modules(k) else (None,[None])
        assert 'value' in x and type(x['value'])==type(start) and x['value'] in opts and type(x['request'])==bool and isinstance(x.get('reason'),str) and len(x['reason'])<=80
        proposals[w]=x['value']
        if x['request'] and x['value']!=start and g[w]=='read':asks.append(w)
    return integrate(k,{'ok':True,'pred':{'action':'route','grants':g}},proposals,asks)
def evaluate():
    rows=[]
    for k in cases:
        d=models[names['q7']]['decisions'][k]
        assert d['ok'] and d['pred']['action'] in ('route','no_followup')
        original=d['pred']['grants']
        first=calc(k,original) if original else integrate(k,d,{})
        sub={w:'read' for w in targets(k)}
        retry={} if first['delivered'] else {w:v for w,v in sub.items() if w not in original}
        second=calc(k,dict(original,**retry)) if retry else first
        only=calc(k,sub)
        rows.append(dict(event=k,q7=first['delivered'],q7_wakes=len(original),failure_only_subscribers=' '.join(retry),
                   fallback=second['delivered'],fallback_wakes=len(original)+len(retry),static=only['delivered'],static_wakes=len(sub)))
    write('subscription.csv',rows)
    print({key:sum(r[key] for r in rows) for key in rows[0] if isinstance(rows[0][key],int)})
if __name__=='__main__':
    import sys
    if len(sys.argv)>1:
        p=worker_prompt('B1-A','M3')
        put(folder/'tasks/astra/worker',p)
        infer(folder/'tasks/astra/worker'/(tag(p)+'.txt'))
    else:evaluate()
