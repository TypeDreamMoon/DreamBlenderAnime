"""Black-box tests of registration, missing regions, regression and exclusions."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('--skills',type=Path,default=ROOT/'skills')
cli = p.parse_args().skills.resolve()/'dream-blender-anime-character'/'tools'/'dream.py'


def run(folder, label, spec, ok=True):
    profile=folder/'profile.json'
    profile.write_text(json.dumps(spec), encoding='utf-8')
    dest=folder/label
    res=subprocess.run([sys.executable,'-B','-X','utf8',str(cli),'compare','--profile',str(profile),
                        '--out',str(dest),'--model',str(folder/'test.blend')],
                        capture_output=True,encoding='utf-8',errors='replace')
    if ok != (res.returncode==0):
        raise AssertionError((res.stdout,res.stderr))
    if ok:
        return json.loads((dest/'comparison.json').read_text(encoding='utf-8'))['views'][0]


(ROOT/'.tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as tmp:
    root=Path(tmp)
    (root/'test.blend').write_bytes(b'BLENDER fixture')
    a=np.zeros((100,100),dtype='uint8')
    a[20:40,20:40]=255
    b=np.roll(a,5,axis=1)
    for name,pixels in [('ref',a),('right',b),('dark',255-b),('empty',a*0)]:
        Image.fromarray(pixels).save(root/(name+'.png'))
    view={'name':'正面','role':'fit','registered':True,
          'reference':{'mask':'ref.png','points':{'tip':[30,20]}},
          'candidate':{'mask':'dark.png','foreground':'dark','points':{'tip':[35,20]}},
          'before':{'mask':'ref.png','points':{'tip':[30,20]}},
          'regions':{'left':[10,15,30,50],'nothing':[70,70,90,90]}}
    spec=dict(part='hair',views=[view])
    out=run(root,'locked',spec)
    c=out['candidate']
    assert c['iou_pct']==60 and c['missing_px']==c['extra_px']==100
    assert c['edges']['max_px']==5 and c['landmarks']['tip']['dx_px']==5
    assert c['regions']['nothing']['iou_pct'] is None
    assert out['change']['regressed_regions']==['left'] and out['change']['regressed_points']==['tip']
    assert out['before']['iou_pct']==100 and out['before']['edges']['mean_px']==0
    run(root,'locked',spec,False)
    view.pop('registered')
    view.pop('before')
    view['max_anchor_px']=.2
    for name,offset in [('reference',0),('candidate',5)]:
        view[name]['anchors']={k:[x+offset,y] for k,x,y in [('a',5,5),('b',55,10),('c',35,50)]}
    result=run(root,'aligned',spec)['candidate']
    assert result['iou_pct']==100 and result['edges']['max_px']==0
    assert math.isclose(result['alignment']['offset_xy'][0],-5,abs_tol=1e-6)
    # Same mask and pupil, but the lid is pinched. Registration shifts the model by -5.
    arc=[[21,25],[25,25],[29,25],[33,25],[37,25]]
    right=[[x+5,y] for x,y in arc]
    view['reference']['curves']={'lid':arc}
    view['candidate']['curves']={'lid':right}
    view['before']=dict(view['candidate'])
    view['candidate']['curves']={'lid':right[:2]+[[34,29]]+right[3:]}
    view['reference']['image']='ref.png'
    view['candidate']['image']='right.png'
    measured=run(root,'arc',spec)
    curve=measured['candidate']['curves']['lid']
    assert measured['candidate']['iou_pct']==100 and measured['candidate']['landmark_mean_px']<1e-6
    assert measured['before']['curves']['lid']['max_px']<1e-6
    assert measured['change']['regressed_curves']==['lid']
    assert np.allclose(curve['move_to_ref_px'],[0,-4]) and curve['turn_error_deg']>80
    assert np.allclose(curve['bend_xy'],[29,29])
    assert '<polyline' in (root/'arc'/'index.html').read_text(encoding='utf8')
    for n,bad in enumerate([right[::-1],right[:3],right[:4]+[[100,24]],right[:4]+[right[3]]]):
        view['candidate']['curves']={'lid':bad}
        run(root,'invalid-arc'+str(n),spec,False)
    view['candidate']['curves']={}
    run(root,'missing-arc',spec,False)
    view.pop('before')
    for k in ('reference','candidate'):
        view[k].pop('curves')
        view[k].pop('image')
    view['candidate']['anchors']['c'][1]+=8
    run(root,'bad-fit',spec,False)
    view['candidate']['anchors']['c'][1]-=8
    view['candidate']['mask']='empty.png'
    run(root,'empty',spec,False)
    view['candidate']['mask']='dark.png'
    view['ignore']='ref.png'
    run(root,'ignored',spec,False)
    sys.path.insert(0,str(cli.parent))
    from stages import FACE_VIEWS,FACE_ARCS,check_comparison,check_hair,hair_template,final_face
    from inputs import digest

    def reject(job):
        try:
            job()
        except ValueError:
            return
        raise AssertionError('incomplete evidence accepted')

    model_hash=digest(root/'test.blend')
    face={'part':'face','views':[]}
    files={}
    for i,(key,(role,marks)) in enumerate(FACE_VIEWS.items()):
        points={k:[23+2*j,26] for j,k in enumerate(sorted(marks))}
        profiles={'name':key,'role':'fit','registered':True}
        for j,name in enumerate(['reference','candidate']):
            ref=key+name+'.png'
            pixels=a.copy()
            pixels[2,2+2*i+j]=255
            Image.fromarray(pixels).save(root/ref)
            profiles[name]=dict(mask='ref.png' if j==0 else 'right.png',image=ref,points=points.copy())
            if not j:
                files[role]=digest(root/ref)
        face['views'].append(profiles)
    def verify(label):
        check_comparison(root/'profile.json', root/label/'comparison.json', model_hash, 'face',files)
    # The masks are deliberately offset even though the test landmark positions agree.
    run(root,'landmarks-only',face)
    reject(lambda:verify('landmarks-only'))
    for v in face['views'][:2]:
        v['curve_limits']=dict(max_px=5,turn_deg=10)
        for part in ('reference','candidate'):
            v[part]['curves']={name:arc for name in FACE_ARCS[v['name']]}
    front=face['views'][0]
    target=front['candidate']['curves']
    target['jaw_l']=arc[:2]+[[29,29]]+arc[3:]
    run(root,'corner',face)
    reject(lambda:verify('corner'))
    target['jaw_l']=[[x,y+6] for x,y in arc]
    run(root,'shift',face)
    reject(lambda:verify('shift'))
    target['jaw_l']=arc
    x=run(root,'three',face)['candidate']
    assert x['landmark_mean_px']==0 and x['iou_pct']==60
    verify('three')
    final={'终版面部来源':'动作工程','终版面部配置':'profile.json','终版面部报告':'three/comparison.json',
           '终版局部复查':'模拟复开对照','终版局部状态':'符合原设'}
    files['动作工程']='stale'
    reject(lambda:final_face(root,final,files))
    files['动作工程']=model_hash
    final_face(root,final,files)
    final['终版局部状态']='返修'
    reject(lambda:final_face(root,final,files))
    final['终版局部状态']='返修后符合原设'
    reject(lambda:final_face(root,final,files))
    for v in face['views'][:2]:
        v['before']=dict(v['candidate'],image='dark.png')
    front['before']['image']=front['candidate']['image']
    run(root,'same-before',face)
    final['终版面部报告']='same-before/comparison.json'
    reject(lambda:final_face(root,final,files))
    for v in face['views'][:2]:
        image=v['candidate']['image']
        dup='prev-'+image
        (root/dup).write_bytes((root/image).read_bytes())
        v['before']['image']=dup
    run(root,'no-change',face)
    final['终版面部报告']='no-change/comparison.json'
    reject(lambda:final_face(root,final,files))
    front['before']['image']='dark.png'
    run(root,'repaired',face)
    final['终版面部报告']='repaired/comparison.json'
    final_face(root,final,files)
    for v in face['views'][:2]:
        del v['before']
    html=(root/'three'/'index.html').read_text(encoding='utf8')
    assert html.count('type="range"')==3 and 'frontreference.png' in html and 'frontcandidate.png' in html
    face['views'][0]['candidate']['points']['chin']=[28,31]
    changed=run(root,'changed-chin',face)['candidate']
    assert changed['worst_landmark']=='chin' and changed['landmark_mean_px']>0
    assert changed['iou_pct']==x['iou_pct']
    wrong=dict(files)
    wrong['背面参考']='stale'
    reject(lambda:check_comparison(root/'profile.json',root/'changed-chin'/'comparison.json',model_hash,'face',wrong))
    run(root,'single',dict(part='face',views=face['views'][:1]))
    reject(lambda:verify('single'))
    for side in ('reference','candidate'):
        del face['views'][0][side]['points']['chin']
    run(root,'missing-chin',face)
    reject(lambda:verify('missing-chin'))
    body={'name':'front','role':'fit','registered':True}
    ref={'shoulder_l':[60,20],'elbow_l':[70,30],'wrist_l':[80,40],'ankle_l':[55,80],
         'shoulder_r':[40,20],'elbow_r':[30,30],'wrist_r':[20,40],'ankle_r':[45,80]}
    body['reference']=dict(image='frontreference.png',mask='ref.png',points=ref)
    body['candidate']=dict(image='frontcandidate.png',mask='right.png',points=dict(ref))
    report=run(root,'apose',dict(part='body',views=[body]))
    assert report['candidate']['apose_deg']['candidate']=={'l':45.,'r':45.}
    binds={'A姿正面参考':digest(root/'frontreference.png'),'素体全身':digest(root/'frontcandidate.png')}
    check_comparison(root/'profile.json',root/'apose'/'comparison.json',model_hash,'body',binds)
    reject(lambda:check_comparison(root/'profile.json',root/'apose'/'comparison.json',model_hash,'body',
                                   dict(binds,A姿正面参考='old')))
    assert '肩腕连线' in (root/'apose'/'index.html').read_text(encoding='utf8')
    run(root,'outfit',dict(part='look',views=[body]))
    def look(info):
        check_comparison(root/'profile.json',root/'outfit'/'comparison.json',model_hash,'look',info)
    outfit=dict(binds,主设对照=binds['素体全身'])
    reject(lambda:look(outfit))
    outfit['素体全身']='different body shot'
    look(outfit)
    body['candidate']['points']['wrist_l']=[90,20]
    run(root,'tpose',dict(part='look',views=[body]),False)
    body['candidate']['points']['wrist_l']=[34,34]
    run(root,'crossed',dict(part='body',views=[body]),False)
    plan=hair_template()
    def check(phase):
        check_hair(root,plan,phase,set(),set(),{})
    reject(lambda:check(4))
    sample=plan['发型小样']
    sample.update(dict.fromkeys(sample,'合成数据'))
    sample.update({'路线':'本地发片','小样对照':'ref.png','小样结论':'返修'})
    reject(lambda:check('hair-sample'))
    sample['小样结论']='可继续'
    sample['Tripo与HairMesh取舍及授权']='只批准补图，未启用插件'
    sample['用户选定路线']='待答复'
    for phase in ('hair-route','hair-sample','hair',4):
        reject(lambda:check(phase))
    sample['用户答复依据']='待答复'
    sample['用户选定路线']='本地发片'
    reject(lambda:check('hair-route'))
    sample['用户选定路线']='Tripo+HairMesh'
    sample['用户答复依据']='用户要求按体块拟合原生发片'
    reject(lambda:check('hair-route'))
    sample['路线']='Tripo+HairMesh'
    sample['小样对照']=''
    check('hair-route')
    reject(lambda:check('hair-sample'))
    sample.update({'路线':'本地发片','用户选定路线':'本地发片','用户答复依据':'用户明确指定本地发片',
                   'Tripo与HairMesh取舍及授权':'仅用本机曲线，不上传','小样对照':'ref.png'})
    check('hair-sample')
    reject(lambda:check(4))
    hair=plan['发型']
    hair.update(dict.fromkeys(hair,'测试记录'))
    hair.update({'发型工程':'test.blend','复查结论':'可继续','对照配置':'profile.json','量测报告':'hair/comparison.json'})
    for role,src in zip(('原设对照','单色多视图','逐束分色','发片线框','留出视角实拍'),
                        ('frontreference','frontcandidate','sidereference','sidecandidate','backreference')):
        hair[role]=src+'.png'
    run(root,'hair',dict(part='hair',views=face['views'][:1]))
    check('hair')
    check(4)
    hair['复查结论']='返修'
    reject(lambda:check(4))
    hair['复查结论']='可继续'
    (root/'test.blend').write_bytes(b'BLENDER changed')
    reject(lambda:check('hair'))
    (root/'test.blend').write_bytes(b'BLENDER fixture')
    Image.fromarray(a).save(root/'right.png')
    reject(lambda:check(4))
    plan['发型小样']={'路线':'原设无发','原设特征和保留量':'原图为无发机器人'}
    check(4)
print('Comparison tests passed')
