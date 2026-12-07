"""Optional named wrist/palm (drawn like the foot: one more joint, same line) and three-segment spine geometry for v10.

All geometry is constructed inside the relational solve. No clip names or
per-motion settings enter these rules. The legacy 14-point path is untouched.
"""
import numpy as np
import torch
from scipy.spatial.transform import Rotation
from sources import J, unit

NAMES = ['hips', 'neckRoot', 'neck', 'head', 'elbowLeft', 'handLeft',
         'kneeLeft', 'ankleLeft', 'toeLeft', 'elbowRight', 'handRight',
         'kneeRight', 'ankleRight', 'toeRight']


def options(value=None):
    value = {} if value is None else value
    if not isinstance(value, dict) or set(value) - {'hands', 'back'}:
        raise ValueError('Options must contain only hands and back')
    result = dict(hands=value.get('hands', 'off'), back=value.get('back', 'off'))
    if result['hands'] not in ('off', 'left', 'right', 'both'):
        raise ValueError('hands must be off/left/right/both')
    if result['back'] not in ('off', 'segmented'):
        raise ValueError('back must be off/segmented')
    return result


def tensor(a):
    return torch.tensor(np.asarray(a).tolist(), dtype=torch.float64)


def rotate(v, rv):
    cv = torch.cross(rv, v, dim=-1)
    return v + 2 / (1 + (rv * rv).sum(-1, keepdim=True)) * (cv + torch.cross(rv, cv, dim=-1))


def align(a, b):
    """Shortest rotation; antiparallel vectors get a stable orthogonal axis."""
    cross = np.cross(a, b); dot = np.clip(np.sum(a * b, -1), -1, 1)
    axis = unit(cross); bad = np.linalg.norm(cross, axis=-1) < 1e-8
    seed = np.eye(3)[np.argmin(np.abs(a), axis=-1)]
    axis[bad] = unit(np.cross(a[bad], seed[bad]))
    return Rotation.from_rotvec(axis * np.arccos(dot)[:, None]).as_matrix()


def validate(s, names, label):
    pts = s[:, [J[k] for k in names]]
    bad = np.argwhere(~np.isfinite(pts))
    if len(bad):
        f, j, _ = bad[0]; raise ValueError(f'{label}: nonfinite {names[j]}, frame {f}')
    delta = np.linalg.norm(np.diff(pts, axis=1), axis=-1)
    bad = np.argwhere(delta < 1e-7)
    if len(bad):
        f, j = bad[0]; raise ValueError(f'{label}: zero segment {names[j]} -> {names[j+1]}, frame {f}')


def prepare(s, r, P, opt):
    cfg = P['optional_geometry']; names = NAMES.copy(); hands = {}
    for side, sd in enumerate(['Left', 'Right']):
        if opt['hands'] not in (sd.lower(), 'both'): continue
        validate(s, [sd+'ForeArm', sd+'Hand', sd+'HandMiddle2'], 'hand')
        wrist, tip, shoulder = len(names), len(names)+1, len(names)+2
        names += ['wrist'+sd, 'palmTip'+sd, 'shoulder'+sd]
        sh = arm_chain(s, r, P, side, sd, cfg)
        source_fore = unit(s[:, J[sd+'Hand']]-s[:, J[sd+'ForeArm']])
        R = align(source_fore, r['dirs'][:, side, 1])
        source_palm=unit(s[:, J[sd+'HandMiddle2']]-s[:, J[sd+'Hand']])
        palm = np.einsum('nij,nj->ni', R, source_palm)
        hands[side] = dict(wrist=wrist, tip=tip, shoulder=shoulder, direction=tensor(palm), source_direction=tensor(source_palm),
                           shoulder_dir=tensor(sh['direction']), shoulder_len=float(sh['length']))
    g = dict(options=opt, names=names, hands=hands, cfg=cfg,
             head_probes=[tensor(p) for p in r['head_probe_weights']])
    if opt['back'] == 'segmented':
        spine_names = ['Hips', 'Spine1', 'Spine2', 'Chest', 'Neck1']
        validate(s, spine_names, 'back')
        spine = s[:, [J[k] for k in spine_names]]
        seglen = np.linalg.norm(np.diff(spine, axis=1), axis=-1)
        arc = np.c_[np.zeros(len(s)), np.cumsum(seglen, axis=1)]
        sampled = np.empty((len(s), 4, 3))
        for f in range(len(s)):
            for axis in range(3):
                sampled[f, :, axis] = np.interp(np.linspace(0, arc[f, -1], 4), arc[f], spine[f, :, axis])
        axis = unit(spine[:, -1]-spine[:, 0]); R = align(axis, r['TD'])
        rel = sampled-spine[:, :1]
        axial = axis[:, None] * np.sum(rel*axis[:, None], -1, keepdims=True)
        rel = axial + cfg['back_curvature']*(rel-axial)
        rel = np.einsum('nij,nkj->nki', R, rel)
        segments = np.diff(rel, axis=1)
        segments /= np.linalg.norm(segments, axis=-1).sum(-1)[:, None, None]
        a, b = len(names), len(names)+1; names += ['backLower', 'backUpper']
        g.update(back_ids=[0,a,b,1], segments=tensor(segments))
        # A continuous arc chart replaces the straight hips-neck contact chart.
        chart = []
        hipwidth = np.linalg.norm(s[:,J['LeftLeg']]-s[:,J['RightLeg']], axis=-1)
        width = np.linalg.norm(s[:,J['LeftArm']]-s[:,J['RightArm']], axis=-1)
        for row in r['body']:
            side, at, bt, _, _, old_weight = row
            if (at, bt) != (0,1): continue
            sd = ['Left','Right'][side]
            pt = (s[:,J[sd+'Hand']]+s[:,J[sd+'HandMiddle2']])/2
            v = np.diff(spine, axis=1)
            t = np.clip(np.sum((pt[:,None]-spine[:,:-1])*v,-1)/(seglen**2),0,1)
            delta = pt[:,None] - spine[:,:-1] - t[:,:,None]*v
            nearest = np.argmin(np.linalg.norm(delta,axis=-1),axis=-1); f = np.arange(len(s))
            along = (arc[f,nearest]+t[f,nearest]*seglen[f,nearest])/arc[:,-1]
            local = along*3; index = np.minimum(local.astype(int),2); blend = local-index
            d = delta[f,nearest]; radius = (hipwidth*.5*(1-along)+width*.28*along)*(1-.8*along**4)
            gap = np.maximum(0,np.linalg.norm(d,axis=-1)-radius)
            off = np.einsum('nij,nj->ni',R,unit(d))*(P['line_radius']*(1+P['torso_line_factor'])+gap*r['scale'])[:,None]
            chart.append((side, torch.tensor(np.array(g['back_ids'])[index].tolist(),dtype=torch.long), torch.tensor(np.array(g['back_ids'])[index+1].tolist(),dtype=torch.long), tensor(blend), tensor(off), tensor(old_weight)))
        r['body'] = [row for row in r['body'] if (row[1],row[2]) != (0,1)]
        g['body_chart'] = chart
    r['geometry'] = g
    # Additional points use observed source motion in the same temporal loss.
    refs = []
    for side in hands:
        sd = ['Left','Right'][side]; refs += [s[:,J[sd+'Hand']],s[:,J[sd+'HandMiddle2']],s[:,J[sd+'Arm']]]
    if 'back_ids' in g: refs += [sampled[:,1],sampled[:,2]]
    if refs:
        refs = np.stack(refs,1).copy(); refs[:,:,1] -= r['floor']; refs *= r['scale']
        r['motion_reference'] = np.concatenate([r['motion_reference'],refs],1)
    return g


def arm_chain(s, r, P, side, sd, cfg):
    """Hands-enabled arm: the arm starts at a shoulder point, not the neck root.
    Shoulder, upper arm and forearm take the SAME total as the legacy arm
    (upper_arm + forearm), split in the clip's own source proportions, and
    every segment follows its true source direction. No width is folded in,
    so the elbow keeps its source relation to the neck and the hand.
    Overwrites this side's direction/relation/preferred-length rows in r."""
    L = P['lengths']; scale = r['scale']; ix = [3, 8][side]
    neck, arm, elbow, wrist = (s[:, J[k]] for k in ['Neck1', sd+'Arm', sd+'ForeArm', sd+'Hand'])
    spread = arm-neck; upper = elbow-arm; lower = wrist-elbow
    sizes = np.array([np.linalg.norm(v, axis=-1).mean() for v in (spread, upper, lower)])
    reserved = cfg['palm_length']*cfg['palm_anchor_fraction']
    total = L['upper_arm']+L['forearm']-reserved
    if total <= 0: raise ValueError('Palm anchor consumes the whole arm budget')
    shoulder_len, upper_len, lower_len = sizes/sizes.sum()*total
    # The shoulder offset turns with the drawn torso line (torso_lean), as the arms do.
    torso = unit(neck-s[:, J['Hips']]); R = align(torso, r['TD'])
    direction = unit(np.einsum('nij,nj->ni', R, spread))
    u = unit(upper); v = unit(lower)
    r['dirs'][:, side] = np.stack([u, v], 1)
    r['relations'][:, side] = np.concatenate([np.sum(u*v, -1, keepdims=True), np.einsum('nji,nj->ni', r['F'], np.cross(u, v))], -1)
    r['preferred'][:, ix] = upper_len; r['preferred'][:, ix+1] = lower_len+reserved
    return dict(direction=direction, length=shoulder_len)


def validate_input(s, P, opt):
    if s.ndim!=3 or s.shape[1:]!=(26,3) or len(s)==0:
        raise ValueError(f'Expected source [frames,26,3], got {s.shape}')
    bad=np.argwhere(~np.isfinite(s))
    if len(bad):
        f,j,_=bad[0];name=next(k for k,v in J.items() if v==j)
        raise ValueError(f'nonfinite {name}, frame {f}')
    cfg=P['optional_geometry']
    for key in ['palm_length','palm_anchor_fraction','back_curvature','wrist_adapt']:
        if not np.isfinite(cfg[key]) or cfg[key]<=0:raise ValueError(f'Invalid optional_geometry.{key}')
    if not 0<cfg['palm_anchor_fraction']<1:raise ValueError('palm_anchor_fraction must be between 0 and 1')
    if cfg['palm_length']*cfg['palm_anchor_fraction']>=P['lengths']['forearm']*(1-P['max_length_adjustment']):
        raise ValueError('Palm anchor consumes the entire forearm length budget')
    for sd in ['Left','Right']:
        if opt['hands'] in (sd.lower(),'both'):validate(s,[sd+'ForeArm',sd+'Hand',sd+'HandMiddle2'],'hand')
    if opt['back']=='segmented':validate(s,['Hips','Spine1','Spine2','Chest','Neck1'],'back')


def rotation_between(a,b):
    v=torch.cross(a,b,dim=-1);c=(a*b).sum(-1);z=torch.zeros_like(c)
    K=torch.stack([z,-v[:,2],v[:,1],v[:,2],z,-v[:,0],-v[:,1],v[:,0],z],-1).reshape(-1,3,3)
    eye=torch.eye(3,dtype=a.dtype)[None]
    R=eye+K+K@K/(1+c).clamp_min(1e-6)[:,None,None]
    seed=torch.nn.functional.one_hot(torch.argmin(torch.abs(a),dim=-1),3).to(a.dtype)
    axis=torch.cross(a,seed,dim=-1);axis=axis/torch.sqrt((axis*axis).sum(-1,keepdim=True)+1e-12)
    opposite=2*axis[:,:,None]*axis[:,None,:]-eye
    return torch.where((c<-.999999)[:,None,None],opposite,R)


def torso(points, H, size, g):
    if 'back_ids' not in g: return
    p = H
    for i, idx in enumerate(g['back_ids'][1:]):
        p = p + g['segments'][:,i]*size[:,None]; points[idx] = p


def hand(points, side, lower, rotation, elbow_rotation, size, g, wrist_rotation=None):
    a = g['hands'][side]; elbow, anchor = [(4,5),(9,10)][side]
    palm = rotate(rotate(a['direction'],rotation),elbow_rotation)
    if wrist_rotation is not None: palm = rotate(palm, wrist_rotation)
    cfg = g['cfg']; palm_length = cfg['palm_length']; fraction = cfg['palm_anchor_fraction']
    points[a['wrist']] = points[elbow]+lower*(size-palm_length*fraction)[:,None]
    points[anchor] = points[a['wrist']]+palm*palm_length*fraction
    points[a['tip']] = points[a['wrist']]+palm*palm_length


def edges(g, legacy, P):
    result = []
    for a,b in legacy:
        if (a,b)==(2,3): continue  # The filled head already covers this internal radius.
        if (a,b)==(0,1) and 'back_ids' in g:
            pairs=list(zip(g['back_ids'][:-1],g['back_ids'][1:])); role='torso'; side='center'
        else:
            side='left' if b in (4,5,6,7,8) else 'right' if b in (9,10,11,12,13) else 'center'
            role='torso' if (a,b) in [(0,1),(1,2)] else 'limb'; pairs=[(a,b)]
            for sd,elbow,anchor in [(0,4,5),(1,9,10)]:
                if (a,b)==(elbow,anchor) and sd in g['hands']:
                    h=g['hands'][sd]; pairs=[(elbow,h['wrist']),(h['wrist'],h['tip'])]
                if (a,b)==(1,elbow) and sd in g['hands']:
                    h=g['hands'][sd]; pairs=[(1,h['shoulder']),(h['shoulder'],elbow)]
        for start,end in pairs:
            palm = any(start==h['wrist'] for h in g['hands'].values())
            result.append(dict(a=start,b=end,role='palm' if palm else role,side=side,
                               radius=P['line_radius']*(P['torso_line_factor'] if role=='torso' else 1)))
    return result


def lengths(q, legacy_lens, g):
    cols=list(legacy_lens.unbind(1))
    def norm(x): return torch.sqrt((x*x).sum(-1)+1e-12)
    if 'back_ids' in g:
        cols[0]=sum(norm(q[:,b]-q[:,a]) for a,b in zip(g['back_ids'][:-1],g['back_ids'][1:]))
    for side,h in g['hands'].items():
        elbow,anchor,ix=[(4,5,4),(9,10,9)][side]
        cols[ix]=norm(q[:,h['wrist']]-q[:,elbow])+norm(q[:,anchor]-q[:,h['wrist']])
        cols[ix-1]=norm(q[:,elbow]-q[:,h['shoulder']])
    return torch.stack(cols,1)


def head_point(q, side, t, r):
    g=r['geometry']; elbow,anchor=[(4,5),(9,10)][side]
    if side not in g['hands']: return q[:,elbow]*(1-t)+q[:,anchor]*t
    h=g['hands'][side]; weights=g['head_probes'][side]
    return (q[:,[elbow,h['wrist'],h['tip']]]*weights[:,:,None]).sum(1)


def extra_loss(q, r, P):
    g=r['geometry']; total=0; leg=P['lengths']['thigh']+P['lengths']['shin']; arm=P['lengths']['upper_arm']+P['lengths']['forearm']
    for side,a,b,t,off,weight in g.get('body_chart',[]):
        f=torch.arange(len(q)); goal=q[f,a]*(1-t[:,None])+q[f,b]*t[:,None]+off
        total += P['weights']['body_contact']*(((q[:,[5,10][side]]-goal)/arm)**2*weight[:,None]).sum()
    ids=[]; radii=[]
    for h in g['hands'].values():
        ids += [h['wrist'],h['tip'],h['shoulder']]; radii += [P['line_radius']]*3
    if 'back_ids' in g:
        ids += g['back_ids'][1:-1]; radii += [P['line_radius']*P['torso_line_factor']]*2
    if ids:
        total += P['weights']['nonpenetration']*((torch.relu(tensor(radii)-q[:,ids,1])/leg)**2).sum()
    return total


def collision_edges(g, P):
    rows=[]
    for side,elbow,anchor in [(0,4,5),(1,9,10)]:
        if side in g['hands']:
            h=g['hands'][side]
            rows += [(1,h['shoulder'],P['line_radius']),(h['shoulder'],elbow,P['line_radius']),(elbow,h['wrist'],P['line_radius']),(h['wrist'],h['tip'],P['line_radius'])]
        else: rows += [(1,elbow,P['line_radius']),(elbow,anchor,P['line_radius'])]
    return rows
