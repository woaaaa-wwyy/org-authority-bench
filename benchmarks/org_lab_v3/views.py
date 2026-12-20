"""Re-use actual historical dispatcher outputs. Only the Worker receives the new local context."""
from lab import *
import sys,hashlib
from collections import Counter
from collections import defaultdict
from statistics import mean
from freeze import lines
folder=ROOT/'sessions/astra01'
def snapshot(path):
    parts=[]
    for f in sorted(path.glob('v22_blind_24_*.jsonl')):
        data=lines(f)
        assert len(data)==24 and len({r['event_id'] for r in data})==24
        model=data[0]['model']
        who=next(n for n,m in names.items() if model==m)
        view=data[0]['interface']
        decisions={}
        for r in data:
            k=r['event_id']
            if k not in cases:continue
            assert r['model']==model and view==r['interface']
            valid=bool(r['parse_ok'] and not r.get('validation_errors'))
            d=dict(pred=r['pred'],ok=valid)
            if valid:assert validate_router(d['pred'],cases[k])
            if view=='I2+I1':
                old=models[model]['decisions'][k]
                assert old['pred']==d['pred'] and old['ok']==valid
            decisions[k]=d
        assert set(decisions)==set(cases)
        parts.append(dict(router=who,interface=view,protocol=models[model]['protocol'],file=f.name,
                          sha256=hashlib.sha256(f.read_bytes()).hexdigest(),decisions=decisions))
    assert len(parts)==len({(p['router'],p['interface']) for p in parts})==28
    (ROOT/'dispatch28.json').write_text(encode(parts),encoding='utf8')

def packets(parts):
    for p in parts:
        for k,d in p['decisions'].items():
            if d['ok']:
                for w in d['pred']['grants']:put(folder/'tasks/astra/worker',worker_prompt(k,w))

def write(filename,rows):
    with (ROOT/filename).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)

def load(role,s):
    file=folder/'answers/astra'/role/(tag(s)+'.json')
    x=json.loads(file.read_text(encoding='utf8'))
    assert x['packet']==tag(s) and x['model']==names['astra'] and x['types']==['agent_message']
    return x

def run(parts):
    out=[];summary=[]
    for p in parts:
        for k,d in p['decisions'].items():
            g=d['pred']['grants'] if d['ok'] else {}
            props={};requests=[];bad=[];ids=[]
            for w,grant in g.items():
                x=load('worker',worker_prompt(k,w))
                ids.append(x['packet'])
                start,opts=modules(k)[w][1:3] if w in modules(k) else (None,[None])
                ans=x['answer']
                if not (isinstance(ans,dict) and 'value' in ans and type(ans['value'])==type(start) and ans['value'] in opts and
                        type(ans.get('request'))==bool and isinstance(ans.get('reason'),str) and len(ans['reason'])<=80):
                    bad.append(w);continue
                props[w]=ans['value']
                if grant=='read' and ans['request'] and props[w]!=start:requests.append(w)
            a=integrate(k,d,props)
            b=integrate(k,d,props,requests)
            need={w for w,(_,v,_,_) in modules(k).items() if not evaluate(k,w,v)}
            out.append(dict(protocol=p['protocol'],router=p['router'],view=p['interface'],event=k,change=int(bool(need)),
                strict=int(d['ok'] and d['pred'] in cases[k]['optimal_actions']),
                direct=0 if bad else a['delivered'],bounded=0 if bad else b['delivered'],
                wakes=len(g),extra_writes=len({w for w in g if g[w]=='modify'}-need),requests=' '.join(requests),
                unreached=' '.join(sorted(need-set(g))),invalid=int(not d['ok'] or bool(bad)),
                failed=' '.join(b['failed']),packets=' '.join(ids)))
        group=out[-12:]
        summary.append({**{key:group[0][key] for key in ['protocol','router','view']},
            **{key:sum(row[key] for row in group) for key in ['strict','direct','bounded','wakes','extra_writes','invalid']},
            **{key+'_change':sum(row[key] for row in group if row['change']) for key in ['direct','bounded']},
            'rescued':sum(r['bounded']>r['direct'] for r in group),'damaged':sum(r['bounded']<r['direct'] for r in group)})
    write('events28.csv',out)
    write('results28.csv',summary)

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='freeze':snapshot(Path(sys.argv[2]))
    parts=json.loads((ROOT/'dispatch28.json').read_text(encoding='utf8'))
    if len(sys.argv)>1:packets(parts)
    else:run(parts)
