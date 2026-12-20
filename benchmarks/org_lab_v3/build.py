from lab import *
def build():
    export()
    matrix=[]
    for w in ('m4','dsh'):
        session=Session('pilot')
        evaluate_run(session,'q7',w,'legacy',list(cases))
        for who,role,code in sorted(session.pending):matrix.append(dict(model=who,role=role,packet=code))
    with (ROOT/'queue.csv').open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=['model','role','packet'])
        wr.writeheader()
        wr.writerows(matrix)
    with (ROOT/'design.csv').open('w',newline='') as f:
        wr=csv.writer(f);wr.writerow(['block','router','worker','source','events','arms'])
        for strong in ['ds32','dsh','m4']:
            for r,w in [('q7','q7'),('q7',strong),(strong,'q7'),(strong,strong)]:
                if (r,w)==('q7','q7') and strong!='ds32':continue
                wr.writerow(['cross',r,w,'fresh',12,'direct|review|bounded'])
        for w in ['q7','ds32','dsh','m4']:wr.writerow(['solo','-',w,'solo',12,'solo'])
        for r in ('q7','q14','q32','ds32','helium','neon','carbon','astra'):
            for w in ('dsh','m4'):wr.writerow(['legacy',r,w,'legacy',12,'direct|review|bounded'])
if __name__=='__main__':build()
