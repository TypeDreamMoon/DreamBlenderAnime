"""Collect project leads and exercise the packaged humanoid references before modeling."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SKIP = {'node_modules', 'binaries', 'intermediate', 'saved', 'deriveddatacache',
        'dist', 'build', '__pycache__', 'venv', 'cache', 'output', 'target'}
TOPICS = {
    'rig': r'骨骼|骨架|重定向|蒙皮|skeleton|retarget|rigging|bone[_ -]?(?:map|chain|hierarchy)',
    'art': r'美术|角色与|造型|表情|角色设定|character|art.direction|style.guide',
    'render': r'角色材质|角色渲染|渲染管线|moontoon|face\s*sdf|shader\s*model',
    'target': r'技术规范|交付|验收|导入|面数|预算|export|budget|\blod\b|pipeline',
}
ARCHIVE = re.compile(r'旧版|存档|归档|废弃|obsolete|archive|backup|deprecated', re.I)
KEYS = {k:re.compile(v, re.I) for k,v in TOPICS.items()}


def linked(path):
    return path.is_symlink() or bool(getattr(path.lstat(), 'st_file_attributes', 0)
                                    & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def moon_toon_declaration(path):
    """Check the descriptor, without loading the plugin or assuming runtime use."""
    if path.stat().st_size > 2_000_000:
        return 'unknown'
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        plugins = data.get('Plugins', [])
        if not isinstance(plugins, list):
            return 'unknown'
        flags = [p.get('Enabled') for p in plugins if p.get('Name','').casefold()=='moontoon']
    except (ValueError, AttributeError, TypeError, RecursionError):
        return 'unknown'
    if not flags:
        return 'unlisted'
    if len(flags)!=1 or type(flags[0]) is not bool:
        return 'unknown'
    return 'enabled' if flags[0] else 'disabled'


def discover(root, name, out):
    matches, skipped, targets = [], [], []
    heading = re.compile(r'^#{1,6}\s*' + re.escape(name) + r'(?:$|[\s·（(｜|])', re.I)
    def on_error(exc):
        skipped.append(Path(exc.filename).relative_to(root).as_posix())

    for parent, dirs, files in os.walk(root, onerror=on_error):
        here = Path(parent)
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d.lower() not in SKIP
                         and here / d != out and not linked(here / d))
        for filename in sorted(files):
            p = here / filename
            suffix = p.suffix.lower()
            if filename.startswith('.') or suffix not in {'.md','.txt','.rst','.json','.py','.yaml','.yml','.uproject'}:
                continue
            rel = p.relative_to(root).as_posix()
            hits = {k:[] for k,pattern in KEYS.items() if pattern.search(p.stem)}
            if name.casefold() in p.stem.casefold():
                hits['character'] = []
            if filename.lower() in ('readme.md','agents.md'):
                hits['entry'] = []
            try:
                if linked(p) or not p.is_file():
                    continue
                if suffix == '.uproject':
                    targets.append(dict(file=rel, moon_toon=moon_toon_declaration(p),
                                        historical=bool(ARCHIVE.search(rel))))
                    continue
                if suffix in {'.md','.rst','.txt'}:
                    if p.stat().st_size > 2_000_000:
                        skipped.append(rel)
                    else:
                        with p.open(encoding='utf-8-sig') as stream:
                            for n,line in enumerate(stream,1):
                                for k,pattern in KEYS.items():
                                    if pattern.search(line) and len(hits.get(k,[])) < 4:
                                        hits.setdefault(k,[]).append(n)
                                if heading.search(line.strip()) and len(hits.get('section',[])) < 4:
                                    hits.setdefault('section',[]).append(n)
                                if name.casefold() in line.casefold() and len(hits.get('character',[])) < 4:
                                    hits.setdefault('character',[]).append(n)
            except (OSError, UnicodeError):
                skipped.append(rel)
            if hits:
                strong = bool(KEYS['rig'].search(p.stem))
                rank = (0 if strong and 'character' in hits else 1 if 'section' in hits
                        else 2 if strong else 3 if 'character' in hits else 4 if 'rig' in hits else 5)
                matches.append(dict(file=rel, lines=hits, rank=rank, historical=bool(ARCHIVE.search(rel))))
    matches.sort(key=lambda item:(item['historical'], item['rank'], item['file']))
    return dict(root=root.name, candidates=matches, render_targets=targets, unreadable_or_large=skipped)


def candidates(given):
    if given:
        yield Path(given).expanduser()
        return
    for source in (os.getenv('BLENDER_BIN'), shutil.which('blender')):
        if source:
            yield Path(source).expanduser()
    if os.name == 'nt':
        import ctypes
        import string
        drive = ctypes.windll.kernel32.GetDriveTypeW
        drive.argtypes = [ctypes.c_wchar_p]
        roots = [Path(os.environ[k]) for k in ('ProgramFiles','ProgramW6432') if k in os.environ]
        roots += [Path(d+':/Program Files') for d in string.ascii_uppercase if drive(d+':'+chr(92)) == 3]
        for root in dict.fromkeys(roots):
            for vendor in ('Blender','Blender Foundation'):
                for pattern in ('[0-9]*/blender.exe','Blender [0-9]*/blender.exe'):
                    yield from sorted((root/vendor).glob(pattern), reverse=True)
    else:
        yield Path('/Applications/Blender.app/Contents/MacOS/Blender')
        yield from sorted(Path('/opt').glob('blender-*/blender'), reverse=True)
        yield Path('/usr/bin/blender')


def compatible(given):
    seen = set()
    for exe in candidates(given):
        if not exe.is_file() or exe.resolve() in seen:
            continue
        seen.add(exe.resolve())
        try:
            v = subprocess.run([str(exe.resolve()), '--version'], capture_output=True,
                               text=True, errors='replace', timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            continue
        match = re.search(r'(?m)^Blender (\d+)\.(\d+)(?:\.(\d+))?', v.stdout)
        if not v.returncode and match:
            version = tuple(map(int,match.groups('0')))
            if version >= (5,2,0):
                return str(exe.resolve())
            print('Too old for the packaged bases:', match.group(0), flush=True)
    raise SystemExit('No compatible Blender 5.2+ found. Project leads saved. '
                     'Pass --blender to select a compatible executable. Base study pending.')


def main():
    p = argparse.ArgumentParser(prog='dream.py prepare',description=__doc__)
    p.add_argument('--project', type=Path, action='append', required=True, help='allowed root, repeatable')
    p.add_argument('--name', required=True, help='character name in reference documents')
    p.add_argument('--out', type=Path, required=True, help='new subdirectory of your character directory')
    p.add_argument('--blender', help='pin a specific executable, no fallback')
    p.add_argument('--no-views', action='store_true', help='inspect data only, visual review remains pending')
    p.add_argument('--part', choices=('both','body','face'), default='both')
    a = p.parse_args(sys.argv[2:])
    print('开工先查原设。缺少关键视图且未约定时，先问能否优先按原设生图。'
          '不要自行画 SVG 代替原设。“从头制作”可从内置凛面部副本捏改。',flush=True)
    roots = list(dict.fromkeys(item.expanduser().resolve() for item in a.project))
    out = a.out.resolve()
    if not a.name.strip() or any(not path.is_dir() or path.parent == path for path in roots):
        p.error('provide a name and project directories, not entire disks')
    if out.exists() or a.out.is_symlink():
        p.error('choose a new directory')
    out.mkdir(parents=True)
    projects = [discover(root,a.name,out) for root in roots]
    with (out/'sources.json').open('x',encoding='utf-8') as f:
        json.dump(dict(name=a.name, projects=projects),f,ensure_ascii=False,indent=2)
    for root, project in zip(roots, projects):
        print('Read the relevant originals. Candidates in',root.name,flush=True)
        for entry in project['render_targets']:
            if entry['historical']:
                continue
            print(entry['file'], 'MoonToon declaration:', entry['moon_toon'])
            if entry['moon_toon']=='enabled':
                print('核实本角色目标材质。使用 MoonToon 时先读 dream-blender-anime-moon-toon/SKILL.md，'
                      '先交底色与遮罩，光影留到目标引擎。')
        if not any('rig' in i['lines'] and not i['historical'] for i in project['candidates']):
            print('No current rig lead found here. Check other roots. This is not evidence of no standard.')
        for item in project['candidates'][:8]:
            print('  ',item['file'],item['lines'],flush=True)
        if project['unreadable_or_large']:
            print('Partial scan, skipped files:',len(project['unreadable_or_large']))
    from stages import template
    template(out,a.name)
    exe = compatible(a.blender)
    parts = ['Body','Face'] if a.part=='both' else [a.part.title()]
    print('Inspecting bases with',exe,flush=True)
    subprocess.run([exe,'-b','--factory-startup','--disable-autoexec','--threads','4',
                    '--python-exit-code','9','-P',str(HERE/'study_bases.py'),'--',
                    str(out),'data' if a.no_views else 'views',*parts],check=True)
    study = json.loads((out/'study.json').read_text(encoding='utf-8'))
    if sorted(study['assets'])!=sorted(parts):
        raise SystemExit('Base study incomplete')
    print('Open sources.json and study.json.', 'Views pending.' if a.no_views else 'Inspect each PNG.')
    print('在 stages.json 填开工选择和视图来源。详见 references/origin.md。')
    print('Default A-Pose: inspect a separate reference with --through pose-ref. Compare both body and clothed front views.')
    print('Before face modeling: supply front, side and back references. Use --through face-ref and dream.py compare.')
    print('新发型先问用户选型。Tripo + HairMesh 需完成 H0 到 H9，H1、H2、H4 的扣点操作逐项先问，见 hair/references/tripo.md。')
    print('Fill stages.json: confirm reference choices, project rules and base strategy. Then run dream.py stage --start',out,'--through 1')
