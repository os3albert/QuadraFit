# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a closed all-quad shell using fitted sections and two square caps."""
from math import sqrt

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from patch import Sculpt, align, resample


def budget(target, span, circumference):
    # k cells per side of each square cap, 4*k points per transverse ring.
    options = []
    for k in range(2, int(sqrt(target/2))+1):
        n = max(2, round((target-2*k*k)/(4*k)))
        aspect = (span/n)/(circumference/(4*k))
        cost = abs((2*k*k + 4*k*n)/target-1) + 0.17 * abs(np.log(aspect))
        options.append((cost, k, n))
    return min(options)[1:]


def cap(sculpt, ring, center, k, points, faces):
    # Map nested squares to the ring by normalized perimeter distance.
    grid = {}
    for j in range(k+1):
        for i in range(k+1):
            u, v = 2*i/k-1, 2*j/k-1
            r = max(abs(u), abs(v))
            if r == 1:
                idx = i if j == 0 else k+j if i == k else 3*k-i if j == k else 4*k-j
                grid[i,j] = ring[idx]
                continue
            if r == 0:
                p = center
            else:
                x, y = u/r, v/r
                t = (1+x if y == -1 else 3+y if x == 1 else 5-x if y == 1 else 7-y)*k/2
                a = int(t) % (4*k)
                b = (a+1) % (4*k)
                rim = points[ring[a]].lerp(points[ring[b]], t-int(t))
                p = sculpt.project(center.lerp(rim, r))
            grid[i,j] = len(points)
            points.append(p)
    for i in range(k):
        for j in range(k):
            faces.append([grid[i,j], grid[i+1,j], grid[i+1,j+1], grid[i,j+1]])


def generate(obj, bm, target, variant):
    if target < 40:
        raise ValueError("Il metodo a sezioni richiede almeno 40 quad")
    sculpt = Sculpt(obj, bpy.context.evaluated_depsgraph_get())
    center = sculpt.points.mean(axis=0)
    _, vectors = np.linalg.eigh(np.cov(sculpt.points.T))
    axis = vectors[:, -1]
    heights = (sculpt.points-center) @ axis
    lo, hi = heights.min(), heights.max()
    length = hi-lo
    transverse = np.ptp(sculpt.points @ vectors[:, :2], axis=0)
    radius = transverse.mean()/2
    if radius <= 0 or length <= 0:
        raise ValueError("Volume insufficiente")
    inset = min(0.23*length, radius*(0.32, 0.22, 0.42, 0.28)[variant % 4])
    start, end = lo+inset, hi-inset
    reference = Vector(center + vectors[:, 0]*radius)
    direction = Vector(axis)

    def cut(height, candidates=None):
        row = sculpt.section(reference + direction*float(height), direction, single=True,
                             heights=heights, level=height, candidates=candidates)
        return row

    mid = cut((start+end)/2)
    circumference = sum((p-mid[i-1]).length for i, p in enumerate(mid))
    if circumference < 1e-10:
        raise ValueError("Sezione nulla")
    k, n = budget(target, end-start, circumference)
    width = k*4
    points = []
    faces = []
    prev = None
    # Sweep the triangle intervals only once, rather than rescanning the
    # entire sculpture for every ring.
    bounds = heights[sculpt.tri]
    lower, upper = bounds.min(axis=1), bounds.max(axis=1)
    enter, leave = np.argsort(lower), np.argsort(upper)
    active = set()
    left = right = 0
    for j, height in enumerate(np.linspace(start, end, n+1)):
        threshold = height - sculpt.size*1e-8
        while left < len(enter) and lower[enter[left]] <= threshold:
            active.add(enter[left])
            left += 1
        while right < len(leave) and upper[leave[right]] <= threshold:
            active.discard(leave[right])
            right += 1
        line = resample(cut(height, sculpt.tri[sorted(active)]), width, True)
        if prev is not None:
            line = align(prev, line, True)
            for i in range(width):
                a = (j-1)*width+i
                b = (j-1)*width+(i+1)%width
                faces.append([a,b,b+width,a+width])
        points.extend(line)
        prev = line
    for offset, sign in ((0,-1), (n*width,1)):
        ring = list(range(offset, offset+width))
        origin = sum((points[i] for i in ring), Vector()) / width
        tip = sculpt.tree.ray_cast(origin, direction*sign)[0]
        if tip is None:
            raise ValueError("Estremità non raggiungibile. Prova le guide")
        cap(sculpt, ring, tip, k, points, faces)

    verts = [bm.verts.new(p) for p in points]
    for f in faces:
        bm.faces.new([verts[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    # Relax the cap corners into the surrounding rings. Equalize the two
    # directions without changing the eight valence-three poles.
    for _ in range(6):
        moves = []
        for v in verts:
            avg = sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges)
            moves.append(sculpt.project(v.co.lerp(avg, 0.52)))
        for v, p in zip(verts, moves):
            v.co = p
    bm.normal_update()
    validate(bm, sculpt.tree)


def validate(bm, tree):
    for f in bm.faces:
        p = f.calc_center_median()
        _, normal, _, dist = tree.find_nearest(p)
        if f.normal.dot(normal) < 0.15 or dist > 0.05:
            raise ValueError("Il volume si ripiega. Usa le guide o il confronto automatico")
        for loop in f.loops:
            a = loop.link_loop_prev.vert.co - loop.vert.co
            b = loop.link_loop_next.vert.co - loop.vert.co
            if b.cross(a).dot(f.normal) <= 0:
                raise ValueError("Quad concavo nella ricostruzione a sezioni")
