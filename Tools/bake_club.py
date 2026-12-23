"""After build_fortedogolf_aaa.py run blender -b -t 4 -P Tools/bake_club.py."""
import json
import math
from pathlib import Path
import struct
import zlib
import numpy as np
from mathutils.bvhtree import BVHTree

root = Path(__file__).resolve().parents[1] / 'Assets/Resources/TheDrs/Maps'
scene = json.loads((root/'reconstruido.json').read_text(encoding='utf8'))
xyz = np.array(scene['positions']).reshape(-1,3)
faces = np.array(scene['visIndices']).reshape(-1,3)
tiles = np.array(scene['visTiles'])
rgb = np.array([[(v>>16)&255,(v>>8)&255,v&255] for v in scene['tileColors']])
names = scene['tiles']
size = 1024
# World square (-84,-10) .. (-4,70), UV origin at the southwest corner.
def save(name, data):
    def chunk(tag, payload):
        return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload))
    h,w,_=data.shape
    raw=b''.join(b'\0'+row.tobytes() for row in data[::-1].astype(np.uint8))
    png = b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',w,h,8,2,0,0,0))
    (root/'Textures'/(name+'.png')).write_bytes(png+chunk(b'IDAT',zlib.compress(raw,9))+chunk(b'IEND',b''))

# Distance to the actual mosaic wall, for the refracted shallows.
walls = faces[tiles==names.index('Pastilha')]
walls = walls[xyz[walls,1].max(axis=1) > .81]
wall = BVHTree.FromPolygons(xyz.tolist(),walls.tolist(),all_triangles=True)
centers = xyz[faces].mean(axis=1)
keep = ((centers[:,0]>-95)&(centers[:,0]<0)&(centers[:,2]>-12)&
        (centers[:,2]<75)&(centers[:,1]>1.16))
verts = xyz.tolist()
tris = faces[keep].tolist()
colors = rgb[tiles[keep]].tolist()
# Approximate the runtime palm crowns with feathered shadow casters.
for x,y,z,scale in np.array(scene['palms']).reshape(-1,4):
    if not (-90<x<0 and -15<z<75): continue
    for k in range(15):
        a=k*2.4
        for j in range(14):
            t=(j+1)/15
            r=t*scale*(3.2+.8*math.sin(k))
            h=y+scale*(math.sin(t*math.pi)*1.15-t*(k%3)*.73)
            for side in [-1,1]:
                i=len(verts)
                for u,v,dh in [(r,0,0),(r+.18,0,0),(r+.36,side*.53*scale*math.sin(t*math.pi),-.27)]:
                    verts.append((x+u*math.cos(a)-v*math.sin(a),h+dh,z+u*math.sin(a)+v*math.cos(a)))
                tris.append((i,i+1,i+2))
                colors.append((57,85,38))
tree=BVHTree.FromPolygons(verts,tris,all_triangles=True)
mask=np.zeros((size,size,3),dtype=np.float32)
for j in range(size):
    z=-10+(j+.5)*80/size
    for i in range(size):
        x=-84+(i+.5)*80/size
        p=(x,1.165,z)
        mask[j,i,0]=tree.ray_cast(p,(-.62,.42,.66),36)[0] is not None
        mask[j,i,1]=tree.ray_cast(p,(-.32,.86,.4),36)[0] is not None
        # Contact shading under the portico, parasol and furniture in both light presets.
        ceiling=tree.ray_cast(p,(0,1,0),4.5)[3]
        if ceiling is not None:
            mask[j,i,:2]=np.maximum(mask[j,i,:2],.72-.055*ceiling)
        dist=wall.find_nearest((x,.7,z),4)[3]
        if dist is not None: mask[j,i,2]=1-dist/4
for axis in (0,1):
    mask=(np.roll(mask,1,axis)+2*mask+np.roll(mask,-1,axis))*.25
save('ClubShade',mask*255)
# A local cylindrical reflection probe. Black represents open sky.
probe=np.zeros((192,1024,3))
for i in range(1024):
    a=((i+.5)/1024-.5)*math.tau
    for j in range(192):
        hit,n,f,d=tree.ray_cast((-62,.74,20),(math.cos(a),(j+.5)/192,math.sin(a)),60)
        if hit is not None:
            probe[j,i]=np.array(colors[f])*(.47+.39*abs(n.y))
save('ClubProbe',probe)
