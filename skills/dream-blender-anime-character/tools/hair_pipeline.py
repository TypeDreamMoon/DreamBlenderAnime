"""Offline evidence checks for a Tripo reference, repaired parts, cards and native HairMesh."""
import hashlib
import json
import math
import zipfile

from inputs import digest,relative_file

STEPS=tuple(f'H{i}' for i in range(10))
CLOUD={'H1':'Tripo 多视图生成','H2':'Smart Low Poly P2 四边面优先','H4':'修复后重新精细拆件'}
REVIEW_PAIRS={'H8':('H1-H7','H7-H8'),'H9':('H1-H9',)}
NOTES=('发型特征与各视图校准','等比试戴与原设差异','面数与形状损失','拓扑修复和保形复查',
       '面对应与误切','顺发流重组与分叉','主束细束和交叠试拟合','保留小样与全头分层',
       '原生导线拖动和复开','轮廓发量锐边和材质复查')


def template():
    steps={}
    for i,tag in enumerate(STEPS):
        entry={}
        if i:
            entry['输入SHA256']=''
        if tag in CLOUD:
            entry.update(来源='',费用与范围='',授权状态='',用户答复依据='',任务记录='')
        if i==0:
            entry['视图']={'front':'','left':'','right':'','back':''}
        else:
            entry['产物']=''
        if i==3:
            entry.update(保形配置='',保形报告='',保护区与容差依据='')
        if i==5:
            entry['截面报告']=''
        if i in (6,7):
            entry.update(发片对应={},补片依据={},控制网='')
        if i in (7,8):
            entry['输入控制网SHA256']=''
        if tag in REVIEW_PAIRS:
            entry['分段复查']=dict.fromkeys(REVIEW_PAIRS[tag],'')
        if i not in (0,6,9):
            entry['对照图']=''
        entry[NOTES[i]]=''
        entry['结论']=''
        steps[tag]=entry
    return steps


def cloud(tag,item,before,filled):
    action=CLOUD[tag]
    if item.get('来源')=='复用已有':
        if before:
            raise ValueError(f'{tag} 复用本地成果，无需提交云任务')
        if not filled(item.get('任务记录')):
            raise ValueError(f'{tag} 需记录已有成果来源和对应版本')
        return
    if (item.get('来源')!='本次云任务' or item.get('授权状态')!='用户已同意'
            or not all(filled(item.get(k)) for k in ('费用与范围','用户答复依据'))
            or item['用户答复依据'].strip() in ('未询问','未答复','待答复','仅授权补图','仅选路线')):
        raise ValueError(f'{tag} {action} 可能消耗积分。先向用户说明本步素材、次数和预计费用，'
                         '明确同意后再提交。选路线或上一步授权不覆盖本步')
    if before:
        if item.get('任务记录') or item.get('产物'):
            raise ValueError(f'{tag} 已记录提交或产物，先查原任务，禁止自动重发')
    elif not filled(item.get('任务记录')):
        raise ValueError(f'{tag} 缺少已完成任务的本地记录')


def check_sections(report,model):
    if report.get('schema')!='dream-hair-sections/1' or report.get('model_sha256')!=model:
        raise ValueError('H5 截面报告不属于本次发流工程，重跑 hair-sections')
    flows=report.get('flows',{})
    if not isinstance(flows,dict) or not flows:
        raise ValueError('H5 缺少带来源的发流截面')
    for key,flow in flows.items():
        if flow.get('components')!=1:
            raise ValueError(f'H5 发流 {key} 仍断开，检查拆件边界')
        levels=set()
        for row in flow['rows']:
            for face,part,a,b in row['segments']:
                if (type(face)!=int or face<0 or type(part)!=int or part<0 or part not in flow['parts']
                        or len(a)!=3 or len(b)!=3 or not all(math.isfinite(x) for x in (*a,*b))
                        or math.dist(a,b)<=0 or not math.isfinite(row['level_mm'])):
                    raise ValueError(f'H5 发流 {key} 片段或来源无效')
                levels.add(row['level_mm'])
        if len(levels)<3:
            raise ValueError(f'H5 发流 {key} 缺少多层有效截面')
    return set(flows)


def check_grids(path,names,frozen=None):
    """Compare pre-conversion grids in a single head-local frame, without executing project code."""
    try:
        import numpy as np
    except ImportError as exc:
        raise ValueError('核对发片控制网需 NumPy，先核对可用环境与安装授权') from exc
    if path.suffix.lower()!='.npz' or not zipfile.is_zipfile(path):
        raise ValueError('需转原生前逐片保存的 .npz 控制网')
    result={}
    try:
        with np.load(path,allow_pickle=False) as grids:
            if len(grids.files)!=len(names) or set(grids.files)!=names:
                raise ValueError('控制网须逐片对应发片名与有依据的补片，不能重名、漏片或多片')
            for key in sorted(names):
                points=grids[key]
                if (not isinstance(points,np.ndarray) or points.ndim!=3 or points.shape[2]!=3
                        or min(points.shape[:2])<2 or points.dtype.kind!='f' or not np.isfinite(points).all()):
                    raise ValueError(f'{key} 控制网应为有限浮点坐标，按根梢行、横向列、XYZ 保存')
                result[key]=points
    except (zipfile.BadZipFile,EOFError) as exc:
        raise ValueError('发片控制网文件损坏') from exc
    for key,points in (frozen or {}).items():
        if key not in result or not np.array_equal(points,result[key]):
            raise ValueError(f'H7 小样控制点已变化或丢失 {key}，先恢复原片或回 H6 复核新版')
    return result


def check_native(data):
    if data.get('app')!='anime-hair-modeler' or not data.get('roots'):
        raise ValueError('H8 需真实原生 .hairmesh 工程，检查插件格式与版本')
    anchors={a['id'] for a in data['anchors']}
    curves={item['id']:item['anchors'] for item in data['items'] if item['type']=='curve'}
    surfaces=[item for item in data['items'] if item['type']=='surface']
    if (not surfaces or not curves or not anchors
            or any(len(set(ids))<2 or not set(ids)<=anchors for ids in curves.values())
            or any(x['a']==x['b'] or not {x['a'],x['b']}<=curves.keys() for x in surfaces)):
        raise ValueError('H8 缺少有效曲线、锚点或墙面，检查导出并复开')


def check(root,record,phase,excluded,pictures,files,before=False):
    from stages import evidence,meaningful,read
    steps=record.get('Tripo流程',{})
    last='H6' if phase=='hair-sample' else phase if phase in STEPS else 'H9'
    seen=set()
    tasks=set()
    observations=set()
    for i,tag in enumerate(STEPS[:STEPS.index(last)+1]):
        item=steps.get(tag,{})
        if not item:
            raise ValueError(f'缺少 {tag} {NOTES[i]}。用 stage --hair-template 补 Tripo流程')
        if i and item.get('输入SHA256')!=files[STEPS[i-1]]:
            raise ValueError(f'{tag} 输入与前一步不符，先核对版本和授权。预期 {files[STEPS[i-1]]}')
        if i in (7,8) and item.get('输入控制网SHA256')!=files[STEPS[i-1]+'控制网']:
            raise ValueError(f'{tag} 上一步发片控制网已变化或未锁定，请重核小样与转换来源')
        if tag in CLOUD:
            cloud(tag,item,before and tag==last,meaningful)
            if before and tag==last:
                print(tag,CLOUD[tag],'仅核对本地记录。仍须核实真实用户授权与费用，未提交任何任务。')
                return
            if item['来源']=='本次云任务':
                task=item['任务记录'].strip()
                if task in tasks:
                    raise ValueError(f'{tag} 不可重复使用上一任务记录')
                tasks.add(task)
        if item.get('结论')!='可继续' or not meaningful(item.get(NOTES[i])):
            raise ValueError(f'{tag} {NOTES[i]} 待补或返修')
        if i==0:
            views={k:v for k,v in item.get('视图',{}).items() if v}
            if 'front' not in views or len(views)<2 or set(views)-{'front','left','right','back'}:
                raise ValueError('H0 需发型独立正面和至少一个其他方向，不能仅用带脸单图')
            images={}
            for k,v in sorted(views.items()):
                images[k]=evidence(relative_file(root,v),'H0 '+k,'image',excluded,pictures)
            files[tag]=hashlib.sha256(json.dumps(images,sort_keys=True).encode()).hexdigest()
            continue
        for pair in REVIEW_PAIRS.get(tag,()):
            note=item.get('分段复查',{}).get(pair)
            if not meaningful(note) or note.strip() in observations:
                raise ValueError(f'{tag} 请单独记录 {pair} 的量测和观察，转换误差与高模保形分开复核')
            observations.add(note.strip())
        if not meaningful(item.get('产物')):
            raise ValueError(f'{tag} 缺少对应产物')
        path=relative_file(root,item['产物'])
        if i==9:
            if path!=relative_file(root,record['发型']['发型工程']):
                raise ValueError('H9 须与最终发型量测工程一致')
            files[tag]=digest(path)
            break
        if i in (1,2,3,4):
            if path.suffix.lower() not in ('.glb','.fbx','.obj','.gltf','.usd','.usdz') or not path.stat().st_size:
                raise ValueError(f'{tag} 需独立的实际几何文件')
            value=digest(path)
        elif i==8:
            if path.suffix.lower()!='.hairmesh':
                raise ValueError('H8 需要 HairMesh 原生文件')
            check_native(read(path))
            value=digest(path)
        else:
            value=evidence(path,tag,'blend',excluded,pictures)
        if value in seen or value in (files.get('面部工程'),files.get('身体工程')):
            raise ValueError(f'{tag} 重复使用其他阶段的产物，请核对来源')
        seen.add(value)
        files[tag]=value
        if i!=6:
            board=relative_file(root,item['对照图'])
            files[tag+'对照']=evidence(board,tag,'image',excluded,pictures)
        if i==3:
            from hair_preserve import verify
            if not all(meaningful(item.get(k)) for k in ('保形配置','保形报告','保护区与容差依据')):
                raise ValueError('H3 需用 hair-preserve 核对高模、简化与修复版。先标保护区，再量测和复核')
            verify(root,item,files,read)
        if i==5:
            sections=relative_file(root,item['截面报告'])
            flows=check_sections(read(sections),value)
            files['截面报告']=digest(sections)
        if i in (6,7):
            mapping=item.get('发片对应')
            if (not isinstance(mapping,dict) or not mapping or not set(mapping)<=flows
                    or any(not isinstance(ids,list) or not ids or not all(map(meaningful,ids))
                           for ids in mapping.values())):
                raise ValueError(f'{tag} 请按真实发流编号列出对应发片名')
            mapped={key for ids in mapping.values() for key in ids}
            extra=item.get('补片依据',{})
            if (not isinstance(extra,dict) or mapped.intersection(extra)
                    or any(not meaningful(k) or not meaningful(v) for k,v in extra.items())):
                raise ValueError(f'{tag} 额外补片须单列名称和设计依据，不与已映射发片重复')
            if not meaningful(item.get('控制网')):
                raise ValueError(f'{tag} 缺少普通开放发片控制网，先保存逐片 .npz 再核对')
            grid_path=relative_file(root,item['控制网'])
            if i==7 and grid_path==relative_file(root,steps['H6']['控制网']):
                raise ValueError('H6 小样和 H7 全头须各自留存控制网')
            files[tag+'控制网']=digest(grid_path)
            grids=check_grids(grid_path,mapped.union(extra),None if i==6 else frozen)
            if i==6:
                sample,frozen=mapping,grids
            elif set(mapping)!=flows or any(not set(ids)<=set(mapping[k]) for k,ids in sample.items()):
                raise ValueError('H7 全头需覆盖各发流并保留已验证小样，改版先更新小样')
    if last=='H5':
        print('H6 先按 H1 体积与 H5 截面做普通开放发片小样。hair-fit 直出仅作辅助。')
    if last=='H6':
        print('H7 直接保留小样控制网，分层补齐主次束、内层和细梢，复查交接和留白。')
    if last=='H7':
        print('H8 从通过的全头发片转原生，分开复查高模到发片、发片到原生求值面的差异。')
    if last=='H8':
        print('H9 复查最终求值网与 H1 的差异，再与原设独立对照。发片转换精度不能代表造型相似度。')
    if last=='H2':
        print('H3 先核对高模保形。用 hair-preserve 比较 H1、H2、H3，超差先返修，不上传。')
    if last in ('H0','H1','H3'):
        next_step=STEPS[STEPS.index(last)+1]
        print(f'下一步 {next_step} {CLOUD[next_step]}。复用已有成果或先问用户积分与上传范围，'
              f'新任务提交前用 --before {next_step} 核对。')
