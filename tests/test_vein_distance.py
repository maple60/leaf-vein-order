import numpy as np
import pytest

from leaf_vein_order.order import measure_order_labels
from leaf_vein_order.vein_distance import (
    DISTANCE_DEFINITIONS,
    MARGIN_POINT_COLUMNS,
    measure_vein_distances,
)


def _rectangle_leaf():
    """40 x 80 px blade with a horizontal 1° vein and one 2° vein above it."""
    leaf = np.zeros((60, 100), dtype=bool)
    leaf[10:50, 10:90] = True
    labels = np.zeros(leaf.shape, dtype=np.uint8)
    labels[29:32, 12:88] = 1
    labels[12:29, 50] = 2
    skeletons = {}
    measure_order_labels(
        labels, order_skeletons=skeletons, primary_endpoints_rc=((30, 12), (30, 87))
    )
    return leaf, labels, skeletons


def _summary(result):
    return {(row["label_name"], row["region"]): row for row in result.summary}


def test_margin_distance_measures_to_the_skeleton_centreline():
    leaf, labels, skeletons = _rectangle_leaf()
    result = measure_vein_distances(leaf, labels, skeletons, pixel_size_mm=0.1)
    rows = _summary(result)

    # 骨格は30行目。輪郭は葉の画素の外側 0.5 px (9.5 行目と 49.5 行目) を通る。
    primary = rows[("primary", "margin")]
    assert primary["max_px"] == pytest.approx(np.hypot(20.5, 2.5), abs=0.1)
    assert primary["max_mm"] == pytest.approx(primary["max_px"] * 0.1)
    assert primary["n_points"] == len(result.margin_points)
    # 外周 2 × (40 + 80) px を 1 px ごとに取る。
    assert len(result.margin_points) == pytest.approx(240, abs=2)

    # 2° は上半分にしかないので、合算すると上側の葉縁だけ距離が縮む。
    combined = result.margin_points["distance_primary_secondary_px"]
    assert np.all(combined <= result.margin_points["distance_primary_px"] + 1e-6)
    assert rows[("primary_secondary", "margin")]["mean_px"] < primary["mean_px"]


def test_every_definition_is_reported_and_missing_orders_are_blank():
    leaf, labels, skeletons = _rectangle_leaf()
    labels[labels == 2] = 0
    del skeletons[2]
    result = measure_vein_distances(leaf, labels, skeletons)
    rows = _summary(result)

    assert [name for name, _, _ in DISTANCE_DEFINITIONS] == [
        "primary", "secondary", "primary_secondary",
    ]
    assert len(result.summary) == 2 * len(DISTANCE_DEFINITIONS)
    secondary = rows[("secondary", "margin")]
    assert secondary["mean_px"] is None and secondary["n_points"] > 0
    assert result.margin_points["distance_secondary_px"].isna().all()
    # 2° が無ければ 1°+2° は 1° と同じ。
    assert rows[("primary_secondary", "lamina")]["mean_px"] == rows[("primary", "lamina")]["mean_px"]
    # 校正していなければ mm の列は空。
    assert rows[("primary", "margin")]["mean_mm"] is None
    assert result.margin_points["distance_primary_mm"].isna().all()
    assert list(result.margin_points.columns) == MARGIN_POINT_COLUMNS


def test_lamina_excludes_labelled_veins_and_holes_but_margin_ignores_holes():
    leaf, labels, skeletons = _rectangle_leaf()
    holed = leaf.copy()
    holed[40:45, 30:35] = False  # 食痕などの穴
    result = measure_vein_distances(holed, labels, skeletons)
    rows = _summary(result)

    assert rows[("primary", "lamina")]["n_points"] == np.count_nonzero(
        holed & ~np.isin(labels, (1, 2))
    )
    reference = measure_vein_distances(leaf, labels, skeletons)
    assert len(result.margin_points) == len(reference.margin_points)
    assert set(result.margin_points["contour_id"]) == {0}


def test_margin_starts_near_the_base_and_flags_roi_edges():
    leaf, labels, skeletons = _rectangle_leaf()
    leaf[:, :30] = False
    leaf[10:50, 0:30] = True  # 左端で ROI に接する
    result = measure_vein_distances(leaf, labels, skeletons, base_rc=(30, 12))
    points = result.margin_points

    first = points.iloc[0]
    assert first["arc_length_px"] == 0
    assert first["base_distance_px"] == pytest.approx(points["base_distance_px"].min(), abs=1)
    edge = points[points["on_roi_edge"]]
    assert len(edge) == pytest.approx(40, abs=2)
    assert np.allclose(edge["col"], -0.5)


def test_tertiary_labels_do_not_change_any_distance():
    leaf, labels, skeletons = _rectangle_leaf()
    reference = measure_vein_distances(leaf, labels, skeletons)

    # 3° を一部の矩形だけに塗っても、距離も葉肉の画素も変わらない。
    labels[35:45, 60] = 3
    skeletons[3] = (labels == 3).astype(np.uint8)
    result = measure_vein_distances(leaf, labels, skeletons)

    assert result.summary == reference.summary
    assert not any("tertiary" in column for column in result.margin_points.columns)


def test_rejects_mismatched_shapes():
    with pytest.raises(ValueError, match="same shape"):
        measure_vein_distances(np.ones((3, 3)), np.zeros((3, 4)), {})
