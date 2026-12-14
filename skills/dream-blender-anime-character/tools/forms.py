"""Small native Blender form library. Drafting space: millimetres, -Y forward."""
from math import pi, sin, cos
import bpy
import numpy as np

def curve(ctrl,n=32):
    a,b,c,d=np.asarray(ctrl,float)
    t=np.linspace(0,1,n)[:,None]
    return (1-t)**3*a+3*t*(1-t)**2*b+3*t*t*(1-t)*c+t**3*d

def linear(hexstr):
    c=np.array(list(bytes.fromhex(hexstr)))/255
    return np.where(c<.04045,c/12.92,((c+.055)/1.055)**2.4)

class Draft:
    def __init__(self,cfg,scale=.001,origin=(0,0,0)):
        self.cfg,self.scale,self.origin=cfg,scale,np.array(origin)
        self.layers={}
        self.mats={}
        self.scene=bpy.context.scene
        self.scene.unit_settings.system='METRIC'

    def layer(self,key):
        if key not in self.layers:
            col=bpy.data.collections.new('Dream.'+key)
            self.scene.collection.children.link(col)
            self.layers[key]=col
        return self.layers[key]

    def mat(self,color):
        if color not in self.mats:
            mat=bpy.data.materials.new('D.'+color)
            mat.diffuse_color=(*linear(color),1)
            mat.use_nodes=True
            shader=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
            shader.inputs['Base Color'].default_value=mat.diffuse_color
            shader.inputs['Roughness'].default_value=.68
            self.mats[color]=mat
        return self.mats[color]

    def sheet(self,name,group,xyz,color,wrap=True,thick=0,sub=1,flip=False):
        p=np.asarray(xyz,dtype=float)
        n,m=p.shape[:2]
        assert np.isfinite(p).all() and min(n,m)>=2
        faces,uv=[],[]
        spans=m if wrap else m-1
        arc=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=-1).mean(axis=1))]
        arc/=max(arc[-1],1e-9)
        for j in range(n-1):
            for i in range(spans):
                a=j*m+i
                b=j*m+(i+1)%m
                f=[a,a+m,b+m,b]
                t=[(i/spans,1-arc[j]),(i/spans,1-arc[j+1]),((i+1)/spans,1-arc[j+1]),((i+1)/spans,1-arc[j])]
                faces.append(f[::-1] if flip else f)
                uv.extend(t[::-1] if flip else t)
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata((p.reshape((-1,3))*self.scale+self.origin).tolist(),[],faces)
        mesh.update()
        if mesh.validate():raise ValueError(name)
        mesh.uv_layers.new(name='UVMap').data.foreach_set('uv',np.array(uv,dtype=np.float32).ravel())
        mesh.polygons.foreach_set('use_smooth',np.ones(len(faces),bool))
        mesh.materials.append(self.mat(color))
        ob=bpy.data.objects.new(name,mesh)
        self.layer(group).objects.link(ob)
        if sub:
            mod=ob.modifiers.new('Limit surface','SUBSURF')
            mod.levels=mod.render_levels=sub
            mod.uv_smooth='PRESERVE_BOUNDARIES'
        if thick:
            mod=ob.modifiers.new('Facing','SOLIDIFY')
            mod.thickness=thick*self.scale
            mod.offset=-1
            mod.use_even_offset=True
        return ob

    def rings(self,name,group,rows,color,m=32,pleats=0,**opts):
        # Top to bottom. Each section = z, horizontal radius, depth radius, center y, center x.
        a=np.arange(m)*2*pi/m
        xyz=[]
        for row in rows:
            z,w,d,y,x=(list(row)+[0.,0.])[:5]
            r=1+pleats*np.cos(16*a)
            xyz.append(np.stack([x+w*r*np.sin(a),y-d*r*np.cos(a),np.full(m,z)],1))
        return self.sheet(name,group,xyz,color,**opts)

    def tube(self,name,group,guide,color,m=16,**opts):
        # Bishop-like frame with fixed depth axis. Top-to-bottom or outward along a limb.
        g=np.array(guide,float)
        t=np.gradient(g[:,:3],axis=0)
        t/=np.linalg.norm(t,axis=1,keepdims=True)
        u=np.cross(t,[0,1,0])
        if np.any(np.linalg.norm(u,axis=1)<.001):raise ValueError('use a non-vertical depth frame')
        u/=np.linalg.norm(u,axis=1,keepdims=True)
        v=np.cross(t,u)
        a=np.arange(m)[None,:,None]*2*pi/m
        xyz=g[:,None,:3]+np.sin(a)*u[:,None,:]*g[:,None,3:4]+np.cos(a)*v[:,None,:]*g[:,None,-1:]
        return self.sheet(name,group,xyz,color,**opts)

    def oval(self,name,group,center,radii,color,m=20,n=12):
        x,y,z=center
        w,d,h=radii
        rows=[(z+h*cos(t),w*sin(t),d*sin(t),y,x) for t in np.linspace(.012,pi-.012,n)]
        return self.rings(name,group,rows,color,m=m,sub=1)

    def patch(self,name,group,rows,color,**opts):
        p=np.array(rows,float)
        flip=np.cross(p[1,0]-p[0,0],p[0,1]-p[0,0])[1]>0
        return self.sheet(name,group,p,color,wrap=False,flip=flip,**opts)

    def lock(self,name,points,color,normal=(0,-1,0)):
        g=curve(points,28)
        t=np.gradient(g[:,:3],axis=0)
        t/=np.linalg.norm(t,axis=1,keepdims=True)
        u=np.cross(normal,t)
        u/=np.linalg.norm(u,axis=1,keepdims=True)
        v=np.cross(t,u)
        a=np.arange(12)[None,:,None]*pi/6
        xyz=g[:,None,:3]+np.sin(a)*u[:,None,:]*g[:,None,3:4]+np.cos(a)*v[:,None,:]*g[:,None,4:]
        return self.sheet(name,'Hair',xyz,color)
