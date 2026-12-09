"""Draw the figures of the spur-pruning method page from a synthetic vein.

Run from the repository root:

    uv run python docs/scripts/spur_pruning_figures.py

The vein is one thick, slightly bumpy 2° vein with a real side branch and a
short isolated piece, built here so the figures are reproducible.  Its drawn
centre lines give the length the skeleton should have.  The
skeletons and lengths come from the plugin's own functions
(``prune_spurs``, ``_skeleton_and_length``).  Each figure is drawn with
English and Japanese labels into ``docs/figures/spur-pruning/en/`` and
``.../ja/``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import to_rgb
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Rectangle
from scipy.ndimage import distance_transform_edt
from skan import Skeleton
from skan.csr import summarize
from skimage.draw import line
from skimage.morphology import skeletonize

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

from synthetic_venation import _resample, _stamp  # noqa: E402

from leaf_vein_order.order import ORDER_LABEL_HEX, _skeleton_and_length  # noqa: E402
from leaf_vein_order.skeleton import drop_isolated_pixels  # noqa: E402

OUT_ROOT = HERE.parent / "figures" / "spur-pruning"
plt.rcParams["font.size"] = 9
FONTS = {
    "en": ["DejaVu Sans", "sans-serif"],
    "ja": ["Yu Gothic", "Meiryo", "Noto Sans JP", "sans-serif"],
}
REGION = ORDER_LABEL_HEX[2]
SPUR = "#e69f00"
KEPT = "#202020"
BRANCH = "#cc3399"
SHAPE = (230, 600)


def make_vein():
    """Return the region mask and the drawn centre lines."""
    rng = np.random.default_rng(7)
    mask = np.zeros(SHAPE, dtype=bool)
    t = np.linspace(0.0, 1.0, 1200)
    main = np.column_stack((165.0 - 85.0 * t - 25.0 * np.sin(np.pi * t), 40.0 + 520.0 * t))
    main = _resample(main)
    s = np.linspace(0.0, 1.0, len(main))
    radius = 13.0 - 5.0 * s
    _stamp(mask, main, radius)

    # 細い脈が付いていた跡の、縁のでこぼこ。
    tangent = np.gradient(main, axis=0)
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    for k in range(25, len(main) - 25, 48):
        side = 1.0 if rng.random() < 0.5 else -1.0
        bump = rng.uniform(3.0, 5.5)
        centre = main[k] + side * normal[k] * (radius[k] + bump * 0.2)
        _stamp(mask, centre[None], np.array([bump]))

    # 本物の枝：親の脈の幅を越えて続く。
    k = int(0.45 * len(main))
    branch = np.column_stack((
        main[k, 0] - np.linspace(0.0, 95.0, 400),
        main[k, 1] + np.linspace(0.0, 45.0, 400),
    ))
    _stamp(mask, _resample(branch), np.full(len(_resample(branch)), 4.0))

    # 塗り残しの短い孤立片（端点から端点までの枝）。
    piece = _resample(np.column_stack((np.linspace(205, 214, 50), np.linspace(420, 470, 50))))
    _stamp(mask, piece, np.full(len(piece), 3.0))
    # 描いた中心線（骨格は両端で半径ぶん内側に終わるので、その分を除く）。
    lines = [
        _trim(main, radius[0], radius[-1]),
        _trim(np.column_stack((branch[:, 0], branch[:, 1])), 0.0, 4.0),
        _trim(piece, 3.0, 3.0),
    ]
    return mask, lines


def _trim(points, start, stop):
    points = _resample(points)
    distance = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    return points[(distance >= start) & (distance <= distance[-1] - stop)]


def drawn_length(lines):
    """Length of the drawn centre lines, measured as pixel chains like the skeleton."""
    raster = np.zeros(SHAPE, bool)
    for points in lines:
        rc = np.round(points).astype(int)
        for (r0, c0), (r1, c1) in zip(rc[:-1], rc[1:]):
            rr, cc = line(r0, c0, r1, c1)
            raster[rr, cc] = True
    return length(skeletonize(raster))


def branches(skeleton):
    graph = Skeleton(drop_isolated_pixels(skeleton).astype(np.uint8), spacing=1)
    return graph, summarize(graph, separator="-")


def junction_of(graph, row):
    src, dst = int(row["node-id-src"]), int(row["node-id-dst"])
    degrees = np.asarray(graph.degrees)
    return src if degrees[src] > 1 else dst


def length(skeleton):
    _, table = branches(skeleton)
    return float(table["branch-distance"].sum()) if len(table) else 0.0


def background(mask):
    rgb = np.ones(mask.shape + (3,))
    rgb[mask] = 0.6 * np.asarray(to_rgb(REGION)) + 0.4
    return rgb


def show(ax, mask, kept, removed=None, view=None, removed_color=SPUR):
    """Region in light blue, skeleton pixels painted on top."""
    rgb = background(mask)
    if removed is not None:
        rgb[removed] = to_rgb(removed_color)
    rgb[kept] = to_rgb(KEPT)
    ax.imshow(rgb, interpolation="nearest")
    if view is not None:
        (r0, r1), (c0, c1) = view
        ax.set_xlim(c0, c1)
        ax.set_ylim(r1, r0)
    ax.set_xticks([])
    ax.set_yticks([])


TEXT = {
    "en": {
        "before": "(a) Skeleton of the 2° region: {:.0f} px",
        "after": "(b) After pruning: {:.0f} px (drawn centre lines: {:.0f} px)",
        "spurs": "spurs ({} branches, {:.0f} px)",
        "kept": "measured skeleton",
        "spur_rule": "(a) Spur: L = {:.0f} px < d = {:.0f} px → removed",
        "branch_rule": "(b) Real branch: L = {:.0f} px > d = {:.0f} px → kept",
        "circle": "vein diameter d at the junction",
        "L": "branch L",
        "end": "(a) Free end: {:.0f} px lost",
        "piece": "(b) Isolated piece: kept ({:.0f} px)",
    },
    "ja": {
        "before": "(a) 2次脈の領域の骨格：{:.0f} px",
        "after": "(b) ひげを除いた後：{:.0f} px（描いた中心線：{:.0f} px）",
        "spurs": "ひげ（{} 本、{:.0f} px）",
        "kept": "測る骨格",
        "spur_rule": "(a) ひげ：L = {:.0f} px < d = {:.0f} px → 除く",
        "branch_rule": "(b) 本物の枝：L = {:.0f} px > d = {:.0f} px → 残す",
        "circle": "分岐点での脈の直径 d",
        "L": "枝の長さ L",
        "end": "(a) 自由な端：{:.0f} px 短くなる",
        "piece": "(b) 孤立した短い片：残す（{:.0f} px）",
    },
}


def save(fig, language, name):
    out = OUT_ROOT / language
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / name, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("wrote", out / name)


mask, lines = make_vein()
raw, raw_length = _skeleton_and_length(mask, prune=False)
pruned, pruned_length = _skeleton_and_length(mask)
raw = drop_isolated_pixels(raw)
pruned = pruned > 0
removed = raw & ~pruned
centre_length = drawn_length(lines)
diameter = 2.0 * distance_transform_edt(mask)

# ひげと本物の枝を1本ずつ選ぶ（端点から分岐点までの枝）。
graph, table = branches(raw)
coords = np.asarray(graph.coordinates).astype(int)
tip_junction = table[table["branch-type"] == 1].copy()
tip_junction["junction"] = [junction_of(graph, row) for _, row in tip_junction.iterrows()]
tip_junction["d"] = [diameter[tuple(coords[j])] for j in tip_junction["junction"]]
spurs = tip_junction[tip_junction["branch-distance"] < tip_junction["d"]]
real = tip_junction[tip_junction["branch-distance"] >= tip_junction["d"]]
# 図2：画像の中央に近いひげと、最も長い本物の枝（横枝）。
spur_row = spurs.iloc[np.argmin(np.abs(spurs["coord-src-1"] - 300))]
branch_row = real.loc[real["branch-distance"].idxmax()]

print(f"raw {raw_length:.0f}  pruned {pruned_length:.0f}  centre {centre_length:.0f}  spurs {len(spurs)}")


def view_of(row):
    """Area shown in Fig. 2 for a spur or the real branch (and boxed in Fig. 1)."""
    j = coords[int(row["junction"])]
    if row is branch_row:
        return (j[0] - 105, j[0] + 20), (j[1] - 40, j[1] + 60)
    return zoom_around(j, 22)


def zoom_around(rc, half=28):
    return (rc[0] - half, rc[0] + half), (rc[1] - half, rc[1] + half)


def draw(language):
    text = TEXT[language]
    plt.rcParams["font.family"] = FONTS[language]

    # 図1：除く前と後。
    fig, ax = plt.subplots(2, 1, figsize=(7.0, 5.6))
    show(ax[0], mask, pruned, removed)
    ax[0].set_title(text["before"].format(raw_length), loc="left")
    ax[0].legend(
        handles=[
            Line2D([], [], c=SPUR, lw=2, label=text["spurs"].format(len(spurs), raw_length - pruned_length)),
            Line2D([], [], c=KEPT, lw=2, label=text["kept"]),
        ],
        loc="upper left", fontsize=7,
    )
    for row, tag in ((spur_row, "2a"), (branch_row, "2b")):
        (r0, r1), (c0, c1) = view_of(row)
        ax[0].add_patch(Rectangle((c0, r0), c1 - c0, r1 - r0, fill=False, ec="0.25", lw=0.8, ls="--"))
        ax[0].text(c0, r1 + 3, tag, va="top", fontsize=7, color="0.25")
    show(ax[1], mask, pruned)
    ax[1].set_title(text["after"].format(pruned_length, centre_length), loc="left")
    fig.tight_layout()
    save(fig, language, "before_after.png")

    # 図2：判定のしかた。分岐点に直径 d の円を描く。
    fig, ax = plt.subplots(1, 2, figsize=(7.0, 3.6))
    for a, row, key in ((ax[0], spur_row, "spur_rule"), (ax[1], branch_row, "branch_rule")):
        j = coords[int(row["junction"])]
        d = float(row["d"])
        path = coords[np.asarray(graph.path(int(row.name)))]
        on_path = np.zeros(mask.shape, bool)
        on_path[path[:, 0], path[:, 1]] = True
        color = SPUR if row is spur_row else BRANCH
        show(a, mask, raw & ~on_path, on_path, view=view_of(row), removed_color=color)
        a.add_patch(Circle((j[1], j[0]), d / 2, fill=False, ec="#d62728", lw=1.3, ls="--"))
        a.plot(j[1], j[0], "o", ms=4, mfc="#d62728", mec="white")
        a.set_title(text[key].format(float(row["branch-distance"]), d), loc="left", fontsize=8.5)
    ax[0].legend(
        handles=[
            Line2D([], [], ls="--", c="#d62728", label=text["circle"]),
            Line2D([], [], c=SPUR, lw=2, label=text["L"]),
        ],
        loc="lower left", fontsize=7,
    )
    fig.tight_layout()
    save(fig, language, "rule.png")

    # 図4：副作用。自由な端と、孤立した片。
    fig, ax = plt.subplots(1, 2, figsize=(7.0, 3.0))
    # 右端の自由な端の区間（端点から最後の分岐点まで）だけを数える。
    tips = [coords[int(r["node-id-dst"] if r["junction"] == r["node-id-src"] else r["node-id-src"])] for _, r in spurs.iterrows()]
    lost_end = float(spurs.iloc[int(np.argmax([t[1] for t in tips]))]["branch-distance"])
    tip = np.argwhere(raw & (np.arange(SHAPE[1])[None, :] > 540))
    tip_rc = tip[np.argmax(tip[:, 1])] if len(tip) else np.array([80, 560])
    show(ax[0], mask, pruned, removed, view=zoom_around(tip_rc, 24))
    ax[0].set_title(text["end"].format(lost_end), loc="left")
    piece = np.zeros(mask.shape, bool)
    piece[195:, 400:] = True
    show(ax[1], mask, pruned, removed, view=((190, 225), (405, 485)))
    ax[1].set_title(text["piece"].format(length(pruned & piece)), loc="left")
    fig.tight_layout()
    save(fig, language, "side_effects.png")


for language in TEXT:
    draw(language)
