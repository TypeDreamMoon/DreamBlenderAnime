"""Check evidence for complete game humanoids. No automatic art or engine approval."""
import argparse
import json
import math
from pathlib import Path

from inputs import digest, relative_file, unique_keys
import hair_pipeline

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


def evidence(path, role, kind, excluded, pictures):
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
    if kind=='image':
        if not (sig.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')) or
                (sig.startswith(b'RIFF') and sig[8:12]==b'WEBP')):
            raise ValueError(f'{role} 需要 PNG、JPEG 或 WebP 实拍或对照板')
        if fingerprint in pictures:
            raise ValueError(f'{role} 重复使用同一图片')
        pictures.add(fingerprint)
    if kind=='rig':
        check_rig(path)
    return fingerprint


POSE_FIELDS = ('A姿正面参考','同角色来源与补图依据','肩肘腕与足底标尺')
POSE_CHECKS = ('A姿配置','A姿报告','同姿偏差与返修','A姿复查结论')
ACTING = ('剧情或关键镜头依据','眼神嘴角与头肩','重心手势与持物','最不像的地方与复查','美术复查结论','关键镜头对照')


START_FIELDS = ('角色主设','补图方式','答复与范围','面部起点','起点依据')
START_ROUTES = ('凛母版捏改','项目母版','已有工程续改','用户指定自建','结构不适配')
ART_CHOICES = ('原图齐全','已授权生图','仅用现有资料','用户供图')
ART_TYPES = ('原设','用户确认','授权生图')
ART_VIEWS = ('A姿正面参考','穿戴A姿参考','正面参考','侧面参考','背面参考')
IDENTITY_FIELDS = ('主设同屏对照','对原设的偏差','地标采集方法','捏改回读')
LOCAL_FIELDS = ('面部容差依据','颊颏眼睑与侧颜复查','局部复查状态')
FINAL_FACE = ('终版面部来源','终版面部配置','终版面部报告','终版局部复查','终版局部状态')
FACE_ARCS = {'front':{'jaw_l','jaw_r','upper_l','lower_l','upper_r','lower_r'},'side':{'profile'}}


def origin_template():
    fields = dict.fromkeys(START_FIELDS,'')
    fields['视图来源'] = dict.fromkeys(ART_VIEWS,'')
    return fields


def check_start(record):
    item=record.get('开工选择',{})
    if item.get('补图方式') not in ART_CHOICES or not meaningful(item.get('答复与范围')):
        raise ValueError('先看已有图，缺图且未约定时先问能否按主设优先生图。'
                         '请记录答复与范围，待答复不等于同意。旧计划见 stage --supplement')
    if item.get('面部起点') not in START_ROUTES or not meaningful(item.get('起点依据')):
        raise ValueError('明确面部起点与依据。同风格优先用凛母版捏改，“从头制作”不等于指定空网格')
    if not meaningful(item.get('角色主设')):
        raise ValueError('请登记当前角色的原始主设图片路径')


def check_sources(record, files):
    item=record['开工选择']
    sources=item.get('视图来源',{})
    for role in ART_VIEWS:
        if role not in files:
            continue
        source=sources.get(role)
        if source not in ART_TYPES:
            raise ValueError(f'{role} 缺独立来源。自描 SVG、转存的线稿和模型截图不能自行充当定稿依据')
        if source=='授权生图' and item['补图方式']!='已授权生图':
            raise ValueError(f'{role} 不能以未获授权的生图作为依据')
        if source=='授权生图' and files[role]==files['角色主设']:
            raise ValueError(f'{role} 补图不能替代原始主设')
    inferred=[k for k in ART_VIEWS if k in files and sources[k]=='授权生图']
    if inferred:
        print('推断视图', '、'.join(inferred), '。对应量测只表示与补图的吻合，须另看原设。')


def check_identity(root, record, excluded, pictures, files):
    item=record['面部']
    if not all(meaningful(item.get(k)) for k in IDENTITY_FIELDS[:3]):
        raise ValueError('需另附角色主设与当前实拍的同屏对照、对原设的偏差和地标采集方法')
    board=relative_file(root,item['主设同屏对照'])
    files['主设同屏对照']=evidence(board,'主设同屏对照','image',excluded,pictures)
    if files['主设同屏对照']==files['角色主设']:
        raise ValueError('请把主设与实拍同屏，不能仅提供主设原件')
    if record['开工选择']['面部起点']!='凛母版捏改':
        return
    if not meaningful(item.get('捏改回读')):
        raise ValueError('凛母版捏改需要 face-base.json，手调后用 face-base --input 复测')
    path=relative_file(root,item['捏改回读'])
    report=read(path)
    source=Path(__file__).resolve().parents[2]/'dream-blender-anime-head/assets/Rin_Face.blend'
    if (report.get('schema')!='dream-face-base/1' or report.get('base_sha256')!=digest(source)
            or report.get('model_sha256')!=files['面部工程']
            or not 1e-5 <= report.get('relative_delta',0) < math.inf):
        raise ValueError('母版、当前面部工程或造型变化与捏改记录不符')
    for key in ('eyeBlinkLeft','eyeBlinkRight','jawOpen','mouthSmileLeft','mouthSmileRight'):
        probe=report['controls'][key]
        if not (1e-5 < probe['response'] < math.inf and 0 <= probe['reset'] < 1e-5):
            raise ValueError(f'{key} 需重测表情与回零')
    files['捏改回读']=digest(path)


def pose_reference(root, record, excluded, pictures, files):
    item = record.get('A姿参考',{})
    if not all(meaningful(item.get(key)) for key in POSE_FIELDS):
        raise ValueError('默认 A-Pose。需要同一角色正面 A 姿参考、出处和姿势标尺')
    file = relative_file(root,item['A姿正面参考'])
    files['A姿正面参考'] = evidence(file,'A姿正面参考','image',excluded,pictures)
    if meaningful(item.get('穿戴A姿参考')):
        ref = relative_file(root,item['穿戴A姿参考'])
        files['穿戴A姿参考'] = evidence(ref,'穿戴A姿参考','image',excluded,pictures)


def check_pose(root,item,files,label,part):
    if not all(meaningful(item.get(k)) for k in POSE_CHECKS) or item['A姿复查结论']!='可继续':
        raise ValueError(f'{label} 需完成 A-Pose 同姿量测与复查')
    config = relative_file(root,item['A姿配置'])
    report = relative_file(root,item['A姿报告'])
    check_comparison(config,report,files[label],part,files)
    files[part+'-A姿报告'] = digest(report)


FACE_VIEWS = {
    'front': ('正面参考', {'eye_l','eye_r','nose','lip','chin'}),
    'side': ('侧面参考', {'eye','nose','lip','chin','ear'}),
    'back': ('背面参考', {'ear_l','ear_r','crown'}),
}
REF_FIELDS = ('来源与推断','中性姿态与同尺度校准',*(role for role,_ in FACE_VIEWS.values()))


def face_reference(root, record, excluded, pictures, files):
    refs = record.get('面部参考',{})
    missing = [field for field in REF_FIELDS if not meaningful(refs.get(field))]
    if missing:
        raise ValueError('开工前先补同角色中性三视图 ' + '、'.join(missing))
    for role,_ in FACE_VIEWS.values():
        files[role] = evidence(relative_file(root,refs[role]),role,'image',excluded,pictures)


def check_arcs(view, source, repaired):
    wanted = FACE_ARCS[view['name']]
    arcs = view['candidate'].get('curves',{})
    for data in (source['reference'],source['candidate'],view['candidate']):
        if not wanted.issubset(data.get('curves',{})):
            raise ValueError(f"{view['name']} 需要曲线 {sorted(wanted)}，仅测瞳心与整头面积不足")
    if repaired and ('before' not in source or 'image' not in source['before']
                     or not wanted.issubset(view.get('before',{}).get('curves',{}))):
        raise ValueError('返修后需带 before 实拍与同名曲线重新量测')
    if repaired and (view['before']['source']['image']==view['reference']['image']
                     or source['before']['image']==source['candidate']['image']):
        raise ValueError('before 需使用独立的返修前实拍')
    limits = source.get('curve_limits',{})
    for metric,option in [('max_px','max_px'),('turn_error_deg','turn_deg')]:
        limit = limits.get(option)
        if type(limit) not in (float,int) or not 0<limit<math.inf or (option=='turn_deg' and limit>=180):
            raise ValueError('按本轮画幅和原设预定 curve_limits 的 max_px 与 turn_deg')
        for name in sorted(wanted):
            value = arcs[name].get(metric)
            if type(value) not in (int,float) or not 0<=value<=limit:
                raise ValueError(f"{view['name']} {name} {metric}={value} 超差或未量测。"
                                 '核对标注并局部修形，不能只用整头 IoU 放行')


def review_state(state):
    if state not in ('符合原设','返修后符合原设'):
        raise ValueError('面部局部仍待复查或返修，先检查非设计折角、眼睑和侧颜')
    return state=='返修后符合原设'


def final_face(root,item,files):
    if not all(meaningful(item.get(k)) for k in FINAL_FACE):
        raise ValueError('需从终版整角或动作工程重新检查中性脸，不能只交早期头模或全身对照')
    label = item['终版面部来源']
    if label not in ('整角工程','动作工程'):
        raise ValueError('终版面部来源应为整角工程或动作工程')
    config = relative_file(root,item['终版面部配置'])
    report = relative_file(root,item['终版面部报告'])
    check_comparison(config,report,files[label],'face',files,review_state(item['终版局部状态']))
    files['终版面部报告']=digest(report)


def face_comparison(root, item, files):
    fields = ('面部对照配置','面部量测报告','五官误差与返修','面部复查结论',*LOCAL_FIELDS)
    missing = [k for k in fields if not meaningful(item.get(k))]
    if missing:
        raise ValueError('缺少面部相似度证据 ' + '、'.join(missing))
    if item['面部复查结论']!='可继续':
        raise ValueError('面部仍待复查或返修')
    config = relative_file(root,item['面部对照配置'])
    report = relative_file(root,item['面部量测报告'])
    check_comparison(config,report,files['面部工程'],'face',files,review_state(item['局部复查状态']))
    files['面部量测报告'] = digest(report)


HAIR_PHASES = ('hair-route',*hair_pipeline.STEPS,'hair-sample','hair')
HAIR_ROUTE = ('Tripo+HairMesh','已有网格+HairMesh','本地发片','指定结构')
HAIR = {
    '发型小样': ('路线','用户选定路线','用户答复依据','Tripo与HairMesh取舍及授权','原设特征和保留量','最难局部与试拟合结果','小样结论','小样对照'),
    '发型': ('发缝与覆盖','耳侧收束和发尾节奏','修改与复开实测','误差解释与返修','复查结论',
            '发型工程','原设对照','单色多视图','逐束分色','发片线框','留出视角实拍','对照配置','量测报告'),
}


def hair_template():
    return {**{label:dict.fromkeys(fields,'') for label,fields in HAIR.items()},
            'Tripo流程':hair_pipeline.template()}


def check_comparison(config, path, model_hash, part="hair", files=None, repaired=False):
    report = read(path)
    profile = read(config)
    if report.get('schema')!='dream-compare/1' or report.get('part')!=part or profile.get('part')!=part:
        raise ValueError('需要对应部件的 comparison.json 和配置')
    if report.get('model_sha256')!=model_hash or report.get('profile_sha256')!=digest(config):
        raise ValueError('候选工程或对照配置已变，请用 --model 重新量测')
    views = report['views']
    if not views or len(views)!=len(profile['views']):
        raise ValueError('缺少对照视角')
    if part=='face' and not set(FACE_VIEWS).issubset({v['name'] for v in views}):
        raise ValueError('面部量测须含 front、side、back 三个视角')
    if part in ('body','look') and not any(v['name']=='front' for v in views):
        raise ValueError('缺少正面 A-Pose 对照')
    local = False
    originals = set()
    renders = set()
    for view,source in zip(views,profile['views']):
        if view['name']!=source['name'] or view['role']!=source['role']:
            raise ValueError('视角不一致')
        for k in ('reference','candidate','before'):
            if k=='before' and k not in source:
                continue
            result = view[k]
            hashes = result if k=='reference' else result['source']
            for name in ('mask','image'):
                if name in source[k]:
                    actual = relative_file(config.parent,source[k][name])
                    if digest(actual)!=hashes[name]:
                        raise ValueError(f'{k} {name} 输入已变化，重新量测')
            if k!='reference':
                overlay = relative_file(path.parent,result['overlay'])
                if digest(overlay)!=result['overlay_sha256']:
                    raise ValueError('叠图已变化')
        if 'image' not in source['reference'] or 'image' not in source['candidate']:
            raise ValueError('阶段复核需要参考原图和模型实拍，不能只交蒙版')
        original = view['reference']['image']
        render = view['candidate']['source']['image']
        if files and render==files.get('角色主设'):
            raise ValueError('主设原图不能充当候选模型实拍')
        if original==render or render in renders or render in originals or original in renders:
            raise ValueError('模型实拍与参考必须独立，不可重复视角')
        originals.add(original)
        renders.add(render)
        if part in ('body','look') and view['name']=='front':
            expected = files['A姿正面参考']
            if part=='look':
                expected = files.get('穿戴A姿参考',expected)
                if render==files['素体全身']:
                    raise ValueError('穿戴版不能沿用素体实拍')
            if original!=expected or 'apose_deg' not in view['candidate']:
                raise ValueError('缺少原 A-Pose 依据或双臂角度')
            if render!=files['素体全身' if part=='body' else '主设对照']:
                raise ValueError('A-Pose 报告需对应本阶段提交的正面实拍')
        if part=='face' and view['name'] in FACE_VIEWS:
            role,keys = FACE_VIEWS[view['name']]
            if files[role]!=original:
                raise ValueError(f'{role} 与开工基准不一致')
            if not keys.issubset(view['candidate']['landmarks']):
                raise ValueError(f'{role} 缺少独立五官或头部地标 {sorted(keys)}')
            if view['name'] in FACE_ARCS:
                check_arcs(view,source,repaired)
        if 'ignore' in source and digest(relative_file(config.parent,source['ignore']))!=view['ignore_sha256']:
            raise ValueError('排除区已变化')
        data = view['candidate']
        if not (0 <= data['iou_pct'] <= 100 and 0 <= data['edges']['p95_px'] < math.inf):
            raise ValueError('无有效轮廓数据')
        local |= bool(data['landmarks']) or any(x['iou_pct'] is not None for x in data['regions'].values())
        print(view['name'],view['role'],'IoU %',data['iou_pct'],'P95 px',round(data['edges']['p95_px'],2),
              '地标均差 px',data.get('landmark_mean_px'),'退步项',view.get('change',{}).get('regressed_regions',[]),
              view.get('change',{}).get('regressed_points',[]), view.get('change',{}).get('regressed_curves',[]))
    if repaired and not any(v['before']['source']['image']!=v['candidate']['source']['image']
                            for v in views if v['name'] in FACE_ARCS):
        raise ValueError('正侧实拍均无变化，核对修形是否生效')
    if not local:
        raise ValueError('整头重叠不足以判断局部，补独立地标或有效区域')


def check_hair(root, record, phase, excluded, pictures, files, before=False):
    sample = record.get('发型小样',{})
    route = sample.get('路线')
    if (before or phase in hair_pipeline.STEPS) and route!='Tripo+HairMesh':
        raise ValueError('H0 至 H9 仅用于用户选定的 Tripo+HairMesh 路线')
    if route=='原设无发':
        if not meaningful(sample.get('原设特征和保留量')):
            raise ValueError('无发角色需说明原设依据')
        print('原设无发，未验发型。')
        return
    if route not in HAIR_ROUTE:
        raise ValueError('先问用户是否用 Tripo + HairMesh，再填写发型小样路线。旧计划用 stage --hair-template 补两节，保留既有记录')
    if (sample.get('用户选定路线') != route or not meaningful(sample.get('用户答复依据'))
            or sample['用户答复依据'].strip() in ('待答复','未询问','未答复','仅授权补图')):
        raise ValueError('先问用户是否用 Tripo + HairMesh，记录实际答复及对应路线。'
                         '只同意补图、插件未启用或尚未答复均不能默认本地发片')
    if not meaningful(sample.get('Tripo与HairMesh取舍及授权')):
        raise ValueError('记录本次适用的安装、上传及耗点范围。选定路线不代表授权外发')
    if phase=='hair-route':
        if route=='Tripo+HairMesh':
            print('先按发型专项手册完成 H0 独立多视图，H1、H2、H4 分别核实费用与授权。')
        return
    if route=='Tripo+HairMesh':
        hair_pipeline.check(root,record,phase,excluded,pictures,files,before)
        if before or phase in hair_pipeline.STEPS[:6]:
            return
    for label,fields in HAIR.items():
        item = record.get(label,{})
        missing = [k for k in fields if not meaningful(item.get(k))]
        if missing:
            raise ValueError(f'{label} 待补 ' + '、'.join(missing))
        if label=='发型' and item['复查结论']!='可继续':
            raise ValueError('发型仍需返修或待证据，不能用整角代替发型验收')
        roles = ('小样对照',) if label=='发型小样' else ('原设对照','单色多视图','逐束分色','发片线框','留出视角实拍')
        for role in roles:
            path = relative_file(root,item[role])
            files[role] = evidence(path, role, 'image', excluded, pictures)
        if sample['小样结论']!='可继续':
            raise ValueError('局部小样先返修，再扩展全头')
        if phase in ('hair-sample','H6','H7','H8'):
            return
    scene = relative_file(root,item['发型工程'])
    hash_value = evidence(scene,'发型工程','blend',excluded,pictures)
    if hash_value in (files.get('面部工程'),files.get('身体工程')):
        raise ValueError('需要单独保存带当前发型的候选工程')
    files['发型工程'] = hash_value
    config = relative_file(root,item['对照配置'])
    report = relative_file(root,item['量测报告'])
    check_comparison(config,report,hash_value)
    files['量测报告'] = digest(report)


def template(folder, name):
    data = {'角色': name, '开工选择':origin_template()}
    for index,label in enumerate(LABELS):
        if index==2:
            data['A姿参考'] = dict.fromkeys((*POSE_FIELDS,'穿戴A姿参考'),'')
            data['面部参考'] = dict.fromkeys(REF_FIELDS,'')
        if index==4:
            data.update(hair_template())
        data[label] = dict.fromkeys((*DECISIONS[index],*FILES[index]), '')
    data['面部'].update(dict.fromkeys(('面部对照配置','面部量测报告','五官误差与返修','面部复查结论'),''))
    data['面部'].update(dict.fromkeys((*IDENTITY_FIELDS,*LOCAL_FIELDS),''))
    for k in ('身体','穿戴'):
        data[k].update(dict.fromkeys(POSE_CHECKS,''))
    data['复审'].update(dict.fromkeys((*ACTING,*FINAL_FACE),''))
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


def check(folder, through, before=False, hair_only=False):
    folder = folder.resolve(strict=True)
    record = read(folder/'stages.json')
    if hair_only:
        if through not in HAIR_PHASES:
            raise ValueError('--hair-only 仅核对独立发型，不可代替整角阶段')
        files={}
        check_hair(folder.parent,record,through,set(),set(),files,before)
        return files
    sources = read(folder/'sources.json')
    if not meaningful(record['角色']) or record['角色']!=sources['name']:
        raise ValueError('角色与开工记录不匹配')
    standards = [c['file'] for project in sources['projects'] for c in project['candidates']
                 if c['rank'] in (0,2) and 'rig' in c['lines'] and not c['historical']]
    excluded, pictures, files = set(),set(),{}
    end = 1 if through in ("pose-ref","face-ref") else 3 if through in HAIR_PHASES else through
    for stage,label in enumerate(LABELS[:end+1]):
        item = record[label]
        missing = [k for k in (*DECISIONS[stage],*FILES[stage]) if not meaningful(item.get(k))]
        if missing:
            raise ValueError(f'{stage} {label} 待补 ' + '、'.join(missing))
        if stage == 0 and standards and not any(Path(s).name in item['骨架依据'] for s in standards):
            raise ValueError('已有骨架候选。请引用文件名和适用条款，或说明排除依据 ' + ', '.join(standards[:5]))
        if stage == 0:
            check_start(record)
            art=relative_file(folder.parent,record['开工选择']['角色主设'])
            files['角色主设']=evidence(art,'角色主设','image',set(),set())
        if stage == 1:
            excluded = check_study(folder)
            if files['角色主设'] in excluded:
                raise ValueError('母版预览不是当前角色原设')
            if through!=1:
                pose_reference(folder.parent,record,excluded,pictures,files)
            if through not in (1,"pose-ref"):
                face_reference(folder.parent,record,excluded,pictures,files)
            check_sources(record,files)
            pictures.add(files['角色主设'])
        for role,kind in FILES[stage].items():
            path = relative_file(folder.parent,item[role])
            fingerprint = evidence(path,role,kind,excluded,pictures)
            if stage==3 and fingerprint==files['面部工程']:
                raise ValueError('需要独立可编辑的面部与身体工程')
            files[role] = fingerprint
        if stage==2:
            check_identity(folder.parent,record,excluded,pictures,files)
            face_comparison(folder.parent,item,files)
        if stage==3:
            check_pose(folder.parent,item,files,'身体工程','body')
            if through!=3:
                check_hair(folder.parent,record,through,excluded,pictures,files,before)
        if stage==4:
            check_pose(folder.parent,item,files,'整角工程','look')
        if stage==6:
            final_face(folder.parent,item,files)
            if not all(meaningful(item.get(k)) for k in ACTING) or item['美术复查结论']!='可继续':
                raise ValueError('缺少关键镜头的神态、姿势与持物复查，或仍有未解决的美术问题')
            pose = relative_file(folder.parent,item['关键镜头对照'])
            files['关键镜头对照'] = evidence(pose,'关键镜头对照','image',excluded,pictures)
    return files


def main(args):
    p = argparse.ArgumentParser(prog='dream.py stage', description=__doc__)
    if args==['--supplement']:
        print(json.dumps({'开工选择':origin_template(),'A姿参考':dict.fromkeys((*POSE_FIELDS,'穿戴A姿参考'),''),
                          '身体':dict.fromkeys(POSE_CHECKS,''),'穿戴':dict.fromkeys(POSE_CHECKS,''),
                          '复审':dict.fromkeys((*ACTING,*FINAL_FACE),''),'面部参考':dict.fromkeys(REF_FIELDS,''),
                          '面部':dict.fromkeys((*IDENTITY_FIELDS,*LOCAL_FIELDS,'面部对照配置','面部量测报告','五官误差与返修','面部复查结论'),''),
                          **hair_template()}, ensure_ascii=False,indent=2))
        return
    if args==['--hair-template']:
        print(json.dumps(hair_template(),ensure_ascii=False,indent=2))
        return
    p.add_argument('--start',type=Path,required=True,help='prepare output directory')
    p.add_argument('--hair-only',action='store_true',help='standalone hair evidence, without full character approval')
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--through',choices=[*map(str,range(7)),'pose-ref','face-ref',*HAIR_PHASES])
    group.add_argument('--before',choices=list(hair_pipeline.CLOUD),help='offline credit and upload checklist before submitting')
    p.epilog='Use stage --supplement for the additional planning and evidence fields in older plans.'
    a = p.parse_args(args)
    try:
        phase = a.before or (int(a.through) if a.through.isdigit() else a.through)
        files = check(a.start,phase,bool(a.before),a.hair_only)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        p.error(f'证据不足或格式错误。{exc}')
    if a.before:
        return
    if a.hair_only:
        print('仅检查独立发型，未核对整角。')
    if phase==1:
        print('下一步先校准同角色 A-Pose 并执行 --through pose-ref，再完成面部正、侧、背三视图和 --through face-ref。无发中性脸量测用 dream.py compare。')
    if phase=='face-ref' and read(a.start/'stages.json')['开工选择']['面部起点']=='凛母版捏改':
        print('从 Rin_Face.blend 副本起步。用 dream.py face-base --help 查看捏改与回读方法。')
    if phase=='face-ref':
        print('逐侧标注眼睑、颊颏和侧脸曲线，预定容差。超差先检查参考和投影，按需用 face-adjust 修形。')
    if phase==3:
        print('新发型先问用户是否用 Tripo + HairMesh，已有明确选择不重问。读 hair/SKILL.md，先检查 --through hair-route。Tripo+HairMesh 须经 H0 至 H9，生成、P2、重新拆件分别先问积分授权。')
    print('已核对记录至',a.through,LABELS[phase] if type(phase)==int else phase,'。内容、审美、独立评审和实机状态须另核。')
    print(json.dumps(files,ensure_ascii=False,indent=2))
