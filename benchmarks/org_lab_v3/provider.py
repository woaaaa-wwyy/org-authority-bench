import json,urllib.request,urllib.error,os
from pathlib import Path
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a): return None
def sf(path, data=None):
    key=os.environ.get('SILICONFLOW_API_KEY')
    if not key:
        f=Path.home()/'AppData/Local/dsh/siliconflow/config.json'
        key=json.loads(f.read_text(encoding='utf-8-sig'))['apiKey']
    request=urllib.request.Request('https://api.siliconflow.cn/v1/'+path,None if data is None else json.dumps(data).encode(),{'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    with urllib.request.build_opener(NoRedirect()).open(request,timeout=75) as response:
        return json.load(response)
if __name__=='__main__':
    for x in sf('models')['data']:
        if any(tag in x['id'].lower() for tag in ('qwen2.5-7b-instruct','qwen2.5-14b-instruct','qwen2.5-32b-instruct','deepseek-v3.2','deepseek-v4','minimax-m4')):print(x['id'])
