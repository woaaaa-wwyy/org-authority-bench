"""Single-packet, ephemeral Codex CLI inference, with tool-use exclusion."""
from lab import *
import tempfile,shutil,time,subprocess,concurrent.futures
RUN='astra01'
def prepare():
    for router in names:
        if names[router] in models:
            evaluate_run(Session(RUN),router,'astra','legacy',list(cases))
    for src in ['solo','fresh']:
        evaluate_run(Session(RUN),'astra','astra',src,list(cases))
def infer(p):
    s=p.read_text(encoding='utf8')
    if tag(s)!=p.stem:raise ValueError('input changed')
    out=Session(RUN).root/'answers'/'astra'/p.parent.name/(p.stem+'.json')
    if out.exists():return
    cmd=[shutil.which('codex.cmd'),'exec','--ignore-user-config','--skip-git-repo-check','--ephemeral','--sandbox','read-only','-m','gpt-6.3-astra','-c','model_reasoning_effort="medium"','--json','-']
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        r=subprocess.run(cmd,cwd=tmp,input=s.encode(),capture_output=True,timeout=105)
    events=[]
    for line in r.stdout.decode('utf8','replace').splitlines():
        try:events.append(json.loads(line))
        except ValueError:pass
    err=r.stderr.decode('utf8','replace')
    items=[e['item'] for e in events if e.get('type')=='item.completed']
    if r.returncode or not items or not any(e.get('type')=='turn.completed' for e in events):
        errors=[e.get('message','') for e in events if e.get('type')=='error']
        print('failed',p.stem,r.returncode,str(errors[-1:])[:220],err[-210:],flush=True)
        raise RuntimeError('no completed turn')
    types=[it['type'] for it in items]
    if any(t not in ('agent_message','reasoning') for t in types):raise ValueError(types)
    raw=[it['text'] for it in items if it['type']=='agent_message'][-1]
    try:answer=json.loads(raw)
    except ValueError:answer=None
    obj=dict(model=names['astra'],packet=p.stem,answer=answer,raw=raw,reported=None,channel='codex-ephemeral',
             metadata_warning=bool(re.search('fallback|falling back|metadata.*not found',err,re.I)),types=types,
             usage=next(e.get('usage') for e in events if e.get('type')=='turn.completed'),seconds=round(time.monotonic()-start,2))
    out.parent.mkdir(exist_ok=True,parents=True)
    with out.open('x',encoding='utf8') as f:f.write(encode(obj))
    print(p.parent.name,p.stem,types,obj['metadata_warning'],flush=True)
if __name__=='__main__':
    import sys
    if len(sys.argv)==1:prepare()
    else:
        run=Session(RUN).root
        inputs=[p for role in sys.argv[2:] for p in sorted((run/'tasks/astra'/role).glob('*.txt')) if not (run/'answers/astra'/role/(p.stem+'.json')).exists()]
        print('waiting',len(inputs))
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(infer,inputs[:int(sys.argv[1])]))
