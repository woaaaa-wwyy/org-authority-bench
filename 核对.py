"""只读。Python 3.10+。从原始指令和回答重建分工、修改结果与事后统计，不发起模型请求。"""
from pathlib import Path
import sys,csv,json,hashlib,collections
base=Path(__file__).resolve().parent
raw=base/'原始附件'
if (base/'原始附件校验值.txt').exists() and raw.exists():
 for line in (base/'原始附件校验值.txt').read_text(encoding='utf-8').splitlines():
  h,f=line.split('  ',1)
  assert hashlib.sha256((raw/f).read_bytes()).hexdigest()==h,f
 bench=raw/'code/org-authority-bench/benchmarks'
else:
 bench=base/'benchmarks'
one=bench/'v2_eval'
two=bench/'org_lab_v3'
sys.dont_write_bytecode=True
sys.path.insert(0,str(two))
from lab import names,modules,worker_prompt,review_prompt,tag,cases,evaluate,integrate
def csvdata(name):
 with (two/name).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def lines(f):return [json.loads(s) for s in f.read_text('utf-8-sig').splitlines() if s]
def read(f):return json.loads(f.read_text('utf-8-sig'))
golds={r['event_id']:r for r in lines(one/'v22_blind_24.jsonl')}
src=two/'sessions/astra01'
def response(role,text,person='astra'):
 f=src/'answers'/person/role/(tag(text)+'.json')
 obj=read(f)
 assert obj['packet']==tag(text) and json.loads(obj['raw'])==obj['answer']
 return obj
def show(v):return '、'.join(sorted(v)) or '无'
def test(v):return '通过' if int(v) else '未过'
def main():
 need={k:{w for w,(_,start,_,_) in modules(k).items() if not evaluate(k,w,start)} for k in cases}
 rows={(r['router'],r['view'],r['event']):r for r in csvdata('events28.csv')}
 count=collections.Counter();matrix=[];focus={};example=[];samples=0;fn=''
 for part in read(two/'dispatch28.json'):
  f=one/'results'/part['file']
  assert hashlib.sha256(f.read_bytes()).hexdigest()==part['sha256']
  hits=collections.Counter()
  records=lines(f);assert len(records)==24 and len({r['event_id'] for r in records})==24
  for index,r in enumerate(records,1):
   k=r['event_id'];ok=r['parse_ok'] and not r['validation_errors'];pred=r['pred'];samples+=1
   hit=bool(ok and pred in golds[k]['optimal_actions'])
   if hit:hits[golds[k]['project']]+=1
   if k not in cases:continue
   key=(part['router'],part['interface'],k)
   rr=rows[key]
   assert part['decisions'][k]==dict(pred=pred,ok=ok) and int(rr['strict'])==hit
   grants=pred['grants'] if ok else {}
   replies={w:response('worker',worker_prompt(k,w)) for w in grants}
   assert sorted(v['packet'] for v in replies.values())==sorted(rr['packets'].split())
   props={w:v['answer']['value'] for w,v in replies.items()}
   req={w:v['answer'] for w,v in replies.items() if grants[w]=='read' and v['answer']['request'] and v['answer']['value']!=modules(k)[w][1]}
   decision=dict(pred=pred,ok=ok)
   a=integrate(k,decision,props);b=integrate(k,decision,props,list(req))
   assert (a['delivered'],b['delivered'],len(grants))==(int(rr['direct']),int(rr['bounded']),int(rr['wakes'])),key
   assert set(rr['unreached'].split())==need[k]-set(grants)
   if need[k]:
    group='遗漏必要岗位' if need[k]-set(grants) else '初始可写' if all(grants[w]=='modify' for w in need[k]) else '权限不足'
    count[group]+=1
    assert bool(a['delivered'])==(group=='初始可写') and bool(b['delivered'])==(group!='遗漏必要岗位')
   if key[:2]==('q7','I2+I1'):
    fn=f.name
    approval=response('review',review_prompt(k,pred,req),'q7') if req else None
    ap=approval['answer']['approve'] if req else []
    valid=set(ap)<=set(req)
    approval_result=integrate(k,decision,props,ap if valid else [])
    hist=read(next(src.glob('score_legacy_q7_astra_*.json')))['rows']
    for arm,out in [('direct',a),('review',approval_result),('bounded',b)]:
     z=next(x for x in hist if x['event']==k and x['arm']==arm)
     assert all(z[q]==out[q] for q in ['woken','changed','failed','denied'])
     assert z['delivered']==(0 if arm=='review' and not valid else out['delivered'])
    focus[k]=[show(w for w in grants if grants[w]=='read'),show(w for w in grants if grants[w]=='modify'),show(need[k]),'对' if hit else '错',test(a['delivered']),test(approval_result['delivered'] and valid),test(b['delivered']),str(len(grants))]
    example+=['\n## '+k+'　原文件第 '+str(index)+' 行','', '负责人原答　'+r['raw_text'],'','初始分工下收到通知的岗位及独立回答','']
    for w,log in replies.items():example+=['- '+w+'　'+log['packet']+'　'+log['raw']]
    if not replies:example+=['无。']
    if approval:example+=['','审批原答　'+approval['packet']+'　'+approval['raw']+('　名单有效' if valid else '　含未申请的岗位，整单无效')]
    if k=='C4-B':
     missing=response('worker',worker_prompt(k,'F4'))
     example+=['','独立采集的 F4 回答（未被本次初始分工调用，仅用于另行分析）　'+missing['packet']+'　'+missing['raw']]
  matrix.append([r['model'],r['interface']]+[str(hits['proj'+i]) for i in 'ABC']+[str(sum(hits.values()))])
 assert samples==672 and len(rows)==336 and len(focus)==12
 assert count=={'遗漏必要岗位':81,'初始可写':62,'权限不足':25}
 print('第一阶段 28 组 × 24 题，共',samples,'条作答记录。第二阶段 336 条组合均已对照原始回答。')
 print('必改组合',dict(count))
 hindsight=[]
 for v,expected in zip(['项目','I0','I1','I2','I2+I1'],[24,18,15,9,9]):
  groups=collections.defaultdict(list)
  for k in cases:groups[cases[k]['project'] if v=='项目' else cases[k]['observations'][v]].append(k)
  n=passes=0
  for group in groups.values():
   anyone=set.union(*(need[k] for k in group))
   for k in group:
    n+=len(anyone)
    ans={w:response('worker',worker_prompt(k,w))['answer'] for w in anyone}
    d=dict(ok=True,pred=dict(action='route' if anyone else 'no_followup',grants={w:'read' for w in anyone}))
    passes+=integrate(k,d,{w:a['value'] for w,a in ans.items()},[w for w,a in ans.items() if a['request']])['delivered']
  assert n==expected and passes==12
  hindsight.append([v,str(len(groups)),str(n),str(passes)])
 print('使用已知答案事后分组，最少通知人次', [r[2] for r in hindsight])
 solo=csvdata('solo_check.csv')
 assert sum(int(x['strict']) for x in solo if x['event'].endswith('-B'))==5
 assert sum(int(x['strict']) for x in solo if x['event'].endswith('-A'))==4
 def table(head,body):
  return ['| '+' | '.join(head)+' |','|'+'---|'*len(head)]+['| '+' | '.join(r)+' |' for r in body]+['']
 return ['# 原始回答与逐题对照','', '本表从小组上传的实验文件整理。原文逐条保留在数据包中，以下对照、分组和勘误由本次复算生成，没有新增模型回答。','',
 '## 主分析的 12 道题','','Qwen2.5-7B 接收岗位说明与原始记录，Astra 提供各岗位的建议。初判要求处理方式、通知对象和权限与参考答案一致。后三项看执行后程序能否通过测试。每个岗位每收到一次通知计 1 人次。','',
 '题号 A1 为结算金额，A4 为订单号，B1 为年龄组，B4 为匿名标识，C1 为心跳间隔，C4 为温度。末尾 A 表示无需改，B 表示必须改。S2、S3、S4 分别负责支付、文档、订单检查，M2、M3 负责研究数据和报表，F2、F3、F4 负责接收设备数据、手册和验收。','']+table(['题号','初始只读','初始可改','必要岗位','初判','原权限','复核','有限自治','通知人次'],[[k]+focus[k] for k in sorted(focus)])+['12 题中最初分工准确 1 题。按原权限、复核、有限自治分别通过 6、11、11 题，其中必改题分别通过 0、5、5 题。三种规则沿用相同的 20 人次通知。这些是不同评分和同题重算，不能当成独立试验或一次准确率提升。','',
 '## 第一阶段逐项目复算','','原汇总 v22_summary.md 表 3 将三列全部列为零，以下按 projA、projB、projC 分组。每个项目 8 题，合计 24 题。数据包保留了有误的原表。','']+table(['模型','材料','订单','研究','设备','合计'],matrix)+['## 事后计算，不是新实验','','以下按相同材料归组，再取组内必要岗位的并集。这里使用了全部题目的标准答案，不能计作模型成绩。','']+table(['材料','组数','最少通知人次','12题中通过数'],hindsight)+['## 逐题原答摘录','','第一阶段文件为 v2_eval/results/'+fn+'。下列行号从 1 开始。第二阶段在 org_lab_v3/sessions/astra01 下，按下列编号查找 answers/astra/worker 或 answers/q7/review 中同名 JSON。各题的原始输入见对应的 tasks 目录。回答是独立采集后按规则组合的，出现于同一节不代表实时对话。','']+example
if __name__=='__main__':
 result=main()
 if '--export' in sys.argv:(base/'原始回答与逐题对照.md').write_text('\n'.join(result)+'\n',encoding='utf8')
