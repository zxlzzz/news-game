"""Continuous anatomical head patches with metric off-surface offsets.

An off-face hand must not acquire a different facial latitude just because a
radial ray is enlarged. Landmark correspondence and residual clearance are
different quantities. No action names or prop calibration enter this chart.
"""
import numpy as np
from sources import J,unit

def anatomical_goal(s,points,SF,hc,rh,front,gap,P,side,control,contact_goal):
    local=np.einsum('nji,nj->ni',SF,points-hc)
    eyes=np.stack([np.einsum('nji,nj->ni',SF,s[:,J[sd+'Eye']]-hc) for sd in ['Left','Right']],1)
    eye=eyes.mean(1);jaw=np.einsum('nji,nj->ni',SF,s[:,J['Jaw']]-hc)
    chin=jaw[:,1]-np.linalg.norm((s[:,J['LeftEye']]+s[:,J['RightEye']])/2-s[:,J['Jaw']],axis=-1)
    mouth_y=jaw[:,1]*.65+eye[:,1]*.35
    mouth_z=front*np.sqrt(np.maximum(0,1-(mouth_y/rh)**2))
    zero=np.zeros(len(s));R=P['lengths']['head_radius']
    src=[];dst=[]
    def add(a,b):src.append(np.asarray(a));dst.append(np.asarray(b))
    add(np.column_stack([zero,mouth_y,mouth_z]),np.tile([0,-.2,np.sqrt(1-.2**2)],(len(s),1)))
    add(jaw,np.tile([0,-.35,np.sqrt(1-.35**2)],(len(s),1)))
    for sd in range(2):
        x=np.clip(eyes[:,sd,0]/rh,-.65,.65);add(eyes[:,sd],np.column_stack([x,zero+.1,np.sqrt(1-x*x-.1**2)]))
    add(np.column_stack([zero,chin,zero]),np.tile([0,-1,0],(len(s),1)))
    add(np.column_stack([zero,rh,zero]),np.tile([0,1,0],(len(s),1)))
    for sign in [-1,1]:add(np.column_stack([rh*sign,eye[:,1],zero]),np.tile([sign,0,0],(len(s),1)))
    add(np.column_stack([zero,eye[:,1],-front]),np.tile([0,0,-1],(len(s),1)))
    forehead_y=(eye[:,1]+rh)/2
    add(np.column_stack([zero,forehead_y,front*np.sqrt(np.maximum(0,1-(forehead_y/rh)**2))]),np.tile([0,.55,np.sqrt(1-.55**2)],(len(s),1)))
    src=np.stack(src,1);dst=np.stack(dst,1)
    distance=np.sum((local[:,None]-src)**2,-1);logw=-distance/(rh[:,None]*P['head_chart']['patch_radius_fraction'])**2
    weights=np.exp(logw-logw.max(1,keepdims=True));weights/=weights.sum(1,keepdims=True)
    src_patch=np.sum(src*weights[:,:,None],1);target_normal=unit(np.sum(dst*weights[:,:,None],1))
    # The closest observed point may be a fingertip. It must not silently
    # become the centre of the target hand cap. Preserve its offset from the
    # represented forearm/palm centre, rather than mapping all hand probes to
    # that one centre and raising the whole hand to the finger's latitude.
    control_local=np.einsum('nji,nj->ni',SF,control-hc)
    goal=target_normal*R+control_local-src_patch
    distance=np.linalg.norm(goal,axis=-1)
    goal=goal*np.maximum(1,(R+P['line_radius'])/np.maximum(distance,1e-9))[:,None]
    sd='Left' if side==0 else 'Right';hand_length=np.linalg.norm(s[:,J[sd+'HandMiddle2']]-s[:,J[sd+'Hand']],axis=-1)
    # At actual skin contact the round cap's facing surface represents the
    # active finger/forearm region. Away from skin contact, its centre must
    # follow the palm, with that finger-to-palm offset retained. One smooth
    # proximity field handles both; there is no action or mode switch.
    surface=np.exp(-(gap/np.maximum(hand_length*P['head_chart']['skin_hand_fraction'],1e-6))**2)
    return contact_goal*surface[:,None]+goal*(1-surface[:,None])
