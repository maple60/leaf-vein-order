import numpy as np
import pytest

from leaf_vein_order.order import _skeleton_and_length, measure_order_labels
from leaf_vein_order.tertiary_boxes import (
    apply_tertiary_boxes,
    box_bounds,
    measure_tertiary_boxes,
    skeleton_length,
)


def test_box_bounds_are_a_square_of_the_rounded_size_around_the_centre():
    assert box_bounds((50, 60), 20) == (40, 60, 50, 70)
    assert box_bounds((50.4, 60.6), 9.6) == (45, 55, 56, 66)
    # 画像の端を越えても切り詰めない（描画と計測で同じ正方形を使う）。
    assert box_bounds((2, 3), 10) == (-3, 7, -2, 8)


def test_skeleton_length_matches_whole_label_measurement():
    mask = np.zeros((60, 60), dtype=bool)
    mask[10:13, 5:55] = True
    mask[10:50, 30:33] = True
    skeleton, length = _skeleton_and_length(mask)
    assert skeleton_length(skeleton) == pytest.approx(length)
    assert skeleton_length(np.zeros((5, 5))) == 0.0


def _leaf_with_veins():
    """100 x 100 px leaf: a 2° vein along row 50 and 3° veins every 10 columns."""
    labels = np.zeros((100, 120), dtype=np.uint8)
    leaf = np.zeros(labels.shape, dtype=bool)
    leaf[:, :100] = True
    labels[50, 0:100] = 2
    for col in range(5, 100, 10):
        labels[20:49, col] = 3
    skeletons = {}
    measure_order_labels(labels, order_skeletons=skeletons)
    return labels, leaf, skeletons


def test_box_lengths_are_clipped_and_area_counts_only_the_leaf():
    labels, leaf, skeletons = _leaf_with_veins()
    # 0.1 mm/px, 4 mm の箱 = 40 px。中心 (40, 40) → 行 20–59、列 20–59。
    rows = measure_tertiary_boxes(
        [(40, 40), (40, 100)], 4.0, 0.1, skeletons, leaf, labels.shape, 0.5,
        image_name="leaf",
    )
    inside, margin = rows

    assert inside["size_px"] == 40
    assert inside["leaf_area_px"] == 1600
    assert inside["leaf_area_mm2"] == pytest.approx(16.0)
    assert inside["leaf_fraction"] == pytest.approx(1.0)
    # 2° は箱の幅 40 px。3° は列 25, 35, 45, 55 の4本で、各 28 px（行 20–48）。
    assert inside["secondary_length_px"] == pytest.approx(39, abs=1)
    assert inside["tertiary_length_px"] == pytest.approx(4 * 28, abs=4)
    l2, l3, area = inside["secondary_length_mm"], inside["tertiary_length_mm"], 16.0
    assert inside["vla3_uncorrected_mm_per_mm2"] == pytest.approx(l3 / area)
    assert inside["vla3_corrected_mm_per_mm2"] == pytest.approx((l2 + l3) / area - 0.5)

    # 葉縁にかかる箱は、葉の部分（列 80–99）だけを面積に数える。
    assert margin["leaf_area_px"] == 40 * 20
    assert margin["leaf_fraction"] == pytest.approx(0.5)


def test_corrected_vla_needs_2nd_order_vla_and_outside_boxes_have_no_value():
    labels, leaf, skeletons = _leaf_with_veins()
    rows = measure_tertiary_boxes(
        [(40, 40), (40, 300)], 4.0, 0.1, skeletons, leaf, labels.shape, None,
    )
    assert rows[0]["vla3_corrected_mm_per_mm2"] is None
    assert rows[0]["vla3_uncorrected_mm_per_mm2"] > 0
    assert rows[1]["leaf_area_px"] == 0
    assert rows[1]["vla3_uncorrected_mm_per_mm2"] is None


def test_box_rows_replace_tertiary_and_major_vla():
    labels, leaf, skeletons = _leaf_with_veins()
    labels[:, 0] = np.where(leaf[:, 0], 1, 0)  # 1° を左端に置く
    skeletons = {}
    rows = measure_order_labels(
        labels, leaf_mask=leaf, pixel_size_mm=0.1, order_skeletons=skeletons
    )
    by_name = {row["label_name"]: row for row in rows}
    vla2 = by_name["secondary"]["vla_mm_per_mm2"]
    box_rows = measure_tertiary_boxes(
        [(40, 40), (40, 70)], 4.0, 0.1, skeletons, leaf, labels.shape, vla2,
    )
    updated = {row["label_name"]: row for row in apply_tertiary_boxes(rows, box_rows)}

    vla3 = np.mean([row["vla3_corrected_mm_per_mm2"] for row in box_rows])
    assert updated["tertiary"]["vla_mm_per_mm2"] == pytest.approx(vla3)
    assert updated["tertiary"]["length_mm"] is None
    assert updated["tertiary"]["vla_source"] == "tertiary_boxes (n=2)"
    assert updated["major"]["vla_mm_per_mm2"] == pytest.approx(
        by_name["primary"]["vla_mm_per_mm2"] + vla2 + vla3
    )
    assert updated["primary_secondary"] == {**by_name["primary_secondary"], "vla_source": "roi"}

    unchanged = apply_tertiary_boxes(rows, [])
    assert [row["vla_source"] for row in unchanged] == ["roi"] * len(rows)
    assert unchanged[2]["length_mm"] == by_name["tertiary"]["length_mm"]


def test_qc_box_outline_lies_outside_the_box():
    from leaf_vein_order.order import QC_BOX_RGB, make_qc_overlay

    labels = np.zeros((40, 40), dtype=np.uint8)
    labels[10:30, 20] = 3
    overlay = make_qc_overlay(None, labels > 0, np.zeros_like(labels), labels, [(10, 30, 10, 30)])
    yellow = np.all(np.abs(overlay - np.array(QC_BOX_RGB) * 255) <= 1, axis=-1)
    assert yellow[8:10, 10:30].all() and yellow[30:32, 10:30].all()
    assert not yellow[10:30, 10:30].any()
