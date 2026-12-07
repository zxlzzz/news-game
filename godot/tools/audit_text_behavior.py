"""Check behavior inventory coverage and declared motion bindings."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / 'godot/npc/text_behavior/table.json'
DOCS = ROOT / 'docs/behavior-system'

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def names(text):
    return {m[1] for m in re.finditer(r'^\| `([^`]+)`', text, re.M)}

def main():
    t = read(TABLE)
    setups = read(ROOT / 'godot/npc/clip-setup.json')['clips']
    behavior_text = (DOCS / 'behaviors.md').read_text(encoding='utf-8').split('## 4.')[0]
    inventory = names(behavior_text)
    aliases = {'walk':'stroll'}
    internal = {'queue', 'serve_customer', 'pass_door'}
    missing = inventory - set(t['rows']) - set(aliases) - internal
    assert not missing, ('inventory behaviors missing from table', sorted(missing))
    assert all(target in t['rows'] for target in aliases.values()), ('missing behavior alias target', aliases)
    for name, a in t['actions'].items():
        assert '?' not in a['label'], ('invalid label', name)
        bindings = {'declared':a.get('clip'), **t.get('bindings',{}).get(name,{})}
        clips = list(dict.fromkeys(v for v in bindings.values() if v is not None))
        for clip in clips:
            path = ROOT / f'assets/animations/npz/{clip}/meta.json'
            motion = ROOT / f'godot/npc/motion/{clip}.json'
            assert path.exists() and motion.exists(), (name,clip,'missing source/export')
            meta = read(path)
            assert meta.get('text'), (clip,'missing source text')
            setup = setups.get(clip,{})
            for kind in ['item','partner']:
                if kind in setup:
                    if kind == 'item':
                        assert (ROOT / f"godot/types/{setup[kind]['type']}.tscn").exists()
                    else:
                        assert (ROOT / f"godot/npc/motion/{setup[kind]['clip']}.json").exists()
            if a['posture'] in ['seated','supported_seated']:
                assert re.search(r'seat|sits|sitting|slouch',meta['text'],re.I), (name,'seated source mismatch')
            if a['posture'] == 'lying':
                assert re.search(r'lying|supine',meta['text'],re.I)
            if setup.get('item') and not a.get('tool'):
                result=a.get('material',{}).get('result',{})
                assert name in ['stand_up','sit_down'] or (a.get('empty') and result.get('hand')==setup['item']['hand'] and result.get('kind') in t['item_kinds']), (name,'prop not declared at input or assigned result')
            if a.get('material'):
                m=a['material'];assert m['event_status']=='assigned' and m['fps']==30 and 0<=m['effect_frame']<m['frames']
                assert hashlib.sha256((ROOT/f'assets/animations/npz/{clip}/motion.npz').read_bytes()).hexdigest()==m['source_sha256']
                assert m['result']['hand']=='right' and a['posture']=='standing' and a.get('empty')
            if a.get('post') and setup.get('post'):
                assert a['post'] == setup['post'], (name,'post mismatch')
        if name in t.get('bindings',{}):
            assert t['bindings'][name]['held'] is None, (name,'unreviewed held source')
        if a.get('clip') and not a.get('empty') and not a.get('tool'):
            raise AssertionError((name,'unrestricted hand with unconditional source'))
    counts = {'inventory':len(inventory),'rows':len(t['rows']),'enabled':sum(r.get('enabled',True) for r in t['rows'].values()),'actions':len(t['actions'])}
    for pose,clip in t['external_facts']['fall'].items():
        if clip is not None:
            meta=ROOT / f'assets/animations/npz/{clip}/meta.json'
            assert meta.exists() and (ROOT / f'godot/npc/motion/{clip}.json').exists()
            source=read(meta)['text']
            assert pose != 'lying' or 'back' in source.lower()
    print('TEXT_BEHAVIOR_AUDIT_OK '+json.dumps(counts,sort_keys=True))

if __name__ == '__main__': main()
