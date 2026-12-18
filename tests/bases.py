"""Reopen both reference assets in Blender background mode. Do not save."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
root = (Path(sys.argv[sys.argv.index('--')+1]).resolve() if '--' in sys.argv
        else Path(__file__).resolve().parents[1] / 'skills')
sys.path.insert(0, str(root/'dream-blender-anime-character'/'tools'))
from study_bases import study

if __name__ == '__main__':
    study(root)
