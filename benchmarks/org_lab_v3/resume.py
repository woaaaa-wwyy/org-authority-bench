from handoff import *
def main():
    p=argparse.ArgumentParser(description='Only send queued, designated SF tasks. Default: offline.')
    p.add_argument('phase',choices=['codex','pilot','legacy','fresh','solo'])
    p.add_argument('--who',choices=['q7','q14','q32','ds32'])
    p.add_argument('--max-calls',type=int,default=0)
    a=p.parse_args()
    if a.max_calls<0 or a.max_calls>0 and not a.who:p.error('Give a specific --who for live runs')
    emit(a.phase)
    if not a.max_calls:return
    jobs=list(csv.DictReader((ROOT/('todo_'+a.phase+'.csv')).open(encoding='utf-8-sig')))
    available=[r for r in jobs if r['who']==a.who]
    for r in available[:a.max_calls]:
        s=Session(r['run'],live=1)
        body=(s.root/'tasks'/a.who/r['role']/(r['packet']+'.txt')).read_text(encoding='utf8')
        if tag(body)!=r['packet']:raise ValueError('packet modified')
        s.get(a.who,r['role'],body)
        print('recorded',r['role'],r['packet'])
    emit(a.phase)
if __name__=='__main__':main()
