"""No external Python packages. Use a fresh output folder."""
import argparse,json,subprocess,sys,os,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--blender',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
a=p.parse_args()
target=a.out.resolve()
target.mkdir(parents=True,exist_ok=False)
env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',BLENDER_BIN=str(a.blender.resolve()),CODEX_HOME=str(target/'isolated'))
def cmd(*args,fail=False):
    done=subprocess.run(list(map(str,args)),cwd=target,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if (done.returncode!=0)!=fail:
        raise RuntimeError(str(args)+'\n'+done.stdout.decode('utf-8','replace')[-2800:])
    print('OK',args[-1],flush=True)
    return done.stdout.decode('utf-8','replace')
def py(*args,**opts):return cmd(sys.executable,'-B',*args,**opts)
def blender(script,*args,scene=None):
    start=[a.blender.resolve(),'--background','--factory-startup','--disable-autoexec']
    if scene:start.append(scene)
    return cmd(*start,'--threads','4','--python-exit-code','9','-P',tools/script,'--',*args)
def data(path):return json.loads((target/path).read_text(encoding='utf-8'))
def digest(path):return hashlib.sha256((target/path).read_bytes()).digest()
py(ROOT/'install.py')
assert 'unchanged 26' in py(ROOT/'install.py')
py(ROOT/'tests/review_loop.py')
cmd(a.blender.resolve(),'--background','--factory-startup','--disable-autoexec',
    '--python-exit-code','9','-P',ROOT/'tests/lod.py')
skills=target/'isolated'/'skills'
assert json.loads(py(skills/'dream-blender-anime-moon-toon/scripts/check_maps.py','--template'))['maps']
tools=skills/'dream-blender-anime-character'/'tools'
cli=tools/'dream.py'
flow=tools/'workflow.py'
py(flow,'plan','--file','CHARACTER.md','--name','Example','--outfit','A')
py(flow,'plan','--file','CHARACTER.md','--name','Example','--outfit','B',fail=True)
py(flow,'log','--file','CHARACTER.md','--outfit','B','--stage','Fit','--status','Review','--evidence','one','--next','two')
assert 'one' in (target/'CHARACTER.md').read_text(encoding='utf8')
py(cli,'doctor')
py(cli,'demo','--out','demo','--size','512','--overlaps')
assert not data('demo/audit.json')['summary']['missing_uv']
for view in ['front','side','turn','back']:assert (target/'demo'/(view+'.png')).stat().st_size>1000
scene=target/'demo/character.blend'
saved=digest(scene)
# Rebuild a stock draft in a second directory from settings alone.
import shutil
source = target/'portable'
source.mkdir()
shutil.copyfile(target/'demo/settings.json', source/'settings.json')
(source/'steps.md').write_text('demo --config settings.json --size 512 --overlaps', encoding='utf-8')
py(cli,'inputs','pin',source/'inputs.json','--source','settings.json','--recipe','steps.md')
moved = target/'second location'
shutil.copytree(source, moved)
py(cli,'inputs','check',moved/'inputs.json')
py(cli,'demo','--config',moved/'settings.json','--out','replay','--size','512','--overlaps')
assert data('demo/settings.json') == data('replay/settings.json')
assert data('demo/pattern.json') == data('replay/pattern.json')
def structure(folder):
    report = data(folder+'/audit.json')
    return {k: (m['vertices'], m['triangles'], m['evaluated_triangles'], m['uv'])
            for k,m in report['meshes'].items()}
assert structure('demo') and structure('demo') == structure('replay')
from struct import unpack
w,h=unpack('>II',(target/'demo/front.png').read_bytes()[16:24])
probe=dict(size=[w,h],probes=[dict(edge='top',name='center',at=[w//2],range=[0,h-1])])
(target/'profile.json').write_text(json.dumps(probe),encoding='utf8')
blender(flow,'contour','--profile','profile.json','--ref','demo/front.png','--before','demo/front.png','--after','demo/front.png','--out','compare.json')
assert data('compare.json')['groups'][0]['new']['mae']==0
# Known 8-bit triplet on a single row catches accidental gamma and vertical flips.
import zlib
from struct import pack
def chunk(t,p):
    return pack('>I',len(p))+t+p+pack('>I',zlib.crc32(t+p))
rgb=bytes([150,143,157])
rows=b''.join(bytes([0])+(rgb if y==1 else bytes([148,147,147]))*3 for y in range(5))
(target/'probe.png').write_bytes(bytes.fromhex('89504e470d0a1a0a')+chunk(b'IHDR',pack('>IIBBBBB',3,5,8,2,0,0,0))
                                  +chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b''))
color=dict(size=[3,5],probes=[dict(edge='top',name='color',at=[1],range=[0,4],run=1,rgb=[[v,v] for v in rgb])])
(target/'color.json').write_text(json.dumps(color),encoding='utf8')
blender(flow,'contour','--profile','color.json','--ref','probe.png','--before','probe.png','--after','probe.png','--out','measured.json')
assert data('measured.json')['groups'][0]['points'][0]['ref']==1
py(cli,'demo','--out','demo',fail=True)
py(cli,'outfit','--input',scene,'--out','bad',fail=True)
py(cli,'outfit','--input',scene,'--body','Head','--out','wrong','--views','none',fail=True)
py(tools/'match_views.py',tools.parent/'examples/rows.json')
profile={'ref':'synthetic','size':[100,120],'center_x':0,'body':'Body','chin':'Face','crown':['Face'],
         'hand_region':1,'exclude_regions':[1],'rows':{'crown':0,'sole':100,'chin':20,'fingertip':48,'crotch':50},'half_widths':{'40':20}}
model={'Body':{'v':[[-2,0,0],[-2,0,8],[2,0,8],[2,0,0],[0,0,5],[-4,0,5.2],[-4,0,6],[4,0,6],[4,0,5.2]],
          'f':[[0,1,2,3,4],[1,5,6],[2,7,8]],'region':[0,1,1]},'Face':{'v':[[0,0,10],[0,0,8]]}}
for name,obj in [('ref',profile),('model',model)]: (target/(name+'.json')).write_text(json.dumps(obj),encoding='utf-8')
assert json.loads(py(tools/'check_front.py','--profile','ref.json','model.json'))['models'][0]['mean_abs_halfwidth_px']==0
blender('audit_body.py','--body','Core','--frames','1:2',scene=scene)
blender('check_head.py','--head','Head','--output',target/'head.json',scene=scene)
blender('audit_hair.py','--hair','Fringe*','--against','Head','--report',target/'hair.json',scene=scene)
blender('render_views.py','--frame','Head','--size',256,'--view',0,0,'--output',target/'first',scene=scene)
blender('render_views.py','--reuse',target/'first/views.json','--output',target/'next',scene=scene)
assert digest(scene)==saved
for fmt in ('glb','fbx'):
    py(cli,'export','--input',scene,'--format',fmt,'--views','none','--outfit-only','--out',fmt)
    blender(ROOT/'tests/fixture.py','load',target/fmt/('character.'+fmt))
fixture=target/'seam.blend'
blender(ROOT/'tests/fixture.py',fixture)
blender(ROOT/'tests/fixture.py','pose',tools,scene=fixture)
flow_args=['--mesh','Left','--frames',1,2,'--report',target/'turn.json']
blender('audit_flow.py',*flow_args,'--chain',0,1,2,scene=fixture)
measured=data('turn.json')['samples']
assert len(measured)==2 and all(abs(f['max_turn_deg']-90)<1e-6 and f['min_length_ratio']==1 for f in measured)
invalid=cmd(a.blender.resolve(),'-b','--factory-startup','--disable-autoexec',fixture,'--python-exit-code','9',
            '-P',tools/'audit_flow.py','--','--mesh','Left','--frames',1,2,'--chain',0,2,3,
            '--report',target/'invalid.json',fail=True)
assert 'not an evaluated edge' in invalid and not (target/'invalid.json').exists()
blender('check_seams.py','--pair','Left','Right','--frames',1,2,'--expect-edges',1,'--max-gap-mm',.001,scene=fixture)
# The gap already exists when measurement starts. Pair at rest, outside the sample.
seam_args=['--pair','Left','Right','--bind-frame',1,'--frames',3,3,'--expect-edges',1]
report=blender('check_seams.py',*seam_args,scene=fixture)
matched=json.loads(next(x.split('SEAM_REPORT ',1)[1] for x in report.splitlines() if 'SEAM_REPORT ' in x))
assert matched['bind_frame']==1 and matched['frames']==[3,3]
assert matched['pairs'][0]['matched_vertices']==2
assert matched['pairs'][0]['angle_deg']['max']<.001
gap=matched['pairs'][0]['gap_mm']
assert gap['frame']==3 and abs(gap['max']-3)<.001
failed=cmd(a.blender.resolve(),'-b','--factory-startup','--disable-autoexec',fixture,'--python-exit-code',9,
           '-P',tools/'check_seams.py','--',*seam_args,'--max-gap-mm',1,fail=True)
assert 'gap_mm exceeded' in failed
scaled=blender('check_seams.py',*seam_args,'--mm-per-unit',500,scene=fixture)
calibrated=json.loads(next(x.split('SEAM_REPORT ',1)[1] for x in scaled.splitlines() if 'SEAM_REPORT ' in x))
assert calibrated['mm_per_unit']==500
assert abs(calibrated['pairs'][0]['gap_mm']['corner_median_at_peak']-1.5)<.001
invalid=cmd(a.blender.resolve(),'-b','--factory-startup','--disable-autoexec',fixture,'--python-exit-code',9,
            '-P',tools/'check_seams.py','--',*seam_args,'--mm-per-unit','nan',fail=True)
assert 'finite positive' in invalid
blender('inspect_rig.py','--frames',1,2,'--output',target/'motion.json',scene=fixture)
assert data('motion.json')['Left']['frames']['2']['max_world_displacement']>.99
py(cli,'audit','--input',fixture,'--overlaps','--views','none','--out','scan')
meshes=data('scan/audit.json')['meshes']
assert meshes['Stacked']['overlap_pairs']>=2 and meshes['Partial']['overlap_pairs']>0 and meshes['Right']['overlap_pairs']==0,meshes
# Join just the independent mannequin parts in a new test fixture, preserving world positions.
bridge=target/'body.py'
bridge.write_text("""import bpy,sys
bpy.ops.object.select_all(action='DESELECT')
for o in bpy.data.collections['Dream.Body'].objects:o.select_set(True)
bpy.context.view_layer.objects.active=bpy.data.objects['Core']
bpy.ops.object.join()
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
""",encoding='utf-8')
blender(bridge,target/'body.blend',scene=scene)
py(cli,'outfit','--body','Core','--input','body.blend','--style','trench','--out','trial','--views','front','--size',384)
assert data('trial/audit.json')['draft']=='outfit'
assert digest(scene)==saved
py(ROOT/'tests/motion_smoke.py','--blender',a.blender.resolve(),'--out',target/'dynamic')
py(ROOT/'tests/deformation_smoke.py','--blender',a.blender.resolve(),'--out',target/'deformation')
# A 2 mm helper offset at half weight contributes 1 mm with an unchanged chain.
fixture=target/'helper_fixture.py'
fixture.write_text("""import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.object.armature_add(enter_editmode=True)
arm=bpy.context.object
bones=arm.data.edit_bones
bones[0].name='root'
for name,z in [('mid',1),('end',2),('tip',1)]:
    b=bones.new(name)
    b.head=(0,0,z)
    b.tail=(0,0,z+1)
    b.parent=bones['root']
bpy.ops.object.mode_set(mode='OBJECT')
arm.pose.bones['tip'].driver_add('location',0).driver.expression='0.002*(frame-1)'
bpy.ops.mesh.primitive_plane_add()
body=bpy.context.object
body.name='Probe'
body.modifiers.new('Skin','ARMATURE').object=arm
for n in ('mid','tip'):
    body.vertex_groups.new(name=n).add([0],0.5,'REPLACE')
""",encoding='utf-8')
helper=skills/'dream-blender-anime-review-loop'/'scripts'/'probe_helper.py'
cmd(a.blender.resolve(),'-b','--factory-startup','--disable-autoexec','--python-exit-code','9',
    '-P',fixture,'-P',helper,'--','--mesh','Probe','--helper','tip','--chain','root','mid','end',
    '--frames','1','1.5','2','--mm-per-bu','1000','--out','tip.json')
samples=data('tip.json')['samples']
assert len(samples)==3 and all(abs(s['peak_mm']-v)<0.001 for s,v in zip(samples,(0,.5,1)))
assert samples[-1]['vertex']==0 and samples[-1]['weight']==.5
# No scene saves in the preflight. Include hidden children and reject stale outputs.
blender(ROOT/'tests/wardrobe_fixture.py',target)
source_hash,target_hash=digest('clothes.blend'),digest('latest.blend')
wardrobe=(cli,'wardrobe-check','--input','clothes.blend','--body','Body','--target','latest.blend',
          '--target-body','Next','--collection','Coat','--mesh','Sleeve','--out','preflight')
py(*wardrobe)
report=data('preflight/wardrobe-check.json')
stats=report['summary']
assert stats['garments']==2 and stats['missing_uv']==1 and not stats['body_index_matches']
assert stats['unweighted_vertices']==1 and stats['nonunit_vertices']==3
assert stats['missing_bones']==['cuff'] and stats['added_bones']==['other']
assert stats['rest_deltas']['root']['angle_deg']>1 and stats['used_chains_to_check']==['arm','cuff']
assert stats['driver_input_review']['missing_target']==1 and stats['with_shape_keys']==1
orphan=next(p for p in report['parts'] if p['name']=='Jacket')['orphan_channels'][0]
assert orphan['driver_type']=='AVERAGE' and not orphan['literal_zero']
assert orphan['shape']['max_local_bu']==.125 and orphan['shape']['nonzero_vertices']==1
assert report['source']['sha256']==source_hash.hex() and report['target']['sha256']==target_hash.hex()
assert digest('clothes.blend')==source_hash and digest('latest.blend')==target_hash
py(*wardrobe,fail=True)
py(*wardrobe[:-2],'--collection','Unknown','--out','no-garment',fail=True)
assert not (target/'no-garment').exists()
motion_check=(cli,'wardrobe-motion','--input','clothes.blend','--mesh','Body','--mesh','Flap',
              '--range',2,3,'--reference',1,'--out','drift')
py(*motion_check)
drift=data('drift/wardrobe-motion.json')
assert drift['source_sha256']==digest('clothes.blend').hex()==source_hash.hex()
stable,flap=drift['parts']['Body'],drift['parts']['Flap']
assert stable['index_check']=='stable' and stable['changing_channels']==['Lift']
assert abs(stable['reference']['channels']['Lift']-.2)<1e-5
assert abs(stable['samples'][1]['channels']['Lift']-.7)<1e-5
assert flap['changed_frames']==[2] and flap['index_check']=='review'
assert flap['modifier_modes_differ']==['Detail']
py(*motion_check,fail=True)
py(*motion_check[:-2],'--mesh','Missing','--out','invalid-mesh',fail=True)
assert not (target/'invalid-mesh').exists()
probe=skills/'dream-blender-anime-hair'/'SKILL.md'
with probe.open('a',encoding='utf-8') as f:f.write('\nTest local edit\n')
py(ROOT/'install.py',fail=True)
py(ROOT/'install.py','--upgrade',fail=True)
assert 'Test local edit' in probe.read_text(encoding='utf-8')
print('ALL CHECKS PASSED')
