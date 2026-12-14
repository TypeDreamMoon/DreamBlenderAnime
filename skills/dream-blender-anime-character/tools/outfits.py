"""Batch-fit separate drafts to one immutable A-pose."""
import argparse,sys,subprocess
from pathlib import Path
from dream import STYLES,EXAMPLES
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--input',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
p.add_argument('--styles',nargs='+',choices=STYLES,default=['sailor','utility','cardigan'])
p.add_argument('--body')
p.add_argument('--axis',choices=['Y','Z'],default='Y')
p.add_argument('--blender')
p.add_argument('--size',type=int,default=900)
p.add_argument('--config-dir',type=Path,help='optional directory with <style>.json overrides')
a=p.parse_args()
if len(set(a.styles))!=len(a.styles) or not a.input.is_file():p.error('provide distinct styles and a valid input')
if any((a.out/style).exists() for style in a.styles):p.error('choose a fresh destination for all styles')
for style in a.styles:
    cmd=[sys.executable,str(Path(__file__).with_name('dream.py')),'outfit','--input',str(a.input),'--style',style,
         '--size',str(a.size),'--axis',a.axis,'--out',str(a.out/style),'--overlaps']
    if a.body:cmd.extend(['--body',a.body])
    if a.blender:cmd.extend(['--blender',a.blender])
    cfg=(a.config_dir or EXAMPLES)/(style+'.json')
    if cfg.is_file():cmd.extend(['--config',str(cfg)])
    subprocess.run(cmd,check=True)
