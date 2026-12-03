"""Exercise the guide in a host window without changing analysis layers."""

import pytest
import numpy as np

from widget_helpers import _has_qt_backend

if not _has_qt_backend():
    pytest.skip("No Qt backend is installed.", allow_module_level=True)

from qtpy.QtCore import QPoint, Qt
from qtpy.QtTest import QTest
from qtpy.QtWidgets import QHBoxLayout, QWidget

def _show_in_window(flow):
    host = QWidget()
    host.resize(1000, 700)
    QHBoxLayout(host).addWidget(flow.widget)
    host.show()
    flow.app.processEvents()
    return host


def test_folipuka_drag_and_window_bounds(widget_flow):
    flow = widget_flow
    host = _show_in_window(flow)
    try:
        guide = flow.widget.folipuka_assistant
        assert guide.isVisible()
        assert guide.parentWidget() is host
        assert not guide.mascot.pixmap().isNull()
        assert guide.mascot.pixmap().width() <= 128
        assert guide.mascot.pixmap().height() <= 128
        assert guide.mascot.pixmap().hasAlphaChannel()
        assert "Guide" in flow.widget.folipuka_checkbox.text()
        start = guide.pos()
        point = QPoint(60, 60)
        QTest.mousePress(guide.mascot, Qt.MouseButton.LeftButton, pos=point)
        QTest.mouseMove(guide.mascot, point - QPoint(180, 120))
        QTest.mouseRelease(guide.mascot, Qt.MouseButton.LeftButton, pos=point)
        assert guide.pos() != start
        assert guide._drag_offset is None
        guide.move(900, 600)
        host.resize(700, 500)
        flow.app.processEvents()
        assert host.rect().contains(guide.geometry())
        # The transparent area beside the dolphin lets canvas clicks through.
        assert not guide.mask().contains(QPoint(5, guide.height() - 5))
    finally:
        host.close()


def test_folipuka_guide_toggle_and_dock_lifetime(widget_flow):
    flow = widget_flow
    host = _show_in_window(flow)
    try:
        guide = flow.widget.folipuka_assistant
        flow.widget._controls.open_section("orders")
        flow.app.processEvents()
        # Opening a later section does not claim earlier operations succeeded.
        assert "Apply Scale" in guide.message.text()
        guide.dismissed.emit()
        assert not flow.widget.folipuka_checkbox.isChecked()
        assert not guide.isVisible()
        flow.widget.folipuka_checkbox.setChecked(True)
        assert guide.isVisible()
        layers_before = list(flow.viewer.layers)
        flow.widget.hide()
        assert not guide.isVisible()
        flow.widget.show()
        assert guide.isVisible()
        assert list(flow.viewer.layers) == layers_before
    finally:
        host.close()


def _message(flow):
    flow.app.processEvents()
    flow.app.processEvents()
    return flow.widget.folipuka_assistant.message.text()


def _choose_language(flow, language):
    combo = flow.widget._controls.language_combo
    combo.setCurrentIndex(combo.findData(language))
    flow.app.processEvents()


def test_guide_language_defaults_to_english_switches_and_is_saved(widget_flow):
    from leaf_vein_order.settings import load_settings

    flow = widget_flow
    widget = flow.widget
    assert widget._controls.language_combo.currentData() == "en"
    assert widget.folipuka_checkbox.text() == "Show Guide"
    assert "File > Open" in _message(flow) or "Apply Scale" in _message(flow)
    english = _message(flow)
    _choose_language(flow, "ja")
    assert widget.folipuka_checkbox.text() == "ガイドを表示"
    assert _message(flow) != english
    assert "してください" in _message(flow)
    path = widget._settings_workflow.path
    assert load_settings(path).values["display"]["language"] == "ja"
    _choose_language(flow, "en")
    assert _message(flow) == english
    assert load_settings(path).values["display"]["language"] == "en"


def test_guide_follows_buttons_from_roi_through_leaf_confirmation(widget_flow):
    flow = widget_flow
    widget = flow.widget
    _choose_language(flow, "ja")
    flow.image_layer.data = np.arange(81).reshape(9, 9)
    widget.apply_scale_button.click()
    assert "矩形または多角形" in _message(flow)
    flow.roi_layer.add_rectangles(np.array([[0, 0], [0, 9], [9, 9], [9, 0]]))
    assert "Add ROI" in _message(flow)
    widget.add_roi_button.click()
    assert "Apply Gaussian" in _message(flow)
    widget.apply_gaussian_button.click()
    assert "Apply Otsu" in _message(flow)
    widget.otsu_button.click()
    assert "Fill holes" in _message(flow)
    leaf = widget._layers.crop_to_leaf[id(widget._layers.active_crop_layer())]
    data = np.zeros((9, 9), np.uint8)
    data[1:8, 1:8] = 1
    data[4, 4] = 0
    leaf.data = data
    widget.fill_leaf_holes_button.click()
    assert "本当の穴" in _message(flow)
    widget.confirm_leaf_button.click()
    assert "Mask threshold" in _message(flow)
    for control in (widget.min_object_size_spinbox, widget.max_hole_size_spinbox,
                    widget.closing_radius_spinbox, widget.opening_radius_spinbox):
        control.setValue(0)
    widget.clean_mask_button.click()
    assert "Create Order Labels" in _message(flow)
    widget.create_order_labels_button.click()
    assert "Mark Start & End" in _message(flow)


def test_guide_follows_endpoint_count_preview_paint_and_export(widget_flow, tmp_path):
    from test_widget_endpoint_trace import setup_leaf

    flow = widget_flow
    _choose_language(flow, "ja")
    order, _, _ = setup_leaf(flow)
    widget = flow.widget
    widget.mark_trace_button.click()
    assert "0 / 2" in _message(flow)
    seeds = widget._endpoint_trace_workflow.seeds
    seeds.add([40, 12])
    assert "1 / 2" in _message(flow)
    assert "先端" in _message(flow)
    seeds.add([40, 105])
    assert "Preview Selected Vein" in _message(flow)
    assert widget.preview_selected_vein() is not None
    assert "Confirm & Paint" in _message(flow)
    widget.confirm_trace_button.click()
    assert "0 / 2" in _message(flow)
    widget._controls.manual_paint_button.click()
    assert "Paint as" in _message(flow)
    widget._controls.open_section("export")
    assert "Export Measurements" in _message(flow)
    assert widget.export_measurements(tmp_path / "exports") is not None
    assert "保存できています" in _message(flow)
    order.data = order.data.copy()
    assert "Export Measurements" in _message(flow)


def test_guide_does_not_advance_on_failed_action_or_reappear_when_hidden(widget_flow, monkeypatch):
    flow = widget_flow
    widget = flow.widget
    _choose_language(flow, "ja")
    widget.calibration_value_input.setText("0")
    widget.apply_scale_button.click()
    assert "Apply Scale" in _message(flow)
    widget.folipuka_checkbox.setChecked(False)
    widget._controls.open_section("settings")
    assert "設定ファイル" in _message(flow)
    assert not widget.folipuka_assistant.isVisible()
