"""Atlas 01: original stylized training mannequin. Dimensions here are in mm."""
from collections import defaultdict
from math import sin, cos, pi
from pathlib import Path
import json
from mathutils import Vector
import numpy as np

V = Vector
TAU = 2 * pi


def mix(a, b, fraction):
    return {a: 1 - fraction, b: fraction}


class Cage:
    def __init__(self):
        self.points, self.faces, self.panels, self.weights = [], [], [], []
        self.groups, self.joints = defaultdict(list), {}
        self.bones = {}

    def bone(self, name, parent, a, b, axis=(1, 0, 0)):
        self.bones[name] = parent, V(a), V(b), V(axis).normalized()

    def point(self, p, weights):
        self.weights.append({weights: 1.} if isinstance(weights, str) else weights)
        self.points.append(V(p))
        return len(self.points) - 1

    def row(self, coords, weights, name=None):
        ids = [self.point(p, weights) for p in coords]
        if name:
            self.groups['LOOP_' + name] = ids
        return ids

    def bridge(self, a, b, color=0, omit=()):
        assert len(a) == len(b)
        for i in range(len(a)):
            if i in omit:
                continue
            j = (i + 1) % len(a)
            self.faces.append((a[i], a[j], b[j], b[i]))
            self.panels.append(color(i) if callable(color) else color)

    def cap(self, rim, color, weight, bulge):
        # Map a square grid to four equal boundary arcs via a Coons patch.
        n = len(rim) // 4
        assert len(rim) == 4*n
        grid = {}
        for i in range(n + 1):
            grid[i, 0], grid[n, i] = rim[i], rim[i+n]
            grid[n-i, n], grid[0, n-i] = rim[(i+2*n) % len(rim)], rim[(i+3*n) % len(rim)]

        def at(x, y):
            return self.points[grid[x, y]]
        for x in range(1, n):
            for y in range(1, n):
                u, v = x/n, y/n
                p = at(x, 0).lerp(at(x, n), v) + at(0, y).lerp(at(n, y), u)
                p -= at(0, 0).lerp(at(n, 0), u).lerp(at(0, n).lerp(at(n, n), u), v)
                grid[x,y] = self.point(p + V(bulge) * (16*u*v*(1-u)*(1-v)), weight)
        for x in range(n):
            for y in range(n):
                self.faces.append((grid[x,y], grid[x+1,y], grid[x+1,y+1], grid[x,y+1]))
                self.panels.append(color)

    def finish(self):
        # Relax the junctions, without moving the skin across a limb.
        used = sorted({i for face in self.faces for i in face})
        remap = {a: i for i, a in enumerate(used)}
        self.points = [self.points[i] for i in used]
        self.weights = [self.weights[i] for i in used]
        self.faces = [tuple(remap[i] for i in face) for face in self.faces]
        self.groups = {k: [remap[i] for i in ids if i in remap] for k, ids in self.groups.items()}
        data = np.array(self.points, dtype=float)
        edges = np.array([(f[j-1], i) for f in self.faces for j, i in enumerate(f)])
        edges = np.unique(np.concatenate([edges, edges[:,::-1]]), axis=0)
        src, dst = edges.T
        count = np.bincount(src)[:, None]
        for strength in (.50,)*6:
            mean = np.zeros_like(data)
            np.add.at(mean, src, data[dst])
            data += strength * (mean / count - data)
        # Authored symmetric tangential corrections, in hundredths of a mm.
        # Keep the construction order fixed. Never transfer these to another mesh.
        fit = json.loads(Path(__file__).with_name('atlas_fit.json').read_text(encoding='utf-8'))
        positive = data[:,0] >= -1e-4
        assert fit['vertices'] == len(data)
        def lookup(p):
            return tuple(np.round((abs(p[0]),p[1],p[2]),2))
        table = dict(zip((lookup(p) for p in data[positive]), fit['positive_x_and_midline'], strict=True))
        assert len(table) == int(positive.sum())
        shift = np.array([table[lookup(p)] for p in data], dtype=float)
        shift[~positive,0] *= -1
        data += shift * .01
        self.ground = float(data[:,2].min())
        data[:,2] -= self.ground
        self.points = [V(p) for p in data]
        for info in self.joints.values():
            info['shift'] = {remap[i]:v for i,v in info['shift'].items()}

    def trunk(self):
        # z, half-width, depth radius, fore/aft centre. Front is -Y.
        self.bone('root', None, (0,0,0), (0,0,105))
        self.bone('pelvis','root',(0,0,855),(0,0,1000))
        self.bone('spine','pelvis',(0,0,1000),(0,0,1180))
        self.bone('chest','spine',(0,0,1180),(0,0,1380))
        self.bone('neck','chest',(0,0,1380),(0,0,1480))
        self.bone('head','neck',(0,0,1480),(0,0,1640))
        rows = [
            (861,163,101,10),(889,166,110,12),(917,161,109,11),(945,151,100,8),
            (975,139,94,3),(1003,124,88,0),(1031,113,82,0),(1058,108,79,0),
            (1084,109,79,0),(1111,113,82,0),(1139,120,86,-2),(1165,126,91,-4),
            (1190,131,96,-6),(1215,134,102,-8),(1240,137,107,-9),(1265,140,105,-6),
            (1290,144,98,-1),(1315,147,91,2),(1340,148,83,4),(1365,145,72,5),
            (1382,122,63,5),(1396,91,54,5),(1407,65,49,4),(1418,52,46,4),
            (1431,48,45,4),(1447,46,45,3),(1462,46,46,1),
            (1476,49,58,-10),(1488,59,78,-15),(1505,72,88,-11),
            (1525,81,96,-5),(1546,87,100,0),(1568,91,102,1),(1590,91,101,3),
            (1612,88,98,4),(1633,82,90,5),(1651,72,78,5),(1665,57,63,5),(1675,39,43,5)]
        rings = []
        for z,rx,ry,y in rows:
            w = 'pelvis'
            for lo,hi,a,b in [(930,1070,'pelvis','spine'),(1110,1230,'spine','chest'),
                              (1380,1430,'chest','neck'),(1448,1495,'neck','head')]:
                if z >= lo:
                    w = mix(a,b,(z-lo)/(hi-lo)) if z < hi else b
            pts = []
            for j in range(32):
                t = TAU*j/32
                x, cy = sin(t), cos(t)
                # Preserve a flattened face plane and a chin in profile.
                lift = -19*max(cy,0)**3*max(0,1-abs(z-1488)/46)
                if 1490 <= z <= 1612 and cy > 0:
                    cy += .12*cy*(1-cy)
                pts.append((rx*x,y-ry*cy,z+lift))
            ring = self.row(pts,w,{1058:'Waist',1431:'Collar',1568:'Head'}.get(z))
            if rings:
                skip = [*range(5,11),*range(21,27)] if 1265 < z <= 1365 else []
                def panels(j):
                    if z >= 1488: return 0
                    if z > 1396: return 2 if z == 1418 else 1
                    if z in (975,1003): return 1 if z == 975 else 2
                    if z <= 945: return 1
                    if z > 1365: return 3
                    if j in (4,27,11,20): return 2
                    return 1 if j in range(5,11) or j in range(21,27) else 0
                self.bridge(rings[-1], ring, panels,skip)
            rings.append(ring)
        self.cap(rings[-1],0,'head',(0,0,10))
        self.groups['RG_Hip'] = sum(rings[:6],[])
        # Shared saddle splits the 32-edge torso into two 24-edge thighs.
        saddle = [self.point((0,-91+202*j/8, 861-65*sin(pi*j/8)), 'pelvis') for j in range(1,8)]
        for side, label in ((1,'.L'),(-1,'.R')):
            opening = [rings[0][side*j] for j in range(17)] + saddle[::-1]
            self.leg(side,label,opening)
            # Two 6 by 4 shoulder windows, each with a perimeter of 20 edges.
            def shoulder(u,v):
                return rings[15+v][side*(8+u)]
            border = ([shoulder(-i,4) for i in range(4)]+[shoulder(-3,i) for i in (3,2,1,0)]
                      +[shoulder(i,0) for i in range(-2,4)]+[shoulder(3,i) for i in (1,2,3,4)]
                      +[shoulder(i,4) for i in (2,1)])
            self.arm(side,label,border)
        self.finish()
        # Bring skeleton and support plane down with the cage.
        for _, a, b, _ in list(self.bones.values())[1:]:
            a.z -= self.ground
            b.z -= self.ground
        return self

    def leg(self,s,k,last):
        hip,knee,ankle,foot = (n+k for n in ('thigh','shin','ankle','toe'))
        self.bone(hip,'pelvis',(s*87,0,880),(s*92,-8,465))
        self.bone(knee,hip,(s*92,-8,465),(s*98,2,80))
        self.bone(ankle,knee,(s*98,2,80),(s*98,-99,28))
        self.bone(foot,ankle,(s*98,-99,28),(s*98,-162,23))
        delta = {}
        self.bone('patella'+k,hip,(s*92,-8,465),(s*92,-8,407))
        self.joints[knee] = dict(shift=delta, sign=1)
        rows = [(825,85,79,93,11),(790,87,77,92,9),(755,88,75,87,6),
                (720,89,73,83,3),(685,91,70,78,0),(650,91,66,74,-2),
                (617,91,62,69,-4),(587,91,57,65,-7),(559,92,53,60,-9),
                (536,92,50,56,-9),(515,92,48,53,-9),(497,92,47,51,-10),
                (481,92,47,51,-10),(465,92,46,51,-10),(449,92,45,49,-9),
                (432,92,44,47,-6),(414,93,44,47,-1),(394,94,45,49,6),
                (372,95,47,51,13),(347,96,49,54,19),(322,97,49,54,21),
                (297,98,48,52,21),(272,99,45,49,20),(248,99,41,45,18),
                (226,100,37,41,16),(205,100,34,38,13),(186,100,31,36,11),
                (168,100,29,34,9),(151,100,28,33,7),(135,99,28,33,6),
                (119,98,29,33,5),(103,98,31,34,4)]
        for z,cx,rx,ry,y in rows:
            coords = []
            for j in range(24):
                t = TAU*(j-2)/24
                u,v = sin(t),cos(t)
                h = z
                if z >= 790: h -= 26 * ((z-790)/35)*max(0,-u)
                coords.append((s*(cx+rx*u),y-ry*v,h))
            w = mix('pelvis',hip,np.clip((886-z)/124,0,1))
            if z < 700: w = mix(hip,knee,np.clip((546-z)/162,0,1))
            if z < 180: w = mix(knee,ankle,np.clip((148-z)/78,0,1))
            ids = self.row(coords,w,{720:'Thigh'+k,465:'Knee'+k,322:'Calf'+k,119:'Ankle'+k}.get(z))
            for j,i in enumerate(ids):
                if abs(z-465)<72:
                    t = TAU*(j-2)/24
                    f = (1-abs(z-465)/72)**1.5
                    delta[i] = V((s*sin(t)*4,-22*max(0,cos(t))**2 - 9*max(0,-cos(t)),0))*f
            if abs(z-465)<55: self.groups['RG_Knee'+k].extend(ids)
            if z>=790: self.groups['RG_Hip'].extend(ids)
            color = 1 if z>=685 or z<=151 else 0
            if z in (650,135,20): color=2
            if z in (497,481,465,449,432): color=3
            self.bridge(last,ids,color)
            last=ids
        # Vertical rings roll into transverse forefoot sections. Each entry
        # describes the top and sole in profile and the lateral half-width.
        profile = [(-34,89,39,87,32),(-38,79,41,69,34),(-43,71,40,50,35),
                   (-50,64,36,31,36),(-57,59,25,15,37),(-65,55,9,5,37),
                   (-73,52,-10,1,37),(-81,50,-29,0,38),(-90,48,-48,1,40),
                   (-99,47,-67,1,43),(-108,46,-85,0,46),(-117,45,-101,0,48),
                   (-126,44,-116,0,48),(-135,43,-130,0,47),(-144,41,-143,1,43),
                   (-152,38,-154,4,37),(-159,34,-161,8,29)]
        for y1,h1,y2,h2,width in profile:
            pts=[]
            for j in range(24):
                t=TAU*(j-2)/24
                v=(1+cos(t))/2
                pts.append((s*(98+width*sin(t)),y1*v+y2*(1-v),h1*v+h2*(1-v)))
            w=mix(ankle,foot,np.clip((-y1-94)/37,0,1))
            ids=self.row(pts,w)
            self.bridge(last,ids,2 if y1==-126 else 1)
            last=ids
        self.cap(last,1,foot,(0,-9,0))

    def arm(self,s,k,last):
        clav,upper,lower,palm = (n+k for n in ('clavicle','arm','forearm','hand'))
        start = V((s*152,0,1321))
        axis,up,front = V((s*.67,0,-.74236)).normalized(),V((s*.74236,0,.67)).normalized(),V((0,-1,0))
        def pos(d, u=0, v=0):
            return start+axis*d+up*u+front*v
        self.bone(clav,'chest',(s*43,0,1347),start)
        self.bone(upper,clav,start,pos(281),s*up)
        self.bone(lower,upper,pos(281),pos(529),s*up)
        self.bone(palm,lower,pos(529),pos(610),s*up)
        delta = {}
        self.bone('elbow'+k,upper,pos(281),pos(331),s*up)
        self.bone('twist'+k,lower,pos(395),pos(524),s*up)
        self.joints[lower] = dict(shift=delta,sign=-1)
        rows = [(18,62,56),(44,61,55),(68,56,51),(91,51,48),(113,46,46),
                (135,44,44),(156,43,43),(176,41,41),(196,39,40),(215,36,38),
                (233,34,35),(250,32,33),(266,31,32),(281,32,33),(296,31,32),
                (312,31,32),(328,32,34),(345,34,36),(363,34,37),(381,33,36),
                (399,31,34),(417,29,32),(435,27,30),(452,25,28),(469,23,27),
                (485,21,26),(501,19,25),(516,18,24),(529,17,24),
                (541,17,25),(553,18,28),(565,19,32),(577,19,35),
                (589,17,36),(600,15,36),(610,13,36)]
        for d,rx,ry in rows:
            coords=[]
            for j in range(20):
                t=TAU*j/20
                u,v=cos(t),sin(t)
                if d>=541:
                    # 8 samples across the four metacarpals, 2 across the palm.
                    a = j if j<=10 else 20-j
                    p = (min(1,max(-1,5-a)),(min(4,a,10-a)/4)*(1 if j<=10 else -1))
                    b = min(1,(d-541)/65)
                    u,v = u*(1-b)+p[0]*b,v*(1-b)+p[1]*b
                offset = -max(0,1-d/76)*u*25
                coords.append(pos(d+offset,rx*u,ry*v))
            w = mix(clav,upper,min(1,d/105))
            if d>120: w=mix(upper,lower,np.clip((d-221)/120,0,1))
            if d>440: w=mix(lower,palm,np.clip((d-495)/68,0,1))
            ids=self.row(coords,w,{91:'Deltoid'+k,281:'Elbow'+k,363:'Forearm'+k,516:'Wrist'+k}.get(d))
            for j,i in enumerate(ids):
                if abs(d-281)<55:
                    t=TAU*j/20
                    f=(1-abs(d-281)/55)**1.5
                    delta[i]=(front*(-16*max(0,-sin(t))**2 - 6*max(0,sin(t)))+up*(3*cos(t)))*f
            if d<=91: self.groups['RG_Shoulder'+k].extend(ids)
            if abs(d-281)<55: self.groups['RG_Elbow'+k].extend(ids)
            color=0
            if d<=68 or d>=516: color=1
            if 265<=d<=312: color=3
            if d in (91,516,541): color=2
            self.bridge(last,ids,color, (4,5) if d in (565,577) else ())
            if d==553: thumb=[ids[4],ids[5],ids[6]]
            if d==565: thumb.extend([ids[6],ids[4]])
            if d==577: thumb[4:4]=[ids[6],ids[5],ids[4]]
            last=ids

        # Thumb emerges from the radial side, with its own opposition axis.
        thumb_name='thumb'+k
        self.bone(thumb_name,palm,pos(562,0,24),pos(618,-8,75),s*up)
        for d,r,h in [(574,40,11),(584,50,10),(596,60,9),(607,67,8),(616,73,7)]:
            ids=self.row([pos(d,-(d-562)*.16,r)+up*(h*cos(-TAU*j/8-pi/4))
                          +(axis-front).normalized()*(h*sin(-TAU*j/8-pi/4)) for j in range(8)],thumb_name)
            self.bridge(thumb,ids,1)
            thumb=ids
        self.cap(thumb,1,thumb_name,(axis+front)*3)
        # One shared web vertex per finger gap keeps the palm watertight.
        centres=[last[5]]+[self.point(pos(610,0,v),palm) for v in (18,0,-18)]+[last[15]]
        for j,(length,r) in enumerate(((76,8.6),(83,8.8),(77,8.3),(62,7.5))):
            a=4-2*j
            edge=[last[a%20],centres[j],last[10-a],last[11-a],last[12-a],
                  centres[j+1],last[(a-2)%20],last[(a-1)%20]]
            name=('index','middle','ring','little')[j]+k
            def centre(t):
                return pos(610+t*length,-6*t*t,(27-18*j)*(1+.18*t))
            self.bone(name,palm,centre(0),centre(1),s*up)
            for t,f in ((.13,1),(.3,.98),(.48,.96),(.65,.92),(.81,.85),(.94,.74)):
                row=self.row([centre(t)+r*f*(up*cos(TAU*i/8+pi/4)+front*sin(TAU*i/8+pi/4))
                              for i in range(8)],mix(palm,name,min(1,t*4)))
                self.bridge(edge,row,1)
                edge=row
            self.cap(edge,1,name,axis*4)
