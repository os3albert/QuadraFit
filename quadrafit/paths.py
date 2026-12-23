# SPDX-License-Identifier: GPL-3.0-or-later
"""Extract real edge paths, distinct from face strips in Edit Mode."""

import numpy as np
from .parts import array


def cycle(ring):
    """Check that a label still denotes one closed circuit after editing."""
    vertices, valence = np.unique(ring, return_counts=True)
    if (valence != 2).any():
        return False
    graph = {v: [] for v in vertices}
    for a, b in ring:
        graph[a].append(b)
        graph[b].append(a)
    seen = set()
    stack = [vertices[0]]
    while stack:
        v = stack.pop()
        if v not in seen:
            seen.add(v)
            stack.extend(graph[v])
    return len(seen) == len(vertices)


def principal(mesh, width, size, start, owner, ids, twin, tags, mirror_axis, barriers):
    # At a four-valent interior vertex, turn twice around the same vertex.
    # This is the unique continuation not sharing a quad with the incoming edge.
    vi = array(mesh.loops, "vertex_index")
    n = len(mesh.vertices)
    ne = len(mesh.edges)
    degree = np.bincount(vi, minlength=n)
    regular = degree == 4
    regular[vi[twin < 0]] = False
    regular[vi[size[owner] != 4]] = False
    step = start[owner] + (np.arange(len(ids)) - start[owner] + 1) % size[owner]
    cross = twin[step]
    forward = np.where((cross >= 0) & regular[vi[step]], step[cross], -1)
    valid = np.flatnonzero(twin >= 0)
    # Reject inconsistent winding rather than connecting two unrelated edges.
    broken = valid[vi[step[valid]] != vi[twin[valid]]]
    forward[broken] = -1
    pos = array(mesh.vertices, "co", 3, np.float32)
    edges = array(mesh.edges, "vertices", 2)
    lengths = np.linalg.norm(pos[edges[:, 1]] - pos[edges[:, 0]], axis=1)
    marked = np.zeros(ne, bool)
    hints = mesh.attributes.get("qf_flow")
    if hints and hints.domain == "EDGE" and hints.data_type == "INT":
        marked |= array(hints.data, "value") != 0
    contours = []
    reserved = np.zeros(ne, bool)
    rings = mesh.attributes.get("qf_rings")
    if rings and rings.domain == "POINT" and rings.data_type == "INT":
        labels = array(rings.data, "value")[edges]
        anatomy = (labels[:, 0] != 0) & (labels[:, 0] == labels[:, 1])
        # Only the edges of this circuit have to be continuous. A sharp
        # transverse edge at a nostril must not break the lip contour.
        if (labels < 0).any():
            regular_degree = np.bincount(edges.ravel(), minlength=n) == 4
            for label in np.unique(labels[anatomy, 0]):
                line = np.flatnonzero(anatomy & (labels[:, 0] == label))
                if (
                    len(line) < 4
                    or barriers[line].any()
                    or not regular_degree[edges[line]].all()
                    or not cycle(edges[line])
                ):
                    continue
                contours.append(
                    (label < 0, True, float(lengths[line].sum()), True, line)
                )
                reserved[line] = True
    # Each tagged facial band has a closed contour where the next band starts.
    face_zone = np.zeros(ne, bool)
    if tags is not None:
        # Follow the interface between consecutive labelled bands, even at
        # cap corners where ordinary opposite-edge continuation is undefined.
        face_zone[ids[tags[owner] > 0]] = True
        count = np.bincount(ids, minlength=ne)
        twice = np.flatnonzero((count == 2) & face_zone)
        first = (count.cumsum() - count)[twice]
        order = ids.argsort()
        a, b = tags[owner[order[first]]], tags[owner[order[first + 1]]]
        labels = np.minimum(a, b)
        interface = (a > 0) & (b > 0) & (a // 10 == b // 10) & (abs(a - b) == 1)
        stop = np.zeros(n, bool)
        stop[edges[barriers & face_zone]] = True
        for label in np.unique(labels[interface]):
            line = twice[interface & (labels == label)]
            if len(line) >= 4 and not stop[edges[line]].any() and cycle(edges[line]):
                contours.append((True, False, 0.0, True, line))
    visited = np.zeros(ne, bool)
    paths = contours
    # Visiting endpoints first makes open chains independent of seed location.
    ends = valid[forward[twin[valid]] < 0]
    for root in np.concatenate((ends, valid)):
        if visited[ids[root]]:
            continue
        path = []
        loop = root
        while loop >= 0 and twin[loop] >= 0 and not visited[ids[loop]]:
            path.append(loop)
            visited[ids[loop]] = True
            loop = forward[loop]
        closed = loop == root
        line = ids[path]
        if reserved[line].any():
            continue
        guided = marked[line].any()
        if len(line) < (1 if guided else 4):
            continue
        if face_zone[line].any():
            continue
        verts = vi[path]
        if len(set(verts)) != len(verts):
            continue
        # Prefer complete circuits and long coherent paths over short fragments.
        length = float(lengths[line].sum())
        if not length:
            continue
        score = (
            length**0.5
            * (2.5 if closed else 1.0)
            / (1 + float(lengths[line].std()) / lengths[line].mean())
        )
        paths.append((False, guided, score, closed, line))

    # One graph step is a jump to the opposite edge of a quad. Suppress only
    # parallel neighbours, leaving transverse paths free to cross a chosen row.
    opposite = np.full((ne, 2), -1, dtype=np.int32)
    half = valid[valid < twin[valid]]
    for k, i in enumerate((half, twin[half])):
        opposite[ids[i], k] = ids[step[step[i]]]
    reflected = None
    if mirror_axis is not None:
        reflected = reflected_edges(pos, edges, mirror_axis)
    if reflected is not None:
        edge_paths = np.full(ne, -1, dtype=int)
        for index, entry in enumerate(paths):
            edge_paths[entry[-1]] = index
    kinds = np.zeros(ne, np.int32)
    blocked = np.zeros(ne, bool)
    selected = []
    for ring, guided, _, closed, line in sorted(
        paths, key=lambda v: v[:3], reverse=True
    ):
        # A long spiral covering adjacent rows is a poor landmark.
        if not guided and not ring and len(line) > width * 10:
            near = opposite[line].ravel()
            if np.isin(near[near >= 0], line, kind="sort").sum() > 0.15 * len(line):
                continue
        if kinds[line].any():
            continue
        if not ring and not guided and blocked[line].mean() > 0.20:
            continue
        group = [line]
        if reflected is not None:
            other = reflected[line]
            if (other >= 0).all() and not np.array_equal(np.sort(other), np.sort(line)):
                idx = edge_paths[other[0]]
                if (
                    idx >= 0
                    and not kinds[other].any()
                    and paths[idx][3] == closed
                    and len(paths[idx][-1]) == len(line)
                    and (edge_paths[other] == idx).all()
                ):
                    group.append(other)
        kind = 3 if ring else (1 if closed else 2)
        for path in group:
            kinds[path] = kind
            selected.append((len(path), bool(closed), kind))
        if ring:
            continue
        frontier = np.concatenate(group)
        blocked[frontier] = True
        for _ in range(width - 1):
            neighbors = opposite[frontier].ravel()
            neighbors = neighbors[neighbors >= 0]
            frontier = neighbors[~blocked[neighbors]]
            if not len(frontier):
                break
            blocked[frontier] = True
    return kinds, selected


def reflected_edges(pos, edges, axis):
    # Use a normalised spatial key for translated centre planes. Only match
    # bijective reflected edges, never add a segment missing from the mesh.
    extent = np.ptp(pos, axis=0).max()
    if not extent:
        return None
    xyz = np.rint(
        (pos.astype(float) - 0.5 * (pos.max(0) + pos.min(0))) * (1e5 / extent)
    ).astype(np.int64)
    keys = {tuple(v): i for i, v in enumerate(xyz)}
    if len(keys) != len(pos):
        return None
    xyz[:, axis] *= -1
    mirror = np.array([keys.get(tuple(v), -1) for v in xyz])
    edges_map = {tuple(sorted(e)): i for i, e in enumerate(edges)}
    return np.array([edges_map.get(tuple(sorted(e)), -1) for e in mirror[edges]])
