"""Offline verification and refresh. Never sends a model request."""
from check import audit
from handoff import emit
from views import ROOT,folder,write,load,route_prompt,models,names,encode,cases,tag,worker_prompt
import csv,json,hashlib,subprocess,sys
def read_csv(p):
    with (ROOT/p).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def main():
    if not __debug__:raise RuntimeError('Do not use -O')
    subprocess.run([sys.executable,'-B','-m','unittest'],cwd=ROOT,check=True)
    audit()
    emit('pilot')
    events=read_csv('events28.csv')
    assert len({(r['router'],r['view'],r['event']) for r in events})==336
    original={(r['router'],r['event']):r for r in events if r['view']=='I2+I1'}
    joins=[]
    for path in sorted(folder.glob('score_legacy_*_astra_*.json')):
        x=json.loads(path.read_text(encoding='utf8'))
        if set(x['events'])!=set(cases):continue
        r=x['router']
        for row in x['rows']:
            if row['arm']=='review':continue
            assert row['delivered']==int(original[r,row['event']][row['arm']])
            joins.append((r,row['event'],row['arm']))
    assert len(set(joins))==192
    trace=[]
    for k,c in cases.items():
        d=models[names['q7']]['decisions'][k]['pred']
        f=load('router',route_prompt(k))['answer']
        u=original['q7',k]
        trace.append(dict(event=k,q7=encode(d),requested=u['requests'],direct=u['direct'],bounded=u['bounded'],
          failed=u['failed'],fresh_astra=encode(f),fresh_strict=int(f in c['optimal_actions'])))
    write('trace.csv',trace)
    for todo in ['todo_codex.csv','todo_pilot.csv']:
        for r in read_csv(todo):
            assert tag((ROOT/r['file']).read_text(encoding='utf8'))==r['packet']
    print('OK: 336 unique dispatches, 192 matching arm results, all pending packets hashed.')
if __name__=='__main__':main()
