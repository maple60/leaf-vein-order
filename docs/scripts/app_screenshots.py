"""Take the app screenshots used in the user guide and the READMEs.

Run from the repository root (a screen is needed; napari opens a window):

    uv run python docs/scripts/app_screenshots.py

The script opens the sample scan ``docs/images/sample/T0138_Quercus_serrata.png``,
runs each step of the widget the way a user would, and saves the whole napari
window after each step to ``docs/images/user-guide/<language>/``, once with the
English guide and once with the Japanese guide. Settings, napari preferences and
exports go to a temporary folder, so the repository and your own settings are
left alone.

Sample scan: 国立科学博物館葉脈標本データベース, specimen T0138
(*Quercus serrata*), CC BY 4.0. See ``docs/images/sample/README.md``.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
SAMPLE = REPO / "docs" / "images" / "sample" / "T0138_Quercus_serrata.png"
OUT = REPO / "docs" / "images" / "user-guide"
LANGUAGES = ("en", "ja")

# Size of the napari window in logical pixels.
WINDOW_SIZE = (1600, 1000)

# Positions in the sample scan as (row, column) pixels.
# The ruler on the right has 1 mm ticks 15.75 px apart (about 400 dpi);
# this line runs along it from the 10 mm tick to the 110 mm tick.
SCALE_LINE = np.array([[170.8, 1330.0], [1746.2, 1330.0]])
SCALE_LENGTH_MM = "100"
# Rectangle around the leaf, leaving out the label, the ruler and the notes.
ROI = np.array([[330.0, 330.0], [1810.0, 1010.0]])
# Leaf-mask rows at and below this belong to the petiole, which is removed
# by hand in the app.
PETIOLE_ROW = 1598
# Base and tip of the 1° vein (below the hole near the apex).
PRIMARY = [(1585, 830), (480, 645)]
# Tips of some teeth; the 2° vein ending in each is traced back to the 1° vein.
SECONDARY_TIPS = [
    (712, 392), (828, 362), (955, 365), (1100, 385), (1225, 420),
    (657, 875), (775, 930), (900, 945), (1003, 958), (1123, 968),
]


def wait(ms: int = 200) -> None:
    from qtpy.QtTest import QTest

    QTest.qWait(ms)


def take(viewer, folder: Path, name: str) -> None:
    """Save the whole window at WINDOW_SIZE, whatever the screen's scaling."""
    from PIL import Image

    from napari._qt.dialogs.qt_notification import NapariQtNotification

    wait(400)
    # Pop-up notifications would cover the image.
    for popup in viewer.window._qt_window.findChildren(NapariQtNotification):
        popup.hide()
    wait(100)
    path = folder / f"{name}.png"
    shot = viewer.screenshot(canvas_only=False)
    Image.fromarray(shot).convert("RGB").resize(WINDOW_SIZE, Image.LANCZOS).save(path, optimize=True)
    print(f"  {path.relative_to(REPO)}")


def fit_view(viewer, rows, cols, margin: float = 0.06) -> None:
    """Centre the camera on a region given in sample-scan pixels."""
    canvas = viewer.window._qt_viewer.canvas.size
    height, width = rows[1] - rows[0], cols[1] - cols[0]
    viewer.camera.center = ((rows[0] + rows[1]) / 2, (cols[0] + cols[1]) / 2)
    viewer.camera.zoom = (1 - 2 * margin) * min(canvas[0] / height, canvas[1] / width)


def snap_primary(points, vein_mask: np.ndarray, radius: int = 30) -> np.ndarray:
    """Move the hand-picked 1° endpoints onto the widest nearby centreline pixel."""
    from scipy.ndimage import distance_transform_edt
    from skimage.morphology import skeletonize

    mask = vein_mask > 0
    skeleton = skeletonize(mask)
    width = distance_transform_edt(mask)
    snapped = []
    for row, col in np.asarray(points, float):
        r0, c0 = int(max(row - radius, 0)), int(max(col - radius, 0))
        rows, cols = np.nonzero(skeleton[r0:int(row + radius + 1), c0:int(col + radius + 1)])
        rows, cols = rows + r0, cols + c0
        best = np.argmin(np.hypot(rows - row, cols - col) - 3 * width[rows, cols])
        snapped.append((rows[best], cols[best]))
    return np.array(snapped, float)


def secondary_clicks(vein_mask: np.ndarray, labels: np.ndarray, tips, radius: int = 40):
    """Return (origin, tip) click pairs for the 2° veins ending near ``tips``.

    From the vein-mask centreline nearest each tooth tip, follow the
    width-preferring path (the cost the app uses) to the traced 1° vein; the
    first 1° pixel reached is where a user would click the origin.
    """
    from scipy.ndimage import distance_transform_edt
    from scipy.sparse.csgraph import dijkstra
    from skimage.morphology import skeletonize

    from leaf_vein_order.auto_order import _VeinGraph
    from leaf_vein_order.skeleton import drop_isolated_pixels

    mask = vein_mask > 0
    graph = _VeinGraph(
        drop_isolated_pixels(skeletonize(mask)), 2 * distance_transform_edt(mask)
    )
    primary = np.flatnonzero(labels[graph.rows, graph.cols] == 1)
    # Cheapest cost from the 1° vein to every centreline pixel, and which 1°
    # pixel that path starts from.
    cost, _, origins = dijkstra(
        graph.cost, directed=False, indices=primary, min_only=True, return_predecessors=True
    )
    reachable = np.isfinite(cost)
    pairs = []
    for row, col in np.asarray(tips, float):
        distance = np.where(reachable, np.hypot(graph.rows - row, graph.cols - col), np.inf)
        if distance.min() > radius:
            print(f"  skipped tooth {(row, col)}: no connected vein nearby")
            continue
        tip = int(np.argmin(distance))
        origin = origins[tip]
        pairs.append(np.array([
            [graph.rows[origin], graph.cols[origin]], [graph.rows[tip], graph.cols[tip]],
        ], float))
    return pairs


def run(language: str, workdir: Path) -> None:
    import napari

    from leaf_vein_order._widget import CropWidget

    folder = OUT / language
    folder.mkdir(parents=True, exist_ok=True)
    print(language)

    settings = workdir / "leaf_vein_order.yaml"
    shutil.copy(REPO / "leaf_vein_order.example.yaml", settings)
    viewer = napari.Viewer(title="Leaf Vein Order")
    widget = CropWidget(viewer, settings_path=settings)
    viewer.window.add_dock_widget(widget, name="Leaf Vein Order", area="right")
    viewer.window._qt_window.resize(*WINDOW_SIZE)
    widget._apply_language(language)
    # Relative to the temporary working folder, so no local path shows in the dock.
    widget._measurement_workflow.set_output_dir("output")
    wait(500)

    # 1. Image & scale: draw a line along the ruler and apply it.
    image = viewer.open(str(SAMPLE))[0]
    wait()
    widget.calibration_method_combo.setCurrentIndex(
        widget.calibration_method_combo.findData("scale_bar")
    )
    widget.draw_scale_bar_line()
    line = viewer.layers[f"{image.name} scale bar"]
    line.add_lines(SCALE_LINE.copy())
    widget.calibration_value_input.setText(SCALE_LENGTH_MM)
    widget.calibration_unit_combo.setCurrentIndex(widget.calibration_unit_combo.findData("mm"))
    viewer.reset_view()
    take(viewer, folder, "01_scale_line")
    widget.apply_scale()
    line.visible = False
    wait()

    # 2. ROI: one rectangle around the leaf.
    roi_layer = viewer.layers[f"{image.name} ROI rectangle"]
    viewer.layers.selection.active = roi_layer
    roi_layer.add_rectangles(ROI.copy())
    take(viewer, folder, "02_roi")
    widget.add_roi()
    wait()
    fit_view(viewer, ROI[:, 0], ROI[:, 1])

    # 3. Leaf mask: Gaussian, Otsu, then remove the petiole and confirm.
    widget.apply_gaussian_filter()
    widget.use_otsu_threshold()
    wait()
    take(viewer, folder, "03_leaf_mask")
    leaf = viewer.layers["leaf_mask"]
    data = np.array(leaf.data, copy=True)
    data[int(PETIOLE_ROW - ROI[0, 0]):, :] = 0
    leaf.data = data
    widget.confirm_leaf()
    wait(600)

    # 4. Vein mask.
    take(viewer, folder, "04_vein_mask")

    # 5. Vein orders: trace the 1° vein, then some 2° veins.
    widget.create_order_labels()
    wait()
    offset = ROI[0]
    vein_mask = viewer.layers["vein_mask"]
    trace = widget._endpoint_trace_workflow

    def preview(order: int, points) -> bool:
        widget.trace_order_combo.setCurrentIndex(widget.trace_order_combo.findData(order))
        seeds = trace.mark()
        seeds.add(points)
        wait()
        if widget.preview_selected_vein() is None:
            print(f"  skipped {order}° vein {points.tolist()}")
            return False
        wait()
        return True

    if not preview(1, snap_primary(np.asarray(PRIMARY, float) - offset, vein_mask.data)):
        raise RuntimeError("Tracing the 1° vein failed.")
    take(viewer, folder, "05_trace_preview")
    trace.confirm()
    labels = widget._layers.active_order_labels_layer().data
    tips = np.asarray(SECONDARY_TIPS, float) - offset
    for pair in secondary_clicks(vein_mask.data, labels, tips):
        if preview(2, pair):
            trace.confirm()
    widget.edit_order_labels()
    wait()
    take(viewer, folder, "06_vein_orders")

    # 6–7. Leaf area & VLA, Export.
    widget._controls.open_section("export")
    if widget.export_measurements() is None:
        raise RuntimeError("Export failed.")
    wait()
    take(viewer, folder, "07_export")

    viewer.close()
    wait()


def main() -> None:
    # napari prints its notifications; keep a Windows console from failing on "mm²".
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    start = Path.cwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        workdir = Path(tmp)
        # Keep napari's own preferences (window layout and so on) out of the user's.
        os.environ["NAPARI_CONFIG"] = str(workdir / "napari_settings.yaml")
        os.chdir(workdir)
        from qtpy.QtWidgets import QApplication


        try:
            for language in sys.argv[1:] or LANGUAGES:
                run(language, workdir)
            QApplication.processEvents()
        finally:
            os.chdir(start)


if __name__ == "__main__":
    main()
