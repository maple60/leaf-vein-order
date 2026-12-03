"""Draw the figures of ``vein_order_algorithms.qmd`` from a synthetic mask.

Run from the repository root:

    uv run python notebooks/scripts/endpoint_trace_figures.py

Every path and width below comes from the plugin's own functions
(``EndpointTracer``, ``primary_path_skeleton``), applied to the reproducible
mask in ``synthetic_venation.py``.  The figures go to
``notebooks/figures/endpoint_trace/``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap, to_rgb
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

from synthetic_venation import NECKED, make_venation  # noqa: E402

from leaf_vein_order.auto_order import primary_path_skeleton  # noqa: E402
from leaf_vein_order.endpoint_trace import EndpointTracer  # noqa: E402
from leaf_vein_order.order import ORDER_LABEL_HEX, _skeleton_and_length  # noqa: E402

OUT = HERE.parent / "figures" / "endpoint_trace"
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "Noto Sans JP", "sans-serif"]
plt.rcParams["font.size"] = 9

RED, BLUE, PURPLE = (ORDER_LABEL_HEX[k] for k in (1, 2, 4))
CYAN, CLICK = "#00b8c8", "#ff3030"


def gray_background(mask):
    """Vein mask as light gray on white, the way a cleared leaf reads."""
    return np.where(mask[..., None], 0.62, 1.0) * np.ones(3)


def paint(rgb, region, color, alpha=0.85):
    out = rgb.copy()
    out[region] = (1 - alpha) * out[region] + alpha * np.asarray(to_rgb(color))
    return out


def unweighted_path(graph, start, end):
    """Geometric shortest path on the same skeleton graph, ignoring width."""
    lengths = csr_matrix((graph.edge_len, (graph.edge_row, graph.edge_col)), shape=(graph.n, graph.n))
    _, pred = dijkstra(lengths, indices=start, return_predecessors=True)
    seq = [end]
    while seq[-1] != start:
        seq.append(int(pred[seq[-1]]))
    return np.array(seq[::-1])


def node_near(graph, point):
    return int(np.argmin(np.hypot(graph.rows - point[0], graph.cols - point[1])))


def save(fig, name):
    fig.savefig(OUT / name, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("wrote", OUT / name)


venation = make_venation()
mask = venation["mask"]
primary, secondaries = venation["primary"], venation["secondaries"]
unlabelled = np.where(mask, 4, 0).astype(np.uint8)

tracer = EndpointTracer()
# Clicks are placed a few pixels off the centreline, as a person would.
base_click, apex_click = primary[0] + (12.0, -22.0), primary[-1] + (4.0, 8.0)
first = tracer.trace(mask, unlabelled, np.array([base_click, apex_click]), 1)
graph = tracer.graph
labels = unlabelled.copy()
labels[first.body] = 1

# --- Figure 1: skeleton graph, diameters, and click snapping -------------
skeleton_d = np.full(mask.shape, np.nan)
skeleton_d[graph.rows, graph.cols] = graph.diameter_px
fig, ax = plt.subplots(1, 2, figsize=(11, 3.4), gridspec_kw={"width_ratios": [1.9, 1]})
ax[0].imshow(gray_background(mask) * 0 + 1)
ax[0].imshow(np.ma.masked_where(~mask, mask), cmap=ListedColormap(["0.85"]))
dots = ax[0].scatter(graph.cols, graph.rows, c=graph.diameter_px, s=0.4, cmap="viridis",
                     vmin=0, vmax=np.percentile(graph.diameter_px, 99))
fig.colorbar(dots, ax=ax[0], fraction=0.025, label="直径 d [px]")
ax[0].set_title("(a) 葉脈 mask の骨格（点）と、各点の直径")
# zoom on the base click
r0, c0 = base_click
radius_margin = 12.0  # uncalibrated click margin in EndpointTracer
snap = node_near(graph, first.coordinates[0])
zoom = (slice(int(r0) - 40, int(r0) + 40), slice(int(c0) - 70, int(c0) + 30))
ax[1].imshow(gray_background(mask)[zoom], extent=(zoom[1].start, zoom[1].stop, zoom[0].stop, zoom[0].start))
near = (np.abs(graph.rows - r0) < 40) & (np.abs(graph.cols - c0) < 70)
ax[1].scatter(graph.cols[near], graph.rows[near], s=3, c="0.3")
ax[1].plot(c0, r0, "x", c=CLICK, ms=9, mew=2, label="クリック位置")
ax[1].plot(graph.cols[snap], graph.rows[snap], "o", mfc="none", mec=BLUE, ms=9, mew=2, label="合わせた骨格の点")
limit = radius_margin + graph.diameter_px[snap] / 2
ax[1].add_patch(plt.Circle((graph.cols[snap], graph.rows[snap]), limit, fill=False, ls="--", ec=BLUE, lw=1))
ax[1].set_title("(b) クリックを骨格に合わせる")
ax[1].legend(loc="lower left", fontsize=7, frameon=True)
for a in ax:
    a.set_axis_off()
save(fig, "skeleton_and_snap.png")

# --- Figure 2: width-preferring cost vs geometric shortest path ----------
arch = secondaries["upper1"]
start, end = node_near(graph, arch[0]), node_near(graph, arch[-1])
weighted = graph.cheapest_path(start, end)
plain = unweighted_path(graph, start, end)
rows, cols = graph.rows[np.r_[weighted, plain]], graph.cols[np.r_[weighted, plain]]
window = (slice(rows.min() - 25, rows.max() + 25), slice(cols.min() - 25, cols.max() + 25))
fig, ax = plt.subplots(figsize=(5.6, 4.2))
ax.imshow(gray_background(mask)[window],
          extent=(window[1].start, window[1].stop, window[0].stop, window[0].start))
ax.plot(graph.cols[plain], graph.rows[plain], c="k", ls="--", lw=1.6,
        label=f"長さだけで最短（{graph.length(plain):.0f} px）")
ax.plot(graph.cols[weighted], graph.rows[weighted], c=CYAN, lw=2.4,
        label=f"長さ÷直径² で最短（{graph.length(weighted):.0f} px）")
for node in (start, end):
    ax.plot(graph.cols[node], graph.rows[node], "x", c=CLICK, ms=9, mew=2)
ax.legend(loc="upper right", fontsize=8)
ax.set_axis_off()
save(fig, "width_preference.png")
print("width preference: plain", graph.length(plain), "weighted", graph.length(weighted))

# --- Figure 3: protecting the 1° vein while tracing a 2° vein -------------
necked = secondaries[NECKED]
clicks = np.array([necked[0], necked[-1]])
protected = tracer.trace(mask, labels, clicks, 2)
unprotected = tracer.trace(mask, unlabelled, clicks, 2)
fig, ax = plt.subplots(1, 2, figsize=(11, 3.6))
rows = np.r_[protected.coordinates[:, 0], unprotected.coordinates[:, 0]]
cols = np.r_[protected.coordinates[:, 1], unprotected.coordinates[:, 1]]
window = (slice(int(rows.min()) - 40, int(rows.max()) + 30), slice(int(cols.min()) - 30, int(cols.max()) + 30))
for a, trace, title in (
    (ax[0], unprotected, f"(a) 1次脈を通れる場合（{unprotected.length_px:.0f} px）"),
    (ax[1], protected, f"(b) 実装：1次脈を通れない（{protected.length_px:.0f} px）"),
):
    rgb = paint(gray_background(mask), labels == 1, RED, 0.8)
    rgb = paint(rgb, trace.body, CYAN, 0.75)
    a.imshow(rgb[window], extent=(window[1].start, window[1].stop, window[0].stop, window[0].start))
    for point in clicks:
        a.plot(point[1], point[0], "x", c=CLICK, ms=9, mew=2)
    a.set_title(title)
    a.set_axis_off()
save(fig, "secondary_protection.png")
print("protection:", unprotected.length_px, protected.length_px)

# --- Figure 4: width smoothing along the 1° path ------------------------
path = np.array([node_near(graph, p) for p in first.coordinates])
xy = first.coordinates.astype(float)
distance = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
degree = np.bincount(graph.edge_row, minlength=graph.n)[path]
fig, ax = plt.subplots(figsize=(7.5, 3.2))
ax.plot(distance, first.raw_radius_px, c="0.55", lw=1, label="骨格上の半径（EDT）")
ax.plot(distance, first.radius_px, c=CYAN, lw=2, label="平滑化した半径（塗り幅）")
for x in distance[degree > 2]:
    ax.axvline(x, c=PURPLE, lw=0.6, alpha=0.5)
ax.plot([], [], c=PURPLE, lw=0.6, label="分岐点")
ax.set_xlabel("基部からの距離 [px]")
ax.set_ylabel("半径 [px]")
ax.legend(fontsize=7, frameon=False)
raw_first = tracer.trace(mask, unlabelled, np.array([base_click, apex_click]), 1, smooth_width=False)
junction = path[np.argmax(degree > 2) if (degree > 2).any() else len(path) // 2]
save(fig, "width_smoothing.png")
print("smoothing:", first.width_smoothing)

# --- Figure 5: painted labels and how the 1° length is measured ---------
for name, curve in secondaries.items():
    trace = tracer.trace(mask, labels, np.array([curve[0], curve[-1]]), 2)
    labels[trace.body & (labels != 1)] = 2
primary_region = labels == 1
all_branches, all_length = _skeleton_and_length(primary_region)
one_path, path_length = primary_path_skeleton(primary_region, (tuple(first.coordinates[0]), tuple(first.coordinates[-1])))
fig, ax = plt.subplots(1, 2, figsize=(11, 3.3), gridspec_kw={"width_ratios": [1.6, 1]})
rgb = gray_background(mask)
rgb = paint(rgb, labels == 4, PURPLE, 0.55)
rgb = paint(rgb, labels == 2, BLUE, 0.85)
rgb = paint(rgb, labels == 1, RED, 0.85)
ax[0].imshow(rgb)
ax[0].set_title("(a) 2点指定で塗った結果：赤＝1次、青＝2次、紫＝未確定")
ax[0].set_axis_off()
jr, jc = graph.rows[junction], graph.cols[junction]
zoom = (slice(jr - 30, jr + 30), slice(jc - 60, jc + 60))
rgb = paint(gray_background(mask)[zoom], primary_region[zoom], RED, 0.45)
ys, xs = np.nonzero(all_branches[zoom])
ax[1].scatter(xs + zoom[1].start, ys + zoom[0].start, s=2, c="k", label="1次脈領域の骨格（全枝）")
ys, xs = np.nonzero(one_path[zoom])
ax[1].scatter(xs + zoom[1].start, ys + zoom[0].start, s=2, c="w", label="長さを測る1本の経路")
ax[1].imshow(rgb, extent=(zoom[1].start, zoom[1].stop, zoom[0].stop, zoom[0].start), zorder=0)
ax[1].set_xlim(zoom[1].start, zoom[1].stop)
ax[1].set_ylim(zoom[0].stop, zoom[0].start)
ax[1].legend(loc="lower left", fontsize=7, facecolor="0.8")
ax[1].set_title(f"(b) 1次脈の長さ：全枝 {all_length:.0f} px、1本の経路 {path_length:.0f} px")
ax[1].set_axis_off()
save(fig, "result_and_primary_length.png")
print("primary length: all branches", all_length, "one path", path_length)
