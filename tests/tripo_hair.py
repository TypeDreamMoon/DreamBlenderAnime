"""Offline checks for labelled hair and the Tripo to HairMesh workflow. No account needed."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--skills',type=Path,default=ROOT/'skills')
tools=parser.parse_args().skills.resolve()/'dream-blender-anime-character/tools'
sys.path.insert(0,str(tools))
from hair_sections import sample


def reject(job):
    try:
        job()
    except ValueError:
        return
    raise AssertionError('expected refusal')


xyz=[(0,0,0),(2,0,0),(2,0,8),(0,0,8),(4,0,0),(4,0,8)]
faces=[((0,1,2),0,3,8),((0,2,3),1,6,8),((1,4,5),2,6,9)]
options=dict(axis='auto',cuts=3)
sections=sample(xyz,faces,options)
assert set(sections)=={'8','9'}
flow=sections['8']
assert flow['parts']==[3,6] and flow['components']==1 and flow['axis']=='Z'
mid=flow['rows'][1]['segments']
assert {tuple(pos) for seg in mid for pos in seg[2:]}=={(0,0,4),(1,0,4),(2,0,4)}
assert {tuple(seg[:2]) for seg in mid}=={(0,3),(1,6)}
broken=[faces[1],((1,4,5),2,9,8)]
assert sample(xyz,broken,options)['8']['components']==2
reject(lambda:sample(xyz,[((0,1,2),0,-1,1)],options))
reject(lambda:sample(xyz,faces,dict(axis='Y',cuts=3)))
print('Section geometry and provenance checks passed')
