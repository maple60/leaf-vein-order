"""A small synthetic vein mask for illustrating the tracing algorithm.

Real scans are not shipped with the repository, so the figures in
``vein_order_algorithms.qmd`` are drawn from this reproducible mask instead.
Coordinates are (row, column) in pixels; the leaf base is on the right.
"""

from __future__ import annotations

import numpy as np
from skimage.draw import disk

SHAPE = (520, 980)
NECKED = "lower3"


def _stamp(mask: np.ndarray, points: np.ndarray, radii: np.ndarray) -> None:
    """Draw a tube by stamping disks along densely sampled points."""
    for (row, col), radius in zip(points, radii):
        rr, cc = disk((row, col), max(radius, 0.8), shape=mask.shape)
        mask[rr, cc] = True


def _resample(points: np.ndarray, step: float = 0.5) -> np.ndarray:
    seg = np.linalg.norm(np.diff(points, axis=0), axis=1)
    distance = np.r_[0.0, np.cumsum(seg)]
    grid = np.arange(0.0, distance[-1], step)
    return np.column_stack([np.interp(grid, distance, points[:, i]) for i in (0, 1)])


def primary_curve(n: int = 2000) -> np.ndarray:
    """Midrib from the base (t = 0, right) to the apex (t = 1, left)."""
    t = np.linspace(0.0, 1.0, n)
    col = 930.0 - 880.0 * t
    row = 262.0 - 20.0 * t - 28.0 * np.sin(np.pi * t)
    return np.column_stack((row, col))


def primary_radius(t: np.ndarray) -> np.ndarray:
    return 11.0 - 8.0 * t


def _bezier(p0, p1, p2, n: int = 600) -> np.ndarray:
    t = np.linspace(0.0, 1.0, n)[:, None]
    p0, p1, p2 = (np.asarray(p, float) for p in (p0, p1, p2))
    return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t**2 * p2


def make_venation() -> dict:
    """Return the vein mask and the named curves used to build it."""
    mask = np.zeros(SHAPE, dtype=bool)
    primary = primary_curve()
    t_primary = np.linspace(0.0, 1.0, len(primary))
    _stamp(mask, _resample(primary), np.interp(
        np.linspace(0, 1, len(_resample(primary))), t_primary, primary_radius(t_primary)))

    secondaries: dict[str, np.ndarray] = {}
    for side, sign in (("upper", -1.0), ("lower", 1.0)):
        for k, t0 in enumerate((0.16, 0.32, 0.48, 0.64, 0.80)):
            origin = primary[int(t0 * (len(primary) - 1))]
            reach = 205.0 - 120.0 * t0  # shorter towards the apex
            control = origin + np.array([sign * 0.6 * reach, -0.3 * reach])
            tip = origin + np.array([sign * 0.95 * reach, -0.95 * reach])
            curve = _bezier(origin, control, tip)
            base_radius = 4.6 - 2.4 * t0
            s = np.linspace(0, 1, len(curve))
            radius = base_radius * (1.0 - 0.6 * s)
            if f"{side}{k}" == NECKED:
                # The mask narrows just beyond the midrib, as thresholding often
                # leaves at a junction.  Tracing must still go through it.
                radius = np.where((s > 0.06) & (s < 0.5), 0.7, radius)
            _stamp(mask, _resample(curve), np.interp(
                np.linspace(0, 1, len(_resample(curve))), np.linspace(0, 1, len(curve)), radius))
            secondaries[f"{side}{k}"] = curve

    # Percurrent tertiaries between neighbouring secondaries (thin rungs).
    tertiaries = []
    for side in ("upper", "lower"):
        for k in range(4):
            a, b = secondaries[f"{side}{k}"], secondaries[f"{side}{k + 1}"]
            for s in (0.45, 0.75):
                start = a[int(s * (len(a) - 1))]
                end = b[int((s - 0.12) * (len(b) - 1))]
                line = _resample(np.vstack((start, end)))
                _stamp(mask, line, np.full(len(line), 1.7))
                tertiaries.append(line)

    # A thin vein that cuts across the arch of one secondary: the shortest
    # geometric route between its origin and tip runs along this chord.
    arch = secondaries["upper1"]
    chord = _resample(np.vstack((arch[int(0.1 * (len(arch) - 1))], arch[int(0.93 * (len(arch) - 1))])))
    _stamp(mask, chord, np.full(len(chord), 1.1))

    return {
        "mask": mask,
        "primary": primary,
        "secondaries": secondaries,
        "tertiaries": tertiaries,
        "chord": chord,
    }
