"""Rebuild hand/back review versions and same-frame front/side contact sheets.

Run from any directory: python review_hand_back.py --map --sheets
FBX reviews reuse frames.json. No Blender or Godot is launched.
"""
import argparse, json, shutil, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import server

TOOL=Path(__file__).resolve().parent
REVIEW=TOOL/'out'/'_review-ymca'
FONT=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',16)


def run_variant(source,name,opt):
    if (server.OUT/name).exists():
        raise RuntimeError(f'Refusing to overwrite review version: {name}')
    job=server.variant(source,name,opt);server.run_job(job['id'])
    return job['name']


def map_reviews(only=None):
    off=dict(hands='off',back='off');on=dict(hands='both',back='segmented')
    results=server.read(REVIEW/'default-comparison.json') if (REVIEW/'default-comparison.json').exists() else {}
    for name in ['Ymca_Dance','Flair','Push_Up']:
        if only and name not in only:continue
        version=run_variant(name,name+'_original',off)
        q=np.load(server.OUT/version/'comparison.npz')['target']
        old=np.load(server.OUT/name/'comparison.npz')['target']
        d=np.abs(q-old)
        results[name]=dict(frames=len(q),fps=float(np.load(server.OUT/version/'comparison.npz')['fps']),
                           max_coordinate_difference_m=float(d.max()),max_point_distance_m=float(np.linalg.norm(q-old,axis=-1).max()),
                           max_frame_point_coordinate=list(map(int,np.unravel_index(np.argmax(d),d.shape))))
        baseline=TOOL/'.scratch-hand-back'/f'{name}.npz'
        if baseline.exists():results[name]['max_vs_prechange_rerun_m']=float(np.abs(q-np.load(baseline)['target']).max())
    if results:
        REVIEW.mkdir(exist_ok=True)
        (REVIEW/'default-comparison.json').write_text(json.dumps(results,indent=2),'utf-8')
    if not only or 'Ymca_Dance' in only:run_variant('Ymca_Dance','Ymca_Dance_hand_back',on)
    for name in ['wave','rub_hands','squat_down','stand_up_support_back']:
        if only and name not in only:continue
        asset=server.V10.parents[2]/'assets'/'animations'/'npz'/name
        # Register the unchanged source as an input job, using its native metadata.
        meta=server.read(asset/'meta.json');target=name+'_hand_back';folder=server.OUT/target
        folder.mkdir()
        shutil.copy2(asset/'motion.npz',folder/'motion.npz')
        jid=str(len(server.jobs)+1)
        server.jobs[jid]=dict(name=target,kind='Kimodo NPZ',file='motion.npz',fps=meta['fps'],text=meta.get('text',''),
                              options=on,source_clip=name,state='排队',started=time.time())
        server.run_job(jid)


def refresh_exports():
    """Add current named metadata/measurements to solved arrays; never re-solve."""
    from mapper import extract
    from optional_geometry import prepare
    for name in ['Ymca_Dance_original','Flair_original','Push_Up_original','Ymca_Dance_hand_back','wave_hand_back','rub_hands_hand_back','squat_down_hand_back','stand_up_support_back_hand_back']:
        folder=server.OUT/name;info=server.read(folder/'source-info.json');P=server.read(folder/'mapping-params.json');opt=info['options']
        path=folder/('frames.json' if info['kind'].startswith('Mixamo') else 'motion.npz')
        s,fps,source_info=server.load(dict(id=name,kind=info['kind'],path=path));r=extract(s,fps,P)
        if opt['hands']!='off' or opt['back']!='off':prepare(s,r,P,opt)
        z=np.load(folder/'comparison.npz');q=z['target'].copy();r['HF']=z['head_axes'].copy();z.close()
        jid='refresh-'+name;server.jobs[jid]=dict(name=name,kind=info['kind'],file=info['upload'],options=opt,source_clip=info['source_clip'],text=info.get('text',''),started=time.time()-info['seconds'])
        server.write_outputs(jid,s,fps,source_info,P,q,info,r)


def panel(data,frame,raw,angle,size=(230,340),palm_style=None):
    w,h=size;scale=h/2.8
    pts=np.asarray(data['source' if raw else 'target'][frame])
    hip=pts[0];center=np.array([hip[0],.99,hip[2]])
    yaw=np.radians(angle);pitch=.12
    right=np.array([np.cos(yaw),0,-np.sin(yaw)])
    up=np.array([-np.sin(pitch)*np.sin(yaw),np.cos(pitch),-np.sin(pitch)*np.cos(yaw)])
    depth=np.cross(right,up)
    xy=np.c_[w/2+(pts-center)@right*scale,h/2-(pts-center)@up*scale]
    im=Image.new('RGB',size,'#f4f4f2');d=ImageDraw.Draw(im)
    if raw:
        edges=[dict(a=a,b=b,radius=.0125,side='right' if data['source_names'][b].startswith('Right') else 'left' if data['source_names'][b].startswith('Left') else 'center') for a,b in data['source_bones']]
    else:
        edges=data['target_edge_styles']
    items=[(float((pts[e['a']]+pts[e['b']])@depth/2),e) for e in edges]
    if not raw:items.append((float(pts[3]@depth),dict(head=True)))
    for _,e in sorted(items,key=lambda it:it[0]):
        if e.get('head'):
            x,y=xy[3];r=data['head_radius']*scale
            d.ellipse((x-r,y-r,x+r,y+r),fill='#111111');continue
        a,b=e['a'],e['b'];r=e['radius']*scale
        if e.get('role')=='palm' and palm_style:r=palm_style[1]*scale
        color=('#c0504d' if e['side']=='right' else '#4f81bd' if e['side']=='left' else '#555555') if raw else '#3a3a3a' if e['side']=='right' else '#111111'
        d.line([tuple(xy[a]),tuple(xy[b])],fill=color,width=max(1,round(2*r)))
        for x,y in xy[[a,b]]:d.ellipse((x-r,y-r,x+r,y+r),fill=color)
    d.text((6,5),('SOURCE' if raw else 'V10')+f'  f{frame} / {angle} deg',font=FONT,fill='#333333')
    return im


def sheet(name):
    data=server.read(server.OUT/name/'preview.json');frames=np.rint(np.linspace(0,data['frames']-1,12)).astype(int)
    w,h=230,340;im=Image.new('RGB',(w*24,h*2+32),'white');d=ImageDraw.Draw(im)
    d.text((8,8),name+' | source / target pairs, 12 uniform native frames | front then side',fill='#222222',font=FONT)
    for row,angle in enumerate([0,90]):
        for k,f in enumerate(frames):
            for raw in [True,False]:
                im.paste(panel(data,int(f),raw,angle),(w*(k*2+(not raw)),32+h*row))
    REVIEW.mkdir(exist_ok=True);im.save(REVIEW/(name+'.png'))
    (REVIEW/(name+'-frames.json')).write_text(json.dumps(dict(frames=frames.tolist(),views=[0,90],source= name,options=data['options']),indent=2),'utf-8')
    print('SHEET',name,flush=True)


def palm_study():
    """Compare stroke/length styles using the same solved forearm directions."""
    import copy
    data=server.read(server.OUT/'Ymca_Dance_hand_back'/'preview.json')
    w,h=300,380;frames=[25,37,98,110]
    styles=[(.12,.0525),(.16,.03),(.16,.02)]
    im=Image.new('RGB',(w*len(frames),len(styles)*(h+30)),'white');d=ImageDraw.Draw(im)
    for row,(length,radius) in enumerate(styles):
        test=copy.deepcopy(data);q=np.asarray(test['target']);ids={n:i for i,n in enumerate(test['target_names'])}
        for sd,e,a in [('Left',4,5),('Right',9,10)]:
            wrist,tip=ids['wrist'+sd],ids['palmTip'+sd]
            v=q[:,wrist]-q[:,e];v/=np.linalg.norm(v,axis=-1)[:,None]
            palm=q[:,tip]-q[:,wrist];palm/=np.linalg.norm(palm,axis=-1)[:,None]
            budget=np.linalg.norm(q[:,wrist]-q[:,e],axis=-1)+np.linalg.norm(q[:,a]-q[:,wrist],axis=-1)
            q[:,wrist]=q[:,e]+v*(budget-length*.5)[:,None]
            q[:,a]=q[:,wrist]+palm*length*.5;q[:,tip]=q[:,wrist]+palm*length
        test['target']=q.tolist()
        for edge in test['target_edge_styles']:
            if edge['role']=='palm':edge['radius']=radius
        y=row*(h+30)
        d.text((8,y+5),f'Palm length {length*100:g} cm / diameter {radius*200:g} cm (same solved arm directions)',font=FONT,fill='#222222')
        for col,f in enumerate(frames):im.paste(panel(test,f,False,0,(w,h)),(col*w,y+30))
    im.save(REVIEW/'palm-style-study.png')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--map',action='store_true');ap.add_argument('--refresh',action='store_true');ap.add_argument('--sheets',action='store_true');ap.add_argument('--palm-study',action='store_true');ap.add_argument('--only',nargs='*');args=ap.parse_args()
    if args.map:map_reviews(args.only)
    if args.refresh:refresh_exports()
    if args.sheets:
        for name in ['Ymca_Dance_original','Ymca_Dance_hand_back','wave_hand_back','rub_hands_hand_back','squat_down_hand_back','stand_up_support_back_hand_back']:
            if args.only and name not in args.only:continue
            sheet(name)
    if args.palm_study:palm_study()


if __name__=='__main__':main()
