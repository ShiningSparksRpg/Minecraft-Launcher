"""Native depth-sorted projection of the same joint animations as the web Atlas."""
import base64
import json
from functools import lru_cache
from math import sin, cos, radians
from operator import itemgetter
from pathlib import Path
from struct import iter_unpack

from PIL import Image, ImageDraw

from config import resource_path

VIEWS = {"wing": (7,154), "tail": (171,162), "mask": (11,39), "crown": (13,34),
         "chest": (9,38), "shoulder": (13,38), "wrist": (15,37), "boot": (18,47),
         "aura": (11,37), "pet": (7,33), "suits": (7,34)}


@lru_cache(maxsize=2)
def load(final):
    name = "guardian" if final else "secrets"
    data = json.loads(Path(resource_path(f"assets/desktop/{name}.json")).read_text("utf8"))
    data["matrices"] = list(iter_unpack("<13h", base64.b64decode(data.pop("transforms"))))
    data["indices"] = {name:i for i,name in enumerate(data["bones"])}
    return data


def render(key, original, pose, degrees, frame, size=360, fx=True):
    final = key == "keeper"
    assets = load(final)
    catalog = assets["catalog"]
    slot = catalog[key][1]
    mode = ("idle","run","jump","glide").index(pose)
    sequence = assets["frames"][mode]
    shift, oy, span, slots, emission = sequence[frame % len(sequence)]
    yaw = radians(degrees + VIEWS[slot][mode == 3])
    co, si = cos(yaw), sin(yaw)
    glide = min(1,max(0,shift*.25)) if mode == 3 else 0
    delta = {"crown":-28,"tail":48,"wing":45}.get(slot,-51)
    tilt = radians(6+glide*(-47 if co>0 else 44) if final else 7+glide*delta)
    cc, ss = cos(tilt), sin(tilt)

    def camera(x,y,z,scale):
        depth = x*si+z*co
        return ((x*co-z*si)/scale,(y*cc+depth*ss)/scale,(depth*cc-y*ss)/scale)

    def joint(idx):
        m = assets["matrices"][idx]
        return (camera(*m[:3],400),[camera(*m[j:j+3],16000) for j in (3,6,9)],m[12]/4096)

    extra = catalog["origin" if original else "evolved"][4] if final else assets["base"]
    main = catalog[key][4]
    span = max(50, span) if mode else (53 if final or slot in ("wing","tail","aura") else 48)
    scale = size/span
    cx,cy = size*.5,size*.5
    faces,lights = [],[]
    for rig in (main, extra):
        for name,blocks in rig.items():
            particle = name.startswith("fx")
            if particle and (not fx or not mode or rig is not main):
                continue
            idx = (emission[catalog[key][3]][int(name[2:])] if particle
                   else slots[assets["indices"][name]])
            if idx < 0:
                continue
            pos, axes, k = joint(idx)
            if final and rig is extra and not particle:
                x,y,z = joint(slots[assets["indices"]["body"]])[1]
                pos = [p-7*x[i]+1.25*y[i]-3.2*z[i] for i,p in enumerate(pos)]
            dx,dy,dz = pos
            (xx,xy,xz),(yx,yy,yz),(zx,zy,zz) = axes
            if particle and k > .1:
                lights.append((cx+(dx+8*yx)*scale,cy+(dy+8*yy)*scale,k,tuple(blocks[0][8:11])))
            for x,y,z,w,h,d,c,s,r,g,b,shine in blocks:
                rgb = r,g,b
                ox = dx+k*(x*xx+y*yx+z*zx)
                oy = dy+k*(x*xy+y*yy+z*zy)
                oz = dz+k*(x*xz+y*yz+z*zz)
                a,b,l = c*xx+s*yx,c*xy+s*yy,c*xz+s*yz
                e,f,m = c*yx-s*xx,c*yy-s*xy,c*yz-s*xz
                vectors = ((a*w*k,b*w*k,l*w*k),(e*h*k,f*h*k,m*h*k),(zx*d*k,zy*d*k,zz*d*k))
                for axis,(nx,ny,nz) in enumerate(((a,b,l),(e,f,m),(zx,zy,zz))):
                    if abs(nz)<.012:
                        continue
                    sign = 1 if nz>0 else -1
                    ax,ay,az = vectors[axis]
                    bx,by,bz = vectors[axis-2]
                    ux,uy,uz = vectors[axis-1]
                    light = 1 if shine else .52+.63*max(0,sign*(-.48*nx-.59*ny+.64*nz))+.25*max(0,sign*(.9*nx-.42*ny))
                    color = tuple(min(255,int(channel*light)) for channel in rgb)
                    mx,my,mz = ox+sign*ax,oy+sign*ay,oz+sign*az
                    # Split long, foreshortened surfaces for stable overlap across joints.
                    # Small embossed face details can be only 0.2 px above the visor.
                    detail = 12 if name=="head" and axis==2 else 4 if name=="head" else 2 if name=="body" else 1
                    cols = 1+int(abs(bz)*detail)
                    rows = 1+int(abs(uz)*detail)
                    bx,by,bz,ux,uy,uz = bx/cols,by/cols,bz/cols,ux/rows,uy/rows,uz/rows
                    for i in range(cols):
                        for j in range(rows):
                            u,v = i*2-cols+1,j*2-rows+1
                            X,Y = cx+(mx+u*bx+v*ux)*scale,cy+(my+u*by+v*uy)*scale
                            du,dv,eu,ev = (bx+ux)*scale,(by+uy)*scale,(bx-ux)*scale,(by-uy)*scale
                            faces.append((mz+u*bz+v*uz,color,(X-du,Y-dv,X+eu,Y+ev,X+du,Y+dv,X-eu,Y-ev)))
    # Fit the whole character and the orbiting companion, including at the peak of a jump.
    xs = [x for _,_,p in faces for x in p[::2]]
    ys = [y for _,_,p in faces for y in p[1::2]]
    ratio = min(1,(size-12)/max(1,max(xs)-min(xs),max(ys)-min(ys)))
    def offset(values):
        return min(size-6-max(values)*ratio,max(6-min(values)*ratio,size*(1-ratio)/2))
    tx,ty = offset(xs),offset(ys)
    if ratio != 1 or tx or ty:
        faces = [(z,c,tuple(v*ratio+(ty if j%2 else tx) for j,v in enumerate(p))) for z,c,p in faces]
        lights = [(x*ratio+tx,y*ratio+ty,k*ratio,c) for x,y,k,c in lights]
    image = Image.new("RGBA",(size,size))
    draw = ImageDraw.Draw(image)
    faces.sort(key=itemgetter(0))
    for _,color,polygon in faces:
        draw.polygon(polygon,fill=color)
    if lights:
        # Keep the glow behind the opaque outfit and away from the frame edge.
        haze = Image.new("RGBA",image.size)
        for x,y,k,rgb in lights:
            radius = int(min(3.2*scale*k,x-2,y-2,size-x-2,size-y-2))
            if radius>2:
                haze.paste((*rgb,112),(int(x)-radius,int(y)-radius,int(x)+radius,int(y)+radius),
                           _falloff(radius))
        image=Image.alpha_composite(haze,image)
        # Avoid invisible RGB values outside the cached alpha bounds.
        image.paste((0,0,0,0),mask=image.getchannel("A").point([255]+[0]*255))
    return image


@lru_cache(maxsize=24)
def _falloff(radius):
    r = Image.radial_gradient("L").point([int(255*max(0,1-i/176)**2) for i in range(256)])
    return r.resize((2*radius,2*radius),Image.Resampling.BILINEAR)
