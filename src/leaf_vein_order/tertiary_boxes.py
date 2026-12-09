"""3° vein density from square sample boxes, following Scoffoni & Sack.

1° and 2° veins are traced on the whole leaf, while 3° veins are painted only
inside a few square boxes of fixed size (mm).  For each box:

* area ``A_box``: confirmed leaf-mask pixels inside the box, so parts of the
  box beyond the margin or over holes do not count;
* ``L1_box``, ``L2_box``, ``L3_box``: lengths of the measured whole-leaf 1°,
  2°, and 3° skeletons clipped to the box (3° painted outside every box is
  ignored);
* uncorrected 3° VLA ``L3_box / A_box``;
* corrected 3° VLA ``(L2_box + L3_box) / A_box - VLA2``, the formula of the
  Prometheus protocol, which removes the bias from the amount of 2° vein that
  happens to fall in the box.

The leaf's 3° VLA is the mean corrected value over the boxes, and major VLA is
``VLA1 + VLA2 + VLA3``.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

import numpy as np
from skan import Skeleton
from skan.csr import summarize

from .calibration import millimetres_per_pixel, validate_positive_finite
from .skeleton import drop_isolated_pixels

TERTIARY_BOX_COLUMNS = [
    "image_name",
    "box_id",
    "center_row",
    "center_col",
    "size_mm",
    "size_px",
    "leaf_area_px",
    "leaf_area_mm2",
    "leaf_fraction",
    "primary_length_px",
    "primary_length_mm",
    "secondary_length_px",
    "secondary_length_mm",
    "tertiary_length_px",
    "tertiary_length_mm",
    "vla3_uncorrected_mm_per_mm2",
    "vla3_corrected_mm_per_mm2",
]

# metadata.yaml に残す計算方法。
TERTIARY_BOX_METHOD = {
    "box": "square of fixed size in mm, centred on the clicked point",
    "area": "confirmed leaf-mask pixels inside the box",
    "lengths": "measured whole-leaf 1°/2°/3° skeletons (spurs removed first) clipped to the box",
    "vla3_corrected": "(L2_box + L3_box) / A_box - VLA2 (Scoffoni & Sack protocol)",
    "vla3_leaf": "mean of the corrected box values",
    "vla_major": "VLA1 + VLA2 (whole leaf) + VLA3 (boxes)",
}


def box_bounds(
    center_rc: Sequence[float], size_px: float
) -> tuple[int, int, int, int]:
    """Return the box's ``(row_start, row_stop, col_start, col_stop)`` in pixels.

    The bounds are not clipped to the image, so drawing and measuring use the
    same square.  ``stop`` is exclusive, as in NumPy slices.
    """
    side = max(int(round(size_px)), 1)
    row_start = int(round(float(center_rc[0]) - side / 2))
    col_start = int(round(float(center_rc[1]) - side / 2))
    return row_start, row_start + side, col_start, col_start + side


def measure_tertiary_boxes(
    centers_rc: Sequence[Sequence[float]],
    size_mm: float,
    pixel_size_mm: float,
    order_skeletons: Mapping[int, np.ndarray],
    leaf_mask: np.ndarray | None,
    shape: Sequence[int],
    vla2_mm_per_mm2: float | None,
    image_name: str = "",
) -> list[dict[str, Any]]:
    """Measure each sample box; see the module docstring for the definitions."""
    size_mm = validate_positive_finite(size_mm, "Box size (mm)")
    pixel_size_mm = millimetres_per_pixel(pixel_size_mm)
    size_px = size_mm / pixel_size_mm
    height, width = int(shape[0]), int(shape[1])
    leaf = None if leaf_mask is None else np.asarray(leaf_mask) > 0

    rows: list[dict[str, Any]] = []
    for box_id, center in enumerate(centers_rc, start=1):
        row_start, row_stop, col_start, col_stop = box_bounds(center, size_px)
        side = row_stop - row_start
        region = (
            slice(max(row_start, 0), min(row_stop, height)),
            slice(max(col_start, 0), min(col_stop, width)),
        )
        if leaf is not None:
            area_px = int(np.count_nonzero(leaf[region]))
        else:
            area_px = int(
                max(region[0].stop - region[0].start, 0)
                * max(region[1].stop - region[1].start, 0)
            )
        area_mm2 = area_px * pixel_size_mm**2

        lengths_px = {}
        for order in (1, 2, 3):
            skeleton = order_skeletons.get(order)
            lengths_px[order] = (
                skeleton_length(np.asarray(skeleton)[region]) if skeleton is not None else 0.0
            )
        lengths_mm = {order: value * pixel_size_mm for order, value in lengths_px.items()}

        uncorrected = corrected = None
        if area_mm2 > 0:
            uncorrected = lengths_mm[3] / area_mm2
            if vla2_mm_per_mm2 is not None:
                corrected = (lengths_mm[2] + lengths_mm[3]) / area_mm2 - float(vla2_mm_per_mm2)

        rows.append({
            "image_name": image_name,
            "box_id": box_id,
            "center_row": float(center[0]),
            "center_col": float(center[1]),
            "size_mm": size_mm,
            "size_px": side,
            "leaf_area_px": area_px,
            "leaf_area_mm2": area_mm2,
            "leaf_fraction": area_px / float(side * side),
            "primary_length_px": lengths_px[1],
            "primary_length_mm": lengths_mm[1],
            "secondary_length_px": lengths_px[2],
            "secondary_length_mm": lengths_mm[2],
            "tertiary_length_px": lengths_px[3],
            "tertiary_length_mm": lengths_mm[3],
            "vla3_uncorrected_mm_per_mm2": uncorrected,
            "vla3_corrected_mm_per_mm2": corrected,
        })
    return rows


def apply_tertiary_boxes(
    rows: Sequence[Mapping[str, Any]],
    box_rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return measurement rows whose 3° and major VLA come from the boxes.

    Whole-ROI lengths of 3° labels mean nothing once 3° is painted only in
    boxes, so the 3° and major rows keep their VLA only (``vla_source``
    says where it came from) and leave length and pixel columns blank.
    Without boxes every row is returned unchanged with ``vla_source = roi``.
    """
    updated = [{**row, "vla_source": "roi"} for row in rows]
    if not box_rows:
        return updated

    corrected = [row["vla3_corrected_mm_per_mm2"] for row in box_rows]
    vla3 = None if any(value is None for value in corrected) else float(np.mean(corrected))
    by_name = {row["label_name"]: row for row in updated}
    vla1 = by_name["primary"].get("vla_mm_per_mm2")
    vla2 = by_name["secondary"].get("vla_mm_per_mm2")

    blank = dict.fromkeys(
        ("area_px", "skeleton_pixels", "length_px", "vla_px_per_px2", "length_mm")
    )
    by_name["tertiary"].update(
        blank, vla_mm_per_mm2=vla3, vla_source=f"tertiary_boxes (n={len(box_rows)})"
    )
    by_name["major"].update(
        blank,
        vla_mm_per_mm2=(
            vla1 + vla2 + vla3 if None not in (vla1, vla2, vla3) else None
        ),
        vla_source=f"1+2 roi, 3 tertiary_boxes (n={len(box_rows)})",
    )
    return updated


def skeleton_length(skeleton: np.ndarray) -> float:
    """Return the skan branch length in px of a skeleton, as for whole labels.

    The skeleton is used as given (not skeletonized again), so a piece clipped
    by a box edge keeps its pixels; single isolated pixels have no length.
    """
    pixels = drop_isolated_pixels((np.asarray(skeleton) > 0).astype(np.uint8))
    if not np.any(pixels):
        return 0.0
    table = summarize(Skeleton(pixels, spacing=1), separator="-")
    return float(table["branch-distance"].sum()) if len(table) else 0.0
