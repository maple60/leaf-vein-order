"""Widget integration tests: masks."""

import numpy as np
import pytest

from widget_helpers import (
    SOURCE_IMAGE,
    _advance_to_mask,
    _advance_to_smoothed_image,
    _draw_rectangle,
    _layer_names,
    _wait_for_delayed_mask_update,
)


def test_image_prepares_roi_and_add_roi_creates_crop(widget_flow):
    flow = widget_flow

    assert flow.viewer.layers.selection.active is flow.roi_layer
    assert flow.roi_layer.mode == "add_rectangle"

    _draw_rectangle(flow)
    assert "leaf ROI" not in _layer_names(flow)

    flow.widget.add_roi()
    crop_layer = flow.viewer.layers["leaf ROI"]

    assert flow.image_layer.visible is False
    assert crop_layer.data.shape == (2, 3)
    np.testing.assert_allclose(crop_layer.translate, [1.0, 1.0])
    np.testing.assert_array_equal(crop_layer.data, SOURCE_IMAGE[1:3, 1:4])
    assert flow.viewer.layers.selection.active is crop_layer
    assert flow.widget.gaussian_sigma_spinbox.value() == 1.0
    assert flow.widget.apply_gaussian_button.isEnabled()
    assert not flow.widget.otsu_button.isEnabled()
    assert flow.module.SMOOTHED_LAYER_NAME not in _layer_names(flow)
    assert flow.module.VEIN_MASK_LAYER_NAME not in _layer_names(flow)


def test_gaussian_enables_threshold_controls_without_creating_mask(widget_flow):
    flow = widget_flow
    crop_layer, smoothed_layer = _advance_to_smoothed_image(flow)

    assert flow.viewer.layers.selection.active is smoothed_layer
    assert (
        smoothed_layer.metadata[flow.module.ROLE_KEY]
        == flow.module.ROLE_SMOOTHED_IMAGE
    )
    assert smoothed_layer.data.shape == crop_layer.data.shape
    assert flow.widget.otsu_button.isEnabled()
    assert flow.widget.threshold_slider.isEnabled()
    assert not flow.widget.clean_mask_button.isEnabled()
    assert not flow.widget.create_order_labels_button.isEnabled()

    _wait_for_delayed_mask_update(flow)
    assert flow.module.VEIN_MASK_LAYER_NAME not in _layer_names(flow)
    assert flow.module.ORDER_LABELS_LAYER_NAME not in _layer_names(flow)

    flow.widget.threshold_slider.setValue(1000)
    _wait_for_delayed_mask_update(flow)
    assert flow.module.VEIN_MASK_LAYER_NAME not in _layer_names(flow)


def test_otsu_creates_editable_mask_and_threshold_updates_it(widget_flow):
    flow = widget_flow
    crop_layer, _, mask_layer = _advance_to_mask(flow)

    assert mask_layer.metadata[flow.module.ROLE_KEY] == flow.module.ROLE_VEIN_MASK
    assert mask_layer.data.shape == crop_layer.data.shape
    np.testing.assert_allclose(mask_layer.translate, [1.0, 1.0])
    assert np.any(mask_layer.data == 1)
    assert flow.viewer.layers.selection.active is mask_layer
    assert mask_layer.mode == "paint"
    assert flow.widget.clean_mask_button.isEnabled()
    assert flow.widget.create_order_labels_button.isEnabled()

    foreground_before = int(np.count_nonzero(mask_layer.data))
    # Otsu は少ない側（葉脈）を自動で選ぶ。その側が縮む向きにスライダーを動かす。
    inverted = flow.widget.invert_threshold_checkbox.isChecked()
    flow.widget.threshold_slider.setValue(0 if inverted else 1000)
    _wait_for_delayed_mask_update(flow)

    assert np.count_nonzero(mask_layer.data) <= foreground_before


def test_clean_mask_removes_small_object_and_keeps_paint_mode(widget_flow):
    flow = widget_flow
    _, _, mask_layer = _advance_to_mask(flow)
    mask_layer.data = np.array([[1, 0, 0], [0, 0, 0]], dtype=np.uint8)
    flow.widget.min_object_size_spinbox.setValue(2)
    flow.widget.max_hole_size_spinbox.setValue(0)
    flow.widget.closing_radius_spinbox.setValue(0)
    flow.widget.opening_radius_spinbox.setValue(0)

    flow.widget.clean_mask()

    assert np.count_nonzero(mask_layer.data) == 0
    assert flow.viewer.layers.selection.active is mask_layer
    assert mask_layer.mode == "paint"


def test_recrop_reuses_crop_and_removes_derived_layers(widget_flow, monkeypatch):
    from qtpy.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    flow = widget_flow
    crop_layer, _, mask_layer = _advance_to_mask(flow)
    mask_layer.data = np.array([[0, 1, 0], [0, 0, 0]], dtype=np.uint8)
    flow.widget.create_order_labels()

    flow.viewer.layers.selection.active = flow.roi_layer
    flow.widget.add_roi()

    assert flow.viewer.layers["leaf ROI"] is crop_layer
    assert flow.viewer.layers.selection.active is crop_layer
    assert flow.image_layer.visible is False
    assert flow.module.SMOOTHED_LAYER_NAME not in _layer_names(flow)
    assert flow.module.VEIN_MASK_LAYER_NAME not in _layer_names(flow)
    assert flow.module.ORDER_LABELS_LAYER_NAME not in _layer_names(flow)
    assert not flow.widget.clean_mask_button.isEnabled()
    assert not flow.widget.create_order_labels_button.isEnabled()


@pytest.mark.parametrize("action", ["gaussian", "roi"])
def test_reprocessing_can_cancel_without_losing_manual_annotations(widget_flow, monkeypatch, action):
    from qtpy.QtWidgets import QMessageBox

    flow = widget_flow
    crop, _, _ = _advance_to_mask(flow)
    flow.widget.create_order_labels()
    layers = flow.widget._layers
    order = layers.active_order_labels_layer()
    order.data = np.where(order.data > 0, 2, 0).astype(np.uint8)
    labels_before = order.data.copy()
    crop_before = crop.data.copy()
    confirmed_before = layers.confirmed_leaf_mask(crop).copy()
    if action == "roi":
        layers.activate(flow.roi_layer)
        flow.widget._controls.open_section("roi")
    before = list(flow.viewer.layers)
    asked = []

    def cancel(*args, **kwargs):
        asked.append(args)
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", cancel)
    operation = flow.widget.apply_gaussian_filter if action == "gaussian" else flow.widget.add_roi
    operation()
    assert len(asked) == 1
    assert list(flow.viewer.layers) == before
    np.testing.assert_array_equal(order.data, labels_before)
    np.testing.assert_array_equal(crop.data, crop_before)
    np.testing.assert_array_equal(layers.confirmed_leaf_mask(crop), confirmed_before)
    if action == "roi":
        assert flow.widget._controls.sections["roi"].is_expanded()
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    operation()
    assert not layers.is_present(order)


def test_unconfirmed_leaf_edits_are_also_protected(widget_flow, monkeypatch):
    from qtpy.QtWidgets import QMessageBox

    flow = widget_flow
    crop, _ = _advance_to_smoothed_image(flow)
    flow.widget.use_otsu_threshold()
    leaf = flow.widget._layers.crop_to_leaf[id(crop)]
    leaf.data = np.ones(crop.data.shape, np.uint8)
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(True) or QMessageBox.StandardButton.No)
    flow.widget.apply_gaussian_filter()
    assert asked and flow.widget._layers.is_present(leaf)
    assert np.all(leaf.data == 1)


def test_vein_mask_colors_vein_pixels_and_paints_vein_label(widget_flow):
    flow = widget_flow
    _, _, mask_layer = _advance_to_mask(flow)

    colors = mask_layer.colormap.color_dict
    assert colors[0][3] == 0
    assert colors[1][3] > 0
    assert mask_layer.selected_label == 1
