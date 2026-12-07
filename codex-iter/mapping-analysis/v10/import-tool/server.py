"""Local import tool: upload Kimodo .npz / Mixamo .fbx / BONES-SEED .bvh,
map with optional v10 wrist/palm and spine geometry, preview in the browser.

Source reading reuses v10/sources.py `load`; mapping is v10/mapper.py `map_motion`.
Nothing here re-implements mapping. Outputs go to import-tool/out/<name>/.
"""
import os, sys, json, re, threading, queue, subprocess, traceback, time, webbrowser, shutil
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
sys.dont_write_bytecode = True
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote

TOOL = Path(__file__).resolve().parent
V10 = TOOL.parent
sys.path.insert(0, str(V10))
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

import numpy as np
from sources import read, load, J, NAMES, basis
from mapper import map_motion, EDGES
from optional_geometry import options as mapping_options, edges as geometry_edges, NAMES as TARGET_NAMES
from measure import measurements

CONFIG = read(TOOL / 'config.json')
OUT = TOOL / 'out'
OUT.mkdir(exist_ok=True)

# Drawn source bones (preview only; mapping never reads this).
SOURCE_BONES = [('Hips', 'Spine1'), ('Spine1', 'Spine2'), ('Spine2', 'Chest'), ('Chest', 'Neck1'),
                ('Neck1', 'Head'), ('Head', 'HeadEnd')]
for sd in ['Left', 'Right']:
    SOURCE_BONES += [('Neck1', sd + 'Arm'), (sd + 'Arm', sd + 'ForeArm'), (sd + 'ForeArm', sd + 'Hand'),
                     (sd + 'Hand', sd + 'HandMiddle2'), ('Hips', sd + 'Leg'), (sd + 'Leg', sd + 'Shin'),
                     (sd + 'Shin', sd + 'Foot'), (sd + 'Foot', sd + 'ToeEnd')]

# Mixamo bones that sources.adapted() reads.
MIXAMO_NEEDED = ['Hips', 'Neck', 'Head', 'HeadTop_End', 'Spine', 'Spine1', 'Spine2']
for sd in ['Left', 'Right']:
    MIXAMO_NEEDED += [sd + k for k in ['Arm', 'ForeArm', 'Hand', 'HandMiddle2', 'UpLeg', 'Leg', 'Foot', 'Toe_End']]

KINDS = {'.npz': 'Kimodo NPZ', '.fbx': 'Mixamo FBX frames', '.bvh': 'BONES-SEED BVH'}

jobs = {}          # id -> dict(name, kind, state, error, started, finished)
jobs_lock = threading.Lock()
work = queue.Queue()


def set_job(jid, **kw):
    with jobs_lock:
        jobs[jid].update(kw)


def unique_name(stem):
    base = re.sub(r'[^\w\-]', '_', stem).strip('_') or 'clip'
    name, i = base, 2
    with jobs_lock:
        taken = {j['name'] for j in jobs.values()}
    while (OUT / name).exists() or name in taken:
        name = f'{base}_{i}'; i += 1
    return name


def sample_fbx(fbx, dst, log):
    blender = Path(CONFIG['blender'])
    if not blender.exists():
        raise RuntimeError(f'找不到 Blender：{blender}（改 import-tool/config.json 里的 blender）')
    cmd = [str(blender), '--background', '--factory-startup', '--python-exit-code', '1',
           '--python', str(TOOL / 'blender_sample.py'), '--', str(fbx), str(dst)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    log.write_text((p.stdout or '') + '\n----stderr----\n' + (p.stderr or ''), 'utf-8')
    if p.returncode != 0 or not dst.exists():
        tail = '\n'.join(((p.stdout or '') + (p.stderr or '')).strip().splitlines()[-15:])
        raise RuntimeError(f'Blender 读 FBX 失败（全文在 {log.name}）：\n{tail}')
    names = read(dst)['names']
    missing = [k for k in MIXAMO_NEEDED if k not in names]
    if missing:
        raise RuntimeError('FBX 里缺这些骨头（要 Mixamo 标准骨架）：' + ', '.join(missing))


def run_job(jid):
    j = jobs[jid]; folder = OUT / j['name']; src = folder / j['file']
    set_job(jid, state='读取源文件')
    if j['kind'] == 'Kimodo NPZ':
        with np.load(src) as z:
            if 'posed_joints' not in z or z['posed_joints'].ndim != 3 or z['posed_joints'].shape[1:] != (77, 3):
                raise RuntimeError('npz 里没有 posed_joints [帧,77,3]，不是 Kimodo SOMA 输出')
        (folder / 'meta.json').write_text(json.dumps(dict(fps=j['fps'], text=j['text']), ensure_ascii=False), 'utf-8')
        path = src
    elif j['kind'] == 'Mixamo FBX frames':
        path = folder / 'frames.json'
        if not path.exists():
            set_job(jid, state='Blender 读 FBX')
            sample_fbx(src, path, folder / 'blender.log')
    else:
        path = src
    s, fps, info = load(dict(id=j['name'], kind=j['kind'], path=path))
    set_job(jid, state=f'映射中（{len(s)} 帧，{fps:g} fps）', mapping_started=time.time())
    P = read(V10 / 'params.json')
    opt = mapping_options(j.get('options'))
    (folder / 'import-options.json').write_text(json.dumps(opt, indent=2), 'utf-8')
    (folder / 'mapping-params.json').write_text(json.dumps(P, indent=2), 'utf-8')
    try:
        q, diag, r = map_motion(s, fps, P, options=opt)
    except Exception as e:
        raise RuntimeError(f'{path}: {e}') from e
    write_outputs(jid,s,fps,info,P,q,diag,r)


def write_outputs(jid,s,fps,info,P,q,diag,r):
    """Write the same protocol for fresh solves and existing-data export refreshes."""
    j=jobs[jid];folder=OUT/j['name'];opt=mapping_options(j.get('options'))
    g = r.get('geometry', dict(names=TARGET_NAMES, hands={}, cfg=P['optional_geometry']))
    styles = geometry_edges(g, EDGES, P)
    display = s.copy(); display[:, :, 1] -= diag['source_floor']
    np.savez_compressed(folder / 'comparison.npz', source=display, target=q, base=r['base'], fps=fps, head_axes=r['HF'],
                        target_names=g['names'],target_edges=[[e['a'],e['b']] for e in styles],options=json.dumps(opt),format_version=2)
    relations=measurements(display,q,fps,P,r['HF'],r.get('geometry'))
    (folder / 'relations.json').write_text(json.dumps(relations, separators=(',',':')), 'utf-8')
    info.update(diag); info['seconds'] = round(time.time() - j['started'], 2); info['upload'] = j['file']
    info.update(options=opt, source_clip=j.get('source_clip', j['name']), format_version=2)
    (folder / 'source-info.json').write_text(json.dumps(info, ensure_ascii=False, indent=2), 'utf-8')
    facing = basis(display)[0][:, 2]
    preview = dict(name=j['name'], kind=j['kind'], fps=fps, frames=len(q), text=j['text'],
                   facing=[float(facing[0]), float(facing[2])],
                   source=np.round(display, 4).tolist(), source_names=NAMES,
                   source_bones=[[J[a], J[b]] for a, b in SOURCE_BONES],
                   target=np.round(q, 5).tolist(), target_edges=[[e['a'],e['b']] for e in styles],
                   target_names=g['names'], target_edge_styles=styles,
                   options=opt, source_clip=info['source_clip'], format_version=2,
                   head_radius=P['lengths']['head_radius'], line_radius=P['line_radius'],
                   torso_line_factor=P['torso_line_factor'],
                   solver=dict(success=diag['solver_success'], iterations=diag['iterations_taken'],
                               limit=diag['configured_iterations'], message=diag['solver_message']))
    (folder / 'preview.json').write_text(json.dumps(preview, ensure_ascii=False, separators=(',', ':')), 'utf-8')
    # A self-contained player works when double-clicked without the server.
    page=(TOOL / 'index.html').read_text('utf-8')
    embedded=json.dumps(preview, ensure_ascii=False, separators=(',', ':')).replace('<','\\u003c')
    page=page.replace("'use strict';", "'use strict';\nwindow.EMBEDDED_CLIP="+embedded+';')
    (folder / 'index.html').write_text(page, 'utf-8')
    print('MAPPED', j['name'], len(q), 'frames', info['seconds'], 's', flush=True)


def variant(source, name=None, options=None):
    """Enqueue a separate version, reusing sampled FBX instead of Blender."""
    src=OUT / source
    if src.parent != OUT or not (src/'source-info.json').exists():
        raise ValueError('没有这条源动作')
    opt=mapping_options(options); info=read(src/'source-info.json')
    target=unique_name(name or source+'_'+opt['hands']+'_'+opt['back'])
    dst=OUT/target;dst.mkdir()
    kind=info['kind']
    filename=info.get('upload') or ('motion.npz' if kind=='Kimodo NPZ' else 'source.bvh')
    if Path(filename).name != filename: raise ValueError('Invalid source filename')
    for filename_to_copy in [filename,'frames.json','meta.json']:
        p=src/filename_to_copy
        if p.exists():shutil.copy2(p,dst/filename_to_copy)
    jid=str(len(jobs)+1)
    with jobs_lock:
        jobs[jid]=dict(name=target,kind=kind,file=filename,fps=info['fps'],text=info.get('text',''),
                       options=opt,source_clip=info.get('source_clip',source),state='排队',started=time.time())
    work.put(jid)
    return dict(id=jid,name=target)


def worker():
    while True:
        jid = work.get()
        try:
            run_job(jid); set_job(jid, state='完成', finished=time.time())
        except Exception as e:
            traceback.print_exc()
            msg = str(e) if isinstance(e, RuntimeError) else traceback.format_exc(limit=4)
            set_job(jid, state='失败', error=msg, finished=time.time())
            (OUT / jobs[jid]['name'] / 'error.txt').write_text(traceback.format_exc(), 'utf-8')


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        elif isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code); self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body))); self.send_header('Cache-Control', 'no-store')
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == '/':
            return self.send(200, (TOOL / 'index.html').read_bytes(), 'text/html; charset=utf-8')
        if u.path == '/jobs':
            now = time.time()
            with jobs_lock:
                rows = [dict(id=k, name=v['name'], kind=v['kind'], state=v['state'], error=v.get('error'),
                             elapsed=round((v.get('finished') or now) - v['started'])) for k, v in jobs.items()]
            return self.send(200, rows)
        if u.path == '/clips':
            rows = []
            for f in sorted(OUT.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if (f / 'preview.json').exists():
                    info = read(f / 'source-info.json')
                    rows.append(dict(name=f.name, kind=info['kind'], frames=info['frames'], fps=info['fps'],
                                     options=info.get('options', mapping_options()),source_clip=info.get('source_clip',f.name)))
            return self.send(200, rows)
        if u.path.startswith('/preview/'):
            p = OUT / unquote(u.path[len('/preview/'):]) / 'preview.json'
            if p.parent.parent != OUT or not p.exists():
                return self.send(404, dict(error='没有这条'))
            return self.send(200, p.read_bytes())
        self.send(404, dict(error='not found'))

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == '/variant':
            try:
                data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                return self.send(200,variant(data['source'],data.get('name'),data.get('options')))
            except (ValueError,KeyError) as e:
                return self.send(400,dict(error=str(e)))
        if u.path != '/upload':
            return self.send(404, dict(error='not found'))
        qs = parse_qs(u.query)
        try:
            opt=mapping_options(dict(hands=qs.get('hands',['off'])[0],back=qs.get('back',['off'])[0]))
        except ValueError as e:
            return self.send(400,dict(error=str(e)))
        filename = Path(qs.get('filename', [''])[0]).name
        ext = Path(filename).suffix.lower()
        if ext not in KINDS:
            return self.send(400, dict(error=f'只认 .npz（Kimodo）/ .fbx（Mixamo）/ .bvh（BONES-SEED）：{filename}'))
        try:
            fps = float(qs.get('fps', ['30'])[0])
        except ValueError:
            return self.send(400, dict(error='帧率不是数字'))
        data = self.rfile.read(int(self.headers['Content-Length']))
        name = unique_name(Path(filename).stem)
        folder = OUT / name; folder.mkdir()
        stored = 'motion.npz' if ext == '.npz' else 'source' + ext
        (folder / stored).write_bytes(data)
        jid = str(len(jobs) + 1)
        with jobs_lock:
            jobs[jid] = dict(name=name, kind=KINDS[ext], file=stored, fps=fps, text=qs.get('text', [''])[0],
                             options=opt,state='排队', started=time.time())
        work.put(jid)
        self.send(200, dict(id=jid, name=name))


if __name__ == '__main__':
    threading.Thread(target=worker, daemon=True).start()
    port = int(CONFIG['port'])
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    url = f'http://127.0.0.1:{port}/'
    print('动作导入工具已启动：', url, '（关掉这个窗口就停）', flush=True)
    if '--no-browser' not in sys.argv:webbrowser.open(url)
    server.serve_forever()
