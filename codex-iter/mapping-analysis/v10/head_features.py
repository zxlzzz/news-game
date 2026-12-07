"""Observed hand-carried feature -> anatomical head correspondence.

Optional observations describe the SAME source geometry and constant grasp.
This is part of the simultaneous mapping solve, before body/prop export. It
does not resize/regrasp an item, add a furniture target or identify an action.
Without observations no wrist variables or feature objective are added.
"""
import numpy as np
import torch

def tensor(x):return torch.tensor(np.asarray(x).tolist(),dtype=torch.float64)
def sq(x):return (x*x).sum()

def prepare(r,observations,n):
    r['head_features']=[]
    if not observations:return
    # Visible palms already supply the observed wrist attitude. Only legacy
    # sides retain the independent held-feature wrist correction.
    r['feature_wrists']=torch.zeros((n,2,3),dtype=torch.float64,requires_grad=True)
    for spec in observations:
        side=0 if spec['hand']==5 else 1
        if spec['hand'] not in [5,10] or spec['elbow'] != [4,9][side]:raise ValueError('Invalid observed hand')
        r['head']=[h for h in r['head'] if h[0]!=side]
        row={k:tensor(spec[k]) for k in ['source_forearm','source_hand_rotation','model_in_hand','feature_local','goal_local','weight','centre_offset']}
        row.update(hand=spec['hand'],elbow=spec['elbow'],side=side,radius=spec['radius'],height=spec['height'])
        # Optional functional attitude is supplied from gravity/opening geometry,
        # independently of an empty native wrist. The original R2 route remains
        # unchanged when absent. It participates BEFORE the body is frozen.
        if 'functional_rotation' in spec:
            R=np.asarray(spec['functional_rotation'],float)
            if R.shape!=(n,3,3) or not np.allclose(R.transpose(0,2,1)@R,np.eye(3),atol=1e-6) or not np.allclose(np.linalg.det(R),1,atol=1e-6):
                raise ValueError('Invalid functional opening rotation')
            row['functional_rotation']=tensor(R)
        r['head_features'].append(row)

def states(q,r):
    result=[]
    for a in r['head_features']:
        hand=r.get('geometry',{}).get('hands',{}).get(a['side'])
        end=hand['wrist'] if hand else a['hand']
        fore=q[:,end]-q[:,a['elbow']];fore=fore/torch.sqrt((fore*fore).sum(-1,keepdim=True)+1e-12)
        source=a['source_forearm'];v=torch.cross(source,fore,dim=-1);c=(source*fore).sum(-1);z=torch.zeros_like(c)
        K=torch.stack([z,-v[:,2],v[:,1],v[:,2],z,-v[:,0],-v[:,1],v[:,0],z],-1).reshape(-1,3,3)
        rotation=torch.eye(3,dtype=q.dtype)[None]+K+K@K/(1+c).clamp_min(1e-6)[:,None,None]
        if hand:
            from optional_geometry import rotation_between
            palm=q[:,hand['tip']]-q[:,hand['wrist']]
            palm=palm/torch.sqrt((palm*palm).sum(-1,keepdim=True)+1e-12)
            predicted=torch.einsum('nij,nj->ni',rotation,hand['source_direction'])
            rotation=rotation_between(predicted,palm)@rotation
        ev=r['feature_wrists'][:,a['side']]
        if hand:ev=ev*0
        K=torch.stack([z,-ev[:,2],ev[:,1],ev[:,2],z,-ev[:,0],-ev[:,1],ev[:,0],z],-1).reshape(-1,3,3)
        wrist=torch.eye(3,dtype=q.dtype)[None]+2/(1+(ev*ev).sum(-1))[:,None,None]*(K+K@K)
        model_R=wrist@rotation@a['source_hand_rotation']@a['model_in_hand']
        if 'functional_rotation' in a:
            model_R=a['functional_rotation']
        centre=q[:,a['hand']]+torch.einsum('nij,j->ni',model_R,a['centre_offset'])
        feature=centre+torch.einsum('nij,nj->ni',model_R,a['feature_local'])
        result.append((a,model_R,centre,feature))
    return result

def loss(q,r,P):
    if not r['head_features']:return 0
    weights=P['head_features'];arm=P['lengths']['upper_arm']+P['lengths']['forearm'];total=0
    for a,model_R,centre,feature in states(q,r):
        goal=q[:,3]+torch.einsum('nij,nj->ni',tensor(r['HF']),a['goal_local'])
        total+=weights['feature']*sq((feature-goal)/arm*torch.sqrt(a['weight'][:,None]))
        # The optional observed held solid is a capped cylinder. Its shape and
        # fixed hand transform are input evidence, never solver variables.
        local=torch.einsum('nji,nj->ni',model_R,q[:,3]-centre)
        radial=torch.sqrt(local[:,0]**2+local[:,2]**2+1e-12)-a['radius'];vertical=torch.abs(local[:,1])-a['height']/2
        delta=torch.stack([radial,vertical],-1)
        sdf=torch.sqrt((torch.relu(delta)**2).sum(-1)+1e-12)+torch.minimum(torch.maximum(radial,vertical),torch.zeros_like(radial))
        total+=weights['clearance']*sq(torch.relu(P['lengths']['head_radius']-sdf)/arm)
    total+=weights['wrist_preference']*sq(r['feature_wrists'])
    if len(q)>2:total+=weights['wrist_acceleration']*sq(torch.diff(r['feature_wrists'],n=2,dim=0)*(r['fps']/30)**2)
    return total

def exported(q,r):
    result=[]
    for a,R,c,f in states(tensor(q),r):
        T=np.repeat(np.eye(4)[None],len(q),axis=0);T[:,:3,:3]=np.asarray(R.detach().tolist());T[:,:3,3]=np.asarray(c.detach().tolist())
        result.append(T)
    return result
