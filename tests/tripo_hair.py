"""Offline checks for labelled hair and the Tripo to HairMesh workflow. No account needed."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--skills',type=Path,default=ROOT/'skills')
tools=parser.parse_args().skills.resolve()/'dream-blender-anime-character/tools'
sys.path.insert(0,str(tools))
from hair_sections import sample


def reject(job):
    try:
        job()
    except ValueError:
        return
    raise AssertionError('expected refusal')


xyz=[(0,0,0),(2,0,0),(2,0,8),(0,0,8),(4,0,0),(4,0,8)]
faces=[((0,1,2),0,3,8),((0,2,3),1,6,8),((1,4,5),2,6,9)]
options=dict(axis='auto',cuts=3)
sections=sample(xyz,faces,options)
assert set(sections)=={'8','9'}
flow=sections['8']
assert flow['parts']==[3,6] and flow['components']==1 and flow['axis']=='Z'
mid=flow['rows'][1]['segments']
assert {tuple(pos) for seg in mid for pos in seg[2:]}=={(0,0,4),(1,0,4),(2,0,4)}
assert {tuple(seg[:2]) for seg in mid}=={(0,3),(1,6)}
broken=[faces[1],((1,4,5),2,9,8)]
assert sample(xyz,broken,options)['8']['components']==2
reject(lambda:sample(xyz,[((0,1,2),0,-1,1)],options))
reject(lambda:sample(xyz,faces,dict(axis='Y',cuts=3)))
print('Section geometry and provenance checks passed')

# Use tiny signature fixtures for the file gates, never for visual acceptance.
import copy
import json
import subprocess
import tempfile
import numpy as np

from inputs import digest
import stages
import hair_pipeline as hp
import hair_preserve as preserve
from PIL import Image

(ROOT/'.tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as tmp:
    root=Path(tmp)
    start=root/'start'
    start.mkdir()
    def write(file,data):
        (root/file).write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
        return file
    def png(n):
        im=Image.new('L',(24,24))
        for i in range(5,19):
            for j in range(6,18):
                im.putpixel((i,j),255)
        im.putpixel((10,10),n)
        im.save(root/f'{n}.png')
        return f'{n}.png'
    def cli(*args,ok=True):
        write('start/stages.json',plan)
        result=subprocess.run([sys.executable,'-B','-X','utf8',str(tools/'dream.py'),*map(str,args)],
                              capture_output=True,encoding='utf8',errors='replace')
        if (result.returncode==0)!=ok:
            raise AssertionError((args,result.stdout[-400:],result.stderr[-600:]))
        return result.stdout+result.stderr
    def run(phase,before=False):
        return stages.check(start,phase,before=before,hair_only=True)
    def save():
        write('start/stages.json',plan)
    plan=stages.hair_template()
    steps=plan['Tripo流程']
    sample_record=plan['发型小样']
    sample_record.update(dict.fromkeys(sample_record,'本地测试数据'))
    sample_record.update(路线='Tripo+HairMesh',用户选定路线='Tripo+HairMesh',小样结论='可继续',小样对照=png(1))
    args=['stage','--start',start,'--hair-only']
    assert json.loads(cli('stage','--hair-template'))['Tripo流程']==steps
    assert 'Tripo流程' in json.loads(cli('stage','--supplement'))
    cli(*args,'--through','hair-route')
    cli(*args,'--through','hair-sample',ok=False)
    cli(*args,'--through','4',ok=False)
    local=copy.deepcopy(plan)
    del local['Tripo流程']
    reject(lambda:stages.check_hair(root,local,4,set(),set(),{}))
    reject(lambda:stages.check_hair(root,local,'hair-sample',set(),set(),{}))
    sheet=np.array([[[0.,0,0],[1,0,0]],[[0,0,1],[1,0,1]]])
    pilot={'片一':sheet,'内衬':sheet+[0,-1,0]}
    full={**pilot,'片二':sheet+[1,0,0]}
    for i,tag in enumerate(hp.STEPS):
        item=steps[tag]
        item.update(结论='可继续')
        item[hp.NOTES[i]]='合成样例，检查阶段关系'
        if i:
            item['输入SHA256']=hashes[hp.STEPS[i-1]]
        else:
            item['视图']['front']=png(2)
            save()
            reject(lambda:run(tag))
            item['视图']['back']=png(3)
        if tag in hp.CLOUD:
            item.update(来源='本次云任务',费用与范围='该阶段一次任务，仅测试，不外发')
            assert '积分' in cli(*args,'--before',tag,ok=False)
            item.update(授权状态='用户已同意',用户答复依据='仅选路线')
            save()
            reject(lambda:run(tag,True))
            item['用户答复依据']='模拟同意本次操作 '+tag
            assert '未提交' in cli(*args,'--before',tag)
            item['任务记录']='offline-'+tag
            save()
            reject(lambda:run(tag,True))
        if '对照图' in item:
            item['对照图']=png(10+i)
        if i:
            name=tag+('.glb' if i<=4 else '.blend')
            (root/name).write_bytes(b'BLENDER-mock-'+tag.encode())
            item['产物']=name
        if i==3:
            save()
            reject(lambda:run(tag))
            # Exercise the offline gate, not Blender. Real geometry is covered by hair_preserve.py.
            region=dict(name='back-hair',view='back',box=[.25,.25,.75,.75])
            config=dict(models={k:dict(path=steps[k]['产物'],mm_per_unit=1000) for k in ('H1','H2','H3')},
                        limits=dict(tolerance_mm=2,max_over_pct=10,max_silhouette_pct=5,surface_p95_mm=3),
                        resolution=64,samples=1000,regions=[region])
            item.update(保形配置=write('preserve-profile.json',config),保形报告='preserve.json',保护区与容差依据='本地测试后发')
            verification=dict(schema='dream-hair-preserve/1',models={k:digest(root/v['path']) for k,v in config['models'].items()},
                profile_sha256=digest(root/item['保形配置']),limits=config['limits'],resolution=64,
                samples=1000,comparisons={},failures=[],viewer_sha256=digest(root/write('index.html',{})))
            metrics=dict(shared=100,lost_pct=0,bulge_pct=0,silhouette_pct=0,p95_mm=0)
            for a,b in preserve.pairs(config):
                row=verification['comparisons'][a+'-'+b]=dict(
                    views={},surface={x+'_to_'+y:dict(p95_mm=0) for x,y in ((a,b),(b,a))},
                    regions={'back-hair':dict(metrics,view='back',box_px=[16,16,48,48])})
                for angle in preserve.VIEWS:
                    file=f'{a}-{b}-{angle}.png'
                    (root/file).write_bytes((root/'2.png').read_bytes())
                    row['views'][angle]=dict(metrics,map=file,sha256=digest(root/file))
            write(item['保形报告'],verification)
        if i==5:
            doc=dict(schema='dream-hair-sections/1',model_sha256=digest(root/name),flows=sections)
            item['截面报告']=write('cuts.json',doc)
        if i in (6,7):
            item.update(控制网=tag+'.npz',补片依据={'内衬':'发缝下局部遮光'})
            np.savez(root/item['控制网'],**(pilot if i==6 else full))
        if i in (7,8):
            item['输入控制网SHA256']=hashes[hp.STEPS[i-1]+'控制网']
        if i==6:
            item['发片对应']={'8':['片一']}
        if i==7:
            item['发片对应']={'8':['片一'],'9':['片二']}
        for pair in hp.REVIEW_PAIRS.get(tag,()):
            item['分段复查'][pair]=pair+' 合成量测和区域说明'
        if i==8:
            native=dict(app='anime-hair-modeler',roots=[1],anchors=[dict(id=j) for j in range(4)],
                        items=[dict(type='curve',id=1,anchors=[0,1]),dict(type='curve',id=2,anchors=[2,3]),
                               dict(type='surface',a=1,b=2)])
            item['产物']=write('trial.hairmesh',native)
        if i==9:
            hair=plan['发型']
            hair.update(dict.fromkeys(hair,'合成夹具'))
            for j,k in enumerate(('原设对照','单色多视图','逐束分色','发片线框','留出视角实拍')):
                hair[k]=png(30+j)
            v=dict(name='front',role='fit',registered=True)
            for j,k in enumerate(('reference','candidate')):
                v[k]=dict(image=png(40+j),mask='2.png',points=dict(tip=[12+j,12]))
            write('profile.json',dict(part='hair',views=[v]))
            cli('compare','--profile',root/'profile.json','--model',root/name,'--out',root/'review')
            hair.update(发型工程=name,对照配置='profile.json',量测报告='review/comparison.json',复查结论='可继续')
        save()
        hashes=run(tag)
        assert tag in hashes
    cli(*args,'--through','hair')
    cli(*args,'--through','hair-sample')
    stages.check_hair(root,plan,6,set(),set(),{})
    for tag,field,bad in [('H2','授权状态','待答复'),('H3','产物','H2.glb'),('H4','输入SHA256',hashes['H1']),
                          ('H4','任务记录','offline-H1'),('H5','结论','返修'),('H6','发片对应',{'10':['虚构']}),
                          ('H7','发片对应',{'8':['片一']}),('H7','发片对应',{'8':['丢弃小样'],'9':['片二']}),
                          ('H6','控制网',''),('H7','控制网','H6.npz'),('H7','输入控制网SHA256','old'),('H7','补片依据',{}),
                          ('H7','补片依据',{'片二':'重复来源'}),('H8','输入控制网SHA256','old'),
                          ('H8','分段复查',{'H1-H7':'缺原生对照'}),
                          ('H8','分段复查',{'H1-H7':'同一判断','H7-H8':'同一判断'}),
                          ('H9','分段复查',{'H1-H9':steps['H8']['分段复查']['H7-H8']}),
                          ('H8','产物','H7.blend'),('H9','产物','H6.blend')]:
        altered=copy.deepcopy(plan)
        altered['Tripo流程'][tag][field]=bad
        reject(lambda:stages.check_hair(root,altered,4,set(),set(),{}))
    # Preserve names but move a point, reverse the order or change a support sheet.
    original=(root/'H7.npz').read_bytes()
    moved=sheet.copy()
    moved[0,0,1]+=.001
    for grids in [dict(full,片一=moved),dict(full,片一=sheet[::-1]),dict(full,片一=sheet[:1]),
                  dict(full,片一=sheet*np.nan),dict(full,片一=sheet.astype(object)),dict(full,内衬=moved)]:
        np.savez(root/'H7.npz',**grids)
        reject(lambda:run('H7'))
    (root/'H7.npz').write_bytes(original)
    run('H8')
    defect=verification['comparisons']['H1-H3']['regions']['back-hair']
    defect['lost_pct']=30
    write('preserve.json',verification)
    assert '保形超限' in cli(*args,'--before','H4',ok=False)
    reject(lambda:run('H3'))
    reject(lambda:run('hair'))
    defect['lost_pct']=0
    write('preserve.json',verification)
    run('H3')
    steps['H2'].update(来源='复用已有',授权状态='',用户答复依据='')
    save()
    run('hair')
    reject(lambda:run('H2',True))
    old=sections['8']['components']
    sections['8']['components']=2
    reject(lambda:hp.check_sections(doc,doc['model_sha256']))
    sections['8']['components']=old
    reject(lambda:hp.check_sections(doc,'other model'))
    native['items'][-1]['b']=999
    write('trial.hairmesh',native)
    reject(lambda:run('H8'))
    (root/'H3.glb').write_bytes(b'different repaired geometry')
    reject(lambda:run('H4'))
print('H0-H9, charge prompts, frozen grids, stale input, native references and route checks passed')
