# SPDX-License-Identifier: GPL-3.0-or-later
"""Guarded tangential correction of the joined facial layers."""

import numpy as np


def proposal(grid, bands, mirror, blocked):
    p = grid.points()
    active = np.zeros(len(p), bool)
    active[grid.faces[bands > 0]] = True
    active &= ~blocked & grid.regular
    active &= active[mirror]
    # At a regular vertex the two continuations are defined by the fan,
    # not by proximity in space. Work in the shared tangent plane.
    left, mid, right = grid.rows
    d, e = grid.directions(p, grid.normals())
    a, b = [np.linalg.norm(p[k] - p[mid], axis=1) for k in (left, right)]
    residual = (d + e) * np.minimum(a, b)[:, None] + (d - e) * ((a - b) / 3)[:, None]
    move = np.zeros_like(p)
    np.add.at(move, mid, residual)
    move[~active] = 0
    # Bound by the shortest incident edge, including near pole transitions.
    shortest = np.full(len(p), np.inf)
    np.minimum.at(shortest, mid, np.minimum(a, b))
    move *= np.minimum(1, 2 * shortest / np.linalg.norm(move, axis=1).clip(1.0e-15))[
        :, None
    ]
    return 0.5 * (move + move[mirror] * [-1, 1, 1])


def flow_quality(grid, bands):
    angles = grid.directions(grid.points(), grid.normals())
    turn = np.degrees(np.arccos((-angles[0] * angles[1]).sum(1).clip(-1, 1)))
    result = []
    for lo in (0, 10, 20):
        ids = grid.faces[(bands > lo) & (bands < lo + 10)]
        group = turn[np.isin(grid.rows[1], ids)]
        if not len(group):
            raise ValueError("Percorsi incompleti")
        result.extend([group.mean(), np.percentile(group, 95)])
    return np.array(result)


def distances(head, surface):
    out = []
    for center, radii in [
        (head.eye, (0.27, 0.2)),
        (head.lips, (0.42, 0.17)),
        (head.nose, (0.22, 0.22)),
    ]:
        points = head.samples(center, np.array(radii) * head.width)
        # Measure the actual opposite side too. Do not reflect samples.
        if center == head.eye:
            other = head.samples((-center[0], center[1]), np.array(radii) * head.width)
            groups = (points, other)
        else:
            groups = (points,)
        for group in groups:
            d = np.array([surface.find_nearest(pt)[3] for pt in group])
            out.append([np.sqrt(np.mean(d * d)), d.max()])
    return np.array(out)
