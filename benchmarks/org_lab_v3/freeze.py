"""Extract only existing dispatches, never worker completions, from v2.2."""
import json,hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8-sig').splitlines() if s.strip()]
def freeze(p):
    cases={e['event_id']:e for e in lines(p/'v22_blind_24.jsonl') if e['event_id'][1] in '14'}
    assert len(cases)==12
    records={}
    for f in sorted((p/'results').glob('v22_blind_24_*_I2_I1.jsonl')):
        rows=lines(f)
        assert len(rows)==24 and len({r['event_id'] for r in rows})==24
        records[rows[0]['model']]=dict(protocol='manual' if 'manual_' in f.name else 'api',
           file=f.name,sha256=hashlib.sha256(f.read_bytes()).hexdigest(),
           decisions={r['event_id']:dict(pred=r['pred'],ok=bool(r['parse_ok'] and not r.get('validation_errors')),errors=r.get('validation_errors')) for r in rows if r['event_id'] in cases})
    assert len(records)==8 and all(len(m['decisions'])==12 for m in records.values())
    (ROOT/'frozen.json').write_text(json.dumps(dict(cases=cases,models=records),ensure_ascii=False,indent=1),encoding='utf8')
if __name__=='__main__':freeze(Path(sys.argv[1]))
