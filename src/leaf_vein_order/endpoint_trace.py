"""Trace one selected major vein on the mask skeleton, without Qt objects."""

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage
from scipy.interpolate import make_smoothing_spline
from skimage.morphology import skeletonize

from .auto_order import _VeinGraph, _vein_body
from .skeleton import drop_isolated_pixels


@dataclass
class TracedVein:
    """coordinates は中心線の行・列座標、body は脈幅を含むbool領域。

    length_px は中心線の長さ。UIで確定するまで次数ラベルには書き込まない。
    """
    coordinates: np.ndarray
    body: np.ndarray
    length_px: float
    raw_radius_px: np.ndarray | None = None
    radius_px: np.ndarray | None = None
    width_smoothing: dict = field(default_factory=dict)


def _smooth_path_radius(graph, path):
    """中心線の累積距離に対し半径を平滑化する。中心線の座標は変更しない。

    分岐の近くで局所中央値より突出する半径を除外し、3次平滑化スプラインを
    GCVで当てはめる。多数の細脈が分岐する主脈でも全点を捨てないよう、
    分岐近傍という理由だけでは除外しない。単調減少は強制しない。
    """
    raw = graph.diameter_px[path] / 2
    xy = np.column_stack((graph.rows[path], graph.cols[path]))
    distance = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    record = {
        "enabled": True, "method": "cubic smoothing spline", "lambda": "GCV",
        "max_fit_samples": 512, "status": "too_short", "excluded_samples": 0,
    }
    if len(path) < 5:
        return raw.copy(), record
    # 等間隔の距離で評価し、斜めの骨格も同じ距離の尺度で処理する。
    # 典型的な半径で距離を規格化して、画像の拡大だけで平滑度が変わらないようにする。
    scale = max(1.0, float(np.median(raw)))
    n = min(512, len(path), max(5, int(np.ceil(distance[-1] / max(1, scale / 2))) + 1))
    grid = np.linspace(0, distance[-1], n)
    values = np.interp(grid, distance, raw)
    step = grid[1] - grid[0]
    window = min(n if n % 2 else n - 1, max(5, int(np.ceil(8 * scale / step)) | 1))
    baseline = ndimage.median_filter(values, size=window, mode="nearest")
    record.update({
        "distance_scale_px": scale, "baseline_window_px": float(window * step),
        "junction_radius_factor": 2.0, "spike_relative_tolerance": 0.05,
        "spike_absolute_tolerance_px": 0.5,
    })
    junctions = distance[np.bincount(graph.edge_row, minlength=graph.n)[path] > 2]
    near_junction = np.zeros(n, dtype=bool)
    if junctions.size:
        # searchsortedで各標本点の左右にある分岐までの距離を求める。
        where = np.searchsorted(junctions, grid)
        left = junctions[np.clip(where - 1, 0, len(junctions) - 1)]
        right = junctions[np.clip(where, 0, len(junctions) - 1)]
        near_junction = np.minimum(abs(grid - left), abs(grid - right)) <= 2 * values
    keep = ~(near_junction & (values > baseline + np.maximum(0.5, 0.05 * baseline)))
    record.update({"excluded_samples": int((~keep).sum()), "fit_samples": int(keep.sum())})
    if keep.sum() < 5:
        record["status"] = "insufficient_samples"
        return raw.copy(), record
    x, y = grid[keep] / scale, values[keep]
    # 端の除外区間へ外挿せず、最寄りの信頼できる半径で延長する。
    evaluate = np.clip(distance / scale, x[0], x[-1])
    if np.ptp(y) < 1e-8:
        fitted = np.full(len(path), float(y[0]))
        record["status"] = "constant"
    else:
        try:
            fitted = make_smoothing_spline(x, y)(evaluate)
            if not np.isfinite(fitted).all():
                raise ValueError("Nonfinite spline radius")
            record["status"] = "spline"
        except (ValueError, np.linalg.LinAlgError):
            # 短い・数値的に不安定な区間は、除外後の値を線形補間する。
            fitted = np.interp(evaluate, x, y)
            record["status"] = "linear_fallback"
    # スプラインの振れで負の幅や、観測範囲を超える太りを作らない。
    return np.clip(fitted, max(0.5, y.min()), y.max()), record


class EndpointTracer:
    """Reuse the expensive skeleton/graph until the vein mask changes."""

    def __init__(self):
        self.mask = None
        self.graph = None

    def trace(self, mask, labels, points, order, mm_per_pixel=None, progress=None, *, smooth_width=True):
        """2点を骨格に合わせ、太い脈を優先する経路と塗る領域を返す。

        points は画像内の (row, column)。napariやQtには触れないため、
        この計算全体をワーカースレッドで実行できる。
        """
        report = progress or (lambda *_: None)
        mask = np.asarray(mask, dtype=bool)
        labels = np.asarray(labels)
        points = np.asarray(points, dtype=float)
        if mask.ndim != 2 or not mask.any() or labels.shape != mask.shape:
            raise ValueError("Tracing needs a nonempty 2D vein mask and matching labels.")
        if order not in (1, 2):
            raise ValueError("Choose 1° or 2° for endpoint tracing.")
        if points.shape != (2, 2) or not np.isfinite(points).all():
            raise ValueError("Mark exactly two finite points: start, then end.")
        if np.any(points < 0) or np.any(points > np.asarray(mask.shape) - 1):
            raise ValueError("Both points must be inside the vein-mask image.")
        if mm_per_pixel is not None and (
            not np.isfinite(mm_per_pixel) or mm_per_pixel <= 0
        ):
            raise ValueError("Pixel size must be positive and finite.")
        if self.mask is None or not np.array_equal(mask, self.mask):
            # 手修正による切断・追加も検出するため、shapeだけでなく配列を比較する。
            report(0.05, "Building the vein skeleton (reused for the next vein)")
            skeleton = drop_isolated_pixels(skeletonize(mask))
            if skeleton.sum() < 2:
                raise ValueError("The vein mask has no connected vein to trace.")
            graph = _VeinGraph(skeleton, 2 * ndimage.distance_transform_edt(mask))
            self.mask, self.graph = mask.copy(), graph
        graph = self.graph
        # 中心線からの許容距離は「その場所の脈の半径＋クリックの余裕」。
        # 固定距離だけでは、太い主脈の内部のクリックまで拒否してしまう。
        # 余裕は校正済みなら0.15 mm（最低2 px）、未校正なら12 px。
        # これは各点の位置の検査であり、始点と終点の間隔に上限は設けない。
        radius = max(2.0, 0.15 / mm_per_pixel) if mm_per_pixel else 12.0
        nodes = []
        for name, point in zip(("Start", "End"), points):
            distance = np.hypot(graph.rows - point[0], graph.cols - point[1])
            limits = radius + graph.diameter_px / 2
            candidates = np.flatnonzero(distance <= limits)
            if not candidates.size:
                nearest = int(np.argmin(distance))
                raise ValueError(
                    f"{name} point is too far from a detected vein "
                    f"(centreline {distance[nearest]:.1f} px away; "
                    f"allowed {limits[nearest]:.1f} px including vein width). "
                    "Mark that point on vein_mask, or repair a missing vein."
                )
            node = int(candidates[np.argmin(distance[candidates])])
            nodes.append(node)
        start, end = nodes
        if start == end:
            raise ValueError("The two points select the same skeleton pixel.")
        report(0.55, "Tracing the selected vein")
        allowed = np.ones(graph.n, dtype=bool)
        if order == 2:
            # Allow departure from the midrib at the start, but prevent a long
            # shortcut along it to a different secondary. Its labels stay 1°.
            primary = labels[graph.rows, graph.cols] == 1
            distance = np.hypot(graph.rows - graph.rows[start], graph.cols - graph.cols[start])
            allowed = ~primary | (distance <= max(2, graph.diameter_px[start] * 1.5))
        path = graph.cheapest_path(start, end, graph.cost_matrix(allowed))
        if path is None:
            raise ValueError("No connected vein path. Repair vein_mask, then preview again.")
        report(0.8, "Preparing the vein-width preview")
        raw_radius = graph.diameter_px[path] / 2
        radii, smoothing = (
            _smooth_path_radius(graph, path) if smooth_width
            else (raw_radius.copy(), {"enabled": False, "status": "disabled"})
        )
        body = _vein_body(graph, path, mask, radii)
        if order == 2:
            # 探索経路の制限とは別に、塗る段階でも既存の1°を保護する。
            body &= labels != 1
        if not body.any():
            raise ValueError("This path contains only protected 1° pixels. Check the two points.")
        return TracedVein(
            np.column_stack((graph.rows[path], graph.cols[path])), body, graph.length(path),
            raw_radius, radii, smoothing,
        )
