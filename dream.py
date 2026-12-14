"""Shortcut when using the source tree."""
from pathlib import Path
import runpy
runpy.run_path(str(Path(__file__).resolve().parent/'skills'/'dream-blender-anime-character'/'tools'/'dream.py'),run_name='__main__')
