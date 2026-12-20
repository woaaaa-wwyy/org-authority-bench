from pathlib import Path
import subprocess,tempfile,os,json,sys
from lab import ROOT,Session,tag,worker_prompt,names,encode
def run(s):
    home=Path.home()
    cli=home/'AppData/Local/Programs/DeepSeek Harness/resources/runtime/cli/bin/dsh.cmd'
    with tempfile.TemporaryDirectory() as tmp:
        proc=subprocess.run([str(cli),'--profile','headless','--json','--permission-mode','read-only','--approval-policy','never','-'],
            cwd=tmp,input=s.encode('utf8'),capture_output=True,timeout=150,
            env={**os.environ,'DSH_HOME':os.environ.get('DSH_HOME',str(home/'.dsh'))})
    print(proc.returncode,len(proc.stdout),len(proc.stderr))
    events=[]
    for line in proc.stdout.decode('utf8','replace').splitlines():
        try: e=json.loads(line)
        except ValueError:continue
        if isinstance(e,dict):events.append(e)
    return events

def collect(limit,run_id,role):
    if limit<1:raise ValueError('Specify a positive call cap')
    folder=Session(run_id).root
    for task in sorted((folder/'tasks'/'dsh'/role).glob('*.txt')):
        dst=folder/'answers'/'dsh'/role/(task.stem+'.json')
        if dst.exists():continue
        s=task.read_text(encoding='utf8')
        if tag(s)!=task.stem:raise ValueError('Packet changed')
        events=run(s)
        if not events or events[-1].get('type')!='final':raise SystemExit('Missing final event')
        final=events[-1]
        reason=final.get('reason',{})
        if isinstance(reason,dict) and reason.get('kind')=='error':
            raise SystemExit(reason.get('error',{}).get('code','failed'))
        if any('tool' in str(e.get('type','')).lower() for e in events):
            raise SystemExit('Tool-use event; exclude this session')
        text=final.get('text','')
        if not text:raise SystemExit('No answer')
        try:answer=json.loads(text)
        except ValueError:answer=None
        obj=dict(packet=task.stem,model=names['dsh'],reported=final.get('model'),channel='desktop-headless',
                 status='model label requires independent verification',answer=answer,raw=text)
        dst.parent.mkdir(parents=True,exist_ok=True)
        with dst.open('x',encoding='utf8') as fp:fp.write(encode(obj))
        limit-=1
        if limit==0:break
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('run')
    p.add_argument('role',choices=['worker','review','router','solo'])
    p.add_argument('--max-calls',type=int,required=True)
    args=p.parse_args()
    collect(args.max_calls,args.run,args.role)
