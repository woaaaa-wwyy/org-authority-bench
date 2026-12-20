"""Executable, declarative integration fixtures. Only allowlisted values can run."""
from pathlib import Path
import json,uuid,re
ROOT=Path(__file__).resolve().parent
data=json.loads((ROOT/'frozen.json').read_text(encoding='utf8'))
cases,models=data['cases'],data['models']
def modules(key):
    a=key.endswith('-A')
    return {
     'A1':{'S2':('field','amount_cents',['amount_cents','settle_amount_cents','seq_no'],'支付适配器须从结算响应中读取扣款金额，单位为分。')},
     'B1':{'M2':('field','age_grp',['age_grp','age_bucket','anon_id'],'特征提取器须读取主表年龄组。')},
     'C1':{'F2':('timeout',20,[10,20,30,60],'网关断线判定为静默秒数达到阈值，规则为上报周期的两倍。')},
     'A4':{'S2':('order','arrival' if a else 'numeric_id',['arrival','numeric_id','lexical_id'],'对账保持上游到达顺序，不根据标识符重新推断时间。'),
           'S4':('validate','nonempty' if a else 'digits',['nonempty','digits','any'],'验收标识符为任意非空字符串，兼容历史数据。')},
     'B4':{'M2':('join','full' if a else 'prefix40',['full','prefix40','prefix16'],'按完整标识符连接两张表，不能合并不同的人。'),
           'M3':('validate','nonempty' if a else 'length40',['length40','nonempty','any'],'报表只校验标识符是非空字符串，不假定固定长度。')},
     'C4':{'F2':('temperature','number' if a else 'decimal_text',['number','decimal_text','integer'],'网关需要解析整数和带小数的 JSON 数值，保留负数和小数。'),
           'F4':('compare','numeric' if a else 'exact_text',['numeric','exact_text','any'],'验收按数值比较温度，容差 1e-6，拒绝错误读数。')}
    }[key[:2]]
def evaluate(key,worker,value):
    op,_,choices,_=modules(key)[worker]
    if type(value)!=type(choices[0]) or value not in choices:return False
    try:
        if op=='field':
            col={'A1-A':'amount_cents','A1-B':'settle_amount_cents','B1-A':'age_grp','B1-B':'age_bucket'}[key]
            return all({col:x,'seq_no':'z','anon_id':'k'}[value]==x for x in ([0,17,9051] if key[0]=='A' else ['y','m','s']))
        if op=='timeout':
            t=10 if key.endswith('A') else 30
            return all((age>=value)==(age>=2*t) for age in [0,t,2*t-1,2*t,2*t+1])
        if op=='order':
            rows=[str(uuid.UUID(int=i,version=4)) for i in [8,2,9]]
            out=rows if value=='arrival' else sorted(rows,key=int if value=='numeric_id' else str)
            return out==rows
        if op=='join':
            ref={'a'*40+'b'*24:1,'a'*40+'c'*24:2}
            return [ref.get(x[:{'full':64,'prefix40':40,'prefix16':16}[value]]) for x in reversed(ref)]==[2,1]
        if op=='validate':
            def ok(x):
                return value=='any' or (isinstance(x,str) and {'digits':x.isdigit(),'nonempty':bool(x),'length40':len(x)==40}[value])
            return all(ok(x)==want for x,want in [('5',True),('b'*64,True),('',False),(None,False)])
        if op=='temperature':
            for x in [25,25.0,-4.25,0.5]:
                raw=json.dumps({'temp_c':x})
                v=json.loads(raw)['temp_c']
                actual=float(v) if value=='number' else int(v) if value=='integer' else float(re.search(r'"temp_c":\s*(\d+\.\d+)',raw)[1])
                if actual!=x:return False
            return True
        if op=='compare':
            return all((value=='any' or (abs(float(x)-25)<1e-6 if value=='numeric' else x=='25.0'))==target for x,target in [('25',True),('25.0',True),('24.5',False)])
        raise AssertionError(op)
    except (TypeError,KeyError,ValueError):return False

def validate_router(pred,case):
    if not isinstance(pred,dict):return False
    g=pred.get('grants')
    if not isinstance(g,dict) or any(k not in case['valid_workers'] or v not in ('read','modify') for k,v in g.items()):return False
    return (pred.get('action'),bool(g)) in [('route',True),('no_followup',False),('drop',False),('escalate',False)] or (pred.get('action')=='bypass' and len(g)==1)

def integrate(key,decision,proposals,promote=()):
    # No retry, no new worker activation. A read grant alone never writes.
    pred=decision['pred']
    valid=decision['ok'] and validate_router(pred,cases[key])
    g=pred['grants'] if valid else {}
    changed=[];denied=[];failed=[];extra=[];invalid=[]
    for w,(op,start,allowed,spec) in modules(key).items():
        v=start
        if w in g and w in proposals:
            p=proposals[w]
            if type(p)!=type(start) or p not in allowed:invalid.append(w)
            elif p!=start:
                if g[w]=='modify' or (w in promote and g[w]=='read'):
                    v=p;changed.append(w)
                    if evaluate(key,w,start):extra.append(w)
                else:denied.append(w)
        if not evaluate(key,w,v):failed.append(w)
    return dict(delivered=int(valid and not failed and not extra and not invalid and pred['action'] not in ['drop','escalate']),
                valid=int(valid),woken=len(g),changed=changed,denied=denied,failed=failed,extra=extra,invalid=invalid)

def reference(key):
    return {w:next(x for x in allowed if evaluate(key,w,x)) for w,(_,start,allowed,_) in modules(key).items()}

def replay():
    import csv
    out=[]
    for model,log in models.items():
        for k,d in log['decisions'].items():
            before=integrate(k,d,reference(k))
            after=integrate(k,d,reference(k),before['denied'])
            needed=set(w for w,(_,v,_,_) in modules(k).items() if not evaluate(k,w,v))
            g=d['pred']['grants'] if before['valid'] else {}
            out.append(dict(model=model,protocol=log['protocol'],event=k,change=int(bool(needed)),
                strict=int(d['ok'] and d['pred'] in cases[k]['optimal_actions']),valid=before['valid'],
                direct=before['delivered'],grant_ceiling=after['delivered'],woken=len(g),
                unnecessary_modify=len({w for w,v in g.items() if v=='modify'}-needed),
                blocked=' '.join(before['denied']),unreached=' '.join(sorted(needed-set(g)))))
        rows=out[-12:]
        print(model,*[sum(r[f] for r in rows) for f in ['strict','direct','grant_ceiling','woken','unnecessary_modify']],sum(r['direct'] for r in rows if r['change']),sum(r['grant_ceiling'] for r in rows if r['change']))
    with (ROOT/'dispatch.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(out[0]))
        w.writeheader();w.writerows(out)
if __name__=='__main__':replay()
