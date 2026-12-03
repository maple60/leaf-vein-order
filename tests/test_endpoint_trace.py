import numpy as np
import pytest

from leaf_vein_order.endpoint_trace import EndpointTracer


def test_trace_follows_one_branch_and_reuses_graph():
    vein = np.zeros((60, 100), bool)
    vein[28:33, 5:95] = True
    vein[8:33, 40:43] = True
    labels = np.where(vein, 4, 0)
    tracer = EndpointTracer()
    primary = tracer.trace(vein, labels, [[30, 8], [30, 90]], 1)
    assert primary.body[30, 60]
    assert not primary.body[10, 41]
    assert not np.any(primary.body & ~vein)
    assert primary.coordinates[0, 1] == 8
    assert primary.coordinates[-1, 1] == 90
    graph = tracer.graph
    labels[primary.body] = 1
    secondary = tracer.trace(vein, labels, [[30, 41], [10, 41]], 2)
    assert secondary.body[10, 41]
    assert not np.any(secondary.body & (labels == 1))
    assert tracer.graph is graph
    vein[45, 10:80] = True
    tracer.trace(vein, labels, [[30, 8], [30, 90]], 1)
    assert tracer.graph is not graph


def test_disconnected_and_remote_points_do_not_bridge_gaps():
    vein = np.zeros((70, 120), bool)
    vein[30, 5:40] = True
    vein[30, 50:100] = True
    labels = np.where(vein, 4, 0)
    tracer = EndpointTracer()
    with pytest.raises(ValueError, match="No connected"):
        tracer.trace(vein, labels, [[30, 10], [30, 90]], 1)
    with pytest.raises(ValueError, match="too far"):
        tracer.trace(vein, labels, [[0, 10], [30, 90]], 1)
    with pytest.raises(ValueError, match="same skeleton"):
        tracer.trace(vein, labels, [[30, 10], [30, 10]], 1)
    with pytest.raises(ValueError, match="inside"):
        tracer.trace(vein, labels, [[-1, 10], [30, 90]], 1)


def test_secondary_does_not_take_a_long_shortcut_along_primary():
    vein = np.zeros((80, 120), bool)
    vein[48:53, 5:115] = True
    vein[15:53, 18:21] = True
    vein[15:53, 98:101] = True
    labels = np.where(vein, 4, 0)
    labels[48:53, 5:115] = 1
    with pytest.raises(ValueError, match="No connected"):
        EndpointTracer().trace(vein, labels, [[20, 19], [20, 99]], 2)


def test_click_inside_thick_primary_is_accepted_at_2400_dpi():
    vein = np.zeros((160, 400), bool)
    vein[40:120, 10:390] = True
    labels = np.where(vein, 4, 0)
    # Both clicks are inside the vein, about 35 px from its centreline.
    # A fixed 0.15 mm limit (~14 px at 2400 dpi) used to reject them.
    result = EndpointTracer().trace(
        vein, labels, [[45, 80], [114, 320]], 1, 25.4 / 2400
    )
    assert result.body[80, 200]
    assert result.length_px > 200
    assert not np.any(result.body & ~vein)


def test_long_primary_has_no_endpoint_separation_limit():
    vein = np.zeros((60, 10000), bool)
    vein[28:33, 5:9995] = True
    result = EndpointTracer().trace(
        vein, np.where(vein, 4, 0), [[30, 100], [30, 9500]], 1, 25.4 / 2400
    )
    assert result.length_px == pytest.approx(9400)


def test_error_identifies_the_misplaced_endpoint_and_distance():
    vein = np.zeros((120, 200), bool)
    vein[58:63, 5:195] = True
    labels = np.where(vein, 4, 0)
    with pytest.raises(ValueError, match=r"End point is too far.*px away"):
        EndpointTracer().trace(vein, labels, [[60, 10], [5, 180]], 1, 25.4 / 2400)


def _tapered_junction_leaf():
    mask = np.zeros((180, 700), bool)
    for col in range(20, 681):
        radius = int(round(14 - 8 * (col - 20) / 660))
        mask[100-radius:101+radius, col] = True
    mask[18:101, 305:316] = True
    rows, cols = np.ogrid[:180, :700]
    mask |= (rows - 100)**2 + (cols - 310)**2 <= 24**2
    return mask


def test_spline_removes_junction_bulge_but_preserves_taper_and_centreline():
    mask = _tapered_junction_leaf()
    labels = np.where(mask, 4, 0)
    tracer = EndpointTracer()
    points = [[100, 45], [100, 650]]
    original = tracer.trace(mask, labels, points, 1, smooth_width=False)
    smooth = tracer.trace(mask, labels, points, 1)
    np.testing.assert_array_equal(original.coordinates, smooth.coordinates)
    assert smooth.length_px == original.length_px
    assert smooth.width_smoothing["status"] == "spline"
    assert smooth.width_smoothing["excluded_samples"] > 0
    at_junction = np.argmin(abs(smooth.coordinates[:, 1] - 310))
    assert smooth.radius_px[at_junction] < 0.7 * original.radius_px[at_junction]
    assert smooth.radius_px[0] > smooth.radius_px[-1] + 5
    assert np.all(smooth.radius_px > 0)
    assert smooth.body.sum() < original.body.sum()
    assert not np.any(smooth.body & ~mask)


def test_spline_keeps_gradual_real_widening_without_junctions():
    mask = np.zeros((100, 500), bool)
    for col in range(10, 490):
        radius = int(round(6 + 8 * np.sin(np.pi * (col - 10) / 480)))
        mask[50-radius:51+radius, col] = True
    result = EndpointTracer().trace(mask, np.where(mask, 4, 0), [[50, 30], [50, 470]], 1)
    middle = len(result.radius_px) // 2
    assert result.radius_px[middle] > max(result.radius_px[0], result.radius_px[-1]) + 4
    assert not np.any(result.body & ~mask)


def test_short_path_keeps_original_width_without_spline_failure():
    mask = np.zeros((8, 12), bool)
    mask[4, 2:6] = True
    result = EndpointTracer().trace(mask, np.where(mask, 4, 0), [[4, 2], [4, 5]], 1)
    assert result.width_smoothing["status"] == "too_short"
    np.testing.assert_array_equal(result.radius_px, result.raw_radius_px)
