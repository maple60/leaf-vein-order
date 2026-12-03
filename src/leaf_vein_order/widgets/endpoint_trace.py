"""Two clicks, a reviewable preview, and one explicitly confirmed vein."""

from dataclasses import dataclass

import numpy as np
from napari.layers import Labels, Points
from napari.layers.base import ActionType
from napari.utils.colormaps import direct_colormap
from qtpy.QtCore import QTimer

from ..calibration import CALIBRATION_MM_PER_PIXEL_KEY
from ..endpoint_trace import EndpointTracer
from ..provenance import array_digest
from .layers import ROLE_KEY, SOURCE_IMAGE_KEY, SOURCE_CROP_KEY


ENDPOINT_MARKER_SIZE = 24.0  # Screen pixels, shared by the reticle and hit area.


@dataclass
class TraceJob:
    """計算開始時の入力コピーと、結果を適用するレイヤーの参照。

    ワーカーは配列だけを読み、レイヤーへの書き込みはGUIスレッドで行う。
    labels・mask・pointsは、計算後に入力が変わっていないかの照合にも使う。
    """
    order_layer: Labels
    mask_layer: Labels
    labels: np.ndarray
    mask: np.ndarray
    points: np.ndarray
    order: int
    mm_per_pixel: float | None
    smooth_width: bool


class EndpointTraceWorkflow:
    """2点指定 → 候補表示 → 確定を管理する。

    pending は未確定の候補、last_vein は直前に確定した1本の取り消し記録。
    水色のpreviewレイヤーは表示専用で、確定するまで元のラベルは変更しない。
    """
    def __init__(self, layers, controls):
        self.layers, self.controls = layers, controls
        self.tracer = EndpointTracer()
        self.seeds = None
        self.crosshair = None
        self.preview = None
        self.target = None
        self.pending = None
        self.last_vein = None
        layers.viewer.layers.events.removed.connect(self._removed)
        layers.viewer.camera.events.zoom.connect(self._update_marker_size)

    def _update_marker_size(self, *_):
        """選択範囲と照準の画面上の大きさをズームによらず一定にする。"""
        if self.seeds is not None and self.layers.is_present(self.seeds):
            self.seeds.size = ENDPOINT_MARKER_SIZE / self.layers.viewer.camera.zoom
            self._draw_crosshair()

    def _draw_crosshair(self, *_):
        """赤い四隅と小さな十字を描く。座標と選択範囲はPointsが管理する。"""
        if self.seeds is None or not self.layers.is_present(self.seeds) or self.target is None:
            return
        points = np.asarray(self.seeds.data)[:2]
        if not self.seeds.visible or not len(points):
            if self.crosshair is not None and self.layers.is_present(self.crosshair):
                self.crosshair.visible = False
            return
        zoom = self.layers.viewer.camera.zoom
        half = ENDPOINT_MARKER_SIZE / 2
        segments = []
        for row in (-1, 1):
            for col in (-1, 1):
                corner = (row * half, col * half)
                segments.extend([
                    [corner, (row * (half - 6), col * half)],
                    [corner, (row * half, col * (half - 6))],
                ])
        segments.extend([[(-6, 0), (6, 0)], [(0, -6), (0, 6)]])
        offsets = np.asarray(segments) / zoom
        lines, widths, colors, z_indices = [], [], [], []
        for index, point in enumerate(points):
            corner_stroke = 3.0 if index in self.seeds.selected_data else 1.5
            for halo, color, z in ((2.0, "#202020", 0), (0.0, "#ff3030", 1)):
                for segment, offset in enumerate(offsets):
                    # Keep the cross slender even when its corner frame is selected.
                    stroke = corner_stroke if segment < 8 else 1.5
                    lines.append(point + offset)
                    widths.append((stroke + halo) / zoom)
                    colors.append(color)
                    z_indices.append(z)
        if self.crosshair is None or not self.layers.is_present(self.crosshair):
            active = self.layers.viewer.layers.selection.active
            self.crosshair = self.layers.viewer.add_shapes(
                lines, shape_type="line", name=self.layers.unique_name("endpoint crosshairs"),
                translate=tuple(self.seeds.translate), edge_width=widths,
                edge_color=colors, z_index=z_indices, opacity=1.0,
                metadata=self._metadata("trace_crosshair"),
            )
            if active is not None and self.layers.is_present(active):
                self.layers.activate(active)
        else:
            self.crosshair.data = lines
            self.crosshair.edge_width = widths
            self.crosshair.edge_color = colors
            self.crosshair.z_index = z_indices
        self.crosshair.editable = False
        self.crosshair.visible = True

    def _removed(self, event):
        if event.value is self.crosshair:
            self.crosshair = None
        if event.value is self.seeds and self.crosshair is not None:
            if self.layers.is_present(self.crosshair):
                self.layers.viewer.layers.remove(self.crosshair)
        if any(event.value is layer for layer in (self.target, self.seeds, self.preview)):
            self.invalidate()
        if event.value is self.target:
            for layer in (self.seeds, self.preview, self.crosshair):
                if layer is not None and self.layers.is_present(layer):
                    self.layers.viewer.layers.remove(layer)
            self.target = None
            self.last_vein = None
            self.tracer = EndpointTracer()
            self.controls.undo_trace_button.setEnabled(False)

    def invalidate(self, message=None):
        """指定点・次数などが変わったら、候補を隠して確定を無効にする。"""
        self.pending = None
        self.controls.confirm_trace_button.setEnabled(False)
        if self.preview is not None and self.layers.is_present(self.preview):
            self.preview.visible = False
        if message:
            self.controls.trace_status_label.setText(message)

    def order_changed(self, *_):
        self.invalidate("Trace options changed. Preview again before painting.")

    def mark(self):
        """対象の次数レイヤーに対応する指定点を用意し、2点の入力を始める。"""
        order = self.layers.active_order_labels_layer()
        if order is None:
            self.controls.warn("Create Order Labels before marking a vein.")
            return None
        if order is not self.target:
            for layer in (self.seeds, self.preview, self.crosshair):
                if layer is not None and self.layers.is_present(layer):
                    self.layers.viewer.layers.remove(layer)
            self.target, self.seeds, self.preview, self.crosshair = order, None, None, None
            self.last_vein = None
            self.controls.undo_trace_button.setEnabled(False)
        self.invalidate()
        if self.seeds is None or not self.layers.is_present(self.seeds):
            self.seeds = self.layers.viewer.add_points(
                np.empty((0, 2)), name=self.layers.unique_name("vein start & end"),
                translate=tuple(order.translate), size=ENDPOINT_MARKER_SIZE / self.layers.viewer.camera.zoom,
                # 透明な四角全体をつかめるようにし、照準は別レイヤーに描く。
                symbol="square", opacity=1.0, antialiasing=0.5,
                face_color="transparent", border_color="transparent", border_width=0,
                metadata=self._metadata("trace_seeds"),
            )
            self.seeds.events.data.connect(self._points_changed)
            self.seeds.events.set_data.connect(self._draw_crosshair)
            self.seeds.events.visible.connect(self._draw_crosshair)
            self.seeds.selected_data.events.items_changed.connect(self._draw_crosshair)
        self.seeds.data = np.empty((0, 2))
        self.seeds.visible = True
        self.layers.move_to_top(self.seeds)
        self.layers.activate(self.seeds)
        self.seeds.mode = "add"
        self.controls.trace_status_label.setText("Click the vein base, then its tip (0 / 2).")
        return self.seeds

    def _metadata(self, role):
        return {
            ROLE_KEY: role, "trace_order_id": id(self.target),
            SOURCE_IMAGE_KEY: self.target.metadata.get(SOURCE_IMAGE_KEY),
            SOURCE_CROP_KEY: self.target.metadata.get(SOURCE_CROP_KEY),
        }

    def _points_changed(self, event):
        self.invalidate()
        # napariは変更前にもdataイベントを出す。その途中でdataを書き換えると
        # setterが再び変更前イベントを出して再帰する。追加後も選択状態の更新が
        # 続くため、配列の整理とモード変更は次のイベントループで行う。
        if event.action in (ActionType.ADDING, ActionType.CHANGING, ActionType.REMOVING):
            return
        seeds = event.source
        QTimer.singleShot(0, lambda: self._finish_point_edit(seeds))

    def _finish_point_edit(self, seeds):
        """点の更新完了後に、最初の2点を残して追加モードを止める。"""
        if seeds is not self.seeds or not self.layers.is_present(seeds):
            return
        if len(seeds.data) > 2:
            # 削除する3点目などが選択中だと、描画側に範囲外の添字が残る。
            seeds.selected_data = set()
            seeds.data = np.array(seeds.data[:2], copy=True)
        n = len(seeds.data)
        if n == 2:
            seeds.selected_data = set()
            seeds.mode = "pan_zoom"
        self._draw_crosshair()
        self.controls.trace_status_label.setText(
            "Two points ready. Move Camera is active; press Preview Selected Vein. "
            "Use Select Points to adjust endpoints." if n == 2
            else f"Click the vein base, then its tip ({n} / 2)."
        )

    def prepare(self):
        """入力を検査してコピーする。ここはGUIスレッドで実行する。"""
        if self.target is None or not self.layers.is_present(self.target):
            self.controls.warn("Press Mark Start & End first.")
            return None
        if self.layers.active_order_labels_layer() is not self.target:
            self.controls.warn("Select this vein's order labels, then mark its endpoints.")
            return None
        if self.seeds is None or not self.layers.is_present(self.seeds) or len(self.seeds.data) != 2:
            self.controls.warn("Mark exactly two points: base, then tip.")
            return None
        mask = self.layers.order_labels_to_mask.get(id(self.target))
        if mask is None or not self.layers.is_present(mask):
            self.controls.warn("The order labels have no vein mask. Create them again.")
            return None
        self.invalidate()
        return TraceJob(
            self.target, mask, np.array(self.target.data, copy=True),
            np.asarray(mask.data).astype(bool), np.array(self.seeds.data, copy=True),
            int(self.controls.trace_order_combo.currentData()),
            self.target.metadata.get(CALIBRATION_MM_PER_PIXEL_KEY),
            self.controls.smooth_trace_checkbox.isChecked(),
        )

    def run(self, job, progress=None):
        """ワーカー用の入口。napariのレイヤーを読まず、入力コピーを計算する。"""
        return self.tracer.trace(
            job.mask, job.labels, job.points, job.order, job.mm_per_pixel, progress,
            smooth_width=job.smooth_width,
        )

    def _current(self, job):
        """計算中や確認中の編集を上書きしないよう、開始時の入力と照合する。

        同名の別レイヤーへの誤適用も防ぐため、配列だけでなく対象の同一性も調べる。
        """
        return (
            self.layers.is_present(job.order_layer) and self.layers.is_present(job.mask_layer)
            and self.layers.active_order_labels_layer() is job.order_layer
            and self.layers.order_labels_to_mask.get(id(job.order_layer)) is job.mask_layer
            and np.array_equal(job.mask, np.asarray(job.mask_layer.data) > 0)
            and np.array_equal(job.labels, job.order_layer.data)
            and self.seeds is not None and self.layers.is_present(self.seeds)
            and np.array_equal(job.points, self.seeds.data)
            and job.order == self.controls.trace_order_combo.currentData()
            and job.smooth_width == self.controls.smooth_trace_checkbox.isChecked()
        )

    def show_preview(self, job, result):
        """入力が一致する場合だけ、水色の候補を表示して確定ボタンを有効にする。"""
        if not self._current(job):
            self.invalidate("Inputs changed during tracing. Mark or preview again.")
            return
        if self.preview is None or not self.layers.is_present(self.preview):
            self.preview = self.layers.viewer.add_labels(
                result.body.astype(np.uint8), name=self.layers.unique_name("vein trace preview"),
                translate=tuple(job.order_layer.translate), opacity=0.8,
                colormap=direct_colormap({0: "transparent", 1: "#00ffff", None: "#00ffff"}),
                metadata=self._metadata("trace_preview"),
            )
        else:
            self.preview.data = result.body.astype(np.uint8)
        self.preview.editable = False
        self.preview.visible = True
        self.layers.move_to_top(self.preview)
        if self.crosshair is not None and self.layers.is_present(self.crosshair):
            self.layers.move_to_top(self.crosshair)
        self.layers.move_to_top(self.seeds)
        self.layers.activate(self.seeds)
        self.pending = (job, result)
        self.controls.confirm_trace_button.setEnabled(True)
        self.controls.trace_status_label.setText(
            "Cyan = candidate only. Check the course, then Confirm & Paint. "
            "To retry, press Mark Start & End."
        )
        self.controls.set_status("Candidate ready. Review the cyan vein, then Confirm & Paint.")

    def confirm(self):
        """候補を再検査して塗り、端点などの記録を保存する。次の指定点は空にする。"""
        if self.pending is None:
            return 0
        job, result = self.pending
        if not self._current(job):
            self.invalidate("Mask, labels or points changed. Preview again before painting.")
            return 0
        selected = result.body & (job.labels != job.order)
        indices = np.flatnonzero(selected)
        # 取り消すのはこの操作で変更した画素だけ。別の場所の手修正は残す。
        record = self.layers.processing(job.order_layer)
        previous_traces = record.get("endpoint_traces", [])
        entry = {
            "order": job.order, "start_rc": job.points[0].tolist(),
            "end_rc": job.points[1].tolist(),
            "snapped_start_rc": result.coordinates[0].tolist(),
            "snapped_end_rc": result.coordinates[-1].tolist(),
            "length_px": float(result.length_px), "pixels_changed": int(indices.size),
            "vein_mask_sha256": array_digest(job.mask.astype(np.uint8)),
            "method": "skeleton shortest path; step cost = length / diameter^2",
            "width_smoothing": result.width_smoothing,
        }
        traces = [*previous_traces, entry]
        self.last_vein = (job, indices, job.labels.ravel()[indices].copy(), previous_traces, traces)
        labels = job.labels.copy()
        labels.ravel()[indices] = job.order
        job.order_layer.data = labels
        record["endpoint_traces"] = traces
        self.layers.record_processing(job.order_layer, record)
        self.controls.undo_trace_button.setEnabled(True)
        self.invalidate()
        self.seeds.data = np.empty((0, 2))
        self.layers.activate(self.seeds)
        self.seeds.mode = "add"
        self.controls.trace_status_label.setText(
            f"Painted one {job.order}° vein. Click the next base and tip (0 / 2)."
        )
        self.controls.set_status(f"Painted one {job.order}° vein. Ready for the next two points.")
        return int(indices.size)

    def undo(self):
        """直前の1本を戻す。mask変更や対象画素の追加編集があれば適用しない。"""
        if self.last_vein is None:
            return
        job, indices, previous, old_traces, traces = self.last_vein
        if (
            not self.layers.is_present(job.order_layer) or not self.layers.is_present(job.mask_layer)
            or not np.array_equal(job.mask, np.asarray(job.mask_layer.data) > 0)
            or np.shape(job.order_layer.data) != job.labels.shape
            or not np.all(np.asarray(job.order_layer.data).ravel()[indices] == job.order)
        ):
            self.controls.warn("This vein was edited or its mask changed; undo was not applied.")
            return
        labels = np.array(job.order_layer.data, copy=True)
        labels.ravel()[indices] = previous
        job.order_layer.data = labels
        record = self.layers.processing(job.order_layer)
        if record.get("endpoint_traces") == traces:
            record["endpoint_traces"] = old_traces
        self.layers.record_processing(job.order_layer, record)
        self.last_vein = None
        self.controls.undo_trace_button.setEnabled(False)
        self.invalidate("Undid the last vein. Mark or preview the next vein.")
