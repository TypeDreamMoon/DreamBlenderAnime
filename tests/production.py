"""Integration and refusal cases for new-character startup. Requires Blender 5.2+."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--blender', required=True, type=Path)
p.add_argument('--older', type=Path, help='optional incompatible Blender')
p.add_argument('--skills', type=Path, default=ROOT/'skills')
args = p.parse_args()
tools = args.skills.resolve()/'dream-blender-anime-character'/'tools'
sys.path.insert(0, str(tools))
from stages import check_rig


def run(*params, ok=True):
    cmd = [sys.executable,'-B','-X','utf8',str(tools/'dream.py'),*map(str,params)]
    r = subprocess.run(cmd, capture_output=True, encoding='utf8', errors='replace')
    if (r.returncode == 0) != ok:
        raise AssertionError((cmd,r.stdout[-800:],r.stderr[-800:]))
    return r.stdout+r.stderr


def put(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')


(ROOT/'.tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as tmp:
    project = Path(tmp)/'项目 文档'
    (project/'Archive').mkdir(parents=True)
    (project/'Archive'/'skeleton.md').write_text('Old skeleton',encoding='utf8')
    (project/'Rig').mkdir()
    (project/'Rig'/'人形骨骼标准.md').write_text('# 共用层级\n星珂单独定骨长',encoding='utf8')
    (project/'Rig'/'check_skeleton.py').write_text('raise RuntimeError()',encoding='utf8')
    (project/'Bio.md').write_text('角色表\n'*6+'## 星珂\n对话近景',encoding='utf8')
    for desc,flag in [('Target',True),('Other',False),('Archive/Old',True)]:
        put(project/(desc+'.uproject'),dict(Plugins=[dict(Name='MoonToon',Enabled=flag)]))
    put(project/'Plain.uproject',dict(Plugins=[dict(Name='MToon',Enabled=True)]))
    (project/'Broken.uproject').write_text('{',encoding='utf8')
    start = Path(tmp)/'星珂'/'start'
    cmd = ['prepare','--project',project,'--name','星珂','--out',start,'--blender',args.blender]
    startup = run(*cmd)
    assert startup.count('dream-blender-anime-moon-toon/SKILL.md') == 1
    targets = json.loads((start/'sources.json').read_text(encoding='utf8'))['projects'][0]['render_targets']
    assert {row['file']:row['moon_toon'] for row in targets if not row['historical']} == {
        'Broken.uproject':'unknown', 'Target.uproject':'enabled', 'Other.uproject':'disabled',
        'Plain.uproject':'unlisted'}
    run(*cmd,ok=False)
    plan = json.loads((start/'stages.json').read_text(encoding='utf8'))
    leads = json.loads((start/'sources.json').read_text(encoding='utf8'))['projects'][0]['candidates']
    assert leads[0]['file']=='Rig/人形骨骼标准.md' and leads[0]['lines']['character']==[2]
    assert leads[1]['lines']['section']==[7] and leads[-1]['historical']
    assert any(row['file'].endswith('check_skeleton.py') for row in leads)
    if args.older:
        old = Path(tmp)/'old'
        run(*cmd[:6],old,'--blender',args.older,ok=False)
        assert (old/'sources.json').is_file() and not (old/'study.json').exists()

    def stage(n,ok):
        put(start/'stages.json',plan)
        return run('stage','--start',start,'--through',n,ok=ok)

    assert '项目' in stage(0,False)
    plan['项目'].update({'用途与镜头':'剧情近景','主设与比例':'按正侧图标肩宽',
                        '骨架依据':'自建骨架','预算与交付范围':'可编辑人形与压力动作'})
    assert '人形骨骼标准' in stage(0,False)
    plan['项目']['骨架依据']='人形骨骼标准.md 第 2 行，骨长由星珂的关节位置重定'
    assert '先问' in stage(0,False)
    choices=plan['开工选择']
    choices.update({'角色主设':'source.png','补图方式':'待答复','答复与范围':'缺头部三视图',
                    '面部起点':'凛母版捏改','起点依据':'风格相近，先试保留原始面流'})
    (start.parent/'source.png').write_bytes(b'\x89PNG\r\n\x1a\nart fixture')
    assert '先问' in stage(0,False)
    choices.update({'补图方式':'仅用现有资料','答复与范围':'本地已有同角度图'})
    choices['面部起点']='从头制作'
    assert '面部起点' in stage(0,False)
    choices['面部起点']='凛母版捏改'
    stage(0,True)
    supplement=json.loads(run('stage','--supplement'))
    assert '开工选择' in supplement and '捏改回读' in supplement['面部']
    for section,key in [('面部','局部复查状态'),('复审','终版面部报告'),('发型小样','用户选定路线')]:
        assert plan[section][key]==supplement[section][key]==''
    assert '母版' in stage(1,False)
    plan['母版'].update({'面部保留与重做':'保留独立眨眼，重标眼距',
                        '身体保留与重做':'按当前角色标定肘部轴与骨长','独立检查条件':'仰视说话'})
    stage(1,True)
    study = json.loads((start/'study.json').read_text(encoding='utf8'))
    assert all(len(a['images'])==6 for a in study['assets'].values())
    blink = study['assets']['Face']['controls']['eyeBlinkLeft']
    blink['reset_mm']=1.
    put(start/'study.json',study)
    assert '回零' in stage(1,False)
    blink['reset_mm']=0.
    put(start/'study.json',study)
    assert 'A-Pose' in stage('pose-ref',False)
    plan['A姿参考'].update({'A姿正面参考':'pose.png','同角色来源与补图依据':'模拟独立姿态',
                              '肩肘腕与足底标尺':'同一视角相同尺寸'})
    (start.parent/'pose.png').write_bytes(b'\x89PNG\r\n\x1a\npose fixture')
    origins=choices['视图来源']
    origins['A姿正面参考']='自描 SVG'
    assert 'SVG' in stage('pose-ref',False)
    origins['A姿正面参考']='原设'
    stage('pose-ref',True)
    assert '背面参考' in stage('face-ref',False)
    # Distinct images are only fixtures for the evidence path checks.
    import struct, zlib
    def chunk(k,data):
        return struct.pack('>I',len(data))+k+data+struct.pack('>I',zlib.crc32(k+data))
    for i,key in enumerate(('正面参考','侧面参考','背面参考')):
        file = start.parent/(str(i)+'.png')
        file.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,0,0,0,0))+
                         chunk(b'IDAT',zlib.compress(bytes([0,i])))+chunk(b'IEND',b''))
        plan['面部参考'][key] = file.name
    plan['面部参考'].update({'来源与推断':'测试夹具','中性姿态与同尺度校准':'测试坐标系'})
    origins.update({'正面参考':'原设','侧面参考':'用户确认','背面参考':'授权生图'})
    assert '未获授权' in stage('face-ref',False)
    choices.update({'补图方式':'已授权生图','答复与范围':'测试夹具，模拟允许补背面'})
    assert '推断视图' in stage('face-ref',True)
    origins['背面参考']='自绘 SVG 转 PNG'
    assert 'SVG' in stage('face-ref',False)
    origins['背面参考']='授权生图'
    original=plan['面部参考']['背面参考']
    plan['面部参考']['背面参考']=plan['面部参考']['侧面参考']
    assert '重复' in stage('face-ref',False)
    plan['面部参考']['背面参考']=original
    plan['面部'].update({'眼口结构与转面':'开口与侧面观察','表情过渡与复位':'眨眼检查',
                        '面部工程':'copy.blend','无发斜侧':'a.png','眼口线框':'a.png','表情对照':'b.png'})
    copy = start.parent/'copy.blend'
    shutil.copyfile(args.skills/'dream-blender-anime-head/assets/Rin_Face.blend',copy)
    assert '使用了母版' in stage(2,False)
    # Signature-only fixtures exercise the duplicate-image guard, never claim geometry validation.
    copy.write_bytes(b'BLENDER-test-fixture')
    (start.parent/'a.png').write_bytes(b'\x89PNG\r\n\x1a\nmock')
    assert '重复' in stage(2,False)
    rig = start.parent/'rig.json'
    row = dict(armature='Rig',unassigned=0,non_unit=0,over_limit=0,
               frames={'1':{'max_world_displacement':0},'2':{'max_world_displacement':0}})
    put(rig,{'Body':row})
    try:
        check_rig(rig)
    except ValueError:
        pass
    else:
        raise AssertionError('static rig accepted')
    row['frames']['2']['max_world_displacement']=.03
    put(rig,{'Body':row})
    check_rig(rig)
print('Production startup checks passed')
