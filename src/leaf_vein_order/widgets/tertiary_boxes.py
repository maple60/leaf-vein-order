"""Place the square 3° sample boxes on the order labels.

Each box is a click on a Points layer (its centre); a Shapes layer above it
shows the squares, redrawn from the points and the size chosen in the dock.
Only the first ``count`` points are kept.  Measuring happens at export in
:mod:`leaf_vein_order.tertiary_boxes`; this module only manages the layers.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from napari.layers import Labels, Points, Shapes
from napari.layers.base import ActionType
from qtpy.QtCore import QTimer

from ..calibration import CALIBRATION_MM_PER_PIXEL_KEY
from ..order import QC_BOX_RGB
from ..tertiary_boxes import box_bounds
from .controls import WorkflowControls
from .layers import (
    ROLE_KEY,
    ROLE_TERTIARY_BOX_OUTLINES,
    ROLE_TERTIARY_BOXES,
    SOURCE_CROP_KEY,
    SOURCE_IMAGE_KEY,
    WorkflowLayers,
)

BOX_CENTRES_LAYER_NAME = "3° box centres"
BOX_OUTLINES_LAYER_NAME = "3° boxes"
# 3° の塗り（緑）と見分けられるよう、QC 画像と同じ黄色で描く。
BOX_COLOR = "#{:02x}{:02x}{:02x}".format(*(round(255 * value) for value in QC_BOX_RGB))


def box_edge_width(shape) -> float:
    """Outline width in pixels; the band is drawn entirely outside the box."""
    return max(2.0, 0.0015 * max(shape))


class TertiaryBoxWorkflow:
    """Create, redraw, and read the 3° sample boxes of each order-label layer."""

    def __init__(self, layers: WorkflowLayers, controls: WorkflowControls):
        self.layers = layers
        self.controls = controls

    def place(self) -> Points | None:
        """Create or select the box centres of the active order labels."""
        order = self.layers.active_order_labels_layer()
        if order is None:
            self.controls.warn("Create Order Labels before placing 3° boxes.")
            return None
        if order.metadata.get(CALIBRATION_MM_PER_PIXEL_KEY) is None:
            self.controls.warn("Apply a scale first: the 3° box size is in mm.")
            return None
        centres = self.centres_layer(order) or self._create_layers(order)
        centres.visible = True
        self.outlines_layer(order).visible = True
        self.redraw(order)
        self.layers.move_to_top(self.outlines_layer(order))
        self.layers.move_to_top(centres)
        self.layers.activate(centres)
        centres.mode = "add"
        return centres

    def restore(self, order: Labels, centres_rc, size_mm: float, count: int) -> Points:
        """Recreate saved boxes (Resume) without changing the active layer."""
        self.controls.set_box_size(size_mm)
        self.controls.box_count_spinbox.setValue(int(count))
        centres = self.centres_layer(order) or self._create_layers(order)
        centres.data = np.asarray(centres_rc, dtype=float).reshape(-1, 2)
        self.redraw(order)
        return centres

    def centres(self, order: Labels) -> np.ndarray:
        """Return the box centres in the order labels' pixel coordinates."""
        centres = self.centres_layer(order)
        if centres is None:
            return np.empty((0, 2))
        return np.asarray(centres.data, dtype=float)[: self.count()]

    def size_mm(self) -> float:
        return float(self.controls.box_size_combo.currentData())

    def count(self) -> int:
        return int(self.controls.box_count_spinbox.value())

    def record(self, order: Labels) -> dict[str, Any] | None:
        """Return what export needs, or None when no box is placed."""
        centres = self.centres(order)
        if not len(centres):
            return None
        return {
            "size_mm": self.size_mm(),
            "count": self.count(),
            "centres_rc": centres.tolist(),
        }

    def centres_layer(self, order: Labels) -> Points | None:
        return self._owned(order, ROLE_TERTIARY_BOXES, Points)

    def outlines_layer(self, order: Labels) -> Shapes | None:
        return self._owned(order, ROLE_TERTIARY_BOX_OUTLINES, Shapes)

    def options_changed(self, *_) -> None:
        """Redraw every analysis's boxes after the size or count changes."""
        for layer in list(self.layers.viewer.layers):
            if (
                isinstance(layer, Labels)
                and self.centres_layer(layer) is not None
            ):
                self.redraw(layer)

    def redraw(self, order: Labels) -> None:
        """Keep the first ``count`` centres and draw their squares."""
        centres = self.centres_layer(order)
        outlines = self.outlines_layer(order)
        if centres is None or outlines is None:
            return
        count = self.count()
        if len(centres.data) > count:
            centres.selected_data = set()
            centres.data = np.array(centres.data[:count], copy=True)
        mm = order.metadata.get(CALIBRATION_MM_PER_PIXEL_KEY)
        rectangles = []
        edge = box_edge_width(order.data.shape)
        if mm:
            size_px = self.size_mm() / float(mm)
            for centre in np.asarray(centres.data, dtype=float):
                row_start, row_stop, col_start, col_stop = box_bounds(centre, size_px)
                # 画素の中心が整数座標なので、矩形の境界は端の画素の半画素外側。
                # 枠の帯はその外側に描き、枠の内縁がちょうど境界になるようにする。
                top, bottom = row_start - 0.5 - edge / 2, row_stop - 0.5 + edge / 2
                left, right = col_start - 0.5 - edge / 2, col_stop - 0.5 + edge / 2
                rectangles.append(
                    [[top, left], [top, right], [bottom, right], [bottom, left]]
                )
        outlines.data = []
        if rectangles:
            outlines.add_rectangles(
                np.asarray(rectangles, dtype=float),
                edge_color=BOX_COLOR, face_color="transparent",
                edge_width=edge,
            )
        placed = len(centres.data)
        if placed < count:
            text = f"3° boxes: {placed} / {count} placed. Click the next box centre."
        else:
            text = (
                f"3° boxes: {placed} / {count} placed. Drag a centre to move it; "
                "paint 3° inside the boxes."
            )
        self.controls.box_status_label.setText(text)

    def _create_layers(self, order: Labels) -> Points:
        metadata = {
            "trace_order_id": id(order),
            SOURCE_IMAGE_KEY: order.metadata.get(SOURCE_IMAGE_KEY),
            SOURCE_CROP_KEY: order.metadata.get(SOURCE_CROP_KEY),
        }
        translate = tuple(order.translate)
        self.layers.viewer.add_shapes(
            name=self.layers.unique_name(BOX_OUTLINES_LAYER_NAME),
            translate=translate,
            metadata={**metadata, ROLE_KEY: ROLE_TERTIARY_BOX_OUTLINES},
        )
        centres = self.layers.viewer.add_points(
            np.empty((0, 2)),
            name=self.layers.unique_name(BOX_CENTRES_LAYER_NAME),
            translate=translate,
            size=max(8, int(0.01 * max(order.data.shape))),
            face_color=BOX_COLOR,  # 中心の点
            border_color="black",
            metadata={**metadata, ROLE_KEY: ROLE_TERTIARY_BOXES},
        )
        centres.events.data.connect(
            lambda event, order=order: self._centres_changed(event, order)
        )
        return centres

    def _centres_changed(self, event, order: Labels) -> None:
        # napari は変更前にもイベントを出す。完了後に、次の周回で描き直す。
        if event.action in (ActionType.ADDING, ActionType.CHANGING, ActionType.REMOVING):
            return
        QTimer.singleShot(0, lambda: self.redraw(order) if self.layers.is_present(order) else None)

    def _owned(self, order: Labels, role: str, kind):
        for layer in self.layers.viewer.layers:
            if (
                isinstance(layer, kind)
                and layer.metadata.get(ROLE_KEY) == role
                and layer.metadata.get("trace_order_id") == id(order)
            ):
                return layer
        return None
