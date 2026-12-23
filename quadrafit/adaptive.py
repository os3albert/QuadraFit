# SPDX-License-Identifier: GPL-3.0-or-later
"""Redistribute an all-quad grid on a reference surface without changing its loops."""

import numpy as np
from mathutils import Vector


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True).clip(1e-14)


class Grid:
    def __init__(self, bm, field, pairs):
        bm.verts.index_update()
        self.verts = list(bm.verts)
        self.field = field
        self.faces = np.array(
            [[v.index for v in f.verts] for f in bm.faces], dtype=np.int32
        )
        if self.faces.ndim != 2 or self.faces.shape[1] != 4:
            raise ValueError("Griglia incompleta")
        self.ids = self.faces.ravel()
        self.valence = np.bincount(self.ids, minlength=len(self.verts)).clip(1)
        self.border = np.array([v.is_boundary for v in self.verts])
        self.regular = (self.valence == 4) & ~self.border
        self.axis = pairs.axis if pairs else -1
        self.free = ~self.border
        if field.cfg["sharp"]:
            self.free &= [
                all(e.calc_face_angle(0) <= 0.6 for e in v.link_edges)
                for v in self.verts
            ]
        self.seam = np.zeros(len(self.verts), bool)
        if pairs:
            self.seam[[v.index for v in pairs.seam]] = True
            self.free[[v.index for _, v in pairs.pairs]] = False
        # The two neighbors that don't share a face at a regular vertex
        # continue one another. Keep these correspondences through every pass.
        rows = []
        for i in np.flatnonzero(self.regular):
            v = self.verts[i]
            loop = next(iter(v.link_loops))
            a, b = loop.link_loop_next.vert, loop.link_loop_prev.vert
            other = loop.link_loop_radial_next
            if other.vert != a:
                continue
            c = other.link_loop_next.link_loop_next.vert
            d = next(
                e.other_vert(v)
                for e in v.link_edges
                if e.other_vert(v) not in (a, b, c)
            )
            rows.extend(((a.index, i, d.index), (b.index, i, c.index)))
        self.rows = np.array(rows, dtype=np.int32).reshape(-1, 3).T

    def points(self):
        return np.array([v.co[:] for v in self.verts])

    def normals(self):
        return np.array([v.normal[:] for v in self.verts])

    def sum(self, values):
        return np.column_stack(
            [
                np.bincount(self.ids, x, minlength=len(self.verts))
                for x in values.reshape(-1, 3).T
            ]
        )

    def directions(self, xyz, normals):
        a, b, c = self.rows
        edges = xyz[[a, c]] - xyz[b]
        n = normals[b]
        return unit(edges - n * (edges * n).sum(axis=2, keepdims=True))

    def score(self, stats):
        if not self.rows.size:
            return
        xyz = self.points()
        a, b, c = self.rows
        left, right = [np.linalg.norm(xyz[q] - xyz[b], axis=1) for q in (a, c)]
        mismatch = abs(left - right) / (left + right).clip(1e-14)
        stats["spacing_error"] = float(mismatch.mean())
        stats["spacing_p95"] = float(np.percentile(mismatch, 95))
        d, e = self.directions(xyz, self.normals())
        angles = np.degrees(np.arccos((-d * e).sum(axis=1).clip(-1, 1)))
        stats["flow_angle"] = float(angles.mean())
        stats["flow_p95"] = float(np.percentile(angles, 95))
        stats["cost"] += 0.018 * stats["flow_angle"]
        if self.seam.any():
            cross = self.seam[self.rows[1]]
            if cross.any():
                stats["seam_angle"] = float(angles[cross].mean())
                stats["cost"] += 0.012 * stats["seam_angle"]
            stats["seam_poles"] = int((self.seam & ~self.regular & ~self.border).sum())
            stats["cost"] += 0.5 * stats["seam_poles"] / self.seam.sum().item()

    def improve(self, bm, tree, cfg, pairs):
        xyz = self.points()
        ids = np.flatnonzero(self.free)
        side = "xyz".index(cfg["bias_axis"])
        bias = (
            cfg["bias"]
            if not pairs and xyz[:, side].min() < 0 < xyz[:, side].max()
            else 0
        )
        for step in range(cfg["steps"]):
            if step % 3 == 0:
                weights = 1 + cfg["gain"] * self.field.samples(xyz).max(axis=1)
            n = self.normals()
            q = xyz[self.faces]
            center = q.mean(axis=1, keepdims=True)
            a, b = (q[:, :2] - q[:, 2:]).transpose(1, 0, 2)
            normal = unit(np.cross(a, b))
            u = (a + np.cross(b, normal)) * 0.25
            v = np.cross(normal, u)
            square = center + np.stack((u, v, -u, -v), axis=1)
            # Pull vertices toward adjacent faces with excess area per unit
            # detail. The local normalization preserves scale across components.
            mass = np.linalg.norm(np.cross(a, b), axis=1) * weights[self.faces].mean(
                axis=1
            )
            mass = np.repeat(mass.clip(1e-18), 4)
            mean = np.bincount(self.ids, mass, minlength=len(xyz)) / self.valence
            pressure = (mass / mean[self.ids] - 1).clip(-0.8, 1.4)
            push = (center - q) * pressure.reshape(-1, 4, 1)
            delta = self.sum(0.54 * (square - q) + 0.75 * push) / self.valence[:, None]
            # Diffuse residual area over several rings. This gives broad dense
            # features a pull even when every immediate neighbor is equally dense.
            if self.field.controls is not None:
                residual = np.log(mean.clip(1e-16))
                for radius in range(6):
                    cells = residual[self.faces].mean(axis=1)
                    smooth = (
                        np.bincount(self.ids, np.repeat(cells, 4), minlength=len(xyz))
                        / self.valence
                    )
                    if radius in (1, 5):
                        slope = cells[:, None] - smooth[self.faces]
                        delta += (
                            0.65
                            * self.sum((center - q) * slope[:, :, None])
                            / self.valence[:, None]
                        )
                    residual = smooth
            # Straighten opposite edges in the tangent plane without flattening
            # the curvature of an eyelid, knuckle or the symmetry seam.
            a, b, c = self.rows
            d, e = self.directions(xyz, n)
            lengths = np.linalg.norm(q - np.roll(q, 1, axis=1), axis=2)
            limit = np.full(len(xyz), np.inf)
            np.minimum.at(
                limit,
                self.ids,
                np.minimum(lengths, np.roll(lengths, -1, axis=1)).ravel(),
            )
            np.add.at(delta, b, 0.13 * (d + e) * limit[b, None])
            if bias:
                x = xyz[:, side]
                t = x / np.where(x > 0, x.max(), x.min())
                delta[:, side] += (
                    bias
                    * (1 - t * t) ** 2
                    * np.minimum(0.23 * limit, 0.11 * np.ptp(x) / cfg["steps"])
                )
            delta -= n * (n * delta).sum(axis=1, keepdims=True)
            if self.field.guide:
                for i in ids:
                    v = self.verts[i]
                    to_line = self.field.line(v.co) - v.co
                    if to_line.length < 0.48 * sum(
                        e.calc_length() for e in v.link_edges
                    ) / len(v.link_edges):
                        delta[i] += (
                            cfg["pull"] * 0.55 * (np.asarray(to_line) - delta[i])
                        )
            if pairs:
                delta[self.seam, self.axis] = 0
            desired = xyz + delta
            for i in ids:
                hit, normal, _, dist = tree.find_nearest(Vector(desired[i]))
                v = self.verts[i]
                if hit is None or normal.dot(v.normal) < 0.35 or dist > 0.45 * limit[i]:
                    continue
                if self.seam[i]:
                    hit[self.axis] = 0
                offset = hit - v.co
                point = v.co + offset * min(
                    1.0, 0.26 * limit[i] / max(1e-14, offset.length)
                )
                if not pairs or self.seam[i] or point[self.axis] > 0:
                    v.co = point
            if pairs:
                pairs.sync(bm)
            else:
                bm.normal_update()
            next_xyz = self.points()
            if np.linalg.norm(next_xyz - xyz, axis=1).max() < 1e-8:
                break
            xyz = next_xyz
        return step + 1

    def fair_positions(self, protected, steps, pairs):
        """Diffuse changes of direction along actual edge rows in the tangent plane."""
        base = self.points()
        xyz = base.copy()
        n = self.normals()
        free = self.free & self.regular & ~protected
        if pairs:
            pos = np.array([a.index for a, b in pairs.pairs], dtype=int)
            neg = np.array([b.index for a, b in pairs.pairs], dtype=int)

            def sync(points):
                points[neg] = points[pos]
                points[neg, self.axis] *= -1
                return points

        q = base[self.faces]

        def corners(p):
            edges = p - np.roll(p, 1, axis=1)
            turns = np.cross(edges, np.roll(edges, -1, axis=1))
            return turns, np.linalg.norm(edges, axis=2)

        turns, lengths = corners(q)
        limit = np.full(len(base), np.inf)
        np.minimum.at(
            limit, self.ids, np.minimum(lengths, np.roll(lengths, -1, axis=1)).ravel()
        )
        fn = unit(turns.sum(1))
        free[self.faces[(n[self.faces] * fn[:, None, :]).sum(2).min(1) < 0.84]] = False
        if pairs:
            free[pos] &= ~protected[neg] & (base[pos, self.axis] > 0.21 * limit[pos])
        det = (turns * fn[:, None, :]).sum(2)
        angles = det / (lengths * np.roll(lengths, -1, axis=1)).clip(1e-22)
        area = det.sum(1)
        a, b, c = self.rows
        for _ in range(steps):
            d, e = self.directions(xyz, n)
            # d+e is zero on a straight row, even with nonuniform spacing.
            # Distribute its correction across the full three-vertex stencil.
            residual = (d + e) * limit[b, None]
            # Give gentle turns and mid-size kinks priority over abrupt creases.
            bend = np.linalg.norm(d + e, axis=1)
            residual *= (
                1
                + 0.46 * np.exp(-((bend / 0.07) ** 2))
                + 0.85 * np.exp(-(((bend - 0.18) / 0.095) ** 2))
            )[:, None]
            move = np.zeros_like(base)
            np.add.at(move, b, 0.118 * residual)
            np.add.at(move, a, -0.027 * residual)
            np.add.at(move, c, -0.027 * residual)
            # Equalize spacing along each row, independently of its crossing.
            direction = unit(e - d)
            span = np.linalg.norm(xyz[c] - xyz[b], axis=1) - np.linalg.norm(
                xyz[a] - xyz[b], axis=1
            )
            lateral = np.zeros_like(base)
            np.add.at(
                lateral,
                b,
                0.05
                * direction
                * np.clip(span, -0.33 * limit[b], 0.33 * limit[b])[:, None],
            )
            lateral[~free] = 0
            if pairs:
                lateral[self.seam, self.axis] = 0
                sync(lateral)
            # Diffuse along adjacent rows so a correction cannot kink a crossing.
            for _ in range(3):
                block = lateral[self.faces]
                lateral = (
                    self.sum((block + np.roll(block, 1, axis=1)) * 0.5)
                    / self.valence[:, None]
                )
            move += lateral
            offset = xyz - base
            move -= 0.035 * offset
            move -= n * (move * n).sum(1, keepdims=True)
            move[~free] = 0
            move[self.seam, self.axis] = 0
            shift = offset + move
            xyz = (
                base
                + shift
                * np.minimum(
                    1, 0.20 * limit / np.linalg.norm(shift, axis=1).clip(1e-16)
                )[:, None]
            )
            if pairs:
                sync(xyz)
        for _ in range(5):
            turn, edge = corners(xyz[self.faces])
            signed = (turn * fn[:, None, :]).sum(2)
            sine = signed / (edge * np.roll(edge, -1, axis=1)).clip(1e-22)
            bad = (sine < np.minimum(0.35, angles * 0.88)).any(1) | (
                abs(signed.sum(1) - area) > 0.17 * area
            )
            if not bad.any():
                return xyz
            locked = np.zeros(len(base), bool)
            locked[self.faces[bad]] = True
            if pairs:
                locked[pos] |= locked[neg]
                locked[neg] = locked[pos]
            xyz[locked] = base[locked]
        raise ValueError("Quad troppo compressi")
