"""Leaf confirmation, area provenance, and re-extraction boundaries."""

import numpy as np
import pytest

from widget_helpers import (
    _advance_to_smoothed_image,
    _wait_for_delayed_mask_update,
)


def _review_leaf(flow, *, calibrated=True):
    crop, _ = _advance_to_smoothed_image(flow)
    if calibrated:
        flow.widget.calibration_method_combo.setCurrentIndex(
            flow.widget.calibration_method_combo.findData("mm_per_pixel")
        )
        flow.widget.calibration_value_input.setText("0.1")
        flow.widget.apply_scale()
    flow.widget.use_otsu_threshold()
    leaf = flow.viewer.layers[flow.module.LEAF_MASK_LAYER_NAME]
    leaf.data = np.array([[1, 1, 0], [1, 1, 0]], dtype=np.uint8)
    return crop, leaf


def _label_veins(flow):
    flow.widget.create_order_labels()
    order = flow.viewer.layers[flow.module.ORDER_LABELS_LAYER_NAME]
    order.data = (np.asarray(order.data) > 0).astype(np.uint8)
    return order


def test_otsu_waits_for_manual_leaf_confirmation(widget_flow):
    flow = widget_flow
    crop, leaf = _review_leaf(flow)
    assert flow.viewer.layers.selection.active is leaf
    assert leaf.mode == "paint"
    assert flow.module.VEIN_MASK_LAYER_NAME not in flow.viewer.layers
    assert not flow.widget.create_order_labels_button.isEnabled()
    flow.widget.threshold_slider.setValue(1000)
    _wait_for_delayed_mask_update(flow)
    assert flow.module.VEIN_MASK_LAYER_NAME not in flow.viewer.layers
    assert id(crop) not in flow.widget._layers.leaf_masks


def test_fill_leaf_holes_preserves_open_gaps_and_allows_manual_holes(widget_flow):
    flow = widget_flow
    assert not flow.widget.fill_leaf_holes_button.isEnabled()
    flow.image_layer.data = np.arange(81).reshape(9, 9)
    flow.roi_layer.add_rectangles(np.array([[0, 0], [0, 9], [9, 9], [9, 0]]))
    flow.widget.add_roi()
    flow.widget.apply_gaussian_filter()
    flow.widget.use_otsu_threshold()
    assert flow.widget.fill_leaf_holes_button.isEnabled()
    layers = flow.widget._layers
    crop = layers.active_crop_layer()
    leaf = layers.crop_to_leaf[id(crop)]
    before = np.zeros((9, 9), dtype=np.uint8)
    before[1:8, 1:8] = 1
    before[2:4, 5:7] = 0  # Enclosed holes, including real holes, are filled.
    before[5, 1:4] = 0  # Gap connected to the outside stays open.
    leaf.data = before.copy()
    flow.widget.fill_leaf_holes_button.click()
    expected = before.copy()
    expected[2:4, 5:7] = 1
    np.testing.assert_array_equal(leaf.data, expected)
    assert layers.processing(leaf)["leaf_hole_fills"] == [{"filled_px": 4}]
    assert id(crop) in layers.pending_leaf_masks
    assert id(crop) not in layers.crop_to_mask
    assert flow.viewer.layers.selection.active is leaf and leaf.mode == "paint"
    # Recreate a real hole with the eraser before confirming.
    leaf.data_setitem((np.array([2]), np.array([5])), 0)
    expected[2, 5] = 0
    flow.widget.confirm_leaf()
    np.testing.assert_array_equal(layers.confirmed_leaf_mask(crop), expected > 0)
    vein = layers.crop_to_mask[id(crop)]
    assert not vein.data[2, 5]
    # Filling again requires review/reconfirmation; existing vein edits stay intact.
    vein_before = vein.data.copy()
    flow.widget.fill_leaf_holes_button.click()
    with pytest.raises(ValueError, match="Confirm Leaf"):
        layers.confirmed_leaf_mask(crop)
    assert layers.crop_to_mask[id(crop)] is vein
    np.testing.assert_array_equal(vein.data, vein_before)


def test_confirmation_keeps_only_largest_leaf_component(widget_flow):
    flow = widget_flow
    crop, leaf = _review_leaf(flow)
    leaf.data = np.array([[1, 0, 1], [1, 0, 0]], dtype=np.uint8)
    flow.widget.confirm_leaf()
    expected = np.array([[1, 0, 0], [1, 0, 0]], dtype=bool)
    np.testing.assert_array_equal(flow.widget._layers.confirmed_leaf_mask(crop), expected)
    assert flow.widget._measurement_workflow.leaf_area_mm2() == pytest.approx(0.02)


def test_largest_component_filter_can_be_disabled(widget_flow):
    flow = widget_flow
    crop, leaf = _review_leaf(flow)
    leaf.data = np.array([[1, 0, 1], [1, 0, 0]], dtype=np.uint8)
    flow.widget._controls.largest_leaf_checkbox.setChecked(False)
    flow.widget.confirm_leaf()
    assert flow.widget._layers.confirmed_leaf_mask(crop).sum() == 3


def test_confirm_uses_edited_region_for_area_and_veins_and_export(widget_flow, tmp_path):
    from leaf_vein_order.provenance import array_digest
    import yaml
    import pandas as pd

    flow = widget_flow
    crop, leaf = _review_leaf(flow)
    expected = np.asarray(leaf.data) > 0
    flow.widget.confirm_leaf()
    vein = flow.viewer.layers[flow.module.VEIN_MASK_LAYER_NAME]
    assert not np.any(np.asarray(vein.data)[~expected])
    assert flow.widget._measurement_workflow.leaf_area_mm2() == pytest.approx(0.04)
    assert flow.widget.leaf_area_source_combo.currentData() == "leaf_mask"
    assert "0.04 mm²" in flow.widget.leaf_area_status_label.text()
    _label_veins(flow)
    rows = flow.widget.measure_veins()
    assert rows is not None
    assert all(row["leaf_area_mm2"] == pytest.approx(0.04) for row in rows)
    assert all(row["leaf_area_source"] == "leaf_mask" for row in rows)
    result = flow.widget.export_measurements(tmp_path / "export")
    np.testing.assert_array_equal(np.load(result.leaf_mask_npy), expected)
    record = yaml.safe_load(result.metadata_yaml.read_text(encoding="utf-8"))
    assert record["leaf_area"]["state"] == "specimen"
    assert record["leaf_area"]["scope"] == "current_roi"
    assert record["leaf_area"]["sha256"] == array_digest(expected.astype(np.uint8))
    exported = pd.read_csv(result.labels.measurements_csv)
    assert set(exported.leaf_area_source) == {"leaf_mask"}


def test_leaf_edits_require_reconfirmation_even_with_external_area(widget_flow, monkeypatch):
    flow = widget_flow
    _, leaf = _review_leaf(flow)
    flow.widget.confirm_leaf()
    order = _label_veins(flow)
    leaf.data = np.ones((2, 3), dtype=np.uint8)
    warnings = []
    monkeypatch.setattr(type(flow.widget._controls), "warn", lambda self, text: warnings.append(text))
    flow.widget.leaf_area_source_combo.setCurrentIndex(flow.widget.leaf_area_source_combo.findData("input"))
    flow.widget.leaf_area_input.setText("10")
    flow.widget._layers.activate(order)
    assert flow.widget.measure_veins() is None
    assert flow.widget.export_measurements() is None
    assert any("Confirm Leaf" in warning for warning in warnings)


def test_reconfirmation_can_cancel_or_replace_veins_and_orders(widget_flow, monkeypatch):
    from qtpy.QtWidgets import QMessageBox

    flow = widget_flow
    crop, leaf = _review_leaf(flow)
    flow.widget.confirm_leaf()
    order = _label_veins(flow)
    vein = flow.viewer.layers[flow.module.VEIN_MASK_LAYER_NAME]
    before = np.array(vein.data, copy=True)
    leaf.data = np.ones((2, 3), dtype=np.uint8)
    flow.widget._layers.activate(leaf)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)
    flow.widget.confirm_leaf()
    np.testing.assert_array_equal(vein.data, before)
    assert flow.widget._layers.is_present(order)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    flow.widget.confirm_leaf()
    assert not flow.widget._layers.is_present(order)
    assert not flow.widget._layers.is_present(vein)
    assert flow.widget._measurement_workflow.leaf_area_mm2() == pytest.approx(0.06)


def test_empty_leaf_is_not_confirmed(widget_flow, monkeypatch):
    flow = widget_flow
    crop, leaf = _review_leaf(flow)
    leaf.data = np.zeros((2, 3), dtype=np.uint8)
    warnings = []
    monkeypatch.setattr(type(flow.widget._controls), "warn", lambda self, text: warnings.append(text))
    flow.widget.confirm_leaf()
    assert warnings
    assert id(crop) not in flow.widget._layers.leaf_masks
    assert flow.module.VEIN_MASK_LAYER_NAME not in flow.viewer.layers


def test_unscaled_leaf_has_pixel_area_without_invented_mm_area(widget_flow):
    flow = widget_flow
    _, leaf = _review_leaf(flow, calibrated=False)
    flow.widget.confirm_leaf()
    _label_veins(flow)
    rows = flow.widget.measure_veins()
    assert rows is not None
    assert all(row["leaf_area_px"] == 4 for row in rows)
    assert all(row["leaf_area_mm2"] is None for row in rows)
    assert "4 px²" in flow.widget.leaf_area_status_label.text()


def test_recalibration_updates_confirmed_area(widget_flow):
    flow = widget_flow
    _, leaf = _review_leaf(flow)
    flow.widget.confirm_leaf()
    flow.widget.calibration_value_input.setText("0.2")
    flow.widget.apply_scale()
    assert flow.widget._measurement_workflow.leaf_area_mm2() == pytest.approx(0.16)
    assert leaf.metadata[flow.module.CALIBRATION_MM_PER_PIXEL_KEY] == pytest.approx(0.2)
    assert "0.16 mm²" in flow.widget.leaf_area_status_label.text()


def test_roi_replacement_removes_leaf_confirmation(widget_flow, monkeypatch):
    from qtpy.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    flow = widget_flow
    crop, leaf = _review_leaf(flow)
    flow.widget.confirm_leaf()
    flow.widget._layers.activate(flow.roi_layer)
    flow.widget.add_roi()
    assert not flow.widget._layers.is_present(leaf)
    assert id(crop) not in flow.widget._layers.leaf_masks
    assert not flow.widget.confirm_leaf_button.isEnabled()


def test_cleanup_stays_inside_confirmed_leaf(widget_flow):
    flow = widget_flow
    _, leaf = _review_leaf(flow)
    expected = np.asarray(leaf.data) > 0
    flow.widget.confirm_leaf()
    vein = flow.viewer.layers[flow.module.VEIN_MASK_LAYER_NAME]
    vein.data = np.ones((2, 3), dtype=np.uint8)
    flow.widget.min_object_size_spinbox.setValue(0)
    flow.widget.max_hole_size_spinbox.setValue(0)
    flow.widget.closing_radius_spinbox.setValue(0)
    flow.widget.opening_radius_spinbox.setValue(0)
    flow.widget.clean_mask()
    np.testing.assert_array_equal(np.asarray(vein.data) > 0, expected)


def test_external_area_is_explicit_and_never_falls_back_when_empty(widget_flow):
    flow = widget_flow
    _review_leaf(flow)
    flow.widget.confirm_leaf()
    _label_veins(flow)
    flow.widget.leaf_area_source_combo.setCurrentIndex(flow.widget.leaf_area_source_combo.findData("input"))
    rows = flow.widget.measure_veins()
    assert all(row["leaf_area_mm2"] is None for row in rows)
    flow.widget.leaf_area_input.setText("5")
    rows = flow.widget.measure_veins()
    assert all(row["leaf_area_mm2"] == 5 for row in rows)
    assert all(row["leaf_area_source"] == "input" for row in rows)


def test_area_source_shows_measured_value_or_external_input(widget_flow):
    flow = widget_flow
    _review_leaf(flow)
    flow.widget.confirm_leaf()
    controls = flow.widget._controls
    assert not controls.leaf_area_input.isVisibleTo(flow.widget)
    assert not controls.leaf_area_unit_combo.isVisibleTo(flow.widget)
    assert "0.04 mm²" in controls.confirmed_leaf_area_label.text()
    assert not controls.confirmed_leaf_area_label.isHidden()
    controls.leaf_area_source_combo.setCurrentIndex(controls.leaf_area_source_combo.findData("input"))
    assert not controls.leaf_area_input.isHidden()
    assert not controls.leaf_area_unit_combo.isHidden()
    assert controls.confirmed_leaf_area_label.isHidden()
    controls.leaf_area_input.setText("12.3")
    controls.leaf_area_source_combo.setCurrentIndex(controls.leaf_area_source_combo.findData("leaf_mask"))
    assert controls.leaf_area_input.isHidden()
    controls.leaf_area_source_combo.setCurrentIndex(controls.leaf_area_source_combo.findData("input"))
    assert controls.leaf_area_input.text() == "12.3"


def test_vein_brush_and_fill_stay_inside_confirmed_leaf(widget_flow):
    flow = widget_flow
    crop, _ = _review_leaf(flow)
    flow.widget.confirm_leaf()
    vein = flow.viewer.layers[flow.module.VEIN_MASK_LAYER_NAME]
    leaf = flow.widget._layers.confirmed_leaf_mask(crop).copy()
    vein.data = np.zeros_like(vein.data)
    vein.brush_size = 20
    vein.paint((0, 1), 1)
    flow.app.processEvents()
    np.testing.assert_array_equal(vein.data > 0, leaf)
    vein.data = np.zeros_like(vein.data)
    vein.fill((0, 2), 1)
    flow.app.processEvents()
    assert not np.any(vein.data[~leaf])
    # Mixed writes include erasing and painting; only inside pixels can become 1.
    vein.data_setitem((np.array([0, 0, 1]), np.array([0, 2, 2])), np.array([1, 1, 0]))
    assert vein.data[0, 0] == 1
    assert not np.any(vein.data[~leaf])
    vein.data_setitem((np.array([0]), np.array([0])), 0)
    assert vein.data[0, 0] == 0


def test_bulk_vein_edits_clip_outside_without_changing_inside_orders(widget_flow):
    flow = widget_flow
    crop, _ = _review_leaf(flow)
    flow.widget.confirm_leaf()
    vein = flow.viewer.layers[flow.module.VEIN_MASK_LAYER_NAME]
    vein.data = np.ones_like(vein.data)
    order = _label_veins(flow)
    labels = np.array([[2, 3, 0], [2, 3, 0]], np.uint8)
    order.data = labels.copy()
    vein.data = np.ones_like(vein.data)
    np.testing.assert_array_equal(order.data, labels)
    assert not np.any(vein.data[~flow.widget._layers.confirmed_leaf_mask(crop)])
    boundary = flow.widget._mask_workflow.leaf_boundary
    flow.widget._layers.clear_mask_layer(crop)
    assert not boundary.installed


def test_edit_mask_repairs_legacy_overflow_and_preserves_annotations(widget_flow, tmp_path):
    flow = widget_flow
    crop, _ = _review_leaf(flow)
    flow.widget.confirm_leaf()
    vein = flow.viewer.layers[flow.module.VEIN_MASK_LAYER_NAME]
    vein.data = np.ones_like(vein.data)
    order = _label_veins(flow)
    # Bypass update events to check that opening the editor enforces the boundary too.
    with vein.events.blocker_all():
        vein.data = np.ones_like(vein.data)
    order.data = np.array([[2, 3, 4], [2, 3, 4]], np.uint8)
    flow.widget._layers.activate(order)
    flow.widget.edit_mask_button.click()
    expected = np.array([[2, 3, 0], [2, 3, 0]], np.uint8)
    np.testing.assert_array_equal(order.data, expected)
    assert flow.widget._layers.mask_to_order_labels[id(vein)] is order
    assert flow.widget._layers.confirmed_leaf_mask(crop).sum() == 4
    result = flow.widget.export_measurements(tmp_path / "repaired")
    assert result is not None
    np.testing.assert_array_equal(np.load(result.labels.order_labels_npy), expected)


def test_vein_boundary_uses_frozen_leaf_until_reconfirmation(widget_flow):
    flow = widget_flow
    crop, editable_leaf = _review_leaf(flow)
    flow.widget.confirm_leaf()
    vein = flow.viewer.layers[flow.module.VEIN_MASK_LAYER_NAME]
    editable_leaf.data = np.zeros_like(editable_leaf.data)
    vein.data = np.ones_like(vein.data)
    np.testing.assert_array_equal(vein.data > 0, flow.widget._layers.leaf_masks[id(crop)])
    assert vein.data.sum() == 4
    with pytest.raises(ValueError, match="Confirm Leaf"):
        flow.widget._layers.confirmed_leaf_mask(crop)
