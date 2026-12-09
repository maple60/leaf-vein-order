"""Recommend the next operation without changing what the user may do."""

from qtpy.QtCore import QObject, QTimer

from .layers import ROLE_KEY, ROLE_TERTIARY_BOXES, SOURCE_IMAGE_KEY
from .controls import NAVIGATION_BUTTONS
from .assistant import NEXT_TIPS, STAGE_TIPS


EDITABLE_ROLES = ("leaf_mask", "vein_mask", "order_labels", "roi_crop")


class WorkflowNavigation(QObject):
    """レイヤーの実際の状態から案内を選ぶ。解析用の状態は持ち直さない。

    校正ボタンを押した記録と、出力後の編集を検出する版番号だけを画像ごとに持つ。
    dataイベント中には画面を切り替えず、次のイベントループで強調を更新する。
    """

    def __init__(self, widget):
        super().__init__(widget)
        self.widget = widget
        self.layers, self.controls = widget._layers, widget._controls
        self.calibrated = set()
        self.revisions = {}
        self.exported = {}
        self.watched = {}
        self.export_token = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        viewer = self.layers.viewer
        viewer.layers.events.inserted.connect(self._inserted)
        viewer.layers.events.removed.connect(self._removed)
        viewer.layers.selection.events.active.connect(self.schedule)
        for section in self.controls.sections.values():
            section.toggle_button.toggled.connect(self.schedule)
        for name in NAVIGATION_BUTTONS:
            getattr(self.controls, name).clicked.connect(self.schedule)
        self.controls.smooth_trace_checkbox.toggled.connect(self.schedule)
        self.controls.trace_order_combo.currentIndexChanged.connect(self.schedule)
        self.controls.paint_order_combo.currentIndexChanged.connect(self.schedule)
        self.controls.leaf_area_input.textChanged.connect(self._measurement_changed)
        self.controls.leaf_area_unit_combo.currentIndexChanged.connect(self._measurement_changed)
        self.controls.leaf_area_source_combo.currentIndexChanged.connect(self._measurement_changed)
        self.refresh()

    def schedule(self, *_):
        self.timer.start(0)

    def _source(self, layer):
        if layer is None:
            return None
        if layer.metadata.get(ROLE_KEY) is None:
            return layer
        name = layer.metadata.get(SOURCE_IMAGE_KEY)
        return next((source for source in self.layers.roi_to_image.values() if source.name == name), None)

    def _bump_revision(self, layer):
        source = self._source(layer)
        if source is not None:
            key = id(source)
            self.revisions[key] = self.revisions.get(key, 0) + 1

    def _inserted(self, event):
        if event.value.metadata.get(ROLE_KEY) in EDITABLE_ROLES:
            self._bump_revision(event.value)
        self.schedule()

    def _edited(self, event):
        layer = event.source
        self._bump_revision(layer)
        pending = self.widget._endpoint_trace_workflow.pending
        if pending is not None and (layer is pending[0].order_layer or layer is pending[0].mask_layer):
            self.widget._endpoint_trace_workflow.invalidate()
        self.schedule()

    def _measurement_changed(self, *_):
        source = self.layers.active_source_image()
        if source is not None:
            key = id(source)
            self.revisions[key] = self.revisions.get(key, 0) + 1
        self.schedule()

    def _removed(self, event):
        layer = event.value
        if layer.metadata.get(ROLE_KEY) in EDITABLE_ROLES:
            self._bump_revision(layer)
        entry = self.watched.pop(id(layer), None)
        if entry is not None:
            for emitter, callback in entry:
                emitter.disconnect(callback)
        for mapping in (self.revisions, self.exported):
            mapping.pop(id(layer), None)
        self.calibrated.discard(id(layer))
        if self.export_token is not None and self.export_token[0] == id(layer):
            self.export_token = None
        self.schedule()

    def scale_applied(self):
        source = self.layers.active_source_image()
        if source is not None:
            self.calibrated.add(id(source))
        self._measurement_changed()

    def export_started(self):
        source = self.layers.active_source_image()
        self.export_token = None if source is None else (id(source), self.revisions.get(id(source), 0))
        self.schedule()

    def export_succeeded(self):
        if self.export_token is not None:
            key, revision = self.export_token
            # 出力中に編集された場合、保存済みの入力と現在の入力を混同しない。
            if self.revisions.get(key, 0) == revision:
                self.exported[key] = revision
        self.schedule()

    def _watch_layers(self):
        for layer in self.layers.viewer.layers:
            if id(layer) in self.watched:
                continue
            role = layer.metadata.get(ROLE_KEY)
            if role not in (
                "leaf_mask", "vein_mask", "order_labels", "roi_crop", "roi_shapes",
                "trace_seeds", ROLE_TERTIARY_BOXES,
            ):
                continue  # 十字などの表示更新・ズームでは案内の再計算をしない。
            editing = role in EDITABLE_ROLES
            callback = self._edited if editing else self.schedule
            connections = []
            for name in ("data", "labels_update"):
                emitter = getattr(layer.events, name, None)
                if emitter is not None:
                    emitter.connect(callback)
                    connections.append((emitter, callback))
            self.watched[id(layer)] = connections

    def refresh(self):
        """成功した処理の成果物だけを見て、押せる操作を強調する。"""
        self._watch_layers()
        controls, layers = self.controls, self.layers
        recommend = self._recommend
        if self.widget._auto_order_worker is not None or self.widget._export_worker is not None:
            recommend(tip="working")
            return
        source = layers.active_source_image()
        if source is None:
            recommend("resume_button")
            return
        roi = layers.active_roi_layer()
        if roi is not None and controls.sections["roi"].is_expanded():
            ready = len(roi.data) == 1 and layers.single_shape_type(roi) in ("rectangle", "polygon")
            recommend(*(("add_roi_button",) if ready else ()), tip=None if ready else "draw_roi")
            return
        crop = layers.active_crop_layer()
        if crop is None:
            if id(source) not in self.calibrated:
                recommend("apply_scale_button")
            else:
                roi = layers.active_roi_layer()
                ready = roi is not None and len(roi.data) == 1 and layers.single_shape_type(roi) in ("rectangle", "polygon")
                recommend(*(("add_roi_button",) if ready else ()), tip=None if ready else "draw_roi")
            return
        if id(crop) not in layers.crop_to_smoothed:
            recommend("apply_gaussian_button")
            return
        leaf = layers.crop_to_leaf.get(id(crop))
        if leaf is None:
            recommend("otsu_button")
            return
        try:
            layers.confirmed_leaf_mask(crop)
        except ValueError:
            filled = bool(layers.processing(leaf).get("leaf_hole_fills"))
            recommend("confirm_leaf_button", tip="leaf_holes" if filled else None)
            return
        mask = layers.crop_to_mask.get(id(crop))
        if mask is None:
            recommend("confirm_leaf_button")
            return
        order = layers.mask_to_order_labels.get(id(mask))
        if order is None or controls.sections["vein_mask"].is_expanded():
            cleaned = bool(layers.processing(mask).get("cleanup"))
            recommend("create_order_labels_button" if cleaned else "clean_mask_button")
            return
        output = any(controls.sections[key].is_expanded() for key in ("leaf_area", "export"))
        if output:
            saved = self.exported.get(id(source)) == self.revisions.get(id(source), 0)
            recommend("next_leaf_button" if saved else "export_button")
            return
        trace = self.widget._endpoint_trace_workflow
        if trace.pending is not None and trace.pending[0].order_layer is order:
            recommend("confirm_trace_button")
        elif trace.target is order and trace.seeds is not None and layers.is_present(trace.seeds) and trace.seeds.visible:
            count = len(trace.seeds.data)
            if count == 2:
                recommend("preview_trace_button")
            else:
                recommend(point_hint=True, tip="trace_start" if count == 0 else "trace_end")
        elif self._box_centres_active(order):
            boxes = self.widget._tertiary_box_workflow
            if len(boxes.centres_layer(order).data) < boxes.count():
                recommend(tip="box_place")
            else:
                recommend("manual_paint_button", tip="box_paint")
        else:
            painting = trace.target is order and trace.seeds is not None and not trace.seeds.visible
            recommend("mark_trace_button", "manual_paint_button", tip="manual_paint_button" if painting else None)

    def _box_centres_active(self, order):
        centres = self.widget._tertiary_box_workflow.centres_layer(order)
        return centres is not None and self.layers.viewer.layers.selection.active is centres

    def _recommend(self, *buttons, point_hint=False, tip=None):
        """Keep the speech bubble and next-button highlight on the same state."""
        self.controls.recommend(*buttons, point_hint=point_hint)
        key = tip or buttons[0]
        guide = self.widget.folipuka_assistant
        message = NEXT_TIPS[guide.language][key]
        if key != "working" and self.controls.sections["settings"].is_expanded():
            message = STAGE_TIPS[guide.language]["settings"]
        guide.set_message(message)
