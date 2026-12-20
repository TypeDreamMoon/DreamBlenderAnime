"""Per-character progress and registered silhouette probes. No scene writes."""
from pathlib import Path
from statistics import mean
import argparse
import json
import sys

def record(a):
    path = a.file
    if a.action == 'plan':
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf-8') as f:
            f.write(f"""# {a.name} · 角色制作计划

## 共用基准

- 游戏用途、最近镜头、台词、持物与表演需求待填写
- 目标渲染器、引擎与插件版本、父材质和槽位、UV 与顶点数据占用待填写
- 可迁移底色和遮罩、预览专用光影、引擎待验证项与实际验收范围分别记录
- 项目规范原文路径与行号、骨架映射、预算、检查工具和未查范围待填写
- 已实际打开的参考及版本，脸部与身体各自保留、重做及验证办法待填写
- 同角色 A-Pose 参考来源、肩肘腕与足底标尺、素体和成衣对照待填写
- 关键剧情镜头、头肩倾角、眼神、手势与持物、用户美术评价单列
- 角色主设与缺图、用户对生图的答复及使用范围、各视图来源待填写
- 面部起点、选择理由、捏改副本与原设同屏复查待填写
- 单位、镜头、姿态和冻结资产待填写
- 视觉特征、用户偏好和验收条件待填写
- 主设锁定项、允许夸张项、明暗与实际结构、独立检查视角待填写
- 当前可编辑入口、已认可基线、实验候选与引擎实测版本分别记录
- 语义部位到实际对象或骨链的对应、重建输入和工具版本按需填写

## {a.outfit} · 制作约定

- 交付深度、预算、参考缺口与确认点待填写
- 待复查的历史意见与独立机位待填写

## 阶段记录

同一服装以末条为准，技术结果和美术认可分别记录。
完整游戏人形按项目、母版、A 姿参考、面部三视图、独立面部、完整身体、发型选型、发型小样、全头、穿戴、动态、复审记录当前阶段与证据目录。选用 Tripo + HairMesh 时按 H0 到 H9 记录，分别确认生成、P2、拆件的积分与上传范围。
写明阶段候选、最坏局部、已冻结项、回退位置和未过项。注明自检或独立复审，未在目标引擎确认的范围另列。
""")
    else:
        if not path.is_file() or path.suffix.lower() != '.md':
            raise ValueError('select an existing markdown plan')
        with path.open('a', encoding='utf-8') as f:
            f.write(f'\n### {a.outfit} · {a.stage} · {a.status}\n\n{a.evidence}\n\n下一步　{a.next}\n')

def reader(path):
    if 'bpy' in sys.modules:
        import bpy
        import numpy as np
        image = bpy.data.images.load(str(path.resolve()), check_existing=False)
        try:
            w,h = image.size
            values = np.empty(w*h*4, dtype='f')
            image.pixels.foreach_get(values)
            rgb = values.reshape(h,w,4)[::-1,:,:3].clip(0,1)
            # Byte-backed PNGs already expose encoded channel values in Blender.
            if image.is_float and image.colorspace_settings.name != 'Non-Color':
                rgb = np.where(rgb <= .0031308, 12.92*rgb, 1.055*rgb**(1/2.4)-.055)
            pix = np.rint(rgb*255).astype(np.int16)
            return (w,h),lambda x,y: pix[y,x]
        finally:
            bpy.data.images.remove(image)
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert('RGB')
    return im.size, lambda x,y: im.getpixel((x,y))

def sample(image, probe):
    (w,h),pixel = image
    edge = probe['edge']
    if edge not in ('top','bottom','right','left'):
        raise ValueError('invalid edge')
    vertical = edge in ('top','bottom')
    lo,hi = probe['range']
    run = probe.get('run',3)
    if not (0 <= lo <= hi < (h if vertical else w) and 1 <= run <= hi-lo+1):
        raise ValueError('bad scan range')
    step = 1 if edge in ('left','top') else -1
    bg = pixel(*probe.get('background',[0,0]))
    delta=probe.get('channel_delta')
    if delta is not None and (len(delta)!=3 or delta[0] not in (0,1,2) or delta[1] not in (0,1,2)):
        raise ValueError('channel_delta requires two RGB indices and a minimum difference')
    def match(c):
        if delta is not None and int(c[delta[0]])-int(c[delta[1]])<delta[2]:
            return False
        if 'rgb' in probe:
            return all(m <= v <= n for v,(m,n) in zip(c,probe['rgb']))
        return max(abs(v-b) for v,b in zip(c,bg)) >= probe.get('threshold',16)
    result = {}
    for k in probe['at']:
        if not 0 <= k < (w if vertical else h):
            raise ValueError('probe outside canvas')
        streak = 0
        result[k] = None
        for t in (range(lo,hi+1) if step==1 else range(hi,lo-1,-1)):
            streak = streak+1 if match(pixel(k,t) if vertical else pixel(t,k)) else 0
            if streak >= run:
                result[k] = t-step*(run-1)
                break
    return result

def compare(config, ref, before, after):
    images = [reader(x) for x in (ref,before,after)]
    if not all(list(size)==config['size'] for size,get in images):
        raise ValueError('register all three images at the declared resolution first')
    groups = []
    for p in config['probes']:
        a,b,c = [sample(im,p) for im in images]
        rows = []
        for k in a:
            row = dict(at=k,ref=a[k],before=b[k],after=c[k])
            if None not in (a[k],b[k],c[k]):
                row.update(old=b[k]-a[k],new=c[k]-a[k])
            rows.append(row)
        valid = [r for r in rows if 'new' in r]
        group = dict(name=p['name'], role=p.get('role','fit'),points=rows,
                     missing=len(rows)-len(valid), compared=len(valid))
        if valid:
            for key in ('old','new'):
                worst = max(valid,key=lambda r:abs(r[key]))
                group[key] = dict(mae=round(mean(abs(r[key]) for r in valid),3),
                                  worst_at=worst['at'],signed_max=worst[key])
            group['regressed'] = [r['at'] for r in valid if abs(r['new'])>abs(r['old'])]
        groups.append(group)
    return dict(size=config['size'],sources=[p.name for p in (ref,before,after)],groups=groups)

def main(args):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action',required=True)
    for op in ('plan','log','contour'):
        p = commands.add_parser(op)
        if op=='contour':
            for key in ('profile','ref','before','after','out'):
                p.add_argument('--'+key,type=Path,required=True)
        else:
            p.add_argument('--file',type=Path,required=True)
            for key in (('name','outfit') if op=='plan' else ('outfit','stage','status','evidence','next')):
                p.add_argument('--'+key,required=True)
    a=parser.parse_args(args)
    if a.action!='contour':
        record(a)
        return
    report=compare(json.loads(a.profile.read_text(encoding='utf-8-sig')),a.ref,a.before,a.after)
    with a.out.open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    for g in report['groups']:
        print(g['name'],g.get('old'),g.get('new'),'missing',g['missing'],'worse',g.get('regressed'))
    if not report['groups'] or any(not g['compared'] for g in report['groups']):
        raise ValueError('empty probe group; review the report and scan ranges')

if __name__ == '__main__':
    main(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:])
