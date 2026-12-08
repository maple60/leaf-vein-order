"""Distance from the leaf margin and lamina to the nearest 1° or 2° centreline.

Only 1° and 2° veins are used: they are traced on the whole leaf, while 3°
veins are usually measured in sample boxes, so a whole-leaf distance to 3°
veins would mostly measure the distance to unpainted parts.

The target of every distance is the measured skeleton (centreline) of each
order: the same pixels whose length gives the vein length, so 1° is the single
base-apex path.  Distances are straight-line (Euclidean) and are not limited to
the lamina, so in deeply lobed leaves they may cross a sinus.

Two regions are summarized for each order definition:

* ``margin``: the 0.5-level contour of the hole-filled leaf mask, resampled
  every 1 px along its length.  Each point is also written to a CSV, in contour
  order, so points near the base, veins reaching the margin, or the ROI edge
  can be filtered afterwards.  Nothing is excluded here.
* ``lamina``: leaf-mask pixels not labelled 1° or 2°.  3° and minor veins
  count as lamina, so the result does not depend on how much of the leaf has
  3° labels, and every definition shares one set of pixels.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
from scipy import ndimage
from skimage.measure import find_contours

from .calibration import millimetres_per_pixel

# 1°、2° を単独で、さらに 1°+2° を合算で測る。3° は葉全体には塗らないので使わない。
DISTANCE_DEFINITIONS = (
    ("primary", "1", (1,)),
    ("secondary", "2", (2,)),
    ("primary_secondary", "1+2", (1, 2)),
)

DISTANCE_REGIONS = ("margin", "lamina")

_STATISTICS = ("mean", "sd", "min", "p10", "p25", "median", "p75", "p90", "max")

DISTANCE_SUMMARY_COLUMNS = [
    "image_name",
    "label_name",
    "label_value",
    "region",
    "n_points",
    "pixel_size_mm",
    *[f"{stat}_px" for stat in _STATISTICS],
    *[f"{stat}_mm" for stat in _STATISTICS],
]

MARGIN_POINT_COLUMNS = [
    "contour_id",
    "point_index",
    "row",
    "col",
    "on_roi_edge",
    "arc_length_px",
    "arc_length_mm",
    "base_distance_px",
    "base_distance_mm",
    *[f"distance_{name}_px" for name, _, _ in DISTANCE_DEFINITIONS],
    *[f"distance_{name}_mm" for name, _, _ in DISTANCE_DEFINITIONS],
]

# metadata.yaml に残す計測の定義。
DISTANCE_METHOD = {
    "target": "measured 1° and 2° skeletons (centrelines); 1° is the base-apex path",
    "metric": "Euclidean (straight line, not constrained to the lamina)",
    "margin": "0.5-level contour of the hole-filled leaf mask, resampled every 1 px",
    "lamina": "leaf-mask pixels not labelled 1° or 2° (3° and minor veins included)",
    "margin_start": "contour vertex nearest the 1° base, when the base is known",
    "filtering": "none; filter the margin point table afterwards",
}


@dataclass(slots=True)
class VeinDistanceResult:
    """Summary rows and the per-point margin table."""

    summary: list[dict[str, Any]]
    margin_points: pd.DataFrame


def measure_vein_distances(
    leaf_mask: np.ndarray,
    order_labels: np.ndarray,
    order_skeletons: Mapping[int, np.ndarray],
    pixel_size_mm: float | None = None,
    image_name: str = "",
    base_rc: Sequence[float] | None = None,
) -> VeinDistanceResult:
    """Measure margin and lamina distances to each order definition's skeleton.

    ``order_skeletons`` maps each single order (1, 2) to the skeleton used for
    its length; other orders are ignored.  ``base_rc`` (the 1° base) sets where each margin contour
    starts and gives ``base_distance`` for filtering near the petiole.
    """
    leaf = np.asarray(leaf_mask) > 0
    labels = np.asarray(order_labels)
    if leaf.ndim != 2 or leaf.shape != labels.shape:
        raise ValueError("leaf_mask and order_labels must be 2D arrays of the same shape.")
    if pixel_size_mm is not None:
        pixel_size_mm = millimetres_per_pixel(pixel_size_mm)

    points = _margin_points(leaf, base_rc)
    lamina = leaf & ~np.isin(labels, (1, 2))
    lamina_index = np.nonzero(lamina)

    summary: list[dict[str, Any]] = []
    for name, value, orders in DISTANCE_DEFINITIONS:
        target = np.zeros(leaf.shape, dtype=bool)
        for order in orders:
            skeleton = order_skeletons.get(order)
            if skeleton is not None:
                target |= np.asarray(skeleton) > 0

        if np.any(target):
            distance = ndimage.distance_transform_edt(~target).astype(np.float32)
            margin_values = ndimage.map_coordinates(
                distance, [points["row"], points["col"]], order=1, mode="nearest"
            ) if len(points) else np.empty(0)
            lamina_values = distance[lamina_index]
        else:
            # 対象の次数が無い葉では距離を定義しない。
            margin_values = np.full(len(points), np.nan)
            lamina_values = np.full(len(lamina_index[0]), np.nan)

        points[f"distance_{name}_px"] = np.asarray(margin_values, dtype=float)
        for region, values in (("margin", margin_values), ("lamina", lamina_values)):
            summary.append({
                "image_name": image_name,
                "label_name": name,
                "label_value": value,
                "region": region,
                "n_points": int(len(values)),
                "pixel_size_mm": pixel_size_mm,
                **_statistics(np.asarray(values, dtype=float), pixel_size_mm),
            })

    scale = np.nan if pixel_size_mm is None else float(pixel_size_mm)
    for column in [c for c in MARGIN_POINT_COLUMNS if c.endswith("_mm")]:
        points[column] = points[column.removesuffix("_mm") + "_px"] * scale
    return VeinDistanceResult(summary=summary, margin_points=points[MARGIN_POINT_COLUMNS])


def _margin_points(leaf: np.ndarray, base_rc: Sequence[float] | None) -> pd.DataFrame:
    """Return the leaf outline resampled every 1 px, largest contour first."""
    filled = ndimage.binary_fill_holes(leaf)
    # 縁を1画素足して、ROI の端に接する葉でも輪郭を閉じる。
    contours = [
        contour - 1.0
        for contour in find_contours(np.pad(filled, 1).astype(np.float32), 0.5)
    ]
    contours.sort(key=lambda contour: -_contour_length(contour))
    height, width = leaf.shape

    frames = []
    for contour_id, contour in enumerate(contours):
        if base_rc is not None:
            contour = _start_near(contour, base_rc)
        steps = np.hypot(*np.diff(contour, axis=0).T)
        cumulative = np.concatenate([[0.0], np.cumsum(steps)])
        total = float(cumulative[-1])
        if total <= 0:
            continue
        n_points = max(int(round(total)), 1)
        arc = np.arange(n_points) * (total / n_points)
        rows = np.interp(arc, cumulative, contour[:, 0])
        cols = np.interp(arc, cumulative, contour[:, 1])
        frames.append(pd.DataFrame({
            "contour_id": contour_id,
            "point_index": np.arange(n_points),
            "row": rows,
            "col": cols,
            # 葉が ROI の端で切れている所は、本当の葉縁ではない。
            "on_roi_edge": (rows < 0) | (rows > height - 1) | (cols < 0) | (cols > width - 1),
            "arc_length_px": arc,
            "base_distance_px": (
                np.hypot(rows - base_rc[0], cols - base_rc[1])
                if base_rc is not None else np.nan
            ),
        }))
    if not frames:
        return pd.DataFrame({
            column: pd.Series(dtype=float)
            for column in MARGIN_POINT_COLUMNS
        })
    return pd.concat(frames, ignore_index=True)


def _contour_length(contour: np.ndarray) -> float:
    return float(np.hypot(*np.diff(contour, axis=0).T).sum())


def _start_near(contour: np.ndarray, point_rc: Sequence[float]) -> np.ndarray:
    """Rotate a closed contour so that it starts at the vertex nearest a point."""
    ring = contour[:-1] if np.allclose(contour[0], contour[-1]) else contour
    start = int(np.argmin(np.hypot(ring[:, 0] - point_rc[0], ring[:, 1] - point_rc[1])))
    ring = np.roll(ring, -start, axis=0)
    return np.vstack([ring, ring[:1]])


def _statistics(values: np.ndarray, pixel_size_mm: float | None) -> dict[str, float | None]:
    stats: dict[str, float | None] = {}
    finite = values[np.isfinite(values)]
    if finite.size:
        p10, p25, median, p75, p90 = np.percentile(finite, [10, 25, 50, 75, 90])
        px = {
            "mean": float(np.mean(finite)),
            "sd": float(np.std(finite, ddof=1)) if finite.size > 1 else None,
            "min": float(np.min(finite)),
            "p10": float(p10),
            "p25": float(p25),
            "median": float(median),
            "p75": float(p75),
            "p90": float(p90),
            "max": float(np.max(finite)),
        }
    else:
        px = dict.fromkeys(_STATISTICS)
    for stat in _STATISTICS:
        stats[f"{stat}_px"] = px[stat]
        stats[f"{stat}_mm"] = (
            px[stat] * float(pixel_size_mm)
            if px[stat] is not None and pixel_size_mm is not None
            else None
        )
    return stats
