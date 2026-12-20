"""Compare registered silhouettes and independent landmarks. No model or source edits."""
import argparse
import html
import json
import math
import os
from urllib.parse import quote
from pathlib import Path

from inputs import digest, relative_file, unique_keys


def points(data, size):
    out = {}
    for key, xy in data.items():
        q = np.asarray(xy, dtype=float)
        if q.shape != (2,) or not ((q >= 0) & (q < size)).all():
            raise ValueError(f"{key}: invalid x,y")
        out[key] = q
    return out


def mask(path, foreground=None):
    with Image.open(path) as im:
        if im.width*im.height > 16_777_216:
            raise ValueError("crop a single view before comparison")
        if foreground is not None:
            if foreground not in ('dark','light'):
                raise ValueError("foreground must be dark or light for a thresholded mask")
            gray = np.asarray(im.convert('L'))
            return gray < 128 if foreground=='dark' else gray >= 128
        if 'A' in im.getbands() or 'transparency' in im.info:
            alpha = np.asarray(im.convert('RGBA').getchannel('A'))
            if alpha.min() < 128:
                return alpha >= 128
        gray = np.asarray(im.convert('L'))
        if im.mode not in ('1','L','LA'):
            rgb = np.asarray(im.convert('RGB'))
            if not np.all(rgb == rgb[:,:,:1]):
                raise ValueError(f"{path.name}: supply a visible-part mask, not a color image")
        return gray >= 128


def read_input(root, spec):
    path = relative_file(root, spec['mask'])
    pixels = mask(path,spec.get('foreground'))
    if not pixels.any() or pixels.all():
        raise ValueError(f"{path.name}: empty or solid mask")
    size = pixels.shape[::-1]
    anchors = points(spec.get('anchors',{}), size)
    marks = points(spec.get('points',{}), size)
    if anchors.keys() & marks.keys():
        raise ValueError("keep evaluation landmarks separate from alignment anchors")
    hashes = {'mask': digest(path)}
    if 'image' in spec:
        image = relative_file(root, spec['image'])
        with Image.open(image) as im:
            if im.size != size:
                raise ValueError("source image and mask sizes differ")
        hashes['image'] = digest(image)
    return pixels, anchors, marks, hashes


def registration(ref, obj, view):
    if view.get('registered') is True:
        if ref[0].shape != obj[0].shape or ref[1] or obj[1]:
            raise ValueError("registered requires identical canvases and no fit anchors")
        return 1+0j, 0j, {'method':'locked canvas'}
    keys = sorted(ref[1])
    if len(keys)<3 or keys!=sorted(obj[1]):
        raise ValueError("provide at least three matching anchors, or explicitly lock registration")
    arrays = [np.array([d[1][k] for k in keys]) for d in (ref,obj)]
    for data in arrays:
        sv = np.linalg.svd(data-data.mean(axis=0), compute_uv=False)
        if sv[-1] < max(1., .01*sv[0]):
            raise ValueError("anchors are too close or nearly collinear")
    target, source = (v[:,0]+1j*v[:,1] for v in arrays)
    a,b = source-source.mean(),target-target.mean()
    factor = np.vdot(a,b)/np.vdot(a,a)
    offset = target.mean()-factor*source.mean()
    residual = abs(source*factor+offset-target)
    limit = float(view['max_anchor_px'])
    if not math.isfinite(limit) or limit<0 or abs(factor)<1e-8 or residual.max()>limit+1e-7:
        raise ValueError(f"alignment rejected, maximum residual {residual.max():.3f} px")
    return factor,offset,dict(method='similarity', scale=abs(factor), rotation_deg=np.angle(factor,deg=True),
        offset_xy=[offset.real,offset.imag], max_residual_px=float(residual.max()), anchors=keys)


def project(pixels, shape, factor, offset):
    if factor == 1 and offset == 0 and pixels.shape==shape:
        return pixels
    h,w = shape
    # Check actual foreground extents. Cropping the candidate can hide extra volume.
    result = np.zeros(shape,dtype=bool)
    for y in range(0,len(pixels),256):
        yy,xx = np.nonzero(pixels[y:y+256])
        q = factor*(xx+1j*(yy+y))+offset
        if ((q.real<-.5)|(q.imag<-.5)|(q.real>=w-.5)|(q.imag>=h-.5)).any():
            raise ValueError("registered foreground leaves reference canvas, pad views first")
    for y in range(0,h,256):
        q = (np.arange(w)+1j*np.arange(y,min(y+256,h))[:,None]-offset)/factor
        i,j = np.rint(q.imag).astype(int),np.rint(q.real).astype(int)
        ok = (i>=0)&(j>=0)&(i<len(pixels))&(j<pixels.shape[1])
        result[y:y+256][ok] = pixels[i[ok],j[ok]]
    if not result.any():
        raise ValueError("no foreground after registration")
    return result


def overlap(a,b,valid):
    common = int((a&b&valid).sum())
    missing = int((a&~b&valid).sum())
    extra = int((b&~a&valid).sum())
    union = common+missing+extra
    def bounds(m):
        y,x = np.nonzero(m & valid)
        return np.array([x.min(),y.min(),x.max(),y.max()]) if x.size else None
    source,actual = bounds(a),bounds(b)
    shift = None if source is None or actual is None else (actual-source).tolist()
    return dict(iou_pct=round(100*common/union,4) if union else None, bbox_delta_ltrb_px=shift,
                shared_px=common,missing_px=missing,extra_px=extra,valid_px=int(valid.sum()))


def edge(m):
    padded=np.pad(m,1)
    return m & ~(padded[:-2,1:-1]&padded[2:,1:-1]&padded[1:-1,:-2]&padded[1:-1,2:])


def contours(a,b,valid):
    # Form boundaries before masking. Ignore edges touching excluded pixels.
    interior = valid & ~edge(valid)
    first,second=[np.argwhere(edge(x)&interior) for x in (a,b)]
    if not len(first) or not len(second):
        raise ValueError("no measurable boundary; check crop and ignore region")
    if max(len(first), len(second))>150000:
        raise ValueError("too many edges, check mask noise or downsample consistently")
    def nearest(x,y):
        try:
            from scipy.spatial import cKDTree
        except ImportError:
            if len(x)*len(y)>250_000_000:
                raise ValueError("large contour; use a smaller view or request SciPy")
            # Exact fallback for a clean Python + Pillow + NumPy installation.
            return np.concatenate([np.sqrt(((chunk[:,None,0]-y[:,0])**2+
                          (chunk[:,None,1]-y[:,1])**2).min(axis=1))
                          for chunk in np.array_split(x,max(1,math.ceil(len(x)*len(y)/1e6)))])
        return cKDTree(y).query(x)[0]
    forward,back = nearest(first,second),nearest(second,first)
    dist = np.concatenate([forward,back])
    i = int(dist.argmax())
    y,x = (first[i] if i<len(first) else second[i-len(first)])
    return dict(mean_px=float(dist.mean()),p95_px=float(np.percentile(dist,95)),
                max_px=float(dist.max()), worst_xy=[int(x),int(y)],
                worst_on='reference' if i<len(first) else 'candidate')


def sample_curve(points, size, valid, factor=1, offset=0):
    """Compare open arcs at equal fractions of length, independent of drawing density."""
    p = np.asarray(points,dtype=float)
    if (p.ndim!=2 or p.shape[1]!=2 or not 5<=len(p)<=4096
            or not ((p>=0)&(p<size)).all()):
        raise ValueError("curve needs 5..4096 ordered x,y points inside its source image")
    q = (p[:,0]+1j*p[:,1])*factor+offset
    ds = np.abs(np.diff(q))
    if ds.min()<1e-6 or abs(q[-1]-q[0])<1e-6 or ds.sum()>8*sum(valid.shape):
        raise ValueError("use a single open curve without repeated neighbours")
    s = np.r_[0.,ds.cumsum()]
    def sample(t):
        return np.column_stack([np.interp(t,s,x) for x in (q.real,q.imag)])
    # Reject an arc crossing an occlusion even when none of its clicks land on it.
    dense = sample(np.unique(np.r_[s,np.linspace(0,s[-1],math.ceil(2*s[-1])+1)]))
    if not ((dense>=0)&(dense<valid.shape[::-1])).all() or not valid[tuple(dense.astype(int).T[::-1])].all():
        raise ValueError("curve leaves measured area, split at occlusions")
    return sample(np.linspace(0,s[-1],25))


def compare_arcs(view, key, valid, size, factor, offset):
    def turns(x):
        # Support on either side is 1/8 of the arc. Preserve the sign of bends.
        d = x[3:]-x[:-3]
        if np.min(np.linalg.norm(d,axis=1))<1e-6:
            raise ValueError("folded arc, check curve direction")
        a,b = d[:-3],d[3:]
        return np.degrees(np.arctan2(a[:,0]*b[:,1]-a[:,1]*b[:,0],(a*b).sum(axis=1)))
    ref = view['reference'].get('curves',{})
    actual = view[key].get('curves',{})
    if not isinstance(ref,dict) or not isinstance(actual,dict) or ref.keys()!=actual.keys():
        raise ValueError("supply matching named curves in reference, candidate and before")
    result = {}
    for label,path in ref.items():
        r = sample_curve(path,valid.shape[::-1],valid)
        c = sample_curve(actual[label],size,valid,factor,offset)
        if np.linalg.norm(r[[0,-1]]-c[[0,-1]]) > np.linalg.norm(r[[0,-1]]-c[[-1,0]])+1e-6:
            raise ValueError(f"{label}: trace both curves in the same direction")
        dist = np.linalg.norm(r-c,axis=1)
        diff = np.abs((turns(c)-turns(r)+180)%360-180)
        i,j = int(dist.argmax()),int(diff.argmax())
        result[label] = dict(p95_px=float(np.percentile(dist,95)),max_px=float(dist[i]),
            worst_xy=c[i].tolist(),move_to_ref_px=(r[i]-c[i]).tolist(),
            turn_error_deg=float(diff[j]),bend_xy=c[j+3].tolist(),
            reference_xy=r.tolist(),candidate_xy=c.tolist())
    return result


def delta(old,new):
    def gain(a,b):
        return None if a is None or b is None else round(b-a,4)
    regions = {key:gain(old['regions'][key]['iou_pct'],z['iou_pct']) for key,z in new['regions'].items()}
    return dict(iou_gain_pp=gain(old['iou_pct'],new['iou_pct']),
                p95_change_px=gain(old['edges']['p95_px'],new['edges']['p95_px']),
                region_gain_pp=regions,
                regressed_curves=[k for k,v in new['curves'].items()
                                  if any(v[m]>old['curves'][k][m]+1e-6
                                         for m in ('max_px','p95_px','turn_error_deg'))],
                regressed_regions=[k for k,v in regions.items() if v is not None and v<0],
                regressed_points=[k for k,v in new['landmarks'].items()
                                  if v['distance_px']>old['landmarks'][k]['distance_px']+1e-6])


ARM_POINTS = {part+'_'+side for part in ('shoulder','elbow','wrist','ankle') for side in ('l','r')}


def arm_angles(points):
    """Measure the projection, not bone rotations. Image axes point right and down."""
    missing = ARM_POINTS-set(points)
    if missing:
        raise ValueError(f"missing A-Pose landmarks {sorted(missing)}")
    result = {}
    for side in ('l','r'):
        shoulder,elbow,wrist,ankle = (points[n+'_'+side] for n in ('shoulder','elbow','wrist','ankle'))
        other = points['shoulder_'+('r' if side=='l' else 'l')]
        outward = np.sign(shoulder[0]-other[0])
        dx,dy = wrist-shoulder
        if (not shoulder[1] < elbow[1] < wrist[1] < ankle[1] or dx*outward<=0
                or not 0 < (elbow[0]-shoulder[0])*outward < abs(dx)):
            raise ValueError(f"check A-Pose arm direction on {side}")
        result[side] = round(math.degrees(math.atan2(dy, abs(dx))),3)
    return result


def compare(root,view,dest,index,part):
    name = view['name']
    if not isinstance(name,str) or not name.strip() or view['role'] not in ('fit','holdout'):
        raise ValueError("name the view and choose fit or holdout")
    ref = read_input(root,view['reference'])
    a = ref[0]
    h,w = a.shape
    valid = np.ones_like(a)
    report = dict(name=name,role=view['role'],size=[w,h],reference=ref[3])
    if 'ignore' in view:
        file=relative_file(root,view['ignore'])
        valid = ~mask(file)
        report['ignore_sha256']=digest(file)
        if valid.shape != a.shape:
            raise ValueError("ignore mask size differs from the reference")
    if not (a&valid).any():
        raise ValueError("reference foreground entirely excluded")
    report['ignored_reference_pct']=round(100*(a&~valid).sum()/a.sum(),3)
    for key in ('candidate','before'):
        if key not in view and key=='before':
            continue
        obj = read_input(root,view[key])
        factor,offset,alignment=registration(ref,obj,view)
        b = project(obj[0],a.shape,factor,offset)
        if not (b&valid).any():
            raise ValueError("candidate foreground entirely excluded")
        data = overlap(a,b,valid)
        data['curves'] = compare_arcs(view,key,valid,obj[0].shape[::-1],factor,offset)
        if part in ('body','look') and name=='front':
            ref_angles=arm_angles(ref[2])
            aligned={k: np.array([z.real,z.imag]) for k,xy in obj[2].items()
                     for z in [factor*complex(*xy)+offset]}
            got=arm_angles(aligned)
            data['apose_deg']={'reference':ref_angles,'candidate':got,
                               'delta':{s:round(got[s]-ref_angles[s],3) for s in got}}
        data.update(source=obj[3],alignment=alignment,edges=contours(a,b,valid),regions={},landmarks={})
        for label,box in view.get('regions',{}).items():
            l,t,r,d=box
            if not (0<=l<r<=w and 0<=t<d<=h):
                raise ValueError(f"bad reference region {label}")
            cut=np.s_[t:d,l:r]
            data['regions'][label]=dict(box=box,**overlap(a[cut],b[cut],valid[cut]))
        if obj[2].keys()!=ref[2].keys():
            raise ValueError("different landmark sets; remove obscured points from both")
        for label,(x,y) in ref[2].items():
            q=factor*complex(*obj[2][label])+offset
            if (any(np.allclose([x,y],pt,atol=1e-6,rtol=0) for pt in ref[1].values())
                    or any(np.allclose(obj[2][label],pt,atol=1e-6,rtol=0) for pt in obj[1].values())):
                raise ValueError(f"{label} duplicates a registration anchor")
            if not (0<=q.real<w and 0<=q.imag<h and valid[int(y),int(x)] and valid[int(q.imag),int(q.real)]):
                raise ValueError(f"{label} is outside the measured area")
            diff=q-complex(x,y)
            data['landmarks'][label]=dict(dx_px=float(diff.real),dy_px=float(diff.imag),
                                           distance_px=float(abs(diff)),reference_xy=[x,y])
        if data['landmarks']:
            distances = {k:v['distance_px'] for k,v in data['landmarks'].items()}
            worst = max(distances,key=distances.get)
            yy = np.nonzero(a)[0]
            span = int(yy.max()-yy.min()+1)
            data.update(landmark_mean_px=float(np.mean(list(distances.values()))),
                        worst_landmark=worst, worst_landmark_px=distances[worst],
                        ref_mask_height_px=span)
            data['landmark_mean_pct_height']=100*data['landmark_mean_px']/span
        colors=np.asarray([[244,246,248],[223,73,60],[25,137,205],[40,60,76],[181,181,181]],dtype='uint8')
        pixels=a.astype('uint8')+2*b.astype('uint8')
        pixels[~valid]=4
        overlay=dest/f'{index:02d}-{key}.png'
        with overlay.open('xb') as file:
            Image.fromarray(colors[pixels]).save(file,format='PNG')
        data.update(overlay=overlay.name,overlay_sha256=digest(overlay))
        data['border_contact'] = bool(((edge(np.ones_like(valid)) & (a|b)) & valid).any())
        data['ignored_candidate_pct']=round(100*(b&~valid).sum()/b.sum(),3)
        report[key]=data
    if 'before' in report:
        report['change']=delta(report['before'],report['candidate'])
    return report


def lightbox(root, dest, spec, key, view):
    """Blend same-canvas previews in the browser. Inputs stay in their project."""
    if 'image' not in spec['reference'] or 'image' not in spec[key]:
        return ''
    w,h=view['size']
    def picture(item, style):
        src=relative_file(root,item['image'])
        try:
            url=quote(os.path.relpath(src,dest).replace(os.sep,'/'),safe='/')
        except ValueError:
            return ''
        return f'<image width="{style[0]}" height="{style[1]}" href="{url}" {style[2]}/>'
    ref=picture(spec['reference'],(w,h,''))
    s=view[key]
    align=s['alignment']
    dx,dy=align.get('offset_xy',[0,0])
    m=align.get('scale',1)*np.exp(1j*math.radians(align.get('rotation_deg',0)))
    # Raster indices denote pixel centres, SVG coordinates denote pixel corners.
    shift=complex(dx,dy)+(.5+.5j)*(1-m)
    tr=f'matrix({m.real} {m.imag} {-m.imag} {m.real} {shift.real} {shift.imag})'
    with Image.open(relative_file(root,spec[key]['image'])) as im:
        obj=picture(spec[key],(*im.size,f'transform="{tr}" opacity=".5" class="model"'))
    if not ref or not obj:
        return '<p>原图与报告请保存在同一卷，才能叠放查看。</p>'
    marks=[]
    radius=max(1,min(w,h)*.004)
    for name,curve in s['curves'].items():
        for field,color in [('reference_xy','#d02f2b'),('candidate_xy','#0075c4')]:
            xy=' '.join(f'{x+.5:.2f},{y+.5:.2f}' for x,y in curve[field])
            marks.append(f'<polyline points="{xy}" fill="none" stroke="{color}" stroke-width="{radius*.55}">'
                         f'<title>{html.escape(name)}</title></polyline>')
        x,y=curve['bend_xy']
        marks.append(f'<circle cx="{x+.5}" cy="{y+.5}" r="{radius}" fill="#e3951b"/>')
    for name,point in s['landmarks'].items():
        x,y=[n+.5 for n in point['reference_xy']]
        u,v=x+point['dx_px'],y+point['dy_px']
        marks.append(f'<g><title>{html.escape(name)}</title><path d="M{x} {y}L{u} {v}" stroke="#183443"/>'
                     f'<circle cx="{x}" cy="{y}" r="{radius}" fill="none" stroke="#d02f2b"/>'
                     f'<circle cx="{u}" cy="{v}" r="{radius*.6}" fill="#0075c4"/></g>')
    return (f'<div><svg viewBox="0 0 {w} {h}">{ref}{obj}{"".join(marks)}</svg>'
            '<label>参考 <input type="range" min="0" max="100" value="50" '
            'oninput="this.closest(\'div\').querySelector(\'.model\').setAttribute(\'opacity\',this.value/100)"> 实拍</label></div>')


def page(results, profiles, root, dest):
    rows=[]
    for v,spec in zip(results,profiles):
        cards=[]
        for key,title in [('before','调整前'),('candidate','当前稿')]:
            if key not in v:
                continue
            s=v[key]
            edges=s['edges']
            details=''.join(f'<li>{html.escape(k)} · {p["iou_pct"] if p["iou_pct"] is not None else "未测"}'
                            f' · 缺 {p["missing_px"]} / 多 {p["extra_px"]} px</li>' for k,p in s['regions'].items())
            details+=''.join(f'<li>{html.escape(k)} · Δx {p["dx_px"]:+.2f} · Δy {p["dy_px"]:+.2f} px</li>'
                             for k,p in s['landmarks'].items())
            if s['landmarks']:
                details=(f"<li>标志点平均误差 {s['landmark_mean_px']:.2f} px · 占参考蒙版高度 "
                         f"{s['landmark_mean_pct_height']:.2f}% · 最偏 {html.escape(s['worst_landmark'])}</li>")+details
            for name,curve in s['curves'].items():
                dx,dy=curve['move_to_ref_px']
                x,y=curve['worst_xy']
                details+=(f'<li>{html.escape(name)} · 曲线 P95 {curve["p95_px"]:.2f} px · '
                          f'最大 {curve["max_px"]:.2f} px @ ({x:.1f}, {y:.1f}) · '
                          f'移向参考 ({dx:+.1f}, {dy:+.1f}) px · 最大转角差 {curve["turn_error_deg"]:.1f}°</li>')
            if 'apose_deg' in s:
                angles = s['apose_deg']['delta']
                details=f'<li>肩腕连线相对水平下倾角差 · 左 {angles["l"]:+.2f}° · 右 {angles["r"]:+.2f}°</li>'+details
            viewer=lightbox(root,dest,spec,key,v)
            cards.append(f'<article><h3>{title} · IoU {s["iou_pct"]:.2f}%</h3>{viewer}'
                f'<a href="{s["overlay"]}"><img src="{s["overlay"]}" alt="轮廓差异"></a>'
                f'<p>边界 P95 {edges["p95_px"]:.2f} px · 最大 {edges["max_px"]:.2f} px '
                f'@ {edges["worst_xy"]}</p><ul>{details}</ul></article>')
        if 'change' in v:
            change = v['change']
            loss = ', '.join(change['regressed_regions']+change['regressed_points']+change['regressed_curves'])
            note = f" · IoU {change['iou_gain_pp']:+.3f} 个百分点 · 退步项 {html.escape(loss or '无')}"
        else:
            note = ''
        rows.append(f'<h2>{html.escape(v["name"])} · {v["role"]}{note}</h2><p>参考前景排除 {v["ignored_reference_pct"]:.2f}% · '+('轮廓接触画框，仅比较画内' if v['candidate']['border_contact'] else '轮廓未触框')+'</p><section>'+''.join(cards)+'</section>')
    return """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>参考轮廓对照</title><style>body{max-width:1180px;margin:auto;padding:2rem;font:16px/1.55 system-ui;color:#263d51}
section{display:flex;gap:24px;flex-wrap:wrap}article{flex:1 1 340px}svg{width:100%;max-height:55vh}label{display:block;text-align:center}input{width:60%}img{width:100%;max-height:68vh;object-fit:contain}
b{color:#ca362d}strong{color:#147dc2}h2{border-top:1px solid #ccd6df;padding-top:1rem}</style>
<h1>参考轮廓对照</h1><p>深色为重叠，<b>红色为缺少</b>，<strong>蓝色为多出</strong>，灰色为排除区。
叠图中红色为参考，蓝色为实拍，橙点为各段转角差最大处。移向参考的向量只适用于当前投影。以参考图像素计，向右、向下为正。IoU 表示可见区域交并比，不评价美术质量。点击图查看原尺寸。</p>""" + ''.join(rows) + '</html>'


def main(args):
    p=argparse.ArgumentParser(prog='dream.py compare',description=__doc__)
    p.add_argument('--profile',required=True,type=Path)
    p.add_argument('--model',type=Path,help='candidate blend to associate with this comparison')
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args(args)
    global np, Image
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        p.error('Requires NumPy and Pillow. Ask before installing missing packages.')
    try:
        spec=json.loads(a.profile.read_text(encoding='utf-8-sig'),object_pairs_hook=unique_keys)
        root=a.profile.resolve().parent
        if not spec['views'] or not spec['part'].strip():
            raise ValueError("specify a part and at least one view")
        if len(set(v['name'] for v in spec['views']))!=len(spec['views']):
            raise ValueError('duplicate view name')
        report=dict(schema='dream-compare/1',part=spec['part'],profile_sha256=digest(a.profile))
        if a.model:
            report['model_sha256']=digest(a.model)
        if not all(v.get('reference',{}).get('mask') and v.get('candidate',{}).get('mask') for v in spec['views']):
            p.error('supply a reference and candidate mask per view')
        a.out.mkdir(parents=True,exist_ok=False)
        views=report['views']=[compare(root,v,a.out,i,spec['part']) for i,v in enumerate(spec['views'],1)]
        (a.out/'index.html').write_text(page(views,spec["views"],root,a.out.resolve()),encoding='utf8')
        with (a.out/'comparison.json').open('x',encoding='utf8') as f:
            json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
        for v in views:
            c=v['candidate']
            for name,arc in c['curves'].items():
                print(v['name'],name,'max px',round(arc['max_px'],2),'move to ref px',
                      [round(x,2) for x in arc['move_to_ref_px']],'turn error deg',round(arc['turn_error_deg'],2))
            print(v['name'],v['role'],'IoU %',c['iou_pct'],'P95 px',round(c['edges']['p95_px'],3),
                  'worst xy',c['edges']['worst_xy'], 'mean landmark px',c.get('landmark_mean_px'), 'change',v.get('change',{}))
    except (OSError,ValueError,TypeError,AttributeError,KeyError,OverflowError) as e:
        p.error(str(e))
