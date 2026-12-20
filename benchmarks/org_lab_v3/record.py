"""Import exactly one answer returned by an isolated manual model session."""
from lab import *
def record(run,who,role,packet,reported,text):
    if not re.fullmatch('[a-f0-9]{14}',packet):raise ValueError('unknown packet')
    s=Session(run)
    path=s.root/'tasks'/who/role/(packet+'.txt')
    if tag(path.read_text(encoding='utf8'))!=packet:raise ValueError('packet mismatch')
    try:obj=json.loads(text)
    except ValueError:obj=None
    answer=dict(model=names[who],reported=reported,packet=packet,answer=obj,raw=text,channel='manual')
    dst=s.root/'answers'/who/role/(packet+'.json')
    dst.parent.mkdir(parents=True,exist_ok=True)
    with dst.open('x',encoding='utf8') as f:f.write(encode(answer))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run')
    p.add_argument('who',choices=names)
    p.add_argument('role',choices=['router','worker','review','solo'])
    p.add_argument('packet')
    p.add_argument('reported',help='Exact model label in UI')
    p.add_argument('file',type=Path)
    a=p.parse_args()
    record(a.run,a.who,a.role,a.packet,a.reported,a.file.read_text(encoding='utf-8-sig'))
