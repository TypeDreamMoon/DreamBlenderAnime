"""Body-relative A-pose garment drafting. Input is a neck-to-foot mesh, not a silhouette."""
import json
from forms import *
from mannequin import SKIN

def snapshot(job):
    path=job['input']
    if path.lower().endswith('.obj'):
        vertices,faces=[],[]
        with open(path,encoding='utf-8-sig') as f:
            for line in f:
                a=line.split('#',1)[0].split()
                if not a:continue
                if a[0]=='v':
                    x,y,z=map(float,a[1:4])
                    vertices.append((x,-z,y) if job['axis']=='Y' else (x,y,z))
                elif a[0]=='f':
                    ids=[int(i.split('/')[0]) for i in a[1:]]
                    if any(i==0 or not -len(vertices)<=i<=len(vertices) for i in ids):raise ValueError('invalid OBJ index')
                    faces.append([i-1 if i>0 else len(vertices)+i for i in ids])
    else:
        ob=bpy.context.scene.objects.get(job['body'])
        if not ob or ob.type!='MESH':raise ValueError('body must name one scene mesh')
        ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        vertices=[tuple(ev.matrix_world@v.co) for v in ev.data.vertices]
        faces=[tuple(p.vertices) for p in ev.data.polygons]
    if len(vertices)<300 or not faces:raise ValueError('expected a full neck-to-foot A-pose mesh')
    a=np.asarray(vertices,float)
    extent=np.ptp(a,axis=0)
    origin=np.array([*(a.min(0)+extent/2)[:1],0,a[:,2].min()])
    scale=extent[2]/1410
    if not np.isfinite(a).all() or scale<=0 or not .53<extent[0]/extent[2]<1.04 or not .08<extent[1]/extent[2]<.32:
        raise ValueError('check axes, scale and A-pose; use neck-to-foot, arms down 35-50 degrees')
    neck=a[a[:,2]>origin[2]+scale*1360]
    if not len(neck) or np.ptp(neck[:,0])>scale*137:raise ValueError('exclude head and accessories')
    origin[1]=np.median(neck[:,1])
    # Keep only a geometric fitting copy, never rewrite the source scene.
    bpy.ops.wm.read_factory_settings(use_empty=True)
    d=Draft(job['settings'],scale,origin)
    mesh=bpy.data.meshes.new('Fit snapshot')
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    if mesh.validate():raise ValueError('invalid input topology')
    mesh.materials.append(d.mat('B6A8A3'))
    mesh.polygons.foreach_set('use_smooth',np.ones(len(faces),bool))
    ob=bpy.data.objects.new('Fit.Body',mesh)
    d.layer('Fitting').objects.link(ob)
    return d,(a-origin)/scale

def fit(d,pts):
    cfg=d.cfg
    style=cfg['style']
    long=style=='trench'
    casual=style in ('cardigan','utility')
    ease=cfg['ease_mm']+(8 if casual else 0)
    main,light,accent=map(cfg.get,('fabric_color','trim_color','accent_color'))
    top=light if style=='sailor' else main
    second=main if style=='sailor' else light
    dark='262637'
    def section(z,w,r,cy,maxx):
        q=pts[(abs(pts[:,2]-z)<24)&(abs(pts[:,0])<maxx)]
        if len(q)<6:return [z,w+ease,r+ease,cy]
        y0,y1=q[:,1].min(),q[:,1].max()
        cy=(y0+y1)*.5
        w=max(w,abs(q[:,0]).max())
        r=max(r,(y1-y0)*.5)
        factor=min(1.24,max(1,np.max(np.hypot(q[:,0]/w,(q[:,1]-cy)/r))))
        return [z,w*factor+ease,r*factor+ease,cy]
    rows=[section(*r) for r in [(1340,50,50,0,55),(1322,84,59,1,98),(1300,143,76,0,133),(1266,144,87,-6,142),(1220,119,99,-13,117),(1176,108,94,-16,112),(1110,91,79,-18,111),(1056,88,75,-19,121)]]
    hip=section(905,143,95,-9,182)
    def bottom(z,w,r):return [z,max(w,hip[1]),max(r,hip[2]),hip[3]]
    hem=1056-(555 if long else (236 if casual else 298))*cfg['length']
    bell=cfg['hem_flare']
    skirt=[rows[-2],rows[-1],section(990,119,87,-12,156),hip,bottom(min(hem+45,(hem+905)*.5),201*bell,123),bottom(hem,212*bell,127)]
    if long:
        rows+=skirt[2:]
    elif casual:
        rows+=skirt[2:]
    else:
        w,r,y=rows[-1][1:]
        d.rings('Pleated skirt','Outfit',[[1058,w-5,r-5,y],[1032,w-3,r-4,y],*skirt[2:]],main,m=128,pleats=.046,thick=2)
        rows += [[1034,w+18,r+14,y],[1024,w+22,r+18,y]]
    d.rings('Bodice','Outfit',rows,top,m=48,thick=2)
    # Sample the actual subdivided front for button lines and trim.
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    bpy.context.view_layer.update()
    cloth=next(o for o in d.layers['Outfit'].objects if o.name=='Bodice')
    tree=BVHTree.FromObject(cloth,bpy.context.evaluated_depsgraph_get())
    def front(x,z):
        src=Vector(d.origin+np.array([x,-450,min(max(z,rows[-1][0]+.8),1339)])*d.scale)
        hit=tree.ray_cast(src,Vector((0,1,0)))[0]
        if hit:return (hit.y-d.origin[1])/d.scale-1.7
        w,r,y=[np.interp(z,[q[0] for q in rows[::-1]],[q[k] for q in rows[::-1]]) for k in (1,2,3)]
        return y-r*np.sqrt(max(.04,1-(x/w)**2))-2
    def panel(name,pairs,color,offset=0):
        grid=[]
        borders=np.concatenate([np.linspace(a,b,8,endpoint=False) for a,b in zip(pairs,pairs[1:])]+[np.array([pairs[-1]])])
        for pair in borders:
            grid.append([[x,front(x,z)-offset*.52,z] for x,z in np.linspace(*pair,9)])
        d.patch(name,'Outfit',grid,color,thick=1,sub=0)
    for s in (-1,1):
        suf='.L' if s==1 else '.R'
        # Estimate arm stations by projection onto the shoulder-to-wrist axis.
        q=pts[pts[:,0]*s>121].copy()
        q[:,0]*=s
        station=(q[:,0]-120+1273-q[:,2])*.7071
        samples=[]
        for t in [72,160,238,315,395]:
            p=q[abs(station-t)<28]
            ref=np.array([120+.716*t,-.035*t,1273-.68*t])
            p=p[np.linalg.norm(p-ref,axis=1)<84]
            if len(p)<4:
                samples.append([*ref,40 if t<320 else 28])
                continue
            mid=(p.max(0)+p.min(0))*.5
            radius=min(57,max(26,np.hypot((p[:,0]-mid[0]+p[:,2]-mid[2])*.7071,p[:,1]-mid[1]).max()))
            samples.append([*mid,radius])
        slack=10 if casual else 4
        guide=[[s*74,0,1270,23,33],[s*98,0,1279,44+ease,54+ease],[s*120,0,1273,55+ease,58+ease]]
        for i,(x,y,z,r) in enumerate(samples):
            rad=max(36,r)+ease+slack
            guide.append([s*x,y,z,rad,rad])
        shape=cfg.get('shoulder_shape','auto')
        if shape=='tailored' or (shape=='auto' and style in ('sailor','trench')):
            # Keep the cap turn near the shoulder. Estimate length from this arm.
            x1,y1,z1,r1,d1=guide[3]
            guide[:3]=[[s*84,0,1274,30,39],[s*109,0,1270,48+ease,53+ease],
                       [s*122,0,1267,50+ease,56+ease],
                       [.69*s*122+.31*x1,.31*y1,.69*1267+.31*z1,48+ease,52+ease]]
            guide[4][3]=max(37+ease,guide[4][3]*.95)
        d.tube('Sleeve'+suf,'Outfit',guide,top,m=32,thick=2)
        x,y,z,w,r=guide[-1]
        d.tube('Cuff'+suf,'Outfit',[(x+s*t,y,z-t,w+3,r+3) for t in (-14,-13,7,8)],second if not long else top,m=32,thick=2)
        if style=='sailor':
            panel('Sailor collar'+suf,[[(s*40,1338),(s*104,1310)],[(s*34,1293),(s*93,1272)],[(s*18,1254),(s*65,1240)],[(0,1210),(s*10,1200)]],main,4)
            panel('Braid'+suf,[[(s*90,1313),(s*96,1312)],[(s*82,1277),(s*88,1276)],[(s*54,1246),(s*60,1244)],[(0,1210),(s*6,1206)]],light,7)
            panel('Scarf'+suf, [[(s*1,1214),(s*20,1210)],[(s*6,1178),(s*27,1177)],[(s*18,1111),(s*34,1132)]],accent,8)
        elif long:
            panel('Lapel'+suf,[[(s*41,1339),(s*79,1314)],[(s*31,1280),(s*102,1266)],[(s*20,1246),(s*66,1255)],[(s*18,1243),(s*89,1217)],[(-s*18,1148),(-s*12,1143)]],main,6)
        elif style=='utility':
            panel('Chest pocket'+suf,[[(s*25,1221),(s*85,1221)],[(s*26,1185),(s*86,1185)],[(s*26,1159),(s*81,1159)]],dark,4)
        if casual or long:
            panel('Pocket'+suf,[[(s*71,963),(s*119,958)],[(s*76,930),(s*124,925)],[(s*82,max(871,hem+12)),(s*130,max(870,hem+11))]],main,6)
    if style=='sailor':
        d.oval('Knot','Details',(0,front(0,1210)-11,1210),(16,12,15),accent)
        flap=[]
        for z,w,r,cy in rows[1:6]:
            xs=np.linspace(-min(92,w*.82),min(92,w*.82),18)
            flap.append([[x,cy+(r+5)*np.sqrt(1-(x/(w+7))**2),z] for x in xs])
        d.sheet('Back flap','Outfit',flap,main,wrap=False,flip=True,thick=2)
    if style=='cardigan':
        panel('Placket',[ [(-w,z),(w,z)] for w,z in [(41,1335),(31,1280),(22,1220),(12,1150),(12,1105),(12,1050),(12,990),(12,905),(13,hem+1)]],light,5)
    if style=='utility':
        d.rings('Stand collar','Outfit',[(1387,64,65),(1350,61,64),(1337,78,72)],main,thick=4)
        panel('Zipper',[[(-4,z),(4,z)] for z,*_ in rows],dark,4)
    if long:
        d.rings('Belt','Details',[(z,rows[7][1]+9,rows[7][2]+10,rows[7][3]) for z in (1086,1084,1048,1046)],dark,thick=3)
    if style in ('trench','cardigan'):
        for x in ([-47,47] if long else [0]):
            for z in (1160,1100,1000,926,856):
                d.oval('Button','Details',(x,front(x,z)-4,z),(10,5,10),dark)
    for s in (-1,1):
        # Lower section guides are independent of coat pattern.
        leg=[]
        for z,w,r in [(416,44,48),(409,45,49),(360,44,52),(314,42,48),(205,31,33),(119,24,29),(92,31,38)]:
            q=pts[(s*pts[:,0]>0)&(abs(pts[:,2]-z)<25)]
            if len(q):
                center=(q.min(0)+q.max(0))/2
                w,r=np.maximum([w,r],np.ptp(q[:,:2],axis=0)*.5)
                x,y=center[:2]
            else:x,y=s*(111-z*.04),1
            leg.append((z,w+6,r+6,y,x))
        d.rings('Sock','Footwear',leg,dark,thick=1)
        foot=pts[(s*pts[:,0]>0)&(pts[:,2]<80)]
        x,y=(foot.min(0)+foot.max(0))[:2]/2
        w,r=np.maximum([43,104],np.ptp(foot[:,:2],axis=0)*.5)+8
        def shoe(name,sections,c):
            a=np.arange(48)*pi/24
            roundbox=lambda v:np.sign(v)*abs(v)**.60
            d.sheet(name,'Footwear',[np.stack([x+w*wide*roundbox(np.sin(a)),y+r*(shift-deep*roundbox(np.cos(a))),np.full(48,z)],1) for z,wide,deep,shift in sections],c)
        shoe('Shoe',[(117,.78,.4,.51),(94,.88,.49,.5),(70,.94,.91,.06),(55,1.08,1.1,0),(16,1.1,1.09,0),(7,1,1.05,0)],'443544')
        shoe('Sole',[(19,1.08,1.08,0),(16,1.14,1.12,0),(-4,1.15,1.12,0),(-5,1.1,1.09,0),(-5,.01,.01,0)],dark)
    return {'bodice_normalized_mm':rows,'draft_unit_in_scene':d.scale,'origin':d.origin.tolist()}
