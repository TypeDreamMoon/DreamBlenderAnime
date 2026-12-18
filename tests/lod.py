"""Synthetic flat strip plus animated support and a welded tip. Run in Blender."""
import sys
from pathlib import Path
import numpy as np
import bpy

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills'/'dream-blender-anime-lod'/'scripts'))
from plan_strips import allocate,grid


def fixture(weld):
    mesh=bpy.data.meshes.new('Test')
    verts=[(i,j,0) for j in range(7) for i in range(3)]
    faces=[(3*j+i,3*j+3+i,3*j+4+i,3*j+1+i) for j in range(6) for i in range(2)]
    if weld:
        verts=verts[:18]+[(1,6,0)]
        faces[-2:]=[(15,18,16),(16,18,17)]
    mesh.from_pydata(verts,[],faces)
    uv=mesh.uv_layers.new(name='Long')
    for loop in mesh.loops:
        i=loop.vertex_index
        uv.data[loop.index].uv=(verts[i][0]/2,verts[i][1]/6)
    ids,tip,sign=grid(mesh,'Long')
    assert sign==1 and tip==weld
    values=np.asarray(verts,dtype=float)[ids]
    if tip:
        assert list(ids[-1])==[18,18,18]
    uv.data[0].uv=(.61,.02)
    try:
        grid(mesh,'Long')
    except ValueError:
        pass
    else:
        raise AssertionError('broken UV accepted')
    return values


assert bpy.app.background
flat=fixture(False)
point=fixture(True)
bent=flat.copy()
bent[2,:,2]=4
# The worst split is driven by pose 2, not by the flat source.
poses=np.stack([flat,bent])
sheet={'sample':(poses,False,[],1)}
a,b,c=allocate(sheet,[24,4,8])
assert [p['triangles'] for p in (a,b,c)]==[4,8,24]
assert b['sheets']['sample']['rows']==[0,2,6]
assert c['sheets']['sample']['max_row_interpolation_mm']==0
sheet['weld']=(point[None],True,[3],2)
plans=allocate(sheet,[10,15,27,46])
assert plans[0]['triangles']==10 and plans[-1]['triangles']==46
for plan in plans:
    assert plan['triangles']<=plan['budget']
    assert 3 in plan['sheets']['weld']['rows']
for low,high in zip(plans,plans[1:]):
    for key in sheet:
        assert set(low['sheets'][key]['rows'])<=set(high['sheets'][key]['rows'])
try:
    allocate(sheet,[9])
except ValueError:
    pass
else:
    raise AssertionError('impossible budget accepted')
print('LOD sampling tests passed')
