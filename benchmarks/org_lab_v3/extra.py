from astra import *
def delta():
    base={tag(worker_prompt(k,w)) for model in models.values() for k,d in model['decisions'].items() if d['ok'] for w in d['pred']['grants']}
    tasks=list((Session(RUN).root/'tasks/astra/worker').glob('*.txt'))
    extra=[p for p in tasks if p.stem not in base]
    assert len(extra)==9
    for p in sorted(extra):infer(p)
if __name__=='__main__':delta()
