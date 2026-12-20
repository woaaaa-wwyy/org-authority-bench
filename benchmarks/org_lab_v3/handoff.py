"""Offline first. Emit the next needed tasks and a denominator-aware scoreboard."""
from lab import *
from views import write
import contextlib,io
def plans(phase):
    if phase=='codex':
        for r in names:
            if names[r] in models:yield ('astra01',r,'astra','legacy')
        for src in ('solo','fresh'):yield ('astra01','astra','astra',src)
    elif phase=='pilot':
        for w in ('dsh','m4'):yield ('pilot','q7',w,'legacy')
    else:
        with (ROOT/'design.csv').open(encoding='utf8') as f:
            for row in csv.DictReader(f):
                src=row['source']
                if phase!=src:continue
                r,w=row['router'],row['worker']
                yield ('pilot' if src=='legacy' else 'cross01',w if src=='solo' else r,w,src)
def emit(phase):
    summary=[];todo=set()
    for run,r,w,source in plans(phase):
        session=Session(run)
        with contextlib.redirect_stdout(io.StringIO()):
            rows=evaluate_run(session,r,w,source,list(cases))
        for m,role,code in session.pending:
            todo.add((run,m,role,code))
        for arm in (['solo'] if source=='solo' else ['direct','review','bounded']):
            active=[v for v in rows if v['arm']==arm]
            assert len({v['event'] for v in active})==len(active)
            good=[v for v in active if v['delivered']]
            summary.append(dict(run=run,source=source,router=r if arm!='solo' else '-',worker=w,arm=arm,
              total=len(cases),scored=len(active),missing=len(cases)-len(active),
              passed=len(good),changed_pass=sum(v['event'].endswith('-B') for v in good),
              nochange_pass=sum(v['event'].endswith('-A') for v in good),
              invalid=sum(not v['valid'] for v in active),requests=sum(len(v.get('requests',[])) for v in active),
              approved=sum(len(v.get('approved',[])) for v in active)))
    write('scores_'+phase+'.csv',summary)
    with (ROOT/('todo_'+phase+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        wt=csv.writer(f);wt.writerow(['run','who','role','packet','file'])
        for run,m,role,code in sorted(todo):
            wt.writerow([run,m,role,code,f'sessions/{run}/tasks/{m}/{role}/{code}.txt'])
    print(phase,'pending unique',len(todo))
    return summary
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('phase',choices=['codex','pilot','legacy','fresh','solo'])
    emit(p.parse_args().phase)
