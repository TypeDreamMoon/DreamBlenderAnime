"""Shortcut when using the source tree."""
from pathlib import Path
import runpy
import sys

if sys.argv[1:2] == ['review-loop']:
    sys.argv.pop(1)
    tool = Path(__file__).resolve().parent/'skills'/'dream-blender-anime-review-loop'/'scripts'/'loop.py'
    runpy.run_path(str(tool), run_name='__main__')
    raise SystemExit(0)

runpy.run_path(str(Path(__file__).resolve().parent/'skills'/'dream-blender-anime-character'/'tools'/'dream.py'),run_name='__main__')
