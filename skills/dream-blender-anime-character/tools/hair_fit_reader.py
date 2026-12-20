"""Read source meshes inside a clean Blender background process. Do not save Blender files."""
import json
from pathlib import Path
import sys
import bpy
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))


def read_cage(job,folder):
    source=Path(job['cage'])
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False,use_scripts=False)
    if Path(bpy.data.filepath).resolve()!=source or bpy.data.version[:2]>bpy.app.version[:2]:
        raise ValueError('unexpected source or incompatible Blender')
    obj=bpy.context.scene.objects[job['mesh']]
    if obj.type!='MESH' or obj.mode!='OBJECT' or obj.modifiers or obj.data.shape_keys:
        raise ValueError('export an unmodified static H5 working mesh with its original face labels')
    mesh=obj.data
    def attribute(field):
        layer=mesh.attributes[job[field]]
        if layer.domain!='FACE' or layer.data_type!='INT':
            raise ValueError('flow and part must be integer face attributes')
        return np.array([r.value for r in layer.data])
    scale=bpy.context.scene.unit_settings.scale_length*1000
    xyz=np.array([obj.matrix_world@v.co for v in mesh.vertices])*scale-job['offset_mm']
    np.savez(folder/'cage.npz',xyz=xyz,idx=[v.vertex_index for v in mesh.loops],
             degree=[p.loop_total for p in mesh.polygons],flow=attribute('flow'),part=attribute('part'))


if __name__=='__main__':
    folder=Path(sys.argv[sys.argv.index('--')+1])
    job=json.loads((folder/'job.json').read_text(encoding='utf8'))
    if 'cage' in job:
        read_cage(job,folder)
    if 'high' in job:
        from hair_rays import load_mesh
        xyz,tri=load_mesh(Path(job['high']),job['transform'],None)
        np.savez(folder/'high.npz',xyz=xyz,tri=tri)
