from views import *
import handoff,subscription
def audit():
    parts=json.loads((ROOT/'dispatch28.json').read_text(encoding='utf8'))
    run(parts)
    subscription.evaluate()
    scored=handoff.emit('codex')
    rows=list(csv.DictReader((ROOT/'events28.csv').open(encoding='utf-8-sig')))
    assert len(rows)==336
    for result in scored:
        if result['source']=='legacy' and result['arm']!='review':
            baseline=[r for r in rows if r['router']==result['router'] and r['view']=='I2+I1']
            assert len(baseline)==12 and result['missing']==0
            assert sum(int(v[result['arm']]) for v in baseline)==result['passed']
    log=[]
    for f in sorted((folder/'answers/astra').glob('*/*.json')):
        d=json.loads(f.read_text(encoding='utf8'))
        p=(folder/'tasks/astra'/f.parent.name/(f.stem+'.txt')).read_text(encoding='utf8')
        assert tag(p)==f.stem==d['packet'] and d['types']==['agent_message']
        assert json.loads(d['raw'])==d['answer']
        log.append(dict(role=f.parent.name,packet=f.stem,warning=d['metadata_warning'],seconds=d['seconds'],**d['usage']))
    write('calls.csv',log)
    print(Counter(r['role'] for r in log),sum(r['warning'] for r in log))
    print('tokens',*[sum(r[k] for r in log) for k in ('input_tokens','cached_input_tokens','output_tokens')])
    solo=[]
    for k in cases:
        raw=load('solo',mono_prompt(k))['answer']['values']
        mods=modules(k)
        translate={v[0]:w for w,v in mods.items()}
        direct=set(raw)==set(mods)
        normal=raw if direct else {translate.get(w,w):v for w,v in raw.items()}
        assert len(translate)==len(mods)
        success=len(normal)==len(raw) and set(normal)==set(mods) and all(evaluate(k,w,v) for w,v in normal.items())
        solo.append(dict(event=k,original=encode(raw),keys_valid=int(direct),strict=int(direct and success),alias_check=int(success)))
    write('solo_check.csv',solo)
    print('solo strict and alias',sum(r['strict'] for r in solo),sum(r['alias_check'] for r in solo))
    n=0
    for k in cases:
        for w in modules(k):
            proposed=load('worker',worker_prompt(k,w))['answer']['value']
            n+=int(evaluate(k,w,proposed))
    print('valid local proposals',n,'/18')
if __name__=='__main__':audit()
