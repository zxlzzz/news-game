"""Protocol/regression checks; visual acceptance remains in PROGRESS-hand-back.md."""
import copy,json
import numpy as np
import server
from mapper import map_motion
from sources import J,unit
from measure import flex
from optional_geometry import options


def main():
    P=server.read(server.V10/'params.json');report=dict(defaults={},optional={},smoke=[],errors=[])
    for name in ['Ymca_Dance','Flair','Push_Up']:
        old=np.load(server.OUT/name/'comparison.npz');new=np.load(server.OUT/(name+'_original')/'comparison.npz')
        assert old['target'].shape==new['target'].shape and float(old['fps'])==float(new['fps'])
        delta=np.abs(old['target']-new['target']);assert delta.max()==0
        report['defaults'][name]=dict(frames=len(new['target']),fps=float(new['fps']),max_coordinate_difference_m=float(delta.max()))
    for name in ['Ymca_Dance','wave','rub_hands','squat_down','stand_up_support_back']:
        folder=server.OUT/(name+'_hand_back');z=np.load(folder/'comparison.npz');q=z['target'];s=z['source'];d=server.read(folder/'preview.json')
        assert q.shape==(len(s),20,3) and np.isfinite(q).all()
        assert len(d['target_names'])==len(set(d['target_names']))==20
        assert json.loads(str(z['options']))==dict(hands='both',back='segmented')
        assert (folder/'index.html').exists() and (folder/'relations.json').exists()
        ids={n:i for i,n in enumerate(d['target_names'])};stats={}
        arc=sum(np.linalg.norm(q[:,ids[b]]-q[:,ids[a]],axis=-1) for a,b in [('hips','backLower'),('backLower','backUpper'),('backUpper','neckRoot')])
        assert np.max(np.abs(arc/P['lengths']['torso']-1))<=P['max_length_adjustment']+1e-9
        for side,sd,e,h in [(0,'Left',4,5),(1,'Right',9,10)]:
            wrist,tip=ids['wrist'+sd],ids['palmTip'+sd]
            assert np.allclose(np.linalg.norm(q[:,tip]-q[:,wrist],axis=-1),P['optional_geometry']['palm_length'],atol=1e-10)
            a=flex(s[:,J[sd+'ForeArm']],s[:,J[sd+'Hand']],s[:,J[sd+'HandMiddle2']]);b=flex(q[:,e],q[:,wrist],q[:,tip])
            assert np.max(np.abs(a-b))<1e-6
            budget=np.linalg.norm(q[:,wrist]-q[:,e],axis=-1)+np.linalg.norm(q[:,h]-q[:,wrist],axis=-1)
            assert np.max(np.abs(budget/P['lengths']['forearm']-1))<=P['max_length_adjustment']+1e-9
            stats[sd+'_max_wrist_angle_difference_deg']=float(np.max(np.abs(a-b)))
        radii=np.zeros(q.shape[1])
        for edge in d['target_edge_styles']:
            assert edge['role'] in ['torso','limb','palm'] and edge['side'] in ['center','left','right']
            for k in ['a','b']:radii[edge[k]]=max(radii[edge[k]],edge['radius'])
        radii[3]=P['lengths']['head_radius']
        stats['lowest_visible_surface_m']=float(np.min(q[:,:,1]-radii))
        stats['back_arc_minus_chord_max_m']=float(np.max(arc-np.linalg.norm(q[:,1]-q[:,0],axis=-1)))
        stats['frames']=len(q);report['optional'][name]=stats
    s,fps,_=server.load(dict(id='smoke',kind='Mixamo FBX frames',path=server.OUT/'Ymca_Dance'/'frames.json'))
    s=s[20:32].copy();testP=copy.deepcopy(P);testP['iterations']=30
    for hands,back,count in [('left','off',16),('right','segmented',18),('off','segmented',16),('both','off',18)]:
        q,_,r=map_motion(s,fps,testP,options=dict(hands=hands,back=back))
        assert q.shape==(12,count,3) and np.isfinite(q).all()
        names=r['geometry']['names']
        assert ('wristLeft' in names)==(hands in ['left','both'])
        assert ('wristRight' in names)==(hands in ['right','both'])
        report['smoke'].append(dict(hands=hands,back=back,points=count,finite=True,iterations=30))
    # Exercise the shared visible wrist in the optional held-feature code path.
    spec=dict(hand=5,elbow=4,source_forearm=unit(s[:,J['LeftHand']]-s[:,J['LeftForeArm']]),
              source_hand_rotation=np.repeat(np.eye(3)[None],len(s),axis=0),model_in_hand=np.eye(3),
              feature_local=np.zeros((len(s),3)),goal_local=np.zeros((len(s),3)),weight=np.zeros(len(s)),
              centre_offset=np.zeros(3),radius=.01,height=.01)
    q,_,r=map_motion(s,fps,testP,head_features=[spec],options=dict(hands='left'))
    assert np.isfinite(r['head_feature_transforms'][0]).all()
    report['shared_feature_wrist']='finite transforms and gradients (synthetic zero-weight feature; not visual acceptance)'
    for value in [dict(hands='bad'),dict(back='bad'),dict(unknown=True)]:
        try:options(value)
        except ValueError as e:report['errors'].append(str(e))
        else:raise AssertionError('Accepted invalid options')
    for joint,previous,frame in [('LeftHandMiddle2','LeftHand',3),('Spine2','Spine1',2)]:
        bad=s.copy();bad[frame,J[joint]]=bad[frame,J[previous]]
        try:map_motion(bad,fps,testP,options=dict(hands='both',back='segmented'))
        except ValueError as e:
            assert joint in str(e) and f'frame {frame}' in str(e);report['errors'].append(str(e))
        else:raise AssertionError('Accepted zero segment')
    bad=s.copy();bad[4,J['LeftHand'],1]=np.nan
    try:map_motion(bad,fps,testP,options=dict(hands='left'))
    except ValueError as e:
        assert 'LeftHand, frame 4' in str(e);report['errors'].append(str(e))
    else:raise AssertionError('Accepted nonfinite source')
    dest=server.OUT/'_review-ymca'/'checks.json';dest.write_text(json.dumps(report,indent=2),'utf-8')
    print('HAND_BACK_CHECKS_OK',dest,flush=True)


if __name__=='__main__':main()
