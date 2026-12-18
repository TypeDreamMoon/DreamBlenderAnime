"""Check evidence for complete game humanoids. No automatic art or engine approval."""
import argparse
import json
import math
from pathlib import Path

from inputs import digest, relative_file, unique_keys

LABELS = ('项目', '母版', '面部', '身体', '穿戴', '动态', '复审')
# A short decision plus a few reproducible artifacts per checkpoint.
DECISIONS = (
    ('用途与镜头', '主设与比例', '骨架依据', '预算与交付范围'),
    ('面部保留与重做', '身体保留与重做', '独立检查条件'),
    ('眼口结构与转面', '表情过渡与复位'),
    ('完整素体与颈口', '关节展开与压缩'),
    ('发量分层与遮挡', '版型和动作余量'),
    ('骨架与规范差异', '浅屈深屈与回落', '表情和动作时序', '引擎实测边界'),
    ('冻结项回归', '遗留问题与下一步', '复审身份与结论'),
)
FILES = (
    {}, {},
    {'面部工程':'blend','无发斜侧':'image','眼口线框':'image','表情对照':'image'},
    {'身体工程':'blend','素体全身':'image','关节线框':'image','屈伸对照':'image'},
    {'整角工程':'blend','主设对照':'image','斜后或俯仰':'image'},
    {'动作工程':'blend','蒙皮回读':'rig','连续动作对照':'image'},
    {'留出视角':'image','复开后实拍':'image'},
)


def template(folder, name):
    data = {'角色': name}
    for index,label in enumerate(LABELS):
        data[label] = dict.fromkeys((*DECISIONS[index],*FILES[index]), '')
    with (folder/'stages.json').open('x',encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2)


def read(path):
    with path.open(encoding='utf-8-sig') as f:
        result = json.load(f,object_pairs_hook=unique_keys)
    if not isinstance(result,dict):
        raise ValueError(f'expected an object in {path.name}')
    return result


def meaningful(value):
    return (isinstance(value,str) and value.strip().casefold() not in
            {'','-','todo','tbd','待定','未指定','无','已读','已完成','通过','待填写','略','n/a'})


def check_rig(path):
    moving = False
    for name,row in read(path).items():
        if not row.get('armature'):
            continue
        if any(row.get(field)!=0 for field in ('unassigned','non_unit','over_limit')):
            raise ValueError(f'{name} 骨权重存在异常或未检查')
        frames = row['frames']
        if len(frames)<2:
            continue
        for sample in frames.values():
            delta = sample.get('max_world_displacement')
            if isinstance(delta,(int,float)) and math.isfinite(delta) and delta>0:
                moving = True
    if not moving:
        raise ValueError('未找到多帧且有实际位移的已绑定网格')


def check_study(folder):
    study = read(folder/'study.json')['assets']
    excluded = set()
    for kind, wanted in [('Face',{'eyeBlinkLeft','eyeBlinkRight','jawOpen','mouthSmileLeft'}),
                         ('Body',{'lowerarm_l','calf_l'})]:
        asset = study[kind]
        tag = 'body' if kind=='Body' else 'head'
        source = Path(__file__).resolve().parents[2]/('dream-blender-anime-'+tag)/'assets'/('Rin_'+kind+'.blend')
        if asset['sha256'] != digest(source):
            raise ValueError(f'{kind} 母版版本已变，请复测')
        excluded.add(asset['sha256'])
        for key in wanted:
            control = asset['controls'][key]
            if not (.1 < control['max_mm'] < math.inf and 0 <= control['reset_mm'] < .002):
                raise ValueError(f'{kind} {key} 没有有效响应或未回零')
        images = asset['images']
        if not {kind+'-'+shot+'.png' for shot in ('front','profile','turn','wire')} <= set(images):
            raise ValueError(f'{kind} 缺少母版视图，数据检查不等于视觉验收')
        for picture in images:
            image = relative_file(folder,picture)
            if not image.stat().st_size:
                raise ValueError(f'{picture} 为空')
            excluded.add(digest(image))
    return excluded


def check(folder, through):
    folder = folder.resolve(strict=True)
    record = read(folder/'stages.json')
    sources = read(folder/'sources.json')
    if not meaningful(record['角色']) or record['角色']!=sources['name']:
        raise ValueError('角色与开工记录不匹配')
    standards = [c['file'] for project in sources['projects'] for c in project['candidates']
                 if c['rank'] in (0,2) and 'rig' in c['lines'] and not c['historical']]
    excluded, pictures, files = set(),set(),{}
    for stage,label in enumerate(LABELS[:through+1]):
        item = record[label]
        missing = [k for k in (*DECISIONS[stage],*FILES[stage]) if not meaningful(item.get(k))]
        if missing:
            raise ValueError(f'{stage} {label} 待补 ' + '、'.join(missing))
        if stage == 0 and standards and not any(Path(s).name in item['骨架依据'] for s in standards):
            raise ValueError('已有骨架候选。请引用文件名和适用条款，或说明排除依据 ' + ', '.join(standards[:5]))
        if stage == 1:
            excluded = check_study(folder)
        for role,kind in FILES[stage].items():
            path = relative_file(folder.parent,item[role])
            with path.open('rb') as stream:
                sig = stream.read(12)
            if not sig:
                raise ValueError(f'{role} 为空')
            fingerprint = digest(path)
            if fingerprint in excluded:
                raise ValueError(f'{role} 使用了母版或其预览，请提供当前角色实物')
            if kind=='blend':
                if path.suffix.lower()!='.blend' or not sig.startswith((b'BLENDER',b'\x28\xb5\x2f\xfd',b'\x1f\x8b')):
                    raise ValueError(f'{role} 需要已保存的 Blender 工程')
                if stage==3 and fingerprint==files['面部工程']:
                    raise ValueError('需要独立可编辑的面部与身体工程')
            if kind=='image':
                if not (sig.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')) or
                        (sig.startswith(b'RIFF') and sig[8:12]==b'WEBP')):
                    raise ValueError(f'{role} 需要 PNG、JPEG 或 WebP 实拍或对照板')
                if fingerprint in pictures:
                    raise ValueError(f'{role} 重复使用同一图片')
                pictures.add(fingerprint)
            if kind=='rig':
                check_rig(path)
            files[role] = fingerprint
    return files


def main(args):
    p = argparse.ArgumentParser(prog='dream.py stage', description=__doc__)
    p.add_argument('--start',type=Path,required=True,help='prepare output directory')
    p.add_argument('--through',type=int,choices=range(7),required=True)
    a = p.parse_args(args)
    try:
        files = check(a.start,a.through)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        p.error(f'证据不足或格式错误。{exc}')
    print('已核对记录至',a.through,LABELS[a.through],'。内容、审美、独立评审和实机状态须另核。')
    print(json.dumps(files,ensure_ascii=False,indent=2))
