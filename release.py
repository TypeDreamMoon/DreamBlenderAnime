"""Build a reproducible offline source bundle from an explicit allowlist."""
from pathlib import Path
import argparse,ast,hashlib,json,re,zipfile
from install import BASE_ASSETS, read_base
ROOT=Path(__file__).resolve().parent
NAMES='brief planning art-direction consistency character reference review review-loop head hair body clothing accessories geometry material uv rig weights animation secondary-motion correctives expression delivery ue lod moon-toon'.split()
TOOLS='hair_guides hair_ribbons hair_lining hair_fit hair_fit_reader hair_strips hair_preserve hair_rays hair_depth_page hair_pipeline hair_sections face_adjust face_base compare stages prepare study_bases retopo inputs workflow audit_body audit_hair audit_flow pose_targets build_panels check_front check_head check_seams dream forms inspect_rig motion motion_worker skin mannequin match_views outfits render_views studio wardrobe wardrobe_check wardrobe_motion'.split()
REFS={'moon-toon':'inputs engine','lod':'strips review','body':'form checks','character':'tools motion providers style replay retopo bases production compare origin','clothing':'checks fit refit motion','ue':'wardrobe','hair':'checks hairmesh shape card-fitting production tripo preserve fit guides','head':'details shape tools','review-loop':'rubric handoff landmarks'}
def bundle():
    allowed=['README.md','install.py','dream.py','release.py','tests/moon_toon.py','tests/hair_ribbons.py','tests/hair_fit.py','tests/hair_preserve.py','tests/tripo_hair.py','tests/face_base.py','tests/comparison.py','tests/production.py','tests/bases.py','tests/smoke.py','tests/inputs.py','tests/lod.py','tests/review_loop.py','tests/wardrobe_fixture.py','tests/fixture.py','tests/motion_fixture.py','tests/motion_smoke.py','tests/deformation_fixture.py','tests/deformation_smoke.py','.gitignore','.gitattributes']
    for name in NAMES:
        folder='skills/dream-blender-anime-'+name+'/'
        allowed.extend([folder+'SKILL.md',folder+'agents/openai.yaml'])
        allowed.extend(folder+'references/'+f+'.md' for f in REFS.get(name,'').split())
        if name in ('correctives','expression'):
            allowed.append(folder+'scripts/'+name+'.py')
        if name=='review-loop':allowed.extend([folder+'scripts/loop.py',folder+'scripts/probe_helper.py'])
        if name=='moon-toon':allowed.append(folder+'scripts/check_maps.py')
        if name=='lod':allowed.append(folder+'scripts/plan_strips.py')
        if name=='rig':allowed.append(folder+'scripts/scan_twist.py')
        if name=='character':
            allowed.extend(folder+'examples/'+k+'.json' for k in ('base','cardigan','rows','utility','compare-face','compare-apose'))
            allowed.extend(folder+'tools/'+t+'.py' for t in TOOLS)
    allowed.extend(BASE_ASSETS)
    entries={}
    for name in allowed:
        path=ROOT/name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):raise ValueError(name)
        if name in BASE_ASSETS:
            entries[name] = read_base(name, ROOT)
            continue
        s=path.read_text(encoding='utf-8-sig')
        if path.suffix=='.py':ast.parse(s)
        if path.suffix=='.json':json.loads(s)
        if path.name=='SKILL.md' and ('name: '+path.parent.name+'\n') not in s:raise ValueError('name mismatch '+name)
        if path.suffix=='.yaml' and '$'+path.parents[1].name+' ' not in s:raise ValueError('prompt mismatch '+name)
        if path.suffix=='.md':
            for target in re.findall(r'\]\(([^)#]+)(?:#[^)]*)?\)',s):
                linked=(path.parent/target).resolve().relative_to(ROOT).as_posix()
                if linked not in allowed and not any(n.startswith(linked+'/') for n in allowed):
                    raise ValueError('unbundled link '+name+' '+target)
        if re.search(r'(?i)(?:\b[a-z]:[/\\]|/(?:Users|home)/[\w. -]+/)',s):raise ValueError('local path '+name)
        entries[name]=s.encode('utf-8')
    return entries
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    f=p.parse_args().out
    contents=bundle()
    f.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(f,'x') as z:
        for name,value in sorted(contents.items()):
            info=zipfile.ZipInfo('DreamBlenderAnime/'+name)
            info.compress_type=zipfile.ZIP_DEFLATED
            info.create_system=3
            info.external_attr=0o100644<<16
            z.writestr(info,value)
    with zipfile.ZipFile(f) as z:
        if z.testzip() or len(z.infolist())!=len(contents):raise RuntimeError('bad archive')
    print(len(contents),'files',hashlib.sha256(f.read_bytes()).hexdigest(),f)
