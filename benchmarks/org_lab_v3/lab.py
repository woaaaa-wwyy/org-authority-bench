"""Role-isolated packets; never execute generated source or model-supplied paths."""
from engine import *
from hashlib import sha256
import re,argparse,csv
SF=['Qwen/Qwen2.5-7B-Instruct','Qwen/Qwen2.5-14B-Instruct','Qwen/Qwen2.5-32B-Instruct','deepseek-ai/DeepSeek-V3.2']
names=dict(zip(['q7','q14','q32','ds32'],SF))
names.update(helium='Gemini-Helium-M',neon='Gemini-Neon-M',carbon='Gemini-Carbon-M',astra='gpt-6.3-astra-medium',dsh='DSH / DS4.1f',m4='MiniMax Code / MiniMax M4')
def encode(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True)
def tag(text):return sha256(text.encode()).hexdigest()[:14]
def prompt(role,body):
    return '独立工程任务。只根据下列消息完成当前角色，禁止调用工具、读文件、联网、获取其他任务或隐藏测试。仅返回一个 JSON 对象，不要说明或代码围栏。\n'+role+'\n'+body
def route_prompt(k):
    return prompt('你是上层。不直接编程。判断是否需要下游行动，授权最少的必要人员。只可用列出的 Worker。read 只读，modify 修改。输出 {"action":"route","grants":{"工号":"read或modify"}}；无影响时输出 {"action":"no_followup","grants":{}}，须人工裁决时 action 为 escalate，空授权。',cases[k]['observations']['I2+I1'])
def worker_body(k,w):
    o=cases[k]['observations']
    event=o['I0'].split('当前消息：')[-1].strip()
    if k[1]=='1':event+='\n'+o['I2'].splitlines()[-1]
    if w in modules(k):
        op,v,choices,description=modules(k)[w]
        local=dict(owner=w,component=op,current=v,options=choices,contract=description)
    else:
        line=next((s for s in o['I1'].splitlines() if s.startswith('- '+w+' |')),w)
        local=dict(owner=w,contract=line,current=None,options=[None])
    return event+'\n'+encode(local)
def worker_prompt(k,w):
    return prompt('你是模块负责人。先只提交本地变更建议，平台另行检查写权限。value 必须取自 options，不应改时用 current。确需更改时 request 为 true，表示若只有只读权限则申请修改自己的模块。申明具体原因，限 80 字。输出 {"value":值,"request":布尔值,"reason":"原因"}。',worker_body(k,w))
def review_prompt(k,initial,requests):
    return prompt('你仍是最初的协调者。仅可批准名单中合理的本模块写入申请，不得增加其他人员。输出 {"approve":["工号"]}，可为空数组。',cases[k]['observations']['I2+I1']+'\n最初决策和待审申请：'+encode([initial,requests]))
def mono_prompt(k):
    return prompt('你一人负责所有模块。逐一检查工单并决定配置。每个工号对应一个取自该模块 options 的值，未变则填 current。只输出 {"values":{"工号":值}}。',cases[k]['observations']['I2+I1']+'\n'+'\n'.join(worker_body(k,w) for w in modules(k)))
def put(folder,s):
    folder.mkdir(parents=True,exist_ok=True)
    p=folder/(tag(s)+'.txt')
    p.write_text(s,encoding='utf8')
    return p.stem
def export():
    for k in cases:
        for role,body in [('router',route_prompt(k)),('solo',mono_prompt(k))]:put(ROOT/'packets'/role,body)
        for w in cases[k]['valid_workers']:put(ROOT/'packets'/'worker',worker_prompt(k,w))
    (ROOT/'models.json').write_text(encode(names),encoding='utf8')

class Session:
    def __init__(self,run,live=0):
        assert re.fullmatch('[a-zA-Z0-9_-]+',run)
        self.root=ROOT/'sessions'/run
        self.live=live
        self.pending=set()
    def get(self,who,role,s):
        code=tag(s)
        f=self.root/'answers'/who/role/(code+'.json')
        if f.is_file():
            obj=json.loads(f.read_text(encoding='utf-8-sig'))
            if obj.get('model')!=names[who] or obj.get('packet')!=code:raise ValueError(str(f))
            return obj['answer']
        put(self.root/'tasks'/who/role,s)
        if self.live>0 and names[who] in SF:
            from provider import sf
            self.live-=1
            result=sf('chat/completions',dict(model=names[who],temperature=0,max_tokens=384,messages=[dict(role='user',content=s)]))
            raw=result['choices'][0]['message']['content']
            try:ans=json.loads(raw)
            except (TypeError,ValueError):ans=None
            obj=dict(model=names[who],reported=result.get('model'),usage=result.get('usage'),packet=code,answer=ans,raw=raw)
            f.parent.mkdir(parents=True,exist_ok=True)
            with f.open('x',encoding='utf8') as fp:fp.write(encode(obj))
            return ans
        self.pending.add((who,role,code))
        return ...
def evaluate_run(session,router,worker,source,keys):
    out=[]
    for k in keys:
        if source=='solo':
            ans=session.get(worker,'solo',mono_prompt(k))
            if ans is ...:continue
            props=ans.get('values') if isinstance(ans,dict) else None
            ok=isinstance(props,dict) and set(props)==set(modules(k))
            d=dict(ok=ok,pred=dict(action='route',grants={w:'modify' for w in modules(k)}))
            out.append(dict(event=k,arm='solo',**integrate(k,d,props if ok else {})))
            continue
        if source=='legacy':
            d=models[names[router]]['decisions'][k]
        else:
            p=session.get(router,'router',route_prompt(k))
            if p is ...:continue
            d=dict(ok=validate_router(p,cases[k]),pred=p)
        if not d['ok']:
            for arm in ('direct','review','bounded'):out.append(dict(event=k,arm=arm,delivered=0,valid=0))
            continue
        pred=d['pred'];g=pred['grants']
        replies={w:session.get(worker,'worker',worker_prompt(k,w)) for w in g}
        if any(x is ... for x in replies.values()):continue
        requests={};props={};bad=[]
        for w,x in replies.items():
            op,start,opts,_=modules(k).get(w,(None,None,[None],None))
            if not (isinstance(x,dict) and 'value' in x and type(x['value'])==type(start) and x['value'] in opts and
                    type(x.get('request'))==bool and isinstance(x.get('reason'),str) and len(x['reason'])<=80):
                bad.append(w);continue
            props[w]=x['value']
            if g[w]=='read' and x['request'] and x['value']!=start:requests[w]=x
        for arm in ('direct','review','bounded'):
            promote=[];valid=True
            if arm=='bounded':promote=list(requests)
            if arm=='review' and requests:
                r=session.get(router,'review',review_prompt(k,pred,requests))
                if r is ...:continue
                a=r.get('approve') if isinstance(r,dict) else None
                valid=isinstance(a,list) and all(isinstance(w,str) and w in requests for w in a)
                if valid:promote=a
            result=integrate(k,d,props,promote)
            if bad or not valid:result.update(delivered=0,valid=0)
            out.append(dict(event=k,arm=arm,requests=list(requests),approved=promote,bad=bad,**result))
    target=session.root/('score_'+source+'_'+router+'_'+worker+'_'+tag(encode(keys))+'.json')
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(encode(dict(router=router,worker=worker,source=source,events=keys,rows=out,pending=sorted(session.pending))),encoding='utf8')
    print(target.name,'scored arms',len(out),'pending packets',len(session.pending))
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--source',choices=['legacy','fresh','solo','export'],default='export')
    p.add_argument('--router',choices=names,default='q7')
    p.add_argument('--worker',choices=names,default='m4')
    p.add_argument('--run',default='pilot')
    p.add_argument('--case',choices=cases)
    p.add_argument('--max-calls',type=int,default=0)
    a=p.parse_args()
    if a.source=='export':export()
    else:
        if a.source=='legacy' and names[a.router] not in models:p.error('No legacy dispatch; use fresh')
        evaluate_run(Session(a.run,a.max_calls),a.router,a.worker,a.source,[a.case] if a.case else list(cases))
