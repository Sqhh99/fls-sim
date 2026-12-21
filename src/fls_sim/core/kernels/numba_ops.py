"""Numba loops. Imported only when Numba is installed.

They release the GIL, so a GUI thread keeps running while they work.
"""

from __future__ import annotations

import math

import numba as nb
import numpy as np

LN10_20 = math.log(10.0) / 20.0


@nb.njit(inline="always", fastmath=True)
def _return_leg(px, py, pz, vx, vy, vz, tb, etat, rx, ry, rz, ux, uy, uz, c, exact):
    """Travel time, length, Doppler factor and direction of the leg scatterer -> element."""
    dx = rx + ux * tb - px
    dy = ry + uy * tb - py
    dz = rz + uz * tb - pz
    dv = dx * ux + dy * uy + dz * uz
    dd = dx * dx + dy * dy + dz * dz
    q = c * c - (ux * ux + uy * uy + uz * uz)
    t2 = (dv + math.sqrt(dv * dv + q * dd)) / q
    r = c * t2
    ir = -1.0 / r
    ex, ey, ez = (dx + ux * t2) * ir, (dy + uy * t2) * ir, (dz + uz * t2) * ir
    bp = ex * ux + ey * uy + ez * uz
    bk = ex * vx + ey * vy + ez * vz
    eta = etat * (c + bp) / (c + bk) if exact else etat + (bp - bk) / c
    return t2, r, eta, ex, ey, ez


@nb.njit(inline="always", fastmath=True)
def _gain(code, exponent, width_l, cl, sa):
    if code == 0:
        return 1.0
    if cl <= 0.0:
        return 0.0
    if code == 1:
        return cl if exponent == 1.0 else cl**exponent
    z = math.pi * width_l * sa
    return 1.0 if abs(z) < 1e-9 else math.sin(z) / z


@nb.njit(parallel=True, fastmath=True, cache=True, nogil=True)
def spread(out, posb, vel, tb, ar, ai, etat, vis, rxw, sub, vp, look, axis, c, exact, code, exponent, width_l,
           alpha0, f_ref, tp, fg, nodes, bary, w, beta):
    """Deposit every arrival on the coarse baseband grid ``out`` (M, Ng, Q)."""
    M, Ng, Q = out.shape
    K = tb.shape[0]
    tmax = Ng / fg
    two_w = 2.0 / w
    for m in nb.prange(M):
        L = np.empty(Q)
        s = sub[m]
        rx, ry, rz = rxw[m, 0], rxw[m, 1], rxw[m, 2]
        for k in range(K):
            if not (vis[k] >> s) & 1:
                continue
            t2, r, eta, ex, ey, ez = _return_leg(posb[k, 0], posb[k, 1], posb[k, 2], vel[k, 0], vel[k, 1], vel[k, 2],
                                                 tb[k], etat[k], rx, ry, rz, vp[0], vp[1], vp[2], c, exact)
            g = _gain(code, exponent, width_l, ex * look[0] + ey * look[1] + ez * look[2],
                      ex * axis[0] + ey * axis[1] + ez * axis[2])
            tc = tb[k] + t2 + 0.5 * tp / eta
            if g == 0.0 or tc >= tmax:
                continue
            g = g / r * math.exp(-LN10_20 * alpha0 * r)
            cyc = f_ref * tc
            ph = -2.0 * math.pi * (cyc - math.floor(cyc))
            cr, ci = math.cos(ph), math.sin(ph)
            vr, vi = g * (ar[k] * cr - ai[k] * ci), g * (ar[k] * ci + ai[k] * cr)
            if Q == 1:
                L[0] = 1.0
            else:
                tot = 0.0
                hit = -1
                for q in range(Q):
                    dd = eta - nodes[q]
                    if abs(dd) < 1e-15:
                        hit = q
                        dd = 1.0
                    L[q] = bary[q] / dd
                    tot += L[q]
                for q in range(Q):
                    L[q] = (1.0 if q == hit else 0.0) if hit >= 0 else L[q] / tot
            x = tc * fg
            i0 = int(math.ceil(x - 0.5 * w))
            for j in range(w):
                z = (i0 + j - x) * two_w
                ker = math.exp(beta * (math.sqrt(max(0.0, 1.0 - z * z)) - 1.0))
                idx = (i0 + j) % Ng
                for q in range(Q):
                    kq = ker * L[q]
                    out[m, idx, q] += complex(kq * vr, kq * vi)


@nb.njit(parallel=True, fastmath=True, cache=True, nogil=True)
def direct(out, posb, vel, tb, ar, ai, etat, vis, rxw, sub, vp, look, axis, c, exact, code, exponent, width_l,
           alpha0, fs, tp, kind, f1, f2, f0, taper, d1, d2):
    """Add closed-form echoes to the real pressure ``out`` (M, N). d1, d2: slope and curvature of absorption."""
    M, N = out.shape
    K = tb.shape[0]
    ramp = 0.5 * taper * tp
    slope = (f2 - f1) / tp
    kappa = (1.0 / f2 - 1.0 / f1) / tp if kind == 1 else 0.0
    two_pi = 2.0 * math.pi
    for m in nb.prange(M):
        s = sub[m]
        for k in range(K):
            if not (vis[k] >> s) & 1:
                continue
            t2, r, eta, ex, ey, ez = _return_leg(posb[k, 0], posb[k, 1], posb[k, 2], vel[k, 0], vel[k, 1], vel[k, 2],
                                                 tb[k], etat[k], rxw[m, 0], rxw[m, 1], rxw[m, 2], vp[0], vp[1], vp[2],
                                                 c, exact)
            g = _gain(code, exponent, width_l, ex * look[0] + ey * look[1] + ez * look[2],
                      ex * axis[0] + ey * axis[1] + ez * axis[2])
            if g == 0.0:
                continue
            g = g / r * math.exp(-LN10_20 * alpha0 * r)
            tau = tb[k] + t2
            path = -LN10_20 * c * tau
            n0 = max(0, int(math.ceil(tau * fs)))
            n1 = min(N, int(math.floor((tau + tp / eta) * fs)) + 1)
            for n in range(n0, n1):
                x = eta * (n / fs - tau)
                a = g
                da = 0.0                        # slope of the envelope, 1/s
                if ramp > 0.0:
                    e = min(x, tp - x)
                    if e < ramp:
                        w = math.pi * max(e, 0.0) / ramp
                        a *= 0.5 * (1.0 - math.cos(w))
                        da = g * eta * 0.5 * math.pi / ramp * math.sin(w) * (1.0 if x < 0.5 * tp else -1.0)
                if kind == 0:
                    ph, fi = two_pi * (f1 * x + 0.5 * slope * x * x), f1 + slope * x
                elif kind == 1:
                    ph, fi = two_pi / kappa * math.log1p(kappa * f1 * x), 1.0 / (1.0 / f1 + kappa * x)
                else:
                    ph, fi = two_pi * f0 * x, f0
                df = fi * eta - f0
                h = math.exp(path * (d1 * df + d2 * df * df))
                a *= h
                b = -h * path * (d1 + 2.0 * d2 * df) * da / two_pi
                cr, ci = math.cos(ph), math.sin(ph)
                out[m, n] += ar[k] * (a * cr - b * ci) - ai[k] * (a * ci + b * cr)
