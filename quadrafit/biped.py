# SPDX-License-Identifier: GPL-3.0-or-later
"""Connected quad charts for front-facing, upright A-pose characters.

All charts share their rim vertices by construction. The layout is generated
in a height-two coordinate system and fitted independently on the two sides.
"""
from math import pi, sin, cos, sqrt
from types import SimpleNamespace

import bmesh
import numpy as np
from mathutils import Vector

import symmetry
import adaptive
import detail
import flow
from loft import cap


def mix(a, b, t):
    return a*(1-t) + b*t


def range01(value, low, high):
    return max(0., min(1., (value-low)/(high-low)))


def smooth(t):
    return t*t*(3-2*t)


def blend(a, b, t):
    t = smooth(max(0., min(1., t)))
    return {a: 1-t, b: t}


def outline(points, cfg):
    """Estimate crotch, wrists, arm slope and head from the frontal silhouette."""
    x, y, z = points.T
    sides = abs(x)
    error = "Serve un bipede intero in posa A, piedi separati, Z in alto e viso verso −Y"
    if not 0.54 < max(sides) < 1.36 or np.ptp(y) > 1.22:
        raise ValueError(error)
    mid = z[sides < .009]
    if not len(mid) or not -.71 < min(mid) < .24:
        raise ValueError(error)
    crotch = float(min(mid))
    shin = points[(z > -.89) & (z < -.71)]
    if not len(shin):
        raise ValueError(error)
    leg = float(np.quantile(abs(shin[:, 0]), .99))
    if leg < .12 or leg > .56:
        raise ValueError(error)
    hand = points[sides > 0.91 * max(sides)]
    hand_z = float(np.quantile(hand[:, 2], .02))
    if hand_z < crotch-.31 or hand_z > .43:
        raise ValueError(error)
    head = points[z > .82]
    width = float(np.quantile(abs(head[:, 0]), .98))
    chin = float(cfg.get("chin", 0)) or min(.76, max(.37, 1-2.37*width))
    if not .11 < width < .36 or chin < crotch+.25:
        raise ValueError(error)
    chest = points[(z > crotch+.08) & (z < crotch+.19)]
    if not len(chest):
        raise ValueError(error)
    waist = float(np.quantile(abs(chest[abs(chest[:,0]) < leg*1.35, 0]), .98))
    if waist < .13:
        raise ValueError(error)
    return crotch, chin, leg, waist, hand_z


def face_profile(points):
    """Find a projecting nose independently of the ears and chin."""
    x, y, z = points.T
    skull = abs(x[z > .86])
    if len(skull) < 24:
        return None
    width = np.quantile(skull, .98)
    central = (abs(x) < .09 * width) & (z > 1 - 1.78 * width) & (z < 1 - .87 * width)
    if central.sum() < 12:
        return None
    front = y[central].min()
    tip = float(np.median(z[central & (y < front + .035 * width)]))
    cheeks = (abs(z - tip) < .075 * width) & (abs(abs(x) - .42 * width) < .08 * width)
    if cheeks.sum() < 12 or not .13 * width < y[cheeks].min() - front < .85 * width:
        return None
    if not .38 < tip-1.03*width < .75:
        return None
    return tip, width


class Layout:
    def __init__(self, k):
        self.k = k
        self.points, self.faces, self.weights = [], [], []
        self.loops, self.bones = {}, []

    def point(self, xyz, weight):
        self.points.append(Vector(xyz))
        self.weights.append(weight)
        return len(self.points)-1

    def bridge(self, a, b):
        assert len(a) == len(b)
        for i in range(len(a)):
            self.faces.append((a[i-1], a[i], b[i], b[i-1]))

    def fill(self, rim, center, weight):
        assert not len(rim) % 4
        cap(SimpleNamespace(project=lambda p: p), rim, Vector(center), len(rim)//4,
            self.points, self.faces)
        self.weights.extend([weight]*(len(self.points)-len(self.weights)))

    def feature(self, name, rim, center, rx, rz):
        # Morph a rectangular chart boundary into nested elliptical loops.
        rows = []
        prev = rim
        phase = np.unwrap([np.arctan2((self.points[i].z-center[2])/rz,
                                      (self.points[i].x-center[0])/rx) for i in rim])
        for r in range(1, self.k//2+1):
            t = r/(self.k//2)
            line = []
            for j, idx in enumerate(rim):
                angle = phase[j]
                q = Vector((center[0]+rx*cos(angle), center[1], center[2]+rz*sin(angle)))
                p = self.points[idx].lerp(q, t)
                line.append(self.point(p, {"head": 1.}))
            self.bridge(prev, line)
            rows.append(line)
            prev = line
        self.loops[name] = rows[:-1]
        self.fill(prev, center, {"head": 1.})

    def build(self, points, cfg):
        self.thumb = cfg.get("thumb", True)
        k, n = self.k, 8*self.k
        crotch, chin, leg, waist, hand_z = outline(points, cfg)
        self.profile = None if cfg.get("chin") else face_profile(points)
        if self.profile:
            tip, width = self.profile
            chin = float(tip - 1.03 * width)
        def height(z):
            if self.profile and z > .45:
                return float(np.interp(z, [.45,.565,.656,.734,1],
                                       [chin,tip-.34*width,tip,tip+.31*width,1]))
            return float(np.interp(z, [-1,-.50,.45,1], [-1,crotch,chin,1]))

        y0 = (float(points[:,1].min())+float(points[:,1].max()))/2
        y_scale = np.ptp(points[:,1])/.83
        head_scale = (1-chin)/.55
        trunk = waist/.45
        joint = height(-.40)
        neck = height(.425)
        self.bones.extend([("pelvis", None, (0,y0,joint), (0,y0,height(-.22))),
                           ("spine", "pelvis", (0,y0,height(-.22)), (0,y0,height(.055))),
                           ("chest", "spine", (0,y0,height(.055)), (0,y0+.07*y_scale,neck)),
                           ("head", "chest", (0,y0+.07*y_scale,neck), (0,y0+.06*y_scale,height(.91)))])
        # Each horizontal row gives height, half width, center depth and half depth.
        profile = np.array([[-.43,.41,.018,.31],[-.31,.416,.0,.356],[-.24,.444,0,.402],
                            [-.12,.455,0,.407],[.01,.428,.016,.39],[.2,.39,.04,.35],
                            [.32,.355,.053,.31],[.395,.31,.06,.285],[.46,.262,.064,.272],
                            [.62,.264,.05,.287],[.75,.248,.062,.27],[.86,.225,.06,.26],
                            [.93,.174,.059,.22],[.976,.105,.06,.132]])
        zs = np.interp(np.arange(7*k+1), [0,2*k,3*k, 3*k+3,4*k+3,5*k+3,6*k,7*k],
                       [-.43,.004,.388,.458,.64,.828,.909,.976])
        rows = []
        eye_z = float(cfg.get("eye_height", .734))
        lip_z = float(cfg.get("lip_height", .565))
        half = k//2
        eye_w = k-2
        eye_h = k-2
        # Extend the socket towards the chest and scapula, keeping the same
        # 4*k boundary. Move its two lower poles up from the armpit crease.
        shift = 1 if self.profile and k >= 10 else 0
        self.socket = k + 2*shift
        holes = [(side*2*k-half-shift,2*k+2*shift,self.socket,k-2*shift,name)
                 for side,name in [(1,"arm.L"),(-1,"arm.R")]] + [
                 (1,4*k+4,eye_w,eye_h,"eye.L"),(-1-eye_w,4*k+4,eye_w,eye_h,"eye.R"),
                 (1-k,3*k+4,2*k-2,k-2,"mouth")]
        # Insert complete horizontal rings between the arm sockets and jaw.
        # Existing eye, mouth and shoulder chart indices stay in template space.
        neck_rows = []
        if self.profile:
            # Distribute the upper chest rows across the transition to the jaw.
            zs[2*k:3*k+1] = np.linspace(.004,.335,k+1)
            zs[3*k:3*k+4] = np.linspace(.335,.458,4)
        levels = list(enumerate(zs))
        for j in range(3*k+2, 3*k-1, -1):
            levels.insert(j+1,(j+.5,(zs[j]+zs[j+1])*.5))
        last = {}
        for j,z in levels:
            w,cy,d = [np.interp(z, profile[:,0], c) for c in profile.T[1:]]
            h = height(z)
            if z < -.10:
                wt = blend("pelvis", "spine", (z+.37)/.26)
            elif z < .26:
                wt = blend("spine","chest",(z+.085)/.26)
            else:
                wt = blend("chest","head",(z-.33)/.19)
            u = range01(z, .32,.47)
            w *= mix(trunk, head_scale, u)
            cy = y0 + cy*y_scale
            d *= mix(y_scale, head_scale, u)
            row = {}
            for i in range(-n//2, n//2):
                if any(a<i<a+nx and b<j<b+ny for a,b,nx,ny,_ in holes):
                    continue
                phi = i*2*pi/n
                # Seed the auricle, nose and open jacket lapels on the outer
                # profile. Nearest projection alone can tuck them inside.
                ear = range01(abs(z-.678),.10,.035)*range01(abs(abs(i)-2*k),k*.30,k*.09)
                nose = range01(abs(z-.659),.065,.017)*range01(abs(i),k*.33,0)
                collar = range01(abs(z-.327),.176,.068)*range01(abs(abs(i)-k*.68),k*.5,.1*k)
                x = (w+.074*head_scale*ear)*sin(phi)
                y = cy-d*cos(phi)-.06*head_scale*nose-.088*y_scale*collar
                row[i] = self.point((x,y,h), wt)
            if j == int(j):
                rows.append(row)
            if 3*k < j <= 3*k+3:
                neck_rows.append(list(row.values()))
            if j:
                for i in row:
                    m = i+1 if i+1<n//2 else -n//2
                    if m in row and m in last and i in last:
                        self.faces.append((last[i],last[m],row[m],row[i]))
            last = row
        self.loops["neck"] = neck_rows
        self.fill([rows[-1][i] for i in range(-n//2,n//2)], (0,cy,1), {"head":1.})
        rims = {}
        for a,b,nx,ny,name in holes:
            rim = ([rows[b][a+i] for i in range(nx)] +
                   [rows[b+j][a+nx] for j in range(ny)] +
                   [rows[b+ny][a+nx-i] for i in range(nx)] +
                   [rows[b+ny-j][a] for j in range(ny)])
            rims[name] = rim
        for sign, side in [(1,".L"),(-1,".R")]:
            self.feature("eye"+side, rims["eye"+side],
                         (sign*cfg.get("eye_spacing",.095)*head_scale, y0-.197*y_scale, height(eye_z)),
                         .050*head_scale,.023*head_scale)
        self.feature("mouth",rims["mouth"], (0,y0-.228*y_scale,height(lip_z)),
                     .084*head_scale, .018*head_scale)
        belt = rows[0]
        front, back = self.points[belt[0]], self.points[belt[-n//2]]
        # One shared arch closes the perineum between the two leg cylinders.
        arch = [self.point((0,mix(back.y,front.y,i/(2*k)),
                            mix(back.z,crotch,sin(pi*i/(2*k)))), {"pelvis":1.})
                for i in range(1,2*k)]
        for sign,side in [(1,".L"),(-1,".R")]:
            rim = [belt[(sign*i+n//2)%n-n//2] for i in range(n//2+1)] + arch
            self.leg(sign,side,rim,leg/.39,y_scale,height)
            rim = rims["arm"+side]
            if sign < 0:
                rim = [rim[(self.socket-i)%len(rim)] for i in range(len(rim))]
            self.arm(sign,side,rim,points,trunk,y_scale,height,hand_z)

    def leg(self, s, side, rim, scale, depth, h):
        thigh, shin, foot = [name+side for name in ("thigh","shin","foot")]
        k = self.k
        def center(z):
            return (s*scale*np.interp(z,[-1,-.80,-.50,-.40],[.23,.218,.204,.186]),
                    depth*np.interp(z,[-1,-.88,-.65,-.4],[.012,.063,.045,.02]), h(z))
        self.bones.extend([(thigh,"pelvis",center(-.40),center(-.675)),
                           (shin,thigh,center(-.675),center(-.90)),
                           (foot,shin,center(-.90),(s*.23*scale,-.188*depth,h(-.97)))])
        rows = []
        prev = rim
        for row in range(1,3*k+1):
            t = row/(3*k)
            z = mix(-.43,-.974,t)
            pos = Vector(center(z))
            rx = scale*np.interp(z,[-1,-.9,-.85,-.70,-.58,-.43],[.153,.159,.154,.176,.19,.207])
            ry = depth*np.interp(z,[-1,-.95,-.85,-.68,-.58,-.43],[.21,.231,.202,.228,.255,.312])
            wt = blend(thigh,shin, (z+.535)/-.28) if z>-.82 else blend(shin,foot,(z+.82)/-.155)
            g = smooth(range01(z,-.43,-.54))
            wt = {key:value*g for key,value in wt.items()}
            wt["pelvis"] = 1-g
            line = []
            for i in range(len(rim)):
                a = (i-k/2)*2*pi/len(rim)
                p = pos + Vector((s*rx*sin(a),-ry*cos(a),0))
                start = self.points[rim[i]]
                f = range01(z,-.43,-.598)
                p.x = mix(start.x,p.x,f)
                p.y = mix(start.y,p.y,f)
                p.z += (start.z-h(-.43))*(1-f)
                line.append(self.point(p,wt))
            self.bridge(prev,line)
            prev = line
            rows.append(line)
        self.loops["knee"+side] = rows[round(1.35*k)-3:round(1.35*k)+2]
        self.fill(prev,center(-1),{foot:1.})

    def arm(self, s, side, rim, points, trunk, depth, h, hand_z):
        k = self.k
        upper, lower, hand = [name+side for name in ("upper_arm","forearm","hand")]
        reach = float(max(s*points[:,0]))
        root = Vector((s*.343*trunk,.114*depth,h(.237)))
        tip = Vector((s*.968*reach,-.025*depth,hand_z))
        def center(t):
            p = root.lerp(tip,t)
            p.x += s*.042*sin(pi*t)
            p.y += .055*depth*sin(pi*t)
            p.z += .057*sin(pi*t)
            return p
        elbow, wrist = center(.39), center(.704)
        self.bones.extend([(upper,"chest",root,elbow),(lower,upper,elbow,wrist),(hand,lower,wrist,tip)])
        prev = rim
        rows = []
        # A separate thumb branch shares a rectangular rim with the palm.
        thumb = getattr(self, "thumb", True)
        start, radius = 3*k-1, max(2,round(k*.3))
        palm = [rim]
        for j in range(1,4*k+1):
            t = float(np.interp(j,[0,k,2*k,3*k,4*k],[0,.305,.495,.727,.963]))
            p = center(t)
            v = center(t+.005)-center(t-.005)
            axis = Vector((-s*v.z,0,s*v.x)).normalized()
            radial = np.interp(t,[0,.28,.40,.56,.68,.76,.9,1],[.20,.174,.153,.163,.136,.098,.065,.028])
            width = np.interp(t,[0,.29,.45,.57,.694,.80,.92,1],[.21,.176,.169,.18,.151,.133,.123,.082])
            axis *= radial*trunk
            width *= depth
            wt = blend(upper,lower,(t-.21)/.38) if t<.60 else blend(lower, hand, (t-.60)/.215)
            g = smooth(range01(t,0,.25))
            wt = {key:value*g for key,value in wt.items()}
            wt["chest"] = 1-g
            line = []
            for i in range(4*k):
                a = 2*pi*(i-(self.socket-k)/2)/(4*k)-.75*pi
                dest = p+axis*sin(a)+Vector((0,width*cos(a),0))
                if j<k:
                    q = self.points[rim[i]]
                    f = j/k
                    dest = q.lerp(center(.305)+axis*sin(a)+Vector((0,width*cos(a),0)), f)
                    dest.z += .03*sin(pi*f)*max(0,sin(a))
                # Keep the inner sleeve off the torso until the last fit.
                dest.x += s*.078*trunk*max(0,-sin(a))**2*min(j/k,1)*range01(t,.53,.30)
                if thumb and start<j<start+2*radius and min(i,4*k-i)<radius:
                    line.append(None)
                else:
                    line.append(self.point(dest,wt))
            for i in range(len(line)):
                face = (prev[i-1],prev[i],line[i],line[i-1])
                if None not in face:
                    self.faces.append(face)
            palm.append(line)
            prev = line
            rows.append(line)
        self.loops["shoulder"+side] = rows[1:5]
        self.loops["elbow"+side] = rows[round(1.45*k)-3:round(1.45*k)+2]
        self.loops["wrist"+side] = rows[3*k-5:3*k-2]
        self.fill(prev,tip,{hand:1.})
        if thumb:
            r = radius
            rim = ([palm[start][i-r] for i in range(2*r)] +
                   [palm[start+i][r] for i in range(2*r)] +
                   [palm[start+2*r][r-i] for i in range(2*r)] +
                   [palm[start+2*r-i][-r] for i in range(2*r)])
            base = sum((self.points[i] for i in rim),Vector())/len(rim)
            end = tip + Vector((-s*.135*trunk,-.096*depth,.057*trunk))
            axis = (end-base).normalized()
            if (end-base).length < .025:
                raise ValueError("Pollice non riconoscibile. Disattiva la diramazione")
            self.bones.append(("thumb"+side,hand,base,end))
            prev = rim
            for j in range(1,k):
                t = j/k
                line = []
                for i in rim:
                    delta = self.points[i]-base
                    delta -= axis*delta.dot(axis)*t
                    point = base.lerp(end,t)+delta*(1-.64*t)
                    line.append(self.point(point,blend(hand,"thumb"+side,t*1.6)))
                self.bridge(prev,line)
                prev = line
            self.fill(prev,end,{"thumb"+side:1.})


def anchors(layout, surface, scale, center):
    """Sample the visible facial surface, including protrusions missed by nearest fit."""
    if not layout.profile:
        return {}
    tip, width = layout.profile
    samples = {}
    for i, p in enumerate(layout.points):
        if p.y >= 0 or abs(p.x) > .86*width or not tip-2.34*width < p.z < tip+.92*width:
            continue
        start = Vector((p.x,-2,p.z))*scale + center
        hit, normal, _, _ = surface.ray_cast(start, (0,1,0))
        if hit is None or normal.y > -.07 or abs(hit.y-center.y-p.y*scale) > 1.1*width*scale:
            continue
        strength = min(1., (.86-abs(p.x)/width)*4, (.92-(p.z-tip)/width)*4,
                       (2.34+(p.z-tip)/width)*3)
        samples[i] = (hit, strength)
    return samples


def fit(bm, surface, scale, k, targets):
    """Progressively trade fairing for surface fidelity. Reject reverse hits."""
    verts = list(bm.verts)
    edges = [list(e.other_vert(v) for e in v.link_edges) for v in verts]
    for step in range(16):
        bm.normal_update()
        moves = []
        for v, neighbors in zip(verts, edges):
            avg = sum((p.co for p in neighbors), Vector())/len(neighbors)
            delta = avg-v.co
            p = v.co + .47*delta
            if step >= 3:
                loc, normal, _, distance = surface.find_nearest(p)
                if loc is not None and normal.dot(v.normal) > .25:
                    amount = min(.38+.04*(step-4),.9)
                    p += (loc-p)*min(amount, scale*.012*10/k/max(1e-10,distance))
            if v.index in targets:
                target, weight = targets[v.index]
                p = p.lerp(target, .46 * weight)
            moves.append(p)
        for v, p in zip(verts, moves):
            v.co = p
    bm.normal_update()


def build(bm, mesh, surface, cfg):
    coords = np.empty(3*len(mesh.vertices), np.float32)
    mesh.vertices.foreach_get("co",coords)
    coords = coords.reshape(-1,3)
    center = (coords.max(axis=0)+coords.min(axis=0))/2
    scale = float(np.ptp(coords[:,2]))/2
    if scale <= 0:
        raise ValueError("Altezza nulla")
    k = max(8,min(20,2*round(5*sqrt(cfg["target"]/16000))))
    layout = Layout(k)
    layout.build((coords-center)/scale,cfg)
    verts = [bm.verts.new(p*scale + Vector(center)) for p in layout.points]
    for f in layout.faces:
        bm.faces.new([verts[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.verts.index_update()
    bm.faces.index_update()
    for name, rings in layout.loops.items():
        for ring in rings:
            if any(len(verts[i].link_edges) != 4 or bm.edges.get((verts[ring[j-1]],verts[i])) is None
                   for j,i in enumerate(ring)):
                raise ValueError("Anello incompleto · "+name)
    fit(bm,surface,scale,k,anchors(layout,surface,scale,Vector(center)))
    folds, crossings, initial = flow.refine_local(bm,True)
    if crossings:
        for iteration in range(44):
            pairs = flow.intersections(bm)
            if not pairs:
                break
            region = {v for pair in pairs for f in pair for v in f.verts}
            for _ in range(3+min(3,iteration//8)):
                region.update(e.other_vert(v) for v in list(region) for e in v.link_edges)
            if len(region) > len(verts)*.12:
                break
            bmesh.ops.smooth_vert(bm, verts=list(region), factor=.6,
                                  use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm.normal_update()
        folds, crossings, _ = flow.refine_local(bm, True)
    # Fair the body at the chart junctions before binding. Preserve the face
    # loops where smoothing the whole head would erase the eyelids.
    limb_verts = [v for i,v in enumerate(verts) if layout.weights[i].get("head",0) < .1]
    for _ in range(3):
        bmesh.ops.smooth_vert(bm, verts=limb_verts, factor=.52,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    # Very short edges at shoulder junctions amplify a tiny skin-weight
    # difference. Fair only those neighborhoods, leaving face and hand charts alone.
    limit = .0065*scale*10/k
    for _ in range(7):
        region = {v for e in bm.edges if e.calc_length() < limit for v in e.verts
                  if "chest" in layout.weights[v.index] and "hand.L" not in layout.weights[v.index] and "hand.R" not in layout.weights[v.index]}
        if not region:
            break
        for ring in range(2):
            region.update(e.other_vert(v) for v in list(region) for e in v.link_edges)
        bmesh.ops.smooth_vert(bm,verts=list(region),factor=.48,
                              use_axis_x=True,use_axis_y=True,use_axis_z=True)
    if layout.profile:
        # A near-reflex turn at the shoulder can fold with even a very small
        # forearm weight. Redistribute only poorly conditioned socket corners.
        sleeve = {i for side in (".L",".R") for row in layout.loops["shoulder"+side]
                  for i in row}
        for _ in range(4):
            region = set()
            for i in sleeve:
                for loop in verts[i].link_loops:
                    u = (loop.link_loop_prev.vert.co-verts[i].co).normalized()
                    v = (loop.link_loop_next.vert.co-verts[i].co).normalized()
                    if abs(u.dot(v)) > .89:
                        region.update(loop.face.verts)
            if not region:
                break
            bmesh.ops.smooth_vert(bm, verts=list(region),factor=.36,
                                  use_axis_x=True,use_axis_y=True,use_axis_z=True)
    bm.normal_update()
    folds, crossings, _ = flow.refine_local(bm,True)
    if layout.profile and not folds and not crossings:
        grid = adaptive.Grid(bm, SimpleNamespace(cfg={"sharp":False}), None)
        base = grid.points()
        tip, width = layout.profile
        band = (base[:,2]-center[2])/scale > tip-2.1*width
        selected = coords[(coords[:,2]-center[2])/scale > tip-2.2*width]
        fitted = detail.recover(grid,surface,selected,~band,None)
        fitted = detail.protect_contacts(base,fitted,grid.faces,None)
        for v,p in zip(grid.verts, fitted):
            v.co = p
        bm.normal_update()
        if symmetry.count_folds(bm) or flow.intersections(bm):
            for v,p in zip(grid.verts, base):
                v.co = p
            bm.normal_update()
    bones = [(name, parent, list(Vector(a)*scale+Vector(center)), list(Vector(b)*scale+Vector(center)))
             for name,parent,a,b in layout.bones]
    stats = dict(folds=folds,intersections=crossings,initial_intersections=initial,
                 rings={name:len(rows) for name,rows in layout.loops.items()})
    return layout, bones, stats


def save_skin(folder, layout, bones, bm, inverse):
    """Diffuse across connected neighbors only, never across a narrow air gap."""
    count = len(bm.verts)
    weights = np.zeros((count,len(bones)))
    columns = {name:i for i,(name,_,_,_) in enumerate(bones)}
    for i, groups in enumerate(layout.weights):
        for name,value in groups.items():
            weights[i,columns[name]] = value
    links = np.array([(v.index,e.other_vert(v).index) for v in bm.verts for e in v.link_edges])
    src,dst = links.T
    xyz = np.array([v.co[:] for v in bm.verts])
    lengths = np.linalg.norm(xyz[src]-xyz[dst],axis=1)
    if np.any(lengths<=0):
        raise ValueError("Spigolo nullo nella griglia del bipede")
    # Conductance falls with length so micro-edges don't span a large pose delta.
    conductance = lengths**-1.6
    factor = (conductance/np.bincount(src,weights=conductance)[src])[:,None]
    for _ in range(round(132*(layout.k/10)**2)):
        sums = np.zeros_like(weights)
        np.add.at(sums,src,weights[dst]*factor)
        weights = .34*weights+.66*sums
    weights[weights < .002] = 0
    keep = np.argsort(weights,axis=1)[:,:-4]
    np.put_along_axis(weights,keep,0,axis=1)
    weights /= weights.sum(axis=1,keepdims=True)
    mask = np.zeros(count, dtype=np.int32)
    # Unique vertex label per closed circuit. A shared region ID would also
    # mark every longitudinal edge joining adjacent anatomical rings.
    serial = 0
    for name, rows in layout.loops.items():
        for row in rows:
            serial += 1
            mask[row] = -serial if name.startswith(("eye", "mouth")) else serial
    np.savez(folder/"skin.npz",weights=weights.astype(np.float32),mask=mask)
    return [(name,parent,list(inverse @ Vector(a)),list(inverse @ Vector(b)))
            for name,parent,a,b in bones]
